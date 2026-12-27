"""Versioned documents and immutable render inputs. One consumer owns the GPU."""
from contextlib import contextmanager
import json
from pathlib import Path
import re
import secrets
import shutil
import sqlite3
import threading
import time
import traceback
import uuid

import engine
import ensemble as parts
import song_trash
import voice_jobs

ROOT = engine.ROOT
ID = re.compile("[0-9a-f]{32}")
ACTIVE = ("queued", "generating", "checking", "original", "separating", "converting", "converted")
LAB = ROOT / "outputs/voice-test"
RUN = LAB / "casting/runs" / engine.VOICES["seoyun-1"]
VOICE_NAMES = {"seoyun-1": "서윤", "guest-1": "게스트"}


def voice_models():
    """The guest converter also initializes the base Voice network and feature bank."""
    if not all((RUN / name).is_file() for name in ("rain-320.pth", "rain-bank.pt")):
        return {}
    models = {"seoyun-1": VOICE_NAMES["seoyun-1"]}
    if all((LAB / "duet" / name).is_file() for name in ("guest-320.pth", "guest-bank.pt")):
        models["guest-1"] = VOICE_NAMES["guest-1"]
    return models


def pack(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False)


def require(condition, message="입력값을 확인해 주세요."):
    if not condition:
        raise ValueError(message)


def uid():
    return uuid.uuid4().hex


def validate(kind, doc):
    require(kind in ("song", "artist", "album") and isinstance(doc, dict))
    require(isinstance(doc.get("title"), str) and len(doc["title"]) <= 100)
    if kind in ("song","artist"):
        voice=doc.get("voice","")
        require(isinstance(voice,str) and (voice in ("",*engine.VOICES) or voice_jobs.CUSTOM.fullmatch(voice)))
    if kind == "song":
        for field, limit in (("lyrics", 12000), ("style", 2000), ("input", 12000), ("brief",1000)):
            require(isinstance(doc.get(field, ""), str) and len(doc.get(field, "")) <= limit,
                    f"{field} 길이를 확인해 주세요. 최대 {limit}자예요.")
        require(doc.get("engine") in engine.PROFILES)
        require(type(doc.get("keepBacking", False)) is bool)
        require(type(doc.get("applyDirections", True)) is bool)
        for key in ("directions", "messages", "marks", "stars", "locks","cues"):
            require(isinstance(doc.get(key, []), list))
        for cue in doc.get("cues",[]):
            require(isinstance(cue,dict) and type(cue.get("start")) is int and cue["start"]>=0
                    and isinstance(cue.get("part"),str) and all(k=="start" or
                    isinstance(v,str) and len(v)<= (12000 if k in ("part","cue") else 300)
                    for k,v in cue.items()), "구간 디렉을 확인해 주세요.")
    else:
        require(doc["title"].strip())
    if kind == "artist":
        materials=doc.get("materials",[])
        require(isinstance(materials,list) and all(isinstance(m,dict) and isinstance(m.get("name",""),str)
                and isinstance(m.get("asset"),str) for m in materials))
    if kind == "album":
        rows = doc.get("tracks", [])
        require(isinstance(rows, list) and len(rows) == len(set(rows)))
        require(not doc.get("lead") or doc["lead"] in rows)
        plans=doc.get("plans",[])
        require(isinstance(plans,list) and isinstance(doc.get("direction",""),str)
                and len(doc.get("direction",""))<=2000)
        seen=set()
        for p in plans:
            require(isinstance(p,dict) and ID.fullmatch(p["id"]) and p["id"] not in seen
                    and isinstance(p["title"],str) and p["title"].strip() and len(p["title"])<=100
                    and isinstance(p["role"],str) and len(p["role"])<=1000
                    and (not p.get("song") or ID.fullmatch(p["song"])),"트랙 기획을 확인해 주세요.")
            seen.add(p["id"])
        linked=[p["song"] for p in plans if p.get("song")]
        require(len(set(linked))==len(linked),"이미 연결된 초안이에요.")
        for ref in rows:
            config=doc.get("settings",{}).get(ref,{})
            level=config.get("trim",0)
            amount=config.get("compression",0)
            require(type(amount) is int and amount in (0,1,2) and type(level) in (int,float)
                    and -12<=level<=12,"수록곡의 음량과 압축을 확인해 주세요.")


