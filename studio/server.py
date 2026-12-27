"""Single-user studio. Bind only to the loopback interface and serve explicit assets."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import json
import mimetypes
import re
import sys
import traceback
from urllib.parse import urlsplit, unquote
from urllib.request import urlopen

import engine
import voice_jobs
import vocal_review
import knowledge
import album
import finish
import archives
import store
from director import chat, MODEL
from store import ROOT, LAB, RUN, Conflict, Studio, previous, require, uid, pack, voice_models

HERE = Path(__file__).resolve().parent
HOST = "127.0.0.1"
PORT = 17887
URL = f"http://{HOST}:{PORT}"
VOICE_SAMPLES = {"seoyun-1": LAB / "duet/seoyun.wav", "guest-1": LAB / "duet/guest.wav"}


class StudioHTTPServer(ThreadingHTTPServer):
    # The styles and application scripts are fetched in a burst on first load.
    request_queue_size = 32


def bind_workspace(base):
    global LAB, RUN
    LAB = store.LAB = base/"voice-test"
    RUN = store.RUN = LAB/"casting/runs"/engine.VOICES["seoyun-1"]
    VOICE_SAMPLES.update({"seoyun-1": LAB/"duet/seoyun.wav","guest-1": LAB/"duet/guest.wav"})
    vocal_review.HOME=base/"vocal-import"
    knowledge.INDEX=base/"studio-v1/knowledge/berklee.npz"


def clips():
    path = RUN / "chosen.json"
    if not path.exists():
        return {}
    titles = {t["id"]: t["title"] for t in engine.cli.read_json(LAB / "casting/tracks.json")}
    return {k:dict(title=titles.get(k.split("_")[0], k), seconds=(b-a)/100)
            for k,(a,b) in engine.cli.read_json(path).items()}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def headers_for(self, status, mime, length):
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(length))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options","nosniff")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header("Content-Security-Policy", "default-src 'self'; img-src 'self' blob: data:; media-src 'self' blob:; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'")

    def respond(self, obj, status=200):
        payload = pack(obj).encode()
        self.headers_for(status, "application/json; charset=utf-8", len(payload))
        self.end_headers()
        self.wfile.write(payload)

    def file(self, path, mime=None):
        if not path.is_file():
            return self.send_error(404)
        size = path.stat().st_size
        start, end = 0, size-1
        match = re.fullmatch(r"bytes=(\d{0,15})-(\d{0,15})", self.headers.get("Range",""))
        ranged = match and any(match.groups())
        if ranged:
            a,b = match.groups()
            if a:
                start = int(a)
                if b:
                    end = min(end,int(b))
            else:
                start = max(0,size-int(b))
            if start > end:
                return self.send_error(416)
        left = end-start+1
        self.headers_for(206 if ranged else 200, mime or mimetypes.guess_type(path.name)[0] or "application/octet-stream", left)
        self.send_header("Accept-Ranges","bytes")
        if ranged:
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        self.end_headers()
        with path.open("rb") as f:
            f.seek(start)
            while left:
                block = f.read(min(left, 65536))
                if not block:
                    break
                self.wfile.write(block)
                left -= len(block)

    def do_GET(self):
        self.dispatch(False)

    def do_POST(self):
        self.dispatch(True)

    def dispatch(self, post):
        manager=getattr(self.server,"archives",None)
        if manager and post and urlsplit(self.path).path!="/archives":
            try:
                with manager.writing(self.headers.get("X-Workspace","main")):
                    return self.handle_api(post)
            except ValueError as exc:
                return self.respond(dict(error=str(exc)),409)
        return self.handle_api(post)

    def handle_api(self, post):
        origin = "http://" + self.headers.get("Host","")
        if origin != self.server.origin or self.headers.get("Origin",origin) != origin:
            return self.send_error(403)
        path = urlsplit(self.path).path
        try:
            if post:
                size = int(self.headers.get("Content-Length",0))
                if path=="/vocal-upload":
                    return self.respond(self.server.app.imports.upload(self.headers.get("X-Artist",""),
                        unquote(self.headers.get("X-Name","")),self.rfile,size))
                require(0 < size <= (52428800 if path == "/upload" else 4000000), "파일이 너무 크거나 비어 있어요.")
                if path == "/upload":
                    return self.upload(size)
                require(self.headers.get_content_type()=="application/json")
                data = json.loads(self.rfile.read(size))
                require(isinstance(data,dict))
                if path=="/audition":
                    audio=finish.audition(self.server.app,data)
                    self.headers_for(200,"audio/wav",len(audio))
                    self.end_headers()
                    self.wfile.write(audio)
                    return
                return self.respond(self.action(path,data))
            return self.read(path)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            return
        except Conflict as exc:
            self.respond(dict(error=str(exc)),409)
        except (ValueError, KeyError, TypeError, AttributeError) as exc:
            self.respond(dict(error=str(exc) or "요청 형식을 확인해 주세요."),400)
        except Exception:
            traceback.print_exc()
            self.respond(dict(error="작업에 실패했어요. 저장 공간과 실행 기록을 확인해 주세요."),500)

    def upload(self, size):
        ext = {"audio/webm":"webm","audio/ogg":"ogg","audio/mpeg":"mp3","audio/wav":"wav","audio/mp3":"mp3",
               "audio/x-wav":"wav","audio/mp4":"m4a","audio/flac":"flac",
               "image/png":"png","image/jpeg":"jpg","image/webp":"webp"}.get(self.headers.get_content_type())
        require(ext, "WAV, MP3, WebM, M4A, FLAC, OGG 또는 JPG, PNG, WebP 파일을 선택하세요.")
        folder = self.server.app.home / "assets"
        folder.mkdir(exist_ok=True)
        ident = uid()+"."+ext
        buf = self.rfile.read(size)
        require(len(buf)==size)
        (folder / ident).write_bytes(buf)
        self.respond(dict(asset=ident))

    def read(self,path):
        app = self.server.app
        if path=="/archives":
            return self.respond(self.server.archives.status())
        if match:=re.fullmatch(r"/archives/([a-f0-9]{32})\.json",path):
            return self.file(self.server.archives.archive(match[1]).with_suffix(".json"),"application/json")
        if match:=re.fullmatch(r"/archives/([a-f0-9]{32})\.zip",path):
            return self.file(self.server.archives.archive(match[1]),"application/zip")
        if match:=re.fullmatch(r"/(chorus-retake|chorus-four|chorus-expression|chorus-style)/(|report\.js|listen\.js|[A-D](?:-voice)?\.wav)",path):
            folder=ROOT/"outputs"/match[1]
            name=match[2] or "index.html"
            if not (folder/"report.js").is_file():
                return self.send_error(404)
            return self.file(folder/name,{".js":"text/javascript; charset=utf-8",".html":"text/html; charset=utf-8",
                ".wav":"audio/wav"}[Path(name).suffix])
        if match:=re.fullmatch(r"/direction-ab/(|report\.js|listen\.js|(?:A|B|control)/(?:(?:original|mix|vocals|instrumental)\.wav|score\.abc))",path):
            folder=ROOT/"outputs/direction-ab"
            name=match[1] or "index.html"
            if not (folder/"report.js").is_file():
                return self.send_error(404)
            return self.file(folder/name,{".js":"text/javascript; charset=utf-8",".html":"text/html; charset=utf-8",
                ".wav":"audio/wav",".abc":"text/plain; charset=utf-8"}[Path(name).suffix])
        if match:=re.fullmatch(r"/voice-reviews/([a-f0-9]{32})/abc/(|player\.js|mix\.json|(?:[A-D](?:-vocal|-before)?|bed|base)\.wav|(?:reference|solo|guide|backing|mr|arranged)\.(?:wav|abc))",path):
            folder=ROOT/"outputs/voice-reviews"/match[1]/"abc"
            if not (folder/"mix.json").is_file():
                return self.send_error(404)
            name=match[2]
            if not name:
                return self.file(HERE/"ui/abc-review.html","text/html; charset=utf-8")
            if name=="player.js":
                return self.file(HERE/"ui/abc-review.js","text/javascript; charset=utf-8")
            mime={".abc":"text/plain; charset=utf-8",".json":"application/json; charset=utf-8",".wav":"audio/wav"}
            return self.file(folder/name,mime[Path(name).suffix])
        if match:=re.fullmatch(r"/voice-reviews/([a-f0-9]{32})/(v[1-9][0-9]*)/(|player\.js|mix\.json|[A-D](?:-vocal)?\.wav)",path):
            folder=ROOT/"outputs/voice-reviews"/match[1]/match[2]
            if not (folder/"mix.json").is_file():
                return self.send_error(404)
            name=match[3]
            if not name:
                return self.file(HERE/"ui/voice-quartet.html","text/html; charset=utf-8")
            if name=="player.js":
                return self.file(HERE/"ui/voice-quartet.js","text/javascript; charset=utf-8")
            return self.file(folder/name,"application/json; charset=utf-8" if name=="mix.json" else "audio/wav")
        if match:=re.fullmatch(r"/voice-reviews/([a-f0-9]{32})/(|player\.js|(?:original|before|after|repaired)\.wav)",path):
            folder=ROOT/"outputs/voice-reviews"/match[1]
            if not (folder/"after.wav").is_file():
                return self.send_error(404)
            if not match[2]:
                return self.file(HERE/"ui/voice-review.html","text/html; charset=utf-8")
            if match[2]=="player.js":
                return self.file(HERE/"ui/voice-review.js","text/javascript; charset=utf-8")
            return self.file(folder/match[2],"audio/wav")
        if path in ("/vocal-review","/vocal-review.css","/vocal-review.js"):
            return self.file(HERE/"ui"/("vocal-review.html" if path=="/vocal-review" else path[1:]))
        if match:=re.fullmatch(r"/vocal-data/([\w-]{11}|[a-f0-9]{32})",path):
            data=vocal_review.manifest(match[1])
            data["workspace"]=getattr(getattr(self.server,"archives",None),"active","main")
            with app.db() as db:
                data["artists"]=[]
                for r in db.execute("SELECT * FROM docs WHERE kind='artist' ORDER BY updated DESC"):
                    body=json.loads(r["body"])
                    if body.get("hidden"):
                        continue
                    cuts=[]
                    for f in body.get("materials",[]):
                        ref=f.get("excerpt","")
                        if re.fullmatch(match[1]+r"/\d+/\d+/\d+",ref):
                            track,a,b=map(int,ref.split("/")[1:])
                            cuts.append(dict(track=track,a=a,b=b))
                    data["artists"].append(dict(id=r["id"],rev=r["rev"],title=body["title"],cuts=cuts))
            return self.respond(data)
        if match:=re.fullmatch(r"/vocal-audio/([\w-]{11}|[a-f0-9]{32})/([1-9][0-9]{0,2})-(mix|vocal)\.wav",path):
            return self.file(vocal_review.directory(match[1])/f"{match[2]}-{match[3]}.wav","audio/wav")
        if path=="/lyric-library":
            return self.file(HERE/"lyric_library/library.html","text/html; charset=utf-8")
        if path=="/lyric-view.js":
            return self.file(HERE/"lyric_library/lyric-view.js","text/javascript; charset=utf-8")
        if path=="/lyric-data":
            from lyric_library.build import payload
            return self.respond(payload())
        if path in ("/","/app.js","/archives.js","/ensemble.js","/ensemble.css","/production.js","/production.css","/finish.js","/direction.js","/library.js","/voice-training.js","/sample.js","/notebook.js","/studio.css","/icons.js","/app.css","/notebook.css"):
            file = HERE / "ui" / (path[1:] or "index.html")
            return self.file(file, "text/javascript" if file.suffix == ".js" else None)
        if path == "/state":
            voices=app.voices.status()
            return self.respond(dict(**app.state(), workspace=getattr(getattr(self.server,"archives",None),"active","main"), defaultStyle=engine.DEFAULT, clips=clips(),
                                     voiceModels={k:dict(name=v,preview=VOICE_SAMPLES[k].is_file())
                                                  for k,v in voice_models().items()} | voices["models"],
                                     voiceJobs=voices["jobs"],vocalSources=app.imports.list(),
                                     handbookIndexed=knowledge.INDEX.is_file(),books=knowledge.library(),
                                     defaultChatModel=MODEL))
        if path == "/takes":
            payload=app.state(True)
            payload["workspace"]=getattr(getattr(self.server,"archives",None),"active","main")
            return self.respond(payload)
        if path == "/voice-jobs":
            return self.respond(dict(**app.voices.status(),sources=app.imports.list()))
        if path.startswith("/voice-sample/") and (match:=voice_jobs.CUSTOM.fullmatch(path[14:])):
            with app.db() as db:
                if path[14:] not in app.voices.models(db):
                    return self.send_error(404)
            return self.file(app.voices.home / match[1] / "preview.wav","audio/wav")
        if path == "/previous":
            return self.respond({k:v for k,(_,v) in previous().items()})
        if path.startswith("/voice-sample/") and path[14:] in VOICE_SAMPLES:
            return self.file(VOICE_SAMPLES[path[14:]], "audio/wav")
        if re.fullmatch(r"/exports/[a-f0-9]{32}/(album\.zip|[0-9]{2,4}\.wav)",path):
            return self.file(app.home / path[1:])
        if path.startswith("/past/"):
            return self.file(previous()[path[6:]][0], "audio/wav")
        if path.startswith("/clip/") and path[6:] in clips():
            key = path[6:]
            return self.file(LAB / "casting" / key.split("_")[0] / (key+".wav"), "audio/wav")
        if re.fullmatch(r"/assets/[a-f0-9]{32}\.(webm|ogg|mp3|wav|m4a|flac|jpg|png|webp)", path):
            return self.file(app.home / path[1:], {"webm":"audio/webm","m4a":"audio/mp4"}.get(path.split(".")[-1]))
        if re.fullmatch(r"/score/[a-f0-9]{32}",path):
            with app.db() as db:
                row = app.audio_row(db, path[7:] + "/original")
                expected = json.loads(row["output"])["original"].get("score")
            folder = app.home / path[7:]
            require(expected and engine.score_info(folder) == expected, "저장된 악보를 확인해 주세요.")
            return self.file(folder / "score.abc", "text/plain; charset=utf-8")
        if match:=re.fullmatch(r"/part/([a-f0-9]{32})/([0-7])",path):
            with app.db() as db:
                take=app.audio_row(db,match[1]+"/mix")
                parts=json.loads(take["output"])["mix"].get("ensemble",{}).get("singers",[])
                require(int(match[2]) < len(parts))
            return self.file(app.home/match[1]/("part-"+match[2]+".wav"),"audio/wav")
        if re.fullmatch(r"/audio/[a-f0-9]{32}/(original|mix)",path):
            with app.db() as db:
                app.audio_row(db,path[7:])
            return self.file(app.home / (path[7:]+".wav"),"audio/wav")
        if re.fullmatch(r"/history/[a-f0-9]{32}",path):
            with app.db() as db:
                rows = db.execute("SELECT rev,body FROM history WHERE id=? ORDER BY rev DESC LIMIT 40",(path[9:],))
                return self.respond([dict(rev=r["rev"], body=json.loads(r["body"])) for r in rows])
        self.send_error(404)

    def action(self,path,d):
        app = self.server.app
        if path=="/archives":
            return self.server.archives.command(d,self.headers.get("X-Workspace","main"))
        if path=="/vocal-match":
            return app.imports.matcher.get(d["artist"],d["key"],d.get("retry") is True)
        if path=="/vocal-import":
            require(d["kind"] in ("youtube","song"))
            return app.imports.enqueue(d["artist"],d["kind"],d["ref"])
        if path=="/vocal-control":
            return app.imports.control(d["id"],d["action"])
        if path=="/vocal-selection":
            return vocal_review.save_cuts(app,d)
        if path == "/train-voice":
            return dict(id=app.voices.enqueue(d["artist"],d["rev"],d["assets"],d.get("separate",[])))
        if path == "/cancel-voice":
            app.voices.cancel(d["id"])
            return dict(ok=True)
        if path == "/save":
            with app.db() as db:
                return dict(rev=app.save(db,d["id"],d["kind"],d["rev"],d["body"]))
        if path == "/song-trash":
            return app.trash_song(d["id"],d["rev"],d["restore"],d["albums"])
        if path == "/song-purge":
            require(isinstance(d.get("songs"),dict))
            return app.purge_songs(d["songs"])
        if path == "/finish":
            return finish.save_take(app,d)
        if path == "/plan-song":
            with app.db() as db:
                entry=db.execute("SELECT rev,body FROM docs WHERE kind='album' AND id=?",(d["album"],)).fetchone()
                require(entry and entry["rev"]==d["rev"],"음반을 다시 열어 주세요.")
                record=json.loads(entry["body"])
                plan=next((p for p in record.get("plans",[]) if p["id"]==d["plan"]),None)
                require(plan and not record.get("hidden") and not plan.get("song"),"연결된 곡을 확인해 주세요.")
                song=uid()
                body=d["body"]
                require(not body.get("chosen") and body["title"]==plan["title"])
                app.save(db,song,"song",0,body)
                plan["song"]=song
                rev=app.save(db,d["album"],"album",entry["rev"],record)
                return dict(song=song,rev=rev,body=record)
        if path == "/export":
            return album.export(app,d)
        if path == "/generate":
            return dict(id=app.queue(d["song"],d["rev"],d["request"],d.get("source",""),
                                     d.get("repeat",""),d.get("parent",""),d.get("direct",""),d.get("ensemble")))
        if path == "/control":
            app.control(d["id"], d["action"])
            return dict(ok=True)
        if path == "/chat":
            with app.db() as db:
                row = db.execute("SELECT rev,body FROM docs WHERE id=? AND kind='song'",(d["id"],)).fetchone()
                require(row and row["rev"]==d["rev"],"초안이 달라졌어요. 다시 요청해 주세요.")
            body=json.loads(row["body"])
            require(not body.get("hidden"),"휴지통에 있는 곡이에요.")
            return chat(body,d.get("target",""),d.get("index",-1),d.get("model"))
        raise ValueError("지원하지 않는 요청이에요.")


def main():
    if "--open" in sys.argv:
        import webbrowser
        try:
            with urlopen(URL+"/takes",timeout=2) as resp:
                if "takes" in json.load(resp):
                    webbrowser.open(URL)
                    return
        except (OSError,ValueError):
            pass
    with StudioHTTPServer((HOST,PORT),Handler) as server:
        server.origin = URL
        server.archives = archives.Manager(server,ROOT/"outputs",bind_workspace)
        print(URL,flush=True)
        if "--open" in sys.argv:
            webbrowser.open(URL)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            server.archives.close()


if __name__ == "__main__":
    main()
