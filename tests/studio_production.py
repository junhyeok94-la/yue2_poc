"""Exercise production in a temporary studio with two existing local recordings."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import zipfile

import soundfile as sf

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"studio"))
from server import StudioHTTPServer, Handler
from store import Studio, previous, uid
from engine import cli


def run():
    with tempfile.TemporaryDirectory(prefix="production-") as tmp, StudioHTTPServer(("127.0.0.1",0),Handler) as http:
        home=Path(tmp)
        app=Studio(home)
        http.app=app
        http.origin="http://127.0.0.1:"+str(http.server_port)
        library=previous()
        for key in ("220859-4c201d1a","blind-F"):
            song=uid()
            item=library[key][1]
            body=dict(title=item["title"],style=item["style"],lyrics=item["lyrics"],engine=item["engine"],
                      voice="",messages=[],stars=[],chosen="",marks=[],directions=[],locks=[],mode="talk",input="")
            with app.db() as db:
                app.save(db,song,"song",0,body)
            take=app.queue(song,1,uid(),source=key)
            assert app.process()
            ref=body["chosen"]=take+"/original"
            body["marks"]=[dict(ref=ref,at=2,end=5,line=1,text="도입"),dict(ref=ref,at=17,end=19,line=5,text="후렴")]
            with app.db() as db:
                app.save(db,song,"song",1,body)
        thread=threading.Thread(target=http.serve_forever,daemon=True)
        thread.start()
        if os.getenv("STUDIO_SCREENSHOTS"):
            Path(os.environ["STUDIO_SCREENSHOTS"]).mkdir(exist_ok=True,parents=True)
        try:
            subprocess.run(["node","tests/studio_production.cjs",http.origin],cwd=ROOT,timeout=150,check=True)
        finally:
            http.shutdown()
            thread.join(5)
            app.close()
        app=Studio(home)
        try:
            state=app.state()
            b=next(d["body"] for d in state["docs"] if d["kind"]=="album")
            assert len(b["plans"])==2 and len(b["tracks"])==2 and b["tracks"][0]==b["lead"]
            assert len(state["takes"])==3
            with zipfile.ZipFile(home/"exports"/b["exportKey"]/"album.zip") as archive:
                assert archive.testzip() is None
                manifest=json.loads(archive.read("album.json"))
                assert "plans" not in manifest["album"] and "direction" not in manifest["album"]
                track=manifest["tracks"][0]
                assert track["source"]==b["lead"] and track["master"]["compression"]==2
                original=home/(track["finish"]["source"]+".wav")
                assert cli.sha256(original)==track["finish"]["sha256"]
                assert sf.info(home/(b["lead"]+".wav")).duration==35
                print("PASS original hash, edit length, track, master, credits and plans after reopening")
        finally:
            app.close()


if __name__=="__main__":
    run()