def previous():
    """Enumerate known successful renders only. Never accept paths from the browser."""
    rows = {}
    outputs = ROOT / "outputs"
    for p in sorted(outputs.glob("20??-??-??/*/metadata.json"), reverse=True):
        try:
            meta = engine.cli.read_json(p)
            side = p.parent / "library.json"
            info = engine.cli.read_json(side) if side.is_file() else {}
            wav = p.parent / "audio.wav"
            if meta["status"] != "succeeded" or info.get("deleted") or not wav.is_file():
                continue
            if not wav.resolve().is_relative_to(outputs):
                continue
            item = meta["input"]
            rows[p.parent.name] = (wav, dict(title=info.get("title") or item["title"],
                lyrics=item["lyrics"], style=item["style"], seed=item["seed"], engine="yue2",
                voice="", model=meta["config"]["model"], vae=meta["config"]["vae"],
                runtime=meta["config"].get("engine_version"), source=p.parent.name, date=p.parent.parent.name))
        except (ValueError, KeyError, TypeError, OSError):
            continue
    blind = outputs / "rain-blind"
    if (blind / "private-key.json").exists():
        for letter, t in zip("ABCDEF", engine.cli.read_json(blind / "private-key.json")["tracks"]):
            folder = blind / t["family"] / str(t["number"])
            if not (folder / "record.json").is_file() or not (folder / "audio.wav").is_file():
                continue
            entry = engine.cli.read_json(folder / "record.json")
            key = "blind-" + letter
            rows[key] = (folder / "audio.wav", dict(title="비 오는 창가 · " + letter, voice="",
                engine=t["family"], seed=entry["seed"], lyrics=entry["lyrics"], style=entry["style"],
                source=key, date="블라인드", **engine.PROFILES[t["family"]]))
    return rows


class Conflict(ValueError):
    pass


