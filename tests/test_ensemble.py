"""No model downloads, GPU or user data writes."""
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import numpy as np
import soundfile as sf

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"studio"))
import align_lyrics
import ensemble
import engine
from store import Studio, uid
from convert import part_weight, render_parts


def fixture(folder,item,cancel,update):
    folder.mkdir(exist_ok=True)
    path=folder/"original.wav"
    if not path.exists():
        sf.write(path,np.sin(np.arange(48000*4)*.1)*.2,48000)
    update("original",original=engine.inspect(path))


class EnsembleTest(unittest.TestCase):
    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        mock=patch("store.voice_models",return_value={"seoyun-1":"서윤","guest-1":"게스트"})
        mock.start()
        self.addCleanup(mock.stop)
        self.app=Studio(Path(tmp.name)/"studio-v1",fixture)
        self.addCleanup(self.app.close)
        self.song=uid()
        self.body=dict(title="비",style="Korean, Jazz",lyrics="[Verse]\n도시\n[Chorus]\n비가 와\n\n[Chorus]\n비가 와",
                       engine="yue2",voice="")
        with self.app.db() as db:
            self.app.save(db,self.song,"song",0,self.body)
        self.parent=self.app.queue(self.song,1,uid())+"/original"
        self.app.process()
        self.members=[dict(artistId=d["id"],voice=d["body"]["voice"]) for d in self.app.state()["docs"]
                      if d["kind"]=="artist"]
        self.rows=[dict(line=1,parts=[]),dict(line=3,parts=[1]),dict(line=6,parts=[0,1])]
        self.plan=dict(singers=self.members,lines=self.rows)

    def queue(self):
        return self.app.queue(self.song,1,uid(),parent=self.parent,ensemble=self.plan)

    def test_derivative_pins_voice_keeps_guide_and_repeated_sections(self):
        self.rows[2]["start"]=2.4
        take=self.queue()
        self.app.process()
        a,b=self.app.state()["takes"]
        self.assertEqual(a["output"],b["output"])
        self.assertEqual(b["song"],self.song)
        self.assertEqual(b["input"]["ensemble"]["lines"][0]["parts"],[0])
        guest=self.members[1]
        with self.app.db() as db:
            self.app.save(db,guest["artistId"],"artist",1,dict(title="변경",voice=""))
        self.parent=take+"/original"
        self.queue()
        self.assertEqual(self.app.state()["takes"][-1]["input"]["ensemble"],b["input"]["ensemble"])
        self.app.queue(self.song,1,uid(),repeat=take)
        resung=self.app.state()["takes"][-1]["input"]["ensemble"]
        self.assertNotIn("start",resung["lines"][2])
        self.assertEqual(b["input"]["ensemble"]["singers"],resung["singers"])

    def test_new_song_and_duplicate_guard(self):
        self.app.queue(self.song,1,uid(),ensemble=self.plan)
        item=self.app.state()["takes"][-1]["input"]
        self.assertEqual(item["voiceProcessing"],engine.ARTICULATION)
        self.assertEqual(item["backingMode"],"auto")
        self.assertNotIn("parent",item)
        self.assertEqual(self.app.state()["takes"][0]["input"]["voice"],"")
        self.members[1]=self.members[0]
        with self.assertRaises(ValueError):self.queue()

    def test_reject_invalid_times_other_song_and_empty_guest(self):
        other=uid()
        with self.app.db() as db:self.app.save(db,other,"song",0,self.body)
        with self.assertRaises(ValueError):
            self.app.queue(other,1,uid(),parent=self.parent,ensemble=self.plan)
        for t in (-1,float("nan"),5):
            self.rows[0]["start"]=t
            with self.assertRaises(ValueError):self.queue()
        self.rows[0]["start"]=1.6
        self.rows[1]["start"]=1.1
        with self.assertRaises(ValueError):self.queue()
        self.rows[1].update(skip=True)
        self.rows[2].update(parts=[0])
        with self.assertRaises(ValueError):self.queue()

    def test_unmatched_skip_and_manual(self):
        rows=ensemble.lines(self.body["lyrics"])
        rows[1].update(skip=True)
        rows[2].update(start=2.75)
        aligned=align_lyrics.align(rows,np.zeros(64000))
        self.assertEqual([r["line"] for r in aligned],[1,6])
        self.assertEqual(aligned[1]["start"],2.75)
        self.assertEqual(aligned[0]["method"],"예상")
        self.assertLess(aligned[0]["start"],aligned[1]["start"])

    def test_snap_from_sustained_note_to_pause(self):
        x=np.ones(16000*7,dtype="float32")*.1
        x[16000*3:16000*4]=0
        rows=[dict(text="처음이야"),dict(text="그대생각")]
        result=align_lyrics.align(rows,x,"처음이야그대생각",[0,.3,.6,.9,2.1,4.1,4.3,4.6])
        self.assertTrue(3<result[1]["start"]<4)

    def test_stems_and_gain(self):
        rate=44100
        rows=[dict(start=0,parts=[0]),dict(start=1,parts=[1]),dict(start=2,parts=[0,1])]
        members=[dict(voice=k,gain=0,shift=0,name=k) for k in ("a","b")]
        members[1].update(gain=-6,shift=7)
        y=np.ones((rate*3,2),dtype="float32")*.1
        with patch("convert.render_lead",side_effect=lambda *args:y[:,0].copy()) as model:
            mix=render_parts(self.app.home,y,rate,np.zeros_like(y),members,rows,True)
        self.assertEqual(model.call_args.args[-2:],([(2,3)],7))
        a,b=[sf.read(self.app.home/s["file"])[0] for s in members]
        self.assertTrue(np.allclose(a+b,mix[:,0],atol=.0001))
        self.assertEqual(a[int(rate*1.5)],0)
        self.assertEqual(b[rate//2],0)
        self.assertAlmostEqual(b[-1]/a[-1],10**(-6/20),places=3)
        self.assertLess(abs(np.diff(part_weight(rows,0,len(a),rate))).max(),.001)
