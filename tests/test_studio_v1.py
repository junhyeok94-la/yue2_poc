"""No production writes. Run with the project's voice-env interpreter."""
from pathlib import Path
import json
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
from http.client import HTTPConnection
import zipfile

import numpy as np
import soundfile as sf
from PIL import Image

sys.path.insert(0,str(Path(__file__).resolve().parents[1] / "studio"))
import album
import articulation
import backing
import song_trash
import engine
import train_voice
import voice_jobs
from store import Studio, Conflict, uid
from server import Handler, ThreadingHTTPServer


def fixture(folder,item,cancel,update):
    folder.mkdir(exist_ok=True)
    wav=folder/"original.wav"
    sf.write(wav,.24*np.sin(np.arange(48000*2)*.12),48000)
    update("original",original=engine.inspect(wav))


class StudioTest(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.store=Studio(tmp.name,fixture)
        self.addCleanup(self.store.close)
        self.doc=dict(title="비",style="Korean, Jazz",lyrics="[Verse]\n비가 내려",engine="yue2",voice="")
        self.song=uid()
        self.save()

    def save(self,rev=0):
        with self.store.db() as db:
            self.store.save(db,self.song,"song",rev,self.doc)

    def test_assign_voice_to_profile_without_rewriting_songs(self):
        artist, song = uid(), uid()
        profile = dict(title="봄", voice="", materials=[{"asset":"vocal.wav"}])
        with patch("store.voice_models",return_value={"seoyun-1":"서윤","guest-1":"게스트"}):
            with self.store.db() as db:
                self.store.save(db,artist,"artist",0,profile)
                self.store.save(db,artist,"artist",1,dict(profile,voice="guest-1"))
                draft=dict(self.doc,artist="봄",artistId=artist,voice="guest-1")
                self.store.save(db,song,"song",0,draft)
                self.store.save(db,artist,"artist",2,dict(profile,voice="seoyun-1"))
                with self.assertRaises(ValueError):
                    self.store.save(db,song,"song",1,dict(draft,voice="seoyun-1"))
                with self.assertRaises(ValueError):
                    self.store.save(db,artist,"artist",3,dict(profile,voice="other.pth"))
            self.store.queue(song,1,uid())
        state=self.store.state()
        docs={d["id"]:d["body"] for d in state["docs"]}
        self.assertEqual(docs[artist],dict(profile,voice="seoyun-1"))
        self.assertEqual(docs[song],draft)
        self.assertEqual(state["takes"][0]["input"]["voice"],"guest-1")
        with patch("store.voice_models",return_value={}),self.store.db() as db:
            with self.assertRaises(ValueError):
                self.store.save(db,artist,"artist",3,dict(profile,voice="guest-1"))

    def test_progress_retry_after_reader_releases_file(self):
        folder = self.store.home
        train_voice.progress(folder, "features", file=9, files=36)
        replace = Path.replace
        attempts = []

        def locked_once(path, target):
            attempts.append(target)
            if len(attempts) == 1:
                raise PermissionError("reader holds progress.json")
            return replace(path, target)

        with patch.object(Path, "replace", locked_once):
            train_voice.progress(folder, "features", file=10, files=36)
        self.assertEqual(len(attempts), 2)
        self.assertEqual(voice_jobs.progress(folder)["file"], 10)
        self.assertFalse((folder / "progress.tmp").exists())

    def test_progress_lock_cannot_abort_training(self):
        folder = self.store.home
        train_voice.progress(folder, "features", file=35, files=36)
        with patch.object(Path, "replace", side_effect=PermissionError("locked")), \
                patch("train_voice.time.sleep"), patch("sys.stderr"):
            train_voice.progress(folder, "features", file=36, files=36)
        self.assertEqual(voice_jobs.progress(folder)["file"], 35)
        train_voice.progress(folder, "train", step=1)
        self.assertEqual(voice_jobs.progress(folder)["step"], 1)
        with patch.object(Path, "write_text", side_effect=OSError("unavailable")), patch("sys.stderr"):
            train_voice.progress(folder, "train", step=5)
        self.assertEqual(voice_jobs.progress(folder)["step"], 1)

    def test_voice_jobs_validate_cancel_and_resume(self):
        artist,asset=uid(),uid()+".wav"
        root=self.store.home/"assets"
        root.mkdir()
        sf.write(root/asset,np.zeros(16000*9),16000)
        profile=dict(title="봄",voice="",materials=[dict(asset=asset,name="봄.wav")])
        with self.store.db() as db:
            self.store.save(db,artist,"artist",0,profile)
        v=self.store.voices
        for bad in [[],[asset]*2,["../"+asset],[uid()+".pth"],[uid()+".wav"]]:
            with self.assertRaises(ValueError):
                v.enqueue(artist,1,bad)
        with self.assertRaises(ValueError):
            v.enqueue(artist,0,[asset])
        job=v.enqueue(artist,1,[asset])
        with self.assertRaises(ValueError):
            v.enqueue(artist,1,[asset])
        with self.assertRaises(ValueError), self.store.db() as db:
            self.store.save(db,artist,"artist",1,dict(profile,voice="rvc-"+job))
        v.cancel(job)
        self.assertFalse(self.store.process())
        job=v.enqueue(artist,1,[asset])
        with self.store.db() as db:
            db.execute("UPDATE voice_jobs SET status='training' WHERE id=?",(job,))
        reopened=Studio(self.store.home,fixture)
        self.addCleanup(reopened.close)
        self.assertEqual([j["status"] for j in reopened.voices.status()["jobs"]],["interrupted","cancelled"])
        self.assertFalse(reopened.voices.status()["models"])

    def test_custom_voice_is_immutable_per_take(self):
        artist,asset=uid(),uid()+".wav"
        root=self.store.home/"assets"
        root.mkdir()
        sf.write(root/asset,np.zeros(16000*9),16000)
        profile=dict(title="봄",voice="",materials=[dict(asset=asset,name="보컬.wav")])
        with self.store.db() as db:
            self.store.save(db,artist,"artist",0,profile)
        def render(cmd,folder,cancel,timeout):
            for f in ("model.pth","bank.pt"):
                (folder/f).write_bytes(b"fixture")
            sf.write(folder/"preview.wav",.2*np.sin(np.arange(80000)*.08),40000)
        for rev in (1,2):
            job=self.store.voices.enqueue(artist,rev,[asset])
            with patch.object(engine,"run",side_effect=render):
                self.assertTrue(self.store.process())
            key="rvc-"+job
            self.assertIn(key,self.store.voices.status()["models"])
            with self.store.db() as db:
                self.store.save(db,artist,"artist",rev,dict(profile,voice=key))
                if rev==1:
                    first=key
                    song=uid()
                    self.store.save(db,song,"song",0,dict(self.doc,voice=key,artistId=artist))
        self.store.queue(song,1,uid())
        self.assertEqual(self.store.state()["takes"][0]["input"]["voiceVersion"],first)
        self.assertEqual(len(self.store.voices.status()["models"]),2)

    def test_trash_song_and_restore_album_and_audio(self):
        take=self.store.queue(self.song,1,uid())
        with self.assertRaises(ValueError):
            self.store.trash_song(self.song,1,False,{})
        self.store.process()
        ref=take+"/original"
        self.doc.update(chosen=ref,messages=[{"role":"user","text":"안녕"}])
        self.save(1)
        aid=uid()
        with self.store.db() as db:
            self.store.save(db,aid,"album",0,dict(title="음반",tracks=[ref],lead=ref,
                stage="발매 완료",exportKey="previous",settings={ref:{"title":"창가"}}))
        with self.assertRaises(Conflict):
            self.store.trash_song(self.song,2,False,{})
        self.assertEqual(len(self.store.state()["takes"]),1)
        result=self.store.trash_song(self.song,2,False,{aid:1})
        album=result["albums"][0]["body"]
        self.assertTrue(result["body"]["hidden"])
        self.assertEqual((album["tracks"],album["lead"],album["stage"]),([],"","변경 검토"))
        self.assertNotIn("exportKey",album)
        self.assertFalse(self.store.state(True)["takes"])
        with self.assertRaises(ValueError), self.store.db() as db:
            self.store.audio_row(db,ref)
        with self.assertRaises(ValueError):
            self.store.queue(self.song,3,uid())
        result=self.store.trash_song(self.song,3,True,{aid:2})
        self.assertEqual(result["body"],self.doc)
        self.assertEqual(result["takes"][0]["id"],take)
        album=result["albums"][0]["body"]
        self.assertEqual((album["tracks"],album["lead"],album["settings"][ref]["title"]),([ref],ref,"창가"))

    def test_purge_only_confirmed_revisions_and_unused_audio(self):
        private, shared = uid()+".wav",uid()+".wav"
        assets=self.store.home/"assets"
        assets.mkdir()
        for name in (private,shared):
            (assets/name).write_bytes(b"memo")
        self.doc.update(lyrics="new",messages=[dict(asset=private),dict(asset=shared)])
        self.save(1)
        with self.store.db() as db:
            self.store.save(db,uid(),"artist",0,dict(title="A",materials=[dict(asset=shared,name="a")]))
        take=self.store.queue(self.song,2,uid())
        self.store.process()
        with self.assertRaises(Conflict):
            self.store.purge_songs({self.song:2})
        self.store.trash_song(self.song,2,False,{})
        with self.assertRaises(Conflict):
            self.store.purge_songs({self.song:3,uid():1})
        self.assertTrue((self.store.home/take).exists())
        self.store.trash_song(self.song,3,True,{})
        self.store.trash_song(self.song,4,False,{})
        with self.assertRaises(Conflict):
            self.store.purge_songs({self.song:3})
        with patch("song_trash.shutil.rmtree",side_effect=PermissionError),patch("song_trash.traceback.print_exc"):
            result=self.store.purge_songs({self.song:5})
        self.assertEqual(result["deleted"],[self.song])
        self.assertTrue(result["pending"])
        self.assertFalse((assets/private).exists())
        self.assertTrue((assets/shared).exists())
        self.store.purge_songs()
        self.assertFalse((self.store.home/take).exists())
        with self.store.db() as db:
            for table,key in (("takes","song"),("history","id"),("docs","id")):
                self.assertFalse(db.execute(f"SELECT 1 FROM {table} WHERE {key}=?",(self.song,)).fetchone())

    def test_retention_and_startup(self):
        other=uid()
        with self.store.db() as db:
            self.store.save(db,other,"song",0,self.doc)
        now=time.time()
        with patch("store.time.time",return_value=now-song_trash.DAYS*86400):
            self.store.trash_song(self.song,1,False,{})
        self.store.trash_song(other,1,False,{})
        with patch("store.time.time",return_value=now-1):
            self.assertFalse(self.store.purge_songs()["deleted"])
        reopened=Studio(self.store.home,fixture)
        self.addCleanup(reopened.close)
        self.assertEqual(reopened.state(True)["trashIds"],[other])
        self.assertFalse(any(d["id"]==self.song for d in reopened.state()["docs"]))

    def test_revision_and_album(self):
        key=uid()
        take=self.store.queue(self.song,1,key)
        self.assertEqual(take,self.store.queue(self.song,1,key))
        self.doc["lyrics"]="다른 곡"
        self.save(1)
        with self.assertRaises(Conflict):
            self.save(1)
        self.store.process()
        ref=take+"/original"
        self.doc["chosen"]=ref
        self.save(2)
        record=uid()
        with self.store.db() as db:
            self.store.save(db,record,"album",0,dict(title="음반",tracks=[ref],lead=ref,settings={}))
        self.doc["chosen"]=""
        self.save(3)
        img=uid()+".png"
        (self.store.home/"assets").mkdir()
        Image.new("RGB",(1600,1600),"green").save(self.store.home/"assets"/img)
        reply=album.export(self.store,dict(id=record,rev=1,cover=img))
        file=self.store.home/"exports"/reply["key"]/"album.zip"
        with zipfile.ZipFile(file) as z:
            self.assertEqual(set(z.namelist()),{"album.json","cover.png","booklet.txt","01.wav"})
            self.assertIn("비가 내려",z.read("booklet.txt").decode("utf8"))
            self.assertNotIn("다른 곡",z.read("booklet.txt").decode("utf8"))
            self.assertLess(reply["tracks"][0]["master"]["peakDBTP"],-1)
        self.assertEqual(sf.info(file.parent/"01.wav").subtype,"PCM_24")

    def test_engine_contract(self):
        for key in ("yue2","minimax"):
            item=engine.snapshot(dict(self.doc,engine=key),1,14)
            with patch.object(engine.cli,'preflight'),patch.object(Path,'is_file',return_value=True):
                cmd=engine.command(item,Path("result.wav"))
            self.assertIn("seed=14",cmd)
            self.assertEqual(cmd[cmd.index("--text")+1],item["lyrics" if key=="yue2" else "style"])
            if key=="yue2":
                self.assertIn("yue2.vae_gguf=yue2-vae-f16.gguf",cmd)
                self.assertIn("cot=full",cmd)
                self.assertIn("--out-dir",cmd)
            else:
                self.assertNotIn("cot=full",cmd)
                self.assertIn("lyrics="+item["lyrics"],cmd)
        with patch.object(engine,"EXE",self.store.home/"missing.exe"),self.assertRaises(ValueError):
            engine.command(item,Path("test.wav"))
        wav=self.store.home/"silent.wav"
        sf.write(wav,np.zeros(16000),16000)
        with self.assertRaises(ValueError):
            engine.inspect(wav)
        with patch.object(engine.shutil,"disk_usage",return_value=type('Disk',(),{'free':0})):
            with self.assertRaises(ValueError):
                engine.render(self.store.home/"job",item,None,None)

    def test_articulation_crosses_chunk_without_cutting_consonants(self):
        length = 20 * 44100 + 5701
        samples = np.arange(length)
        src = (.12 * np.sin(samples * .31)).astype("float32")
        lead = (.19 * np.sin(samples * .03)).astype("float32")
        f0 = np.full((length + 440) // 441, 210, dtype="float32")
        f0[1992:2006] = 0
        wet = articulation.protect(src, lead, f0)
        np.testing.assert_allclose(wet,articulation._protect(src, lead, f0),atol=1e-6)
        self.assertLess(np.max(abs(wet[:44100]-lead[:44100])),1e-5)
        self.assertLess(np.max(abs(wet[882000:882441]-src[882000:882441])),.001)
        with self.assertRaises(ValueError):
            articulation.protect(src,lead,f0[:40])

    def test_automatic_harmony_is_local(self):
        t=np.arange(44100*6)/44100
        lead=np.repeat((.2*np.sin(440*np.pi*t))[:,None],2,axis=1).astype("float32")
        harmony=np.repeat((.11*np.sin(660*np.pi*t))[:,None],2,axis=1).astype("float32")
        for residual in (lead*.5, harmony*.03, harmony*(t<.2)[:,None]):
            raw=lead+residual
            converted,report=backing.route(raw,lead)
            self.assertFalse(report["detected"])
            np.testing.assert_array_equal(converted,raw)
        raw=lead+harmony
        raw[:44100*2]=lead[:44100*2]*1.3
        raw[44100*4:]=lead[44100*4:]*1.3
        converted,report=backing.route(raw,lead)
        self.assertTrue(report["detected"])
        self.assertGreater(report["overlapSeconds"],1.5)
        np.testing.assert_array_equal(converted[:44100],raw[:44100])
        np.testing.assert_array_equal(converted[-44100:],raw[-44100:])
        np.testing.assert_allclose(converted[120000:140000],lead[120000:140000],atol=1e-6)

    def test_score_revoice_and_repeat(self):
        self.store.renderer = engine.render
        abc = "X:1\nM:4/4\nQ:1/4=90\nK:C\nCDEF|"
        commands = []
        def run(cmd, folder, cancel):
            commands.append(cmd)
            if cmd[0] == "generate":
                (folder / "score.abc").write_text(abc, encoding="utf8")
            if "--auto-backing" in cmd:
                engine.cli.save_json(folder/"backing.json",dict(detected=True,overlapSeconds=1))
            sf.write(folder/"rendering.wav",.2*np.sin(np.arange(88200)*.2),44100)
        def separate(raw, folder, cancel):
            for key in ("vocals", "instrumental"):
                (folder/(key+".wav")).write_bytes(raw.read_bytes())
        with patch("store.voice_models",return_value={"guest-1":"게스트"}), \
                patch("engine.command",return_value=["generate"]),patch("engine.run",run), \
                patch("engine.separate",separate):
            parent = self.store.queue(self.song,1,uid())
            self.store.process()
            other = uid()
            draft = dict(self.doc,voice="guest-1",keepBacking=True)
            with self.store.db() as db:
                self.store.save(db,other,"song",0,draft)
            ident = self.store.queue(other,1,uid(),parent=parent+"/original")
            self.store.process()
            first, second = self.store.state()["takes"]
            self.assertEqual(second["status"],"done")
            self.assertEqual(first["output"]["original"],second["output"]["original"])
            self.assertEqual((self.store.home/ident/"score.abc").read_text(),abc)
            self.assertEqual(second["input"]["voiceProcessing"],engine.ARTICULATION)
            self.assertEqual(len(commands),2)
            self.assertEqual(commands[-1][-2:],["--articulation","--auto-backing"])
            self.assertTrue(second["output"]["mix"]["backing"]["detected"])
            with self.store.db() as db:
                self.store.save(db,other,"song",1,dict(draft,keepBacking=False))
            self.store.queue(other,2,uid(),repeat=ident)
            self.store.process()
            self.assertEqual(commands[2],["generate"])
            self.assertIn("--auto-backing",commands[-1])
            self.store.queue(other,2,uid())
            self.store.process()
            self.assertEqual(commands[-1][-1],"--auto-backing")

    def test_legacy_and_missing_score(self):
        folder = self.store.home / "render"
        item = engine.snapshot(self.doc,1,37)
        def render(cmd, folder, cancel):
            sf.write(folder/"rendering.wav",np.full(44100,.1),44100)
        with patch("engine.run",render),patch("engine.command",return_value=[]):
            folder.mkdir()
            (folder/"score.abc").write_text("K:C\nCDEF|")
            with self.assertRaisesRegex(ValueError,"ABC"):
                engine.render(folder,item,None,lambda *args,**kw: None)
            self.assertFalse((folder/"original.wav").exists())
            engine.render(folder,dict(item,cot="off"),None,lambda *args,**kw: None)
            self.assertTrue((folder/"original.wav").exists())

    def test_cancel_and_next(self):
        started=threading.Event()
        def block(folder,item,cancel,update):
            if not started.is_set():
                started.set()
                cancel.wait(5)
                raise engine.Cancelled()
            fixture(folder,item,cancel,update)
        self.store.renderer=block
        a=self.store.queue(self.song,1,uid())
        b=self.store.queue(self.song,1,uid(),repeat=a)
        self.store.task.start()
        self.assertTrue(started.wait(3))
        self.store.control(a,"cancel")
        for _ in range(100):
            rows=self.store.state(True)["takes"]
            if rows[-1]["status"]=="done":
                break
            time.sleep(.03)
        self.assertEqual([t["status"] for t in rows],["cancelled","done"])
        self.assertEqual(rows[-1]["id"],b)
        self.assertNotEqual(rows[0]["input"]["seed"],rows[1]["input"]["seed"])

    def test_interruption(self):
        a=self.store.queue(self.song,1,uid())
        with self.store.db() as db:
            db.execute("UPDATE takes SET status='generating'")
        reopened=Studio(self.store.home,fixture)
        row=reopened.state()["takes"][0]
        self.assertEqual(row["status"],"interrupted")
        reopened.control(a,"retry")
        reopened.process()
        self.assertEqual(reopened.state()["takes"][0]["input"],row["input"])

    def test_http(self):
        server=ThreadingHTTPServer(("127.0.0.1",0),Handler)
        server.app=self.store
        server.origin="http://127.0.0.1:"+str(server.server_port)
        threading.Thread(target=server.serve_forever,daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        def request(method,path,body=None,**headers):
            c=HTTPConnection(*server.server_address)
            c.request(method,path,json.dumps(body) if body else None,headers)
            r=c.getresponse()
            result=r.status,r.read()
            c.close()
            return result
        self.assertEqual(request("GET","/state")[0],200)
        self.assertEqual(request("GET","/../studio.sqlite")[0],404)
        self.assertEqual(request("GET","/state",Origin="http://other.test")[0],403)
        code,data=request("POST","/generate",dict(song=self.song,rev=1,request=uid()),**{"Content-Type":"application/json"})
        self.assertEqual(code,200)
        self.store.process()
        ref=json.loads(data)["id"]+"/original"
        self.assertEqual(request("GET","/audio/"+ref,Range="bytes=0-3"),(206,b"RIFF"))
        path="/score/"+ref.split("/")[0]
        self.assertEqual(request("GET",path)[0],400)
        abc=b"X:1\nK:C\nCDEF|"
        def scored(folder,item,cancel,update):
            fixture(folder,item,cancel,update)
            (folder/"score.abc").write_bytes(abc)
            update("original",original=dict(engine.inspect(folder/"original.wav"),score=engine.score_info(folder)))
        self.store.renderer=scored
        ident=self.store.queue(self.song,1,uid())
        self.store.process()
        self.assertEqual(request("GET","/score/"+ident),(200,abc))
        self.store.trash_song(self.song,1,False,{})
        self.assertEqual(request("GET","/score/"+ident)[0],400)
        def purge(body):
            return request("POST","/song-purge",body,**{"Content-Type":"application/json"})[0]
        self.assertEqual(purge(dict(songs=None)),400)
        self.assertEqual(purge(dict(songs={})),400)
        self.assertEqual(purge(dict(songs={self.song:1})),409)
        self.assertEqual(purge(dict(songs={self.song:2})),200)
        self.assertEqual(request("GET","/audio/"+ref)[0],400)


if __name__=="__main__":
    unittest.main()
