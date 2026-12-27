"""Local, artist-scoped vocal sources. The studio consumer serializes GPU work."""
import json
import math
from pathlib import Path
import re
import shutil
import sys
import tempfile
import threading
import time
import traceback
from urllib.parse import urlsplit, parse_qs

import soundfile as sf

import engine
from store import ROOT, uid, require
import vocal_review as review

TOOLS = ROOT / "runtime/media-tools"
FFMPEG = TOOLS / "ffmpeg/ffmpeg.exe"
MAX_SECONDS = 3600
MAX_UPLOAD = 512 * 1024**2
ACTIVE = ("queued", "download", "decode", "separate", "analyze")
VIDEO = re.compile(r"[A-Za-z0-9_-]{11}")


def video_id(link):
    msg = "YouTube 영상 하나의 주소를 넣어 주세요. 재생목록은 지원하지 않아요."
    require(isinstance(link, str) and 0 < len(link) <= 2048, msg)
    link = link.strip()
    url = urlsplit(link if "://" in link else "https://" + link)
    require(url.scheme in ("https", "http"), msg)
    path = url.path.strip("/")
    if url.netloc.lower() == "youtu.be":
        key = path
    else:
        require(url.netloc.lower() in ("youtube.com","www.youtube.com","m.youtube.com","music.youtube.com"), msg)
        if path == "watch":
            key = parse_qs(url.query).get("v", [""])[0]
        else:
            prefix, _, key = path.partition("/")
            require(prefix in ("shorts","live","embed"), msg)
    require(VIDEO.fullmatch(key), msg)
    return key


def download(key, work, cancel):
    require(VIDEO.fullmatch(key))
    require((TOOLS/"yt_dlp").is_dir() and FFMPEG.is_file(), "yt-dlp와 FFmpeg 설치를 확인해 주세요.")
    # Only pass a reconstructed, single-video URL to the isolated CLI.
    cmd = [sys.executable, "-X", "utf8", "-c",
           "import sys;sys.path.insert(0,sys.argv.pop(1));import yt_dlp;yt_dlp.main()",
           str(TOOLS), "--ignore-config", "--no-cache-dir", "--no-playlist",
           "--ffmpeg-location", str(FFMPEG.parent), "--js-runtimes", "node",
           "--no-progress", "--no-simulate", "--write-info-json",
           "--match-filters", f"!is_live & duration <= {MAX_SECONDS}",
           "--max-filesize", "512M", "--abort-on-unavailable-fragments",
           "--retries", "2", "--fragment-retries", "2", "--socket-timeout", "20",
           "-o", str(work/"audio.%(ext)s")]
    for fmt in ("234/bestaudio/233", "bestaudio/233"):
        if cancel.is_set():
            raise engine.Cancelled()
        try:
            engine.run(cmd+["-f",fmt,"--","https://www.youtube.com/watch?v="+key],work,cancel,1800)
        except RuntimeError:
            continue
        meta = work/"audio.info.json"
        if not meta.exists():
            raise ValueError("진행 중인 생방송이나 60분을 넘는 영상은 가져올 수 없어요.")
        info = json.loads(meta.read_text("utf8"))
        require(info["id"] == key and not info.get("is_live"))
        for ext in ("mp4","webm","m4a","opus","aac","ogg"):
            audio = work/("audio."+ext)
            if audio.is_file() and audio.stat().st_size:
                return audio, info
    raise ValueError("YouTube에서 음원을 받지 못했어요. 공개 상태와 연결을 확인하거나 원본 파일을 올려 주세요.")


def decode(audio, work, cancel):
    require(FFMPEG.is_file(), "FFmpeg 설치를 확인해 주세요.")
    try:
        engine.run([str(FFMPEG),"-nostdin","-loglevel","error","-y","-protocol_whitelist","file",
                    "-format_whitelist","wav,flac,mp3,ogg,aac,mov,mp4,m4a,3gp,3g2,mj2,matroska,webm,avi,mpegts,asf,aiff",
                    "-i",str(audio),"-map","0:a:0","-vn","-t",str(MAX_SECONDS+1),"-ac","2","-ar","44100",
                    "-c:a","pcm_s16le",str(work/"source.wav")],work,cancel,600)
    except RuntimeError:
        raise ValueError("오디오를 읽을 수 없어요. 음원이나 영상 파일 형식을 확인해 주세요.") from None
    duration = sf.info(work/"source.wav").duration
    require(1.5 <= duration <= MAX_SECONDS, "1.5초 이상, 60분 이하의 원본을 선택하세요.")
    return duration


