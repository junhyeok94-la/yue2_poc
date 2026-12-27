"""Durable RVC jobs. Only completed, server-created model IDs can be used by a song."""
import json
import re
import shutil
import sys
from pathlib import Path
import tempfile
import threading
import time
import traceback
import uuid

import engine

CUSTOM = re.compile(r"rvc-([a-f0-9]{32})")
AUDIO = re.compile(r"[a-f0-9]{32}\.(wav|mp3|flac|ogg)")


def setup(db):
    db.execute("""CREATE TABLE IF NOT EXISTS voice_jobs(
        id TEXT PRIMARY KEY, artist TEXT REFERENCES docs(id), version INTEGER,
        name TEXT, inputs TEXT, status TEXT, error TEXT, created REAL, UNIQUE(artist,version))""")
    db.execute("UPDATE voice_jobs SET status='interrupted' WHERE status='training'")


def progress(folder):
    try:
        return json.loads((folder/"progress.json").read_text("utf8"))
    except (OSError, ValueError):
        return {}


def ready(folder):
    return all((folder/key).is_file() and (folder/key).stat().st_size>0
               for key in ("model.pth","bank.pt","preview.wav"))


class VoiceJobs:
    def __init__(self, studio):
        self.studio=studio
        self.home=studio.home/"voices"

    def models(self,db):
        return {"rvc-"+r["id"]:dict(name=r["name"]+" v"+str(r["version"]),preview=True,
                                    version=r["version"],artistId=r["artist"])
                for r in db.execute("SELECT * FROM voice_jobs WHERE status='done' ORDER BY created DESC")
                if ready(self.home/r["id"])}

    def status(self):
        with self.studio.db() as db:
            rows=db.execute("SELECT * FROM voice_jobs ORDER BY created DESC").fetchall()
            models=self.models(db)
        jobs=[]
        for r in rows:
            folder=self.home/r["id"]
            job=dict(r)
            job["inputs"]=json.loads(job["inputs"])
            job["progress"]=progress(folder)
            if r["status"]=="done" and "rvc-"+r["id"] not in models:
                job.update(status="failed",error="저장된 모델 파일을 찾지 못했어요.")
            jobs.append(job)
        return dict(jobs=jobs,models=models)

    def enqueue(self,artist,rev,assets,separate=()):
        from train_voice import inspect_audio, MIN_SECONDS, MAX_SECONDS
        if not (isinstance(assets,list) and 0<len(assets)<=200 and
                all(isinstance(a,str) and AUDIO.fullmatch(a) for a in assets) and len(set(assets))==len(assets)):
            raise ValueError("학습할 보컬을 선택해 주세요. WAV, MP3, FLAC, OGG 파일을 200개까지 사용할 수 있어요.")
        total=0
        if not isinstance(separate,(list,tuple)) or not all(isinstance(a,str) and a in assets for a in separate):
            raise ValueError("보컬을 분리할 파일을 다시 선택해 주세요.")
        root=(self.studio.home/"assets").resolve()
        for asset in assets:
            path=root/asset
            if not path.is_file() or path.resolve().parent!=root:
                raise ValueError("학습 자료를 찾지 못했어요.")
            total+=inspect_audio(path)
        if not MIN_SECONDS<=total<=MAX_SECONDS:
            raise ValueError(f"선택한 자료는 {total:.1f}초예요. 합계 {MIN_SECONDS}초부터 {MAX_SECONDS//60}분까지 선택해 주세요.")
        with self.studio.db() as db:
            row=db.execute("SELECT * FROM docs WHERE id=? AND kind='artist'",(artist,)).fetchone()
            if not row or row["rev"]!=rev:
                raise ValueError("가수 정보가 바뀌었어요. 새로고침해 주세요.")
            doc=json.loads(row["body"])
            files={m["asset"]:m.get("name") or m["asset"] for m in doc.get("materials",[])}
            if doc.get("hidden") or not set(assets)<=files.keys():
                raise ValueError("이 가수에게 담은 자료만 선택해 주세요.")
            if db.execute("SELECT 1 FROM voice_jobs WHERE artist=? AND status IN ('queued','training')",(artist,)).fetchone():
                raise ValueError("이 가수의 학습이 이미 진행 중이에요.")
            version=db.execute("SELECT COALESCE(MAX(version),0)+1 FROM voice_jobs WHERE artist=?",(artist,)).fetchone()[0]
            ident=uuid.uuid4().hex
            inputs=dict(assets=assets,names=[files[a] for a in assets],seconds=round(total,2),
                        separate=[a for a in assets if a in separate])
            db.execute("INSERT INTO voice_jobs VALUES(?,?,?,?,?,?,?,?)",
                       (ident,artist,version,doc["title"],json.dumps(inputs,ensure_ascii=False),"queued","",time.time()))
        self.studio.wake.set()
        return ident

    def cancel(self,ident):
        app=self.studio
        with app.guard,app.db() as db:
            cur=db.execute("UPDATE voice_jobs SET status='cancelled' WHERE id=? AND status IN ('queued','training')",(ident,))
            if not cur.rowcount:
                raise ValueError("이미 종료된 학습이에요.")
            if ident in app.events:
                app.events[ident].set()

    def process(self):
        app=self.studio
        with app.guard,app.db() as db:
            row=db.execute("SELECT * FROM voice_jobs WHERE status='queued' ORDER BY created LIMIT 1").fetchone()
            if not row:
                return False
            take=db.execute("SELECT MIN(updated) FROM takes WHERE status='queued'").fetchone()[0]
            if take is not None and take<row["created"]:
                return False
            ident=row["id"]
            cancel=app.events[ident]=threading.Event()
            db.execute("UPDATE voice_jobs SET status='training' WHERE id=?",(ident,))
        folder=self.home/ident
        status,error="done",""
        try:
            folder.mkdir(parents=True)
            (folder/"input.json").write_text(row["inputs"],"utf8")
            if shutil.disk_usage(folder).free<512*1024**2:
                raise ValueError("학습에 필요한 디스크 공간이 부족해요.")
            with engine.GPU:
                if cancel.is_set():
                    raise engine.Cancelled()
                engine.free_chat_memory()
                from train_voice import progress as report
                separate=json.loads(row["inputs"]).get("separate",[])
                for i,asset in enumerate(separate):
                    if cancel.is_set():
                        raise engine.Cancelled()
                    report(folder,"separating",file=i+1,files=len(separate))
                    with tempfile.TemporaryDirectory(dir=folder) as tmp:
                        engine.separate(app.home/"assets"/asset,Path(tmp),cancel,folder)
                        shutil.copyfile(Path(tmp)/"vocals.wav",folder/(asset+".vocal.wav"))
                if cancel.is_set():
                    raise engine.Cancelled()
                engine.run([sys.executable,"-u","-X","utf8",str(engine.ROOT/"studio/train_voice.py"),str(folder)],
                           folder,cancel,timeout=7200)
            if not ready(folder):
                raise ValueError("완성된 모델이나 미리 듣기 파일을 확인할 수 없어요.")
            engine.inspect(folder/"preview.wav")
        except engine.Cancelled:
            status="interrupted"
        except Exception as exc:
            traceback.print_exc()
            status="failed"
            error=progress(folder).get("error") or (str(exc) if isinstance(exc,ValueError) else
                    "학습을 완료하지 못했어요. GPU와 모델 파일을 확인해 주세요. 기록은 voices/"+ident+"/engine.log에 있어요.")
        finally:
            with app.guard,app.db() as db:
                db.execute("UPDATE voice_jobs SET status=?,error=? WHERE id=? AND status='training'",(status,error,ident))
                app.events.pop(ident,None)
        return True
