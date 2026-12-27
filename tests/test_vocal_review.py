"""Exercise the review and selection flow with an isolated artist database."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import numpy as np
import soundfile as sf

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "studio"))
from store import Studio, Conflict, uid
import vocal_review as review


class VocalSelection(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        home = patch.object(review, "HOME", root / "imports")
        home.start()
        self.addCleanup(home.stop)
        self.key = "abcdefghijk"
        self.folder = review.directory(self.key)
        self.folder.mkdir(parents=True)
        self.app = Studio(root / "test")
        self.artist = uid()
        with self.app.db() as db:
            self.rev = self.app.save(db, self.artist, "artist", 0,
                dict(title="Test", materials=[dict(asset="previous.wav",name="Previous")]))
        meta = dict(id=self.key, duration=24, chapters=[
            dict(title="오프닝", start_time=0, end_time=2),
            dict(title="Song", start_time=2, end_time=24)])
        (self.folder/"source.info.json").write_text(json.dumps(meta), "utf8")
        waves = np.repeat(np.arange(240)/250, review.TICK)
        for name, gain in (("source", .3), ("vocals", 1)):
            sf.write(self.folder/(name+".wav"), waves*gain, review.RATE)
        review.prepare(self.key,"Test")
        self.request = dict(key=self.key, artist=self.artist, rev=self.rev,
                            cuts=[dict(track=1, a=10, b=95)])

    def test_audio_and_duplicate(self):
        t, = review.manifest(self.key)["tracks"]
        self.assertEqual((t["start"],t["length"],len(t["wave"])), (20,220,440))
        self.assertEqual(sum(c["pick"] for c in t["clips"]), 1)
        review.checked(self.key, [dict(track=1,**c) for c in t["clips"]])
        result = review.save_cuts(self.app,self.request)
        with self.assertRaises(Conflict):
            review.save_cuts(self.app,self.request)
        self.request["rev"] = result["rev"]
        duplicate = review.save_cuts(self.app,self.request)
        self.assertEqual(duplicate["added"],0)
        self.assertEqual(duplicate["assets"],result["assets"])
        with self.app.db() as db:
            body = json.loads(db.execute("SELECT body FROM docs WHERE id=?", (self.artist,)).fetchone()[0])
            self.assertEqual(db.execute("SELECT count(*) FROM voice_jobs").fetchone()[0],0)
        self.assertEqual(len(body["materials"]),2)
        self.assertEqual(body["materials"][0]["asset"],"previous.wav")
        wav,rate = sf.read(self.app.home/"assets"/result["assets"][0])
        self.assertEqual(len(wav),85*review.TICK)
        self.assertAlmostEqual(wav[0],30/250,places=4)
        self.assertEqual(rate,review.RATE)

    def test_reject_invalid_and_rollback(self):
        for track,a,b in [(1,0,14),(1,0,221),(0,0,15),(1,-1,15),(1,90,110),(True,0,15)]:
            with self.assertRaises(ValueError):
                review.checked(self.key,self.request["cuts"]+[dict(track=track,a=a,b=b)])
        with self.assertRaises(ValueError):
            review.directory("../unsafe")
        with patch.object(self.app,"save",side_effect=Conflict("busy")):
            with self.assertRaises(Conflict):
                review.save_cuts(self.app,self.request)
        self.assertEqual(list((self.app.home/"assets").glob("*.wav")),[])

    def test_edit_existing_and_clear(self):
        first=review.save_cuts(self.app,self.request)
        old=self.app.home/"assets"/first["assets"][0]
        original=old.read_bytes()
        self.request.update(replace=True,rev=first["rev"],cuts=[dict(track=1,a=20,b=110)])
        changed=review.save_cuts(self.app,self.request)
        self.assertEqual((changed["added"],changed["removed"]),(1,1))
        self.assertEqual(old.read_bytes(),original)
        source,=self.app.imports.list()
        with self.assertRaises(ValueError):
            self.app.imports.control(source["id"],"remove")
        self.request.update(rev=changed["rev"],cuts=[])
        self.assertEqual(review.save_cuts(self.app,self.request)["removed"],1)
        self.app.imports.control(source["id"],"remove")
        self.assertEqual(self.app.imports.list(),[])
        with self.app.db() as db:
            body=json.loads(db.execute("SELECT body FROM docs WHERE id=?",(self.artist,)).fetchone()[0])
        self.assertEqual(body["materials"],[dict(name="Previous",asset="previous.wav")])

    def test_youtube_cache_scope_and_url_validation(self):
        from vocal_imports import video_id
        for prefix in ("https://youtu.be/","youtube.com/shorts/","https://www.youtube.com/watch?v="):
            link=prefix+self.key
            self.assertEqual(video_id(link),self.key)
            result=self.app.imports.enqueue(self.artist,"youtube",link)
            self.assertTrue(result["cached"])
        self.assertEqual(len(self.app.imports.list()),1)
        for link in ("file:///video","http://localhost/watch?v="+self.key,
                     "https://youtu.be@evil.com/"+self.key,"youtu.be/--help",
                     "www.youtube.com/playlist?list=123","youtube.com.fake/watch?v="+self.key):
            with self.assertRaises(ValueError):
                video_id(link)
        other=uid()
        with self.app.db() as db:
            self.app.save(db,other,"artist",0,dict(title="Second"))
        self.app.imports.enqueue(other,"youtube","youtu.be/"+self.key+"?t=10")
        self.assertEqual({s["artist"] for s in self.app.imports.list()},{other,self.artist})
        self.assertFalse(self.app.process())

    def test_restart_cancel_retry_and_no_chapters(self):
        from io import BytesIO
        import engine
        import shutil
        raw=(self.folder/"source.wav").read_bytes()
        job=self.app.imports.upload(self.artist,"song.wav",BytesIO(raw),len(raw))
        self.app.imports.control(job["id"],"cancel")
        self.assertFalse(self.app.process())
        self.app.imports.control(job["id"],"retry")
        with self.app.db() as db:
            db.execute("UPDATE vocal_sources SET stage='separate'")
        self.app=Studio(self.app.home)
        self.assertEqual(self.app.imports.list()[0]["stage"],"queued")
        def decode(path,work,cancel):
            shutil.copyfile(path,work/"source.wav")
            return 24
        def separate(work,cancel):
            shutil.copyfile(self.folder/"vocals.wav",work/"vocals.wav")
        with patch("vocal_imports.decode",decode),patch.object(engine,"separate_pcm",separate),patch.object(engine,"free_chat_memory"):
            self.assertTrue(self.app.process())
        source,=self.app.imports.list()
        self.assertEqual((source["stage"],source["tracks"]),("ready",1))
        self.assertGreater(source["clips"],0)
        self.assertFalse(self.app.process())