class Studio:
    def __init__(self, home, renderer=engine.render):
        self.home = Path(home).resolve()
        self.home.mkdir(parents=True, exist_ok=True)
        self.renderer = renderer
        self.guard = threading.RLock()
        self.maintenance = threading.Lock()
        self.events = {}
        self.voices = voice_jobs.VoiceJobs(self)
        import vocal_imports
        self.imports = vocal_imports.Imports(self)
        self.wake = threading.Event()
        self.stop = threading.Event()
        self.task = threading.Thread(target=self.consume, daemon=True)
        with self.db() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS docs(id TEXT PRIMARY KEY, kind TEXT, rev INTEGER, body TEXT, updated REAL);
                CREATE TABLE IF NOT EXISTS history(id TEXT, rev INTEGER, body TEXT, PRIMARY KEY(id,rev));
                CREATE TABLE IF NOT EXISTS takes(
                    id TEXT PRIMARY KEY, song TEXT REFERENCES docs(id), request TEXT UNIQUE,
                    input TEXT, status TEXT, output TEXT, error TEXT, created REAL, updated REAL);
                CREATE INDEX IF NOT EXISTS by_song ON takes(song,created);
            """)
            voice_jobs.setup(db)
            song_trash.setup(db)
            vocal_imports.setup(db)
            db.execute("UPDATE takes SET status='interrupted' WHERE status NOT IN ('done','failed','cancelled','interrupted','queued')")
            if not db.execute("SELECT 1 FROM docs WHERE kind='artist'").fetchone():
                for key, title in voice_models().items():
                    self.save(db, uid(), "artist", 0, dict(title=title, voice=key, gender="미지정",
                        description="비 오는 창가 · 보컬 18구간" if key == "seoyun-1" else "듀엣 실험 보컬"))
        self.purge_songs()
        self.wake.set()

    @contextmanager
    def db(self):
        conn = sqlite3.connect(self.home / "studio.sqlite", timeout=10)
        conn.row_factory = sqlite3.Row
        try:
            with conn:
                conn.execute("PRAGMA foreign_keys=ON")
                conn.execute("BEGIN IMMEDIATE")
                yield conn
        finally:
            conn.close()

    def save(self, db, ident, kind, rev, body):
        require(ID.fullmatch(ident) and type(rev) is int)
        validate(kind, body)
        if kind=="song":
            require(not body.get("hidden") and "_trash" not in body)
        old = db.execute("SELECT * FROM docs WHERE id=?", (ident,)).fetchone()
        if (old["rev"] if old else 0) != rev:
            raise Conflict("다른 창에서 변경됐어요. 입력 내용을 복사한 뒤 새로고침해 주세요.")
        if old:
            require(old["kind"] == kind)
            prior = json.loads(old["body"])
            if kind=="song":
                require(not prior.get("hidden"),"휴지통에서 먼저 복구해 주세요.")
                require(prior.get("voice", "") == body.get("voice", ""), "목소리를 바꾸려면 새 곡으로 시작해 주세요.")
            if kind=="artist" and body.get("hidden"):
                require(not db.execute("SELECT 1 FROM vocal_sources WHERE artist=? AND stage IN ('queued','download','decode','separate','analyze')",
                        (ident,)).fetchone(),"진행 중인 자료 가져오기를 먼저 취소해 주세요.")
                require(not db.execute("SELECT 1 FROM voice_jobs WHERE artist=? AND status IN ('queued','training')",
                        (ident,)).fetchone(),"진행 중인 학습을 먼저 취소해 주세요.")
            if kind == "song" and (prior["lyrics"],prior["style"]) != (body["lyrics"],body["style"]):
                db.execute("INSERT INTO history VALUES (?,?,?)", (ident, rev, old["body"]))
        if kind in ("artist","song") and body.get("voice") and (not old or prior.get("voice") != body["voice"]):
            require(body["voice"] in voice_models() or body["voice"] in self.voices.models(db),
                    "사용할 수 없는 목소리 모델이에요. 새로고침 후 다시 선택해 주세요.")
        if kind == "song" and body.get("chosen"):
            Studio.audio_row(db, body["chosen"], ident)
        if kind == "album":
            previous={p["id"]:p.get("song") for p in prior.get("plans",[])} if old else {}
            for p in body.get("plans",[]):
                linked=p.get("song")
                if linked and previous.get(p["id"])!=linked:
                    require(db.execute("SELECT 1 FROM docs WHERE kind='song' AND id=?",(linked,)).fetchone()
                            and not self.hidden(db,linked),"작업실 초안을 확인해 주세요.")
            for ref in body.get("tracks", []):
                Studio.audio_row(db, ref)
        db.execute("""INSERT INTO docs VALUES (?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET
            rev=excluded.rev, body=excluded.body, updated=excluded.updated""",
            (ident, kind, rev+1, pack(body), time.time()))
        return rev+1

    @staticmethod
    def audio_row(db, ref, song=None):
        take, _, version = ref.partition("/")
        row = db.execute("SELECT * FROM takes WHERE id=?", (take,)).fetchone()
        require(row and (not song or row["song"] == song) and version in ("original","mix")
                and version in json.loads(row["output"]), "완성된 음원만 선택할 수 있어요.")
        require(not Studio.hidden(db,row["song"]),"휴지통에 있는 곡이에요.")
        return row

    @staticmethod
    def hidden(db,ident):
        doc=db.execute("SELECT body FROM docs WHERE id=? AND kind='song'",(ident,)).fetchone()
        return doc and json.loads(doc["body"]).get("hidden")

    def trash_song(self,ident,rev,restore,albums):
        """Move a project and its current album links in a single revision-checked transaction."""
        require(type(restore) is bool and type(rev) is int and isinstance(albums,dict))
        with self.db() as db:
            row=db.execute("SELECT * FROM docs WHERE id=? AND kind='song'",(ident,)).fetchone()
            if not row or row["rev"]!=rev:
                raise Conflict("곡이 변경됐어요. 새로고침해 주세요.")
            body=json.loads(row["body"])
            require(bool(body.get("hidden"))==restore)
            takes={r["id"]:r["status"] for r in db.execute("SELECT id,status FROM takes WHERE song=?",(ident,))}
            require(not any(s in ACTIVE for s in takes.values()),"음원 생성이 끝나거나 취소된 후 삭제할 수 있어요.")
            links=body.pop("_trash",{})
            if restore:
                body.pop("hidden",None)
                body.pop("trashedAt",None)
            else:
                body.update(hidden=True,trashedAt=time.time(),_trash=links)
            changed=[]
            for a in db.execute("SELECT * FROM docs WHERE kind='album'").fetchall():
                aid=a["id"]
                album=json.loads(a["body"])
                tracks=album.get("tracks",[])
                if restore:
                    snap=links.get(aid)
                    if not snap:
                        continue
                    for i,ref in snap["positions"]:
                        if ref not in tracks:
                            tracks.insert(i,ref)
                    if snap.get("lead") and not album.get("lead"):
                        album["lead"]=snap["lead"]
                    album.setdefault("settings",{}).update(snap["settings"])
                else:
                    positions=[(i,ref) for i,ref in enumerate(tracks) if ref.partition("/")[0] in takes]
                    if not positions:
                        continue
                    refs={ref for _,ref in positions}
                    settings=album.get("settings",{})
                    snap=links[aid]=dict(positions=positions,settings={k:settings.pop(k) for k in refs if k in settings})
                    if album.get("lead") in refs:
                        snap["lead"]=album["lead"]
                        album["lead"]=""
                    album["tracks"]=[ref for ref in tracks if ref not in refs]
                if album.get("stage") in ("발매 예정","발매 완료"):
                    album["stage"]="변경 검토"
                album.pop("exportKey",None)
                changed.append((aid,a["rev"],album))
            if albums!={aid:v for aid,v,_ in changed}:
                raise Conflict("수록 음반이 변경됐어요. 새로고침한 뒤 다시 확인해 주세요.")
            db.execute("UPDATE docs SET body=?,rev=rev+1,updated=? WHERE id=?",(pack(body),time.time(),ident))
            for aid,v,album in changed:
                self.save(db,aid,"album",v,album)
            recovered=[dict(dict(t),input=json.loads(t["input"]),output=json.loads(t["output"]))
                       for t in db.execute("SELECT * FROM takes WHERE song=? ORDER BY created",(ident,))] if restore else []
            return dict(rev=rev+1,body=body,takes=recovered,albums=[dict(id=aid,rev=v+1,body=b) for aid,v,b in changed])

    def purge_songs(self, expected=None):
        """Automatic sweeps select expired rows. A manual request names the exact confirmed revisions."""
        automatic = expected is None
        with self.guard, self.db() as db:
            hidden = song_trash.candidates(db, expired=automatic)
            if not automatic:
                require(isinstance(expected,dict) and expected and
                        all(type(rev) is int and ID.fullmatch(key) for key,rev in expected.items()))
                if any(hidden.get(key) != rev for key,rev in expected.items()):
                    raise Conflict("휴지통이 변경됐어요. 새로고침 후 다시 확인해 주세요.")
            deleted = []
            for ident in hidden if automatic else expected:
                if any(t["status"] in ACTIVE or t["id"] in self.events
                       for t in db.execute("SELECT id,status FROM takes WHERE song=?", (ident,))):
                    if automatic:
                        continue
                    raise Conflict("진행 중인 작업이 있어요. 잠시 후 다시 시도해 주세요.")
                song_trash.remove(db, ident)
                deleted.append(ident)
        pending = song_trash.cleanup(self)
        return dict(deleted=deleted,pending=pending)

    def state(self, takes_only=False):
        with self.db() as db:
            data = dict(takes=[dict(dict(t), input=json.loads(t["input"]), output=json.loads(t["output"]))
                              for t in db.execute("""SELECT t.* FROM takes t JOIN docs d ON t.song=d.id
                              WHERE COALESCE(json_extract(d.body,'$.hidden'),0)=0 ORDER BY t.created""")])
            data["trashDays"] = song_trash.DAYS
            if takes_only:
                data["trashIds"] = list(song_trash.candidates(db))
            else:
                data["docs"] = [dict(dict(d), body=json.loads(d["body"])) for d in db.execute("SELECT * FROM docs ORDER BY updated DESC")]
            return data

    def queue(self, song, rev, request, source="", repeat="", parent="", direct="", ensemble=None):
        require(ID.fullmatch(request))
        with self.db() as db:
            old = db.execute("SELECT * FROM takes WHERE request=?", (request,)).fetchone()
            if old:
                require(old["song"] == song)
                return old["id"]
            doc = db.execute("SELECT * FROM docs WHERE id=? AND kind='song'", (song,)).fetchone()
            if not doc or doc["rev"] != rev:
                raise Conflict("초안이 달라졌어요. 다시 확인해 주세요.")
            body = json.loads(doc["body"])
            require(not body.get("hidden"),"휴지통에 있는 곡이에요.")
            require(sum(bool(k) for k in (source,repeat,parent,direct))<=1)
            if ensemble is not None:
                require(not (source or direct or repeat))
                if parent:
                    require(parent.endswith("/original"), "파트를 나눌 원곡이 필요해요.")
                    original=self.audio_row(db,parent,song)
                    old_item=json.loads(original["input"])
                    require(not old_item.get("finish"),"다듬기 전 원곡에 파트를 배정해 주세요.")
                    meta=json.loads(original["output"])["original"]
                    item=dict(old_item,parent=parent,imported=False,revisionId=rev,parentHash=meta["sha256"])
                    item.pop("keepBacking",None)
                    if "score" in meta:
                        item["parentScoreHash"]=meta["score"]["sha256"]
                else:
                    item=engine.snapshot(body,rev,secrets.randbelow(2**31))
                    old_item={k:body.get(k,"") for k in ("voice","artist","artistId","lyrics")}
                plan=parts.freeze(db,ensemble,old_item,meta["seconds"] if parent else 0,
                                  {**voice_models(),**self.voices.models(db)},engine.VOICES)
                main=plan["singers"][0]
                item.update(ensemble=plan,artist=main["name"],artistId=main["artistId"],
                            voice=main["voice"],voiceVersion=main["voiceVersion"],**engine.vocal_settings(main))
            elif direct:
                require(isinstance(direct,str) and ID.fullmatch(direct))
                original=self.audio_row(db,direct+"/original",song)
                past=json.loads(original["input"])
                meta=json.loads(original["output"])["original"]
                require(past["engine"]=="yue2" and "score" in meta and not past.get("performance"),
                        "디렉을 적용하기 전의 YuE2 악보가 필요해요.")
                require(body["lyrics"]==past["lyrics"] and body["voice"]==past["voice"] and
                        (body["style"].strip() or engine.DEFAULT)==past["style"],
                        "가사와 전체 스타일이 달라졌어요. 현재 초안으로 새 테이크를 만든 뒤 비교해 주세요.")
                require(any(p["notes"] for p in engine.performance.parts(body)), "구간 디렉을 먼저 적어 주세요.")
                folder=self.home/direct
                require(engine.score_info(folder)==meta["score"], "원곡의 악보가 변경되었어요.")
                item=engine.snapshot(dict(body,engine="yue2"),rev,past["seed"])
                item.update(baseABC=engine.score.read(folder)["abc"],directedFrom=direct,
                            performance=engine.performance.VERSION,applyDirections=True)
            elif parent:
                original = self.audio_row(db, parent)
                require(parent.endswith("/original") and body["voice"])
                old_item = json.loads(original["input"])
                require(not old_item.get("finish"),"다듬기 전 원곡에 목소리를 입혀 주세요.")
                require(body["lyrics"] == old_item["lyrics"] and body["style"] == old_item["style"],
                        "원곡과 초안의 가사 또는 스타일이 달라요.")
                metadata = json.loads(original["output"])["original"]
                item = dict(old_item, parent=parent, imported=False, voice=body["voice"],
                            revisionId=rev, parentHash=metadata["sha256"], **engine.vocal_settings(body))
                item.pop("keepBacking", None)
                item.pop("ensemble", None)
                if "score" in metadata:
                    item["parentScoreHash"] = metadata["score"]["sha256"]
            elif source:
                library = previous()
                require(source in library)
                item = library[source][1]
                require(not body["voice"] and body["lyrics"]==item["lyrics"] and body["style"]==item["style"])
                item = dict(item, revisionId=rev, imported=True)
            elif repeat:
                row = db.execute("SELECT * FROM takes WHERE id=? AND song=?", (repeat, song)).fetchone()
                require(row)
                past = json.loads(row["input"])
                item = engine.snapshot(dict(past, voice=body["voice"], applyDirections=bool(past.get("performance"))),
                                       past["revisionId"], secrets.randbelow(2**31))
                if past.get("ensemble"):
                    for r in past["ensemble"]["lines"]:
                        r.pop("start",None)
                    for k in ("artist","artistId","voice","voiceVersion","ensemble"):
                        item[k]=past[k]
                    item.update(engine.vocal_settings(item))
            else:
                item = engine.snapshot(body, rev, secrets.randbelow(2**31))
            if item["voice"] and not item.get("ensemble"):
                key=item["voice"]
                require(key in voice_models() or key in self.voices.models(db), "목소리 모델 파일을 확인해 주세요.")
                item.update(artist=body.get("artist",""), artistId=body.get("artistId",""), voiceVersion=engine.VOICES.get(key,key))
            ident = uid()
            now = time.time()
            db.execute("INSERT INTO takes VALUES (?,?,?,?,?,?,?,?,?)",
                       (ident,song,request,pack(item),"queued","{}","",now,now))
        self.wake.set()
        return ident

    def control(self, ident, action):
        with self.guard, self.db() as db:
            row = db.execute("SELECT * FROM takes WHERE id=?", (ident,)).fetchone()
            require(row)
            if action == "retry":
                require(not self.hidden(db,row["song"]),"휴지통에 있는 곡이에요.")
                require(row["status"] in ("failed","cancelled","interrupted"))
                status = "queued"
            else:
                require(action == "cancel" and row["status"] in ACTIVE)
                status = "cancelled"
                if ident in self.events:
                    self.events[ident].set()
            db.execute("UPDATE takes SET status=?,error='',updated=? WHERE id=?", (status,time.time(),ident))
        self.wake.set()

    def process(self):
        if self.imports.process() or self.voices.process():
            return True
        with self.guard, self.db() as db:
            row = db.execute("SELECT * FROM takes WHERE status='queued' ORDER BY updated LIMIT 1").fetchone()
            if not row:
                return False
            ident = row["id"]
            cancel = self.events[ident] = threading.Event()
            db.execute("UPDATE takes SET status='generating',updated=? WHERE id=?", (time.time(),ident))
        output = json.loads(row["output"])
        def update(status, error="", **extra):
            with self.guard, self.db() as db:
                if cancel.is_set():
                    raise engine.Cancelled()
                output.update(extra)
                db.execute("UPDATE takes SET status=?,output=?,error=?,updated=? WHERE id=?",
                           (status,pack(output),error,time.time(),ident))
        try:
            item = json.loads(row["input"])
            folder = self.home / ident
            if item.get("imported"):
                source = previous()[item["source"]][0]
                folder.mkdir(exist_ok=True)
                update("checking")
                target = folder / "import.wav"
                shutil.copyfile(source, target)
                info = engine.inspect(target)
                target.replace(folder / "original.wav")
                update("original", original=info)
            else:
                if item.get("parent") and not (folder / "original.wav").exists():
                    folder.mkdir(exist_ok=True)
                    update("checking")
                    target = folder / "import.wav"
                    shutil.copyfile(self.home / (item["parent"]+".wav"), target)
                    require(engine.inspect(target)["sha256"]==item["parentHash"],"원곡이 변경되었어요.")
                    if item.get("parentScoreHash"):
                        source_folder = self.home / item["parent"].split("/")[0]
                        shutil.copyfile(source_folder / "score.abc", folder / "score.abc")
                        if item.get("performance") and (source_folder / "performance.json").is_file():
                            shutil.copyfile(source_folder / "performance.json", folder / "performance.json")
                        require(engine.cli.sha256(folder / "score.abc") == item["parentScoreHash"],
                                "원곡의 ABC 악보가 변경되었어요.")
                    target.replace(folder / "original.wav")
                    source_folder = self.home / item["parent"].split("/")[0]
                    if (source_folder / "stems.json").is_file() and item.get("ensemble"):
                        # Reuse only verified, time-matched separation from this same original.
                        stems = engine.cli.read_json(source_folder / "stems.json")
                        if all((source_folder/(k+".wav")).is_file() and
                               engine.cli.sha256(source_folder/(k+".wav"))==stems[k]["sha256"]
                               for k in ("vocals","instrumental")):
                            for name in ("vocals.wav","instrumental.wav","stems.json"):
                                shutil.copyfile(source_folder / name,folder / name)
                with engine.GPU:
                    if cancel.is_set():
                        raise engine.Cancelled()
                    self.renderer(folder, item, cancel, update)
            update("done")
        except engine.Cancelled:
            pass
        except Exception as exc:
            traceback.print_exc()
            if not cancel.is_set():
                try:
                    update("failed", str(exc)[:600])
                except engine.Cancelled:
                    pass
        finally:
            with self.guard:
                self.events.pop(ident, None)
        return True

    def consume(self):
        sweep = time.monotonic() + song_trash.INTERVAL
        while not self.stop.is_set():
            self.wake.wait(2)
            self.wake.clear()
            try:
                while not self.stop.is_set():
                    with self.maintenance:
                        if time.monotonic() >= sweep:
                            sweep = time.monotonic() + song_trash.INTERVAL
                            self.purge_songs()
                        if not self.process():
                            break
            except Exception:
                traceback.print_exc()

    def close(self):
        self.stop.set()
        self.wake.set()
        with self.guard:
            for e in self.events.values():
                e.set()
        if self.task.is_alive():
            self.task.join(8)
