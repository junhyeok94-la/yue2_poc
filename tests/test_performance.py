"""No GPU or production writes. Verify score editing and same-song pairing."""
import json
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
import soundfile as sf

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"studio"))
import engine
import performance
from store import Studio, uid


SCORE = 'X:1\nM:4/4\nL:1/16\nQ:1/4=93\nK:C\n% verse\nV: Vocal\n"C"G4A4B4z4|\nV: Ins\nZ|\n'
SONG = dict(title="비",lyrics="[Verse]\n찬 바람이 분다",style="Korean pop",voice="",engine="yue2",
            cues=[dict(part="Verse",start=0,vocal="마지막 음을 늘려줘")])
PLAN = dict(style="Korean pop, Verse soft",sections=[dict(name="Verse",tags="soft",
           hold=True,dense=False,breath="",lines=["찬 바람이 분다"])])


class PerformanceTest(unittest.TestCase):
    def test_directing_is_automatic_only_for_matching_yue2_cues(self):
        for options in (dict(applyDirections=False),dict(engine="minimax"),dict(cues=[]),
                        dict(cues=[dict(SONG["cues"][0],start=1)]),
                        dict(cues=[dict(SONG["cues"][0],vocal="  ")])):
            self.assertNotIn("performance",engine.snapshot(dict(SONG,**options),1,11))
        self.assertEqual(engine.snapshot(SONG,1,11)["performance"],performance.VERSION)

    def test_first_render_compiles_automatically_and_retry_reuses_score(self):
        with tempfile.TemporaryDirectory() as tmp:
            app=Studio(tmp)
            song=uid()
            with app.db() as db:
                app.save(db,song,"song",0,SONG)
            calls=[]
            def run(cmd,folder,cancel,timeout=3600):
                if "performance.py" in str(cmd):
                    calls.append("interpret")
                    engine.cli.save_json(folder/"plan.json",PLAN)
                    return
                wav=Path(cmd[cmd.index("--out")+1])
                if any(arg.startswith("abc_file=") for arg in cmd):
                    calls.append("directed")
                    self.assertIn("style="+PLAN["style"],cmd)
                    self.assertIn("B6z2",(folder/"input.abc").read_text())
                    if len(calls)==3:
                        raise RuntimeError("retry")
                else:
                    calls.append("draft")
                    (wav.parent/"score.abc").write_text(SCORE,encoding="utf8")
                sf.write(wav,.2*np.sin(np.arange(88200)*.2),44100)
            with patch("engine.run",run),patch.object(engine.cli,"preflight"),patch.object(engine,"EXE",Path(__file__)):
                take=app.queue(song,1,uid())
                app.process()
                self.assertEqual(app.state()["takes"][0]["status"],"failed")
                app.control(take,"retry")
                app.process()
                result=app.state()["takes"][0]
                self.assertEqual(result["status"],"done",result["error"])
                self.assertEqual(calls,["draft","interpret","directed","directed"])
                self.assertEqual((app.home/take/"base.abc").read_text(),SCORE)
                self.assertIn("B6z2",(app.home/take/"score.abc").read_text())
                self.assertEqual(result["output"]["original"]["performance"]["style"],PLAN["style"])
            app.close()

    def test_notes_and_meter(self):
        for field,value,expected in (("hold",True,"G4A4B6z2"),("dense",True,"G2G2A4B4z4"),
                                     ("breath","바람이","G4A3zB4z4")):
            row=dict(PLAN["sections"][0],hold=False)
            row[field]=value
            result=performance.modify(SCORE,dict(sections=[row]))
            self.assertEqual(result,SCORE.replace("G4A4B4z4",expected))
            self.assertEqual(row["actions"],[field])
        row=dict(PLAN["sections"][0],name="Bridge")
        self.assertEqual(performance.modify(SCORE,dict(sections=[row])),SCORE)
        self.assertTrue(row["unmatched"])

    def test_directed_take_uses_saved_score_and_same_seed(self):
        with tempfile.TemporaryDirectory() as tmp:
            app=Studio(tmp)
            song=uid()
            with app.db() as db:
                app.save(db,song,"song",0,dict(SONG,applyDirections=False))
            calls=[]
            def run(cmd,folder,cancel,timeout=3600):
                if "performance.py" in str(cmd):
                    engine.cli.save_json(folder/"plan.json", PLAN)
                    return
                calls.append(cmd)
                if len(calls)==1:
                    (folder/"score.abc").write_text(SCORE,encoding="utf8")
                else:
                    self.assertTrue((folder/"input.abc").is_file())
                sf.write(folder/"rendering.wav",.2*np.sin(np.arange(88200)*.2),44100)
            with patch("engine.run",run), patch.object(engine.cli,"preflight"),patch.object(engine,"EXE",Path(__file__)):
                base=app.queue(song,1,uid())
                app.process()
                with self.assertRaises(ValueError):
                    app.queue(song,1,uid(),direct=base,repeat=base)
                pair=app.queue(song,1,uid(),direct=base)
                app.process()
                a,b=app.state()["takes"]
                self.assertEqual(b["status"],"done",b["error"])
                self.assertEqual(b["input"]["seed"],a["input"]["seed"])
                self.assertEqual(b["input"]["baseABC"],SCORE)
                self.assertIn("style="+PLAN["style"],calls[1])
                self.assertTrue(any(x.startswith("abc_file=") for x in calls[1]))
                self.assertIn(SONG["lyrics"],calls[1])
                self.assertEqual((app.home/base/"score.abc").read_text(),SCORE)
                self.assertIn("B6z2",(app.home/pair/"score.abc").read_text())
                self.assertEqual(b["output"]["original"]["performance"]["sections"][0]["actions"],["hold"])
                with self.assertRaises(ValueError):
                    app.queue(song,1,uid(),direct=pair)
                with app.db() as db:
                    app.save(db,song,"song",1,dict(SONG,style="Other"))
                with self.assertRaises(ValueError):
                    app.queue(song,2,uid(),direct=base)
            app.close()
