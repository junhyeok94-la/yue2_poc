"""Opt-in real 320-step GPU smoke test. No writes to the user's studio."""
import sys
import tempfile
import threading
from pathlib import Path
import requests
import soundfile as sf
import subprocess

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"studio"))
from server import Handler,StudioHTTPServer
from store import Studio,LAB,uid
import engine


def test_run(home):
    app=Studio(home)
    with StudioHTTPServer(("127.0.0.1",0),Handler) as server:
        server.app=app
        url=server.origin=f"http://127.0.0.1:{server.server_port}"
        thread=threading.Thread(target=server.serve_forever,daemon=True)
        thread.start()
        def post(path,**data):
            r=requests.post(url+path,json=data,timeout=30)
            assert r.ok,r.text
            return r.json()
        try:
            artist=uid()
            body=dict(title="연습실",voice="",materials=[])
            post("/save",id=artist,kind="artist",rev=0,body=body)
            y,hz=sf.read(LAB/"rain/vocals.wav",frames=30*44100)
            for i in range(2):
                wav=home/f"test-{i}.wav"
                sf.write(wav,y[i*15*hz:(i+1)*15*hz],hz)
                r=requests.post(url+"/upload",data=wav.read_bytes(),headers={"Content-Type":"audio/wav"},timeout=10)
                body["materials"].append(dict(asset=r.json()["asset"],name=wav.name))
            post("/save",id=artist,kind="artist",rev=1,body=body)
            jid=post("/train-voice",artist=artist,rev=2,assets=[r["asset"] for r in body["materials"]])["id"]
            print("queued",jid,home,flush=True)
            app.process()
            res=requests.get(url+"/voice-jobs",timeout=10).json()
            print(res,flush=True)
            if res["jobs"][0]["status"]!="done":
                print((home/"voices"/jid/"engine.log").read_text("utf8")[-2000:])
                raise AssertionError("training failed")
            key="rvc-"+jid
            assert requests.get(url+"/voice-sample/"+key,timeout=10).content.startswith(b"RIFF")
            body["voice"]=key
            post("/save",id=artist,kind="artist",rev=2,body=body)
            song=uid()
            draft=dict(title="시험",artist="연습실",artistId=artist,voice=key,engine="yue2",
                       lyrics="[Verse]\n다시 돌아와",style="Korean Pop")
            post("/save",id=song,kind="song",rev=0,body=draft)
            take=post("/generate",song=song,rev=1,request=uid())["id"]
            item=app.state()["takes"][0]["input"]
            assert item["voice"]==item["voiceVersion"]==key
            dest=home/take
            dest.mkdir()
            for stem in ("vocals.wav","instrumental.wav"):
                data,hz=sf.read(LAB/"miss"/stem,frames=44100*8)
                sf.write(dest/stem,data,hz)
            subprocess.run([sys.executable,"-X","utf8",str(ROOT/"studio/convert.py"),str(dest),key],check=True,timeout=240)
            result=engine.inspect(dest/"rendering.wav")
            assert abs(result["seconds"]-8)<.1
            print("PASS upload / train / preview / apply / queue / convert",result)
        finally:
            server.shutdown()
            app.close()


if __name__=="__main__":
    with tempfile.TemporaryDirectory(dir=ROOT/"outputs") as directory:
        test_run(Path(directory))