def setup(db):
    db.execute("""CREATE TABLE IF NOT EXISTS vocal_sources(
        id TEXT PRIMARY KEY, artist TEXT REFERENCES docs(id), key TEXT, kind TEXT, ref TEXT,
        title TEXT, stage TEXT, error TEXT, created REAL, UNIQUE(artist,key))""")
    db.execute("UPDATE vocal_sources SET stage='queued' WHERE stage IN ('download','decode','separate','analyze')")
    # Adopt existing excerpts without editing the artist or its previous training inputs.
    for artist in db.execute("SELECT id,body FROM docs WHERE kind='artist'"):
        sources = {f["excerpt"].split("/")[0] for f in json.loads(artist["body"]).get("materials",[])
                   if isinstance(f.get("excerpt"), str)}
        for key in sources:
            if review.KEY.fullmatch(key) and (review.directory(key)/"review.json").is_file():
                attach(db,artist["id"],key)


def attach(db, artist, key):
    db.execute("""INSERT OR IGNORE INTO vocal_sources VALUES(?,?,?,?,?,?,'ready','',?)""",
               (uid(),artist,key,"youtube" if VIDEO.fullmatch(key) else "file","",review.manifest(key)["title"],time.time()))


class Imports:
    def __init__(self, studio):
        from vocal_match import Matcher
        self.matcher=Matcher(studio)
        self.app = studio
        self.raw = studio.home/"source-files"
        self.separating = None

    def list(self):
        with self.app.db() as db:
            rows = db.execute("""SELECT id,artist,key,kind,title,stage,error FROM vocal_sources
                               ORDER BY created DESC""").fetchall()
        result = []
        for row in rows:
            item = dict(row)
            progress = self.separating
            if item["stage"]=="separate" and progress and progress[0]==row["id"]:
                _,path,duration=progress
                try:
                    # With overlap=2, the 8-second RoFormer window advances every 4 seconds.
                    done=path.read_bytes().count(b"bs_roformer.graph.compute_ms")
                    item["percent"]=min(99,int(100*done/(math.ceil(duration/4)+2)))
                except OSError:
                    pass
            if item["stage"]=="ready":
                try:
                    tracks = review.manifest(item["key"])["tracks"]
                    item.update(tracks=len(tracks),clips=sum(len(t["clips"]) for t in tracks))
                    match=self.matcher.get(item["artist"],item["key"])
                    item["match"]={k:v for k,v in match.items() if k!="rows"}
                except (ValueError, OSError):
                    item.update(stage="failed",error="분리한 파일을 찾을 수 없어요. 다시 가져와 주세요.")
            result.append(item)
        return result

    def upload(self, artist, name, stream, size):
        require(0 < size <= MAX_UPLOAD, "파일 하나에 최대 512MB까지 올릴 수 있어요.")
        require(Path(name).suffix.lower() in (".wav",".mp3",".m4a",".aac",".ogg",".flac",".opus",".webm",
                ".mp4",".mov",".mkv",".avi",".wma",".aiff"), "지원하는 오디오나 영상 파일을 선택해 주세요.")
        self.raw.mkdir(exist_ok=True)
        key = uid()
        path = self.raw/key
        try:
            with path.open("xb") as out:
                while size:
                    chunk = stream.read(min(size,1024**2))
                    require(chunk, "업로드가 중단됐어요.")
                    out.write(chunk)
                    size -= len(chunk)
            return self.enqueue(artist, "file", key, name[:160])
        except Exception:
            path.unlink(missing_ok=True)
            raise

    def enqueue(self, artist, kind, ref, title=""):
        with self.app.db() as db:
            row=db.execute("SELECT body FROM docs WHERE kind='artist' AND id=?", (artist,)).fetchone()
            require(row and not json.loads(row["body"]).get("hidden"),"가수를 먼저 등록해 주세요.")
            if kind=="youtube":
                key = ref = video_id(ref)
                title = "YouTube · "+key
            elif kind=="song":
                take = self.app.audio_row(db,ref)
                song = db.execute("SELECT body FROM docs WHERE id=?", (take["song"],)).fetchone()
                title = (json.loads(song["body"])["title"] or "제목 없는 곡")+" · "+("원곡" if ref.endswith("/original") else "믹스")
                existing = db.execute("SELECT key FROM vocal_sources WHERE kind='song' AND ref=?",(ref,)).fetchone()
                key = existing["key"] if existing else uid()
            else:
                require(kind=="file" and re.fullmatch("[a-f0-9]{32}",ref) and (self.raw/ref).is_file())
                key = ref
            cached = (review.directory(key)/"review.json").is_file()
            if cached:
                title = review.manifest(key)["title"]
            existing = db.execute("SELECT * FROM vocal_sources WHERE artist=? AND key=?", (artist,key)).fetchone()
            ident = existing["id"] if existing else uid()
            if not existing or existing["stage"] in ("failed","cancelled","ready"):
                db.execute("""INSERT INTO vocal_sources VALUES(?,?,?,?,?,?,?,'',?)
                            ON CONFLICT(artist,key) DO UPDATE SET stage=excluded.stage,title=excluded.title,
                            error='',created=excluded.created""",
                           (ident,artist,key,kind,ref,title,"ready" if cached else "queued",time.time()))
        self.app.wake.set()
        return dict(id=ident,cached=cached)

    def control(self, ident, action):
        app = self.app
        with app.guard, app.db() as db:
            row = db.execute("SELECT * FROM vocal_sources WHERE id=?",(ident,)).fetchone()
            require(row, "원본을 찾을 수 없어요.")
            if action=="remove":
                require(row["stage"] not in ACTIVE)
                artist = db.execute("SELECT body FROM docs WHERE id=?", (row["artist"],)).fetchone()
                require(not any(f.get("excerpt","").startswith(row["key"]+"/")
                            for f in json.loads(artist["body"]).get("materials",[])),
                        "구간 편집에서 선택한 구간을 먼저 비워 주세요.")
                db.execute("DELETE FROM vocal_sources WHERE id=?",(ident,))
            elif action=="cancel":
                require(row["stage"] in ACTIVE)
                db.execute("UPDATE vocal_sources SET stage='cancelled' WHERE id=?",(ident,))
                if ident in app.events:
                    app.events[ident].set()
            else:
                require(action=="retry" and (row["stage"] in ("cancelled","failed") or
                        not (review.directory(row["key"])/"review.json").is_file() and row["stage"]=="ready"))
                db.execute("UPDATE vocal_sources SET stage='queued',error='',created=? WHERE id=?",(time.time(),ident))
        app.wake.set()
        return {}

    def process(self):
        app=self.app
        with app.guard,app.db() as db:
            row=db.execute("SELECT * FROM vocal_sources WHERE stage='queued' ORDER BY created LIMIT 1").fetchone()
            if not row:
                return False
            prior=db.execute("""SELECT MIN(t) FROM (SELECT updated AS t FROM takes WHERE status='queued'
                              UNION ALL SELECT created AS t FROM voice_jobs WHERE status='queued')""").fetchone()[0]
            if prior is not None and prior<row["created"]:
                return False
            ident=row["id"]
            cancel=app.events[ident]=threading.Event()
            db.execute("UPDATE vocal_sources SET stage='decode' WHERE id=?",(ident,))

        def update(stage,title):
            if cancel.is_set():
                raise engine.Cancelled()
            with app.db() as db:
                db.execute("""UPDATE vocal_sources SET stage=?,title=? WHERE id=?
                            AND stage NOT IN ('cancelled','queued')""",(stage,title,ident))

        error=""
        stage="ready"
        try:
            title=self.build(row,cancel,update)
            update("ready",title)
        except engine.Cancelled:
            stage="queued"
        except Exception as exc:
            traceback.print_exc()
            stage="failed"
            error=str(exc) if isinstance(exc,ValueError) else "가져오지 못했어요. 파일과 디스크 공간, GPU 상태를 확인해 주세요."
        finally:
            with app.guard,app.db() as db:
                if stage!="ready":
                    db.execute("""UPDATE vocal_sources SET stage=?,error=? WHERE id=?
                                AND stage NOT IN ('cancelled','queued')""",(stage,error,ident))
                app.events.pop(ident,None)
        if stage=="ready":
            self.matcher.get(row["artist"],row["key"])
        return True

    def build(self, row, cancel, update):
        key = row["key"]
        folder = review.directory(key)
        if (folder/"review.json").is_file():
            return review.manifest(key)["title"]
        review.HOME.mkdir(parents=True,exist_ok=True)
        title = row["title"]
        with tempfile.TemporaryDirectory(dir=review.HOME,prefix="work-") as tmp:
            work=Path(tmp)
            info={}
            if row["kind"]=="youtube":
                update("download",title)
                audio,info=download(key,work,cancel)
                title=(info.get("title") or title)[:180]
            elif row["kind"]=="song":
                with self.app.db() as db:
                    self.app.audio_row(db,row["ref"])
                audio=self.app.home/(row["ref"]+".wav")
            else:
                audio=self.raw/key
            update("decode",title)
            duration=decode(audio,work,cancel)
            require(shutil.disk_usage(work).free>duration*800000+512*1024**2,"보컬 분리를 위한 저장 공간이 부족해요.")
            metadata=dict(id=key,duration=duration,chapters=info.get("chapters") or [])
            (work/"source.info.json").write_text(json.dumps(metadata),"utf8")
            with engine.GPU:
                update("separate",title)
                engine.free_chat_memory()
                self.separating=(row["id"],work/"engine.log",duration)
                try:
                    engine.separate_pcm(work,cancel)
                finally:
                    self.separating=None
            update("analyze",title)
            review.prepare(key,title,folder=work,cancel=cancel)
            if cancel.is_set():
                raise engine.Cancelled()
            # Publish the manifest last. Signed URLs, partial files and logs remain private.
            folder.mkdir(exist_ok=True)
            for path in work.glob("[0-9]*-*.wav"):
                path.replace(folder/path.name)
            (work/"review.json").replace(folder/"review.json")
            return title
