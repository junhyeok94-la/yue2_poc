"""Local snapshots. Never extract over an existing workspace."""
from contextlib import closing, contextmanager
from pathlib import Path
import hashlib
import json
import os
import re
import shutil
import sqlite3
import tempfile
import threading
import time
import zipfile

from store import Studio, require, uid

FORMAT = "hansojul-1"
DIRS = ("studio-v1", "vocal-import", "voice-test/casting", "voice-test/duet")
KEY = re.compile("[a-f0-9]{32}")
MB = 1024**2


def write_json(path, data):
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(data, ensure_ascii=False), "utf8")
    os.replace(temp, path)


def read_json(path):
    return json.loads(path.read_text("utf8"))


def files(base):
    for part in DIRS:
        root = base / part
        if not root.exists():
            continue
        for path in sorted(root.rglob("*")):
            require(path.resolve() == path.absolute() and not path.is_symlink(),
                    "백업 대상에 링크가 있어요. 실제 파일을 확인해 주세요.")
            if not path.is_file() or path.name in ("studio.sqlite", "studio.sqlite-wal",
                    "studio.sqlite-shm", "studio.sqlite-journal") or path.suffix == ".tmp":
                continue
            yield path.relative_to(base).as_posix(), path


def fingerprint(base):
    digest = hashlib.sha256()
    for name, path in [("db", base/"studio-v1/studio.sqlite"), *files(base)]:
        s = path.stat()
        digest.update(f"{name}:{s.st_size}:{s.st_mtime_ns}\n".encode())
    return digest.hexdigest()


def transfer(source, dest, progress):
    h = hashlib.sha256()
    while chunk := source.read(2*MB):
        h.update(chunk)
        dest.write(chunk)
        progress["bytes"] += len(chunk)
    return h.hexdigest()


def audit(base):
    """Validate the DB and the files that have identities outside this ZIP."""
    home = base/"studio-v1"
    missing = []
    def check(path, digest=None):
        require(path.resolve().is_relative_to(base.resolve()))
        if not path.is_file():
            missing.append(path.relative_to(base).as_posix())
        elif digest:
            h = hashlib.sha256()
            with path.open("rb") as src:
                while chunk := src.read(2*MB):
                    h.update(chunk)
            require(h.hexdigest()==digest, "저장된 녹음의 해시가 다릅니다. "+path.name)
    with closing(sqlite3.connect((home/"studio.sqlite").as_uri()+"?mode=ro&immutable=1",uri=True)) as db:
        require(db.execute("PRAGMA integrity_check").fetchone()==("ok",)
                and not db.execute("PRAGMA foreign_key_check").fetchall(), "백업 DB 검사 실패")
        for key, output in db.execute("SELECT id,output FROM takes"):
            for kind, info in json.loads(output).items():
                check(home/key/(kind+".wav"),info.get("sha256"))
                if "score" in info:
                    check(home/key/"score.abc",info["score"]["sha256"])
                for part in info.get("ensemble",{}).get("singers",[]):
                    check(home/key/part["file"],part["sha256"])
        for key,inputs in db.execute("SELECT id,inputs FROM voice_jobs WHERE status='done'"):
            for name in ("model.pth","bank.pt","preview.wav","sources.json"):
                check(home/"voices"/key/name)
            for name in json.loads(inputs)["assets"]:
                check(home/"assets"/name)
        for key, in db.execute("SELECT DISTINCT key FROM vocal_sources WHERE stage='ready'"):
            check(base/"vocal-import"/key/"review.json")
        for kind,body in db.execute("SELECT kind,body FROM docs"):
            b=json.loads(body)
            for m in b.get("materials",[])+b.get("messages",[]):
                if m.get("asset"):
                    check(home/"assets"/m["asset"])
            if b.get("cover"):
                check(home/"assets"/b["cover"])
            if kind=="album":
                for item in [b,*b.get("history",[])]:
                    if item.get("exportKey"):
                        check(home/"exports"/item["exportKey"]/"album.zip")
        counts={k:count for k,count in db.execute("SELECT kind,count(*) FROM docs GROUP BY kind")}
    require(not missing,"백업 참조 파일이 없어요. "+", ".join(missing[:3]))
    return counts


def idle(app):
    with app.db() as db:
        pending=any(db.execute(q).fetchone() for q in (
            "SELECT 1 FROM takes WHERE status NOT IN ('done','failed','cancelled','interrupted')",
            "SELECT 1 FROM voice_jobs WHERE status IN ('queued','training')",
            "SELECT 1 FROM vocal_sources WHERE stage IN ('queued','download','decode','separate','analyze')"))
    require(not pending,"생성·학습·가져오기가 끝난 뒤 다시 시도해 주세요.")


