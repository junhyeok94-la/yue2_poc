"""Fast offline checks for immutable edits and album mastering."""
from io import BytesIO
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
import zipfile

import numpy as np
from PIL import Image
import soundfile as sf

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"studio"))
import album
import archives
import engine
import finish
from store import Studio, Conflict, uid, pack


class ProductionTests(unittest.TestCase):
    def setUp(self):
        root=TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.app=app=Studio(Path(root.name)/"studio-v1")
        self.addCleanup(app.close)
        self.song=uid()
        self.record=uid()
        self.take=uid()
        self.ref=self.take+"/mix"
        self.path=app.home/self.take
        self.path.mkdir()
        self.wave=self.path/"mix.wav"
        sr=44100
        clock=np.arange(12*sr)/sr
        singers=[]
        stems=[]
        for i,frequency in enumerate((440,660)):
            track=.48*np.sin(2*np.pi*frequency*clock)
            track[:sr]*=.08
            track*=clock<8 if i==0 else clock>=4
            file=self.path/f"part-{i}.wav"
            sf.write(file,track,sr)
            stems.append(track)
            singers.append(dict(name=f"보컬{i}",role="듀엣",version=i+1,voice=f"test-{i}",
                                file=file.name,sha256=engine.cli.sha256(file)))
        sf.write(self.wave,sum(stems),sr)
        rows=[dict(start=4*i,end=4*i+4,parts=p,line=i) for i,p in enumerate(([0],[0,1],[1]))]
        self.metadata=dict(engine.inspect(self.wave),ensemble=dict(lines=rows,singers=singers))
        body=dict(title="비",lyrics="도입\n중심\n끝",voice="",style="pop",engine="yue2")
        item=dict(body,seed=1,ensemble=dict(lines=rows,singers=singers))
        with app.db() as db:
            app.save(db,self.song,"song",0,body)
            db.execute("INSERT INTO takes VALUES (?,?,?,?,?,?,?,?,?)",
                (self.take,self.song,uid(),pack(item),"done",pack(dict(mix=self.metadata)),"",1,1))
        self.edit=dict(song=self.song,rev=1,ref=self.ref,request=uid(),
                       edit=dict(start=1,end=10,fadeIn=.4,fadeOut=.5))
        (app.home/"assets").mkdir(exist_ok=True)
        self.cover=uid()+".png"
        Image.new("RGB",(1600,1600)).save(app.home/"assets"/self.cover)

    def register(self,refs):
        b=dict(title="첫 음반",tracks=refs,lead=refs[0],settings={k:{"compression":2} for k in refs},
               plans=[dict(id=uid(),song=self.song,title="private",role="intro")],direction="private")
        with self.app.db() as db:
            self.app.save(db,self.record,"album",0,b)

    def test_preview_is_output_edits_are_immutable_and_idempotent(self):
        preview=finish.audition(self.app,dict(self.edit,mode="finish"))
        self.assertEqual(len(self.app.state()["takes"]),1)
        cut=finish.save_take(self.app,self.edit)
        self.assertEqual(finish.save_take(self.app,self.edit),cut)
        file=self.app.home/(cut["ref"]+".wav")
        self.assertEqual(file.read_bytes(),preview)
        audio,rate=sf.read(file)
        self.assertEqual(len(audio),rate*9)
        self.assertLess(np.max(abs(audio[:40])),.0002)
        self.assertLess(np.max(abs(audio[-40:])),.0002)
        self.assertEqual(engine.cli.sha256(self.wave),self.metadata["sha256"])
        self.assertEqual(archives.audit(self.app.home.parent)["song"],1)
        meta=self.app.state()["takes"][-1]["output"]["mix"]
        self.assertEqual([(r["start"],r["end"]) for r in meta["ensemble"]["lines"]],[(0,3),(3,7),(7,9)])
        for part in meta["ensemble"]["singers"]:
            self.assertEqual(sf.info(file.parent/part["file"]).frames,len(audio))

    def test_single_remaining_singer_and_album_credits(self):
        cut=finish.save_take(self.app,dict(self.edit,edit=dict(start=9,end=11)))["ref"]
        meta=self.app.state()["takes"][-1]["output"]["mix"]["ensemble"]
        self.assertEqual([m["name"] for m in meta["singers"]],["보컬1"])
        self.assertEqual(meta["lines"][0]["parts"],[0])
        self.register([cut])
        result=album.export(self.app,dict(id=self.record,rev=1,cover=self.cover))
        with zipfile.ZipFile(self.app.home/"exports"/result["key"]/"album.zip") as archive:
            self.assertNotIn("private",archive.read("album.json").decode())
            self.assertNotIn("보컬0",archive.read("booklet.txt").decode("utf-8-sig"))
            track=json.loads(archive.read("album.json"))["tracks"][0]
            self.assertEqual(track["participants"][0]["name"],"보컬1")
            self.assertEqual(track["finish"]["source"],self.ref)

    def test_transition_matches_master_and_compression(self):
        cut=finish.save_take(self.app,self.edit)["ref"]
        self.register([self.ref,cut])
        spec=dict(id=self.record,rev=1,index=0,mode="album",variant="preview",pair=True)
        preview,sr=sf.read(BytesIO(finish.audition(self.app,spec)))
        self.assertEqual(len(preview),sr*16)
        result=album.export(self.app,dict(id=self.record,rev=1,cover=self.cover))
        folder=self.app.home/"exports"/result["key"]
        first,second=[sf.read(folder/file)[0] for file in ("01.wav","02.wav")]
        np.testing.assert_array_equal(np.concatenate((first[-8*sr:],second[:8*sr])),preview)
        metrics=result["tracks"][0]["master"]
        self.assertGreater(metrics["reductionDB"],0)
        self.assertLess(metrics["peakDBTP"],-1)
        self.assertEqual(sf.info(folder/"01.wav").subtype,"PCM_24")
        with self.assertRaises(ValueError):
            finish.audition(self.app,dict(spec,index=1))

    def test_failed_master_does_not_publish_partial_album(self):
        cut=finish.save_take(self.app,self.edit)["ref"]
        self.register([cut,self.ref])
        self.wave.write_bytes(b"changed")
        with self.assertRaises(ValueError):
            album.export(self.app,dict(id=self.record,rev=1,cover=self.cover))
        self.assertEqual(list((self.app.home/"exports").iterdir()),[])

    def test_marks_respect_order(self):
        specs=[dict(ref=self.ref,at=a,end=a+1) for a in (8,1,4)]
        y,sr=sf.read(BytesIO(finish.audition(self.app,dict(mode="sequence",song=self.song,segments=specs))))
        original=sf.read(self.wave)[0]
        expected=np.concatenate([original[a*sr:(a+1)*sr] for a in (8,1,4)])
        np.testing.assert_array_equal(y[:,0],expected)

    def test_reject_invalid_range_wrong_song_or_changed_files(self):
        for settings in [dict(start=-1,end=3),dict(end=13),dict(end=.4),dict(fadeOut=13),
                         dict(end=float("nan")),dict(start=4,end=5,fadeOut=.8,fadeIn=.4)]:
            with self.assertRaises(ValueError):
                finish.save_take(self.app,dict(self.edit,edit=settings))
        with self.assertRaises(Conflict):
            finish.save_take(self.app,dict(self.edit,rev=5))
        with self.assertRaises(ValueError):
            finish.audition(self.app,dict(self.edit,mode="finish",song=uid()))
        (self.path/"part-1.wav").write_bytes(b"corrupt")
        with self.assertRaises(ValueError):
            finish.save_take(self.app,self.edit)
        self.assertEqual(len(self.app.state()["takes"]),1)
        self.assertEqual(engine.cli.sha256(self.wave),self.metadata["sha256"])