def snapshot(app, out, progress, auto=False, workspace="main"):
    base=app.home.parent
    require(app.home.name=="studio-v1")
    idle(app)
    out.mkdir(exist_ok=True, parents=True)
    key=uid()
    with tempfile.TemporaryDirectory(dir=out) as td:
        work=Path(td)
        dbfile=work/"studio.sqlite"
        with closing(sqlite3.connect(app.home/"studio.sqlite")) as src, closing(sqlite3.connect(dbfile)) as dest:
            src.backup(dest)
        items=[("studio-v1/studio.sqlite",dbfile),*files(base)]
        total=sum(f.stat().st_size for _,f in items)
        require(shutil.disk_usage(out).free>total+256*MB,"백업 저장 공간이 부족해요.")
        progress.update(total=total,bytes=0)
        archive=work/"snapshot.zip"
        manifest={}
        with zipfile.ZipFile(archive,"x",allowZip64=True) as z:
            for name,f in items:
                with f.open("rb") as source,z.open(name,"w",force_zip64=True) as target:
                    manifest[name]=transfer(source,target,progress)
            z.writestr("manifest.json",json.dumps(dict(format=FORMAT,files=manifest)))
        progress["phase"]="검사 중"
        counts=audit(base)
        info=dict(key=key,created=time.time(),auto=auto,workspace=workspace,counts=counts,
                  count=len(items),size=archive.stat().st_size,signature=fingerprint(base))
        with zipfile.ZipFile(archive) as z:
            require(z.testzip() is None, "백업 파일 검사 실패")
        archive.replace(out/(key+".zip"))
        write_json(out/(key+".json"),info)
    return info


def restore(archive,copies,progress):
    copies.mkdir(parents=True,exist_ok=True)
    key=uid()
    with tempfile.TemporaryDirectory(dir=copies) as td,zipfile.ZipFile(archive) as z:
        work=Path(td)/"workspace"
        meta=json.loads(z.read("manifest.json"))
        names=meta["files"]
        entries=z.infolist()
        require(meta["format"]==FORMAT and "studio-v1/studio.sqlite" in names and
                len(entries)==len(names)+1 and set(z.namelist())==set(names)|{"manifest.json"},
                "백업 형식이 맞지 않아요.")
        total=sum(x.file_size for x in entries if x.filename!="manifest.json")
        require(shutil.disk_usage(copies).free>total+256*MB,"복원할 공간이 부족해요.")
        progress.update(bytes=0,total=total)
        for name,digest in names.items():
            require(name.startswith(tuple(k+"/" for k in DIRS)) and "\\" not in name and ":" not in name
                    and all(s not in ("",".","..") and s==s.rstrip(". ") for s in name.split("/")))
            dest=work/name
            require(dest.resolve().is_relative_to(work.resolve()) and not dest.is_reserved())
            dest.parent.mkdir(exist_ok=True,parents=True)
            with z.open(name) as src,dest.open("xb") as target:
                require(transfer(src,target,progress)==digest,"파일 검사 실패 · "+name)
        progress["phase"]="복원 검사 중"
        counts=audit(work)
        # A dormant backup can be older than the trash retention period. Give
        # the copy time to recover those songs before Studio's startup sweep.
        with closing(sqlite3.connect(work/"studio-v1/studio.sqlite")) as db, db:
            db.execute("""UPDATE docs SET body=json_set(body,'$.trashedAt',?)
                          WHERE kind='song' AND json_extract(body,'$.hidden')=1""",(time.time(),))
        write_json(work/"copy.json",dict(key=key,created=time.time(),backup=archive.stem,counts=counts))
        work.rename(copies/key)
    return key


class Manager:
    """Only one live workspace. Heavy work runs off the request thread."""
    def __init__(self, server, base, bind):
        self.server,self.base,self.bind=server,base,bind
        self.out=base/"studio-backups"
        self.out.mkdir(exist_ok=True)
        self.copies=base/"studio-copies"
        self.settings=self.out/"settings.json"
        self.options=read_json(self.settings) if self.settings.exists() else {}
        self.lock=threading.RLock()
        self.job={}
        self.writers=0
        self.changed=time.time()
        self.closed=threading.Event()
        self.active=self.options.get("active","main")
        try:
            self.open(self.active)
        except (OSError,ValueError,sqlite3.Error):
            if self.active=="main":raise
            self.open("main")
            self.job={"error":"최근 사본을 열지 못해 기본 작업실을 열었어요."}
        threading.Thread(target=self.schedule,daemon=True).start()

    def open(self,key):
        base=self.base
        if key!="main":
            require(isinstance(key,str) and KEY.fullmatch(key))
            base=self.copies/key
            require((base/"copy.json").is_file() and (base/"studio-v1/studio.sqlite").is_file(),
                    "작업실 사본을 찾지 못했어요.")
        old=getattr(self.server,"app",None)
        if old:
            require(key!=self.active,"이미 열려 있는 작업실이에요.")
            idle(old)
            require(not self.matching(),"음색 비교가 끝난 뒤 전환해 주세요.")
        if old:
            require(old.maintenance.acquire(timeout=3),"이전 작업을 마치는 중이에요. 잠시 후 다시 시도해 주세요.")
        try:
            self.bind(base)
            app=Studio(base/"studio-v1")
            opts=dict(self.options,active=key)
            write_json(self.settings,opts)
        except Exception:
            if old:self.bind(old.home.parent)
            raise
        finally:
            if old:old.maintenance.release()
        if old:old.close()
        self.options=opts
        self.active=key
        self.server.app=app
        app.task.start()

    def matching(self):
        matcher=self.server.app.imports.matcher
        with matcher.lock:
            return any(v["stage"]=="matching" for v in matcher.jobs.values())

    def schedule(self):
        while not self.closed.wait(60):
            try:
                if not self.options.get("auto") or time.time()-self.changed<60:continue
                self.command(dict(action="automatic"),self.active)
            except (ValueError,OSError):
                continue

    @contextmanager
    def writing(self,workspace):
        with self.lock:
            require(self.active==workspace,"작업실이 바뀌었어요. 이 탭을 새로고침해 주세요.")
            self.writers+=1
            self.changed=time.time()
        try:
            yield
        finally:
            with self.lock:self.writers-=1

    def entries(self,copy=False):
        rows=[]
        for f in (self.copies.glob("*/copy.json") if copy else self.out.glob("*.json")):
            key=f.parent.name if copy else f.stem
            if not KEY.fullmatch(key) or (not copy and not self.archive(key).is_file()):continue
            try:
                row=read_json(f)
                if row.get("key")==key:rows.append(row)
            except (OSError,ValueError):continue
        return sorted(rows,key=lambda x:x["created"],reverse=True)

    def archive(self,key):
        require(isinstance(key,str) and KEY.fullmatch(key))
        return self.out/(key+".zip")

    def status(self):
        return dict(active=self.active,auto=self.options.get("auto",False),archives=self.entries(),
                    copies=self.entries(True),job=dict(self.job),path=str(self.out))

    def command(self,data,workspace):
        mode,key=data["action"],data.get("key")
        with self.lock:
            require(workspace==self.active,"작업실이 바뀌었어요. 새로고침해 주세요.")
            require(not self.job.get("running") and not self.writers, "저장이나 다른 작업이 끝난 뒤 다시 시도해 주세요.")
            if mode=="auto":
                self.options["auto"]=data["enabled"] is True
                write_json(self.settings,self.options)
                return dict(ok=True)
            if mode=="open":
                self.open(key)
                self.job={}
                return dict(ok=True)
            require(mode in ("create","automatic","restore"))
            if mode=="restore":
                require(self.archive(key).is_file() and (self.out/(key+".json")).is_file(),"등록한 백업을 찾지 못했어요.")
            else:
                idle(self.server.app)
                require(not self.matching(),"음색 비교가 끝난 뒤 백업해 주세요.")
            if mode=="automatic":
                entries=[r for r in self.entries() if r["workspace"]==self.active]
                if entries and time.time()-entries[0]["created"]<86400:return
                if entries and entries[0]["signature"]==fingerprint(self.server.app.home.parent):return
                if sum(r["auto"] for r in entries)>=3:
                    self.job=dict(error="자동 백업 3개를 보관 중이에요. ZIP과 같은 이름의 JSON을 다른 폴더로 옮겨 주세요.")
                    return
            self.job=dict(phase="복원 중" if mode=="restore" else "백업 중",running=True,bytes=0)
            self.thread=threading.Thread(target=self.run,args=(mode,key),daemon=True)
            self.thread.start()
            return dict(ok=True)

    def run(self,mode,key):
        try:
            if mode=="restore":
                restored=restore(self.archive(key),self.copies,self.job)
                self.job.update(phase="복원 완료",copy=restored)
            else:
                app=self.server.app
                with self.lock:
                    require(not self.writers and not self.matching(),"저장 후 다시 시도해 주세요.")
                    with app.maintenance:
                        snapshot(app,self.out,self.job,mode=="automatic",self.active)
                self.job["phase"]="백업 완료"
        except Exception as exc:
            self.job.update(error=str(exc) or "저장 공간과 파일을 확인하세요.",phase="중단")
        finally:
            self.job["running"]=False

    def close(self):
        self.closed.set()
        if getattr(self,"thread",None):self.thread.join()
        self.server.app.close()
