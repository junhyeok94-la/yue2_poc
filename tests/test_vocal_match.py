import sys
import unittest
from pathlib import Path
import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"studio"))
import vocal_match as vm
from pitch_track import stabilize, jumps


class MatchAndPitch(unittest.TestCase):
    def test_reference_source_does_not_drift(self):
        a,b="abcdefghijk","ABCDEFGHIJK"
        files=[dict(asset=f"{i:032x}.wav",excerpt=f"{a if i<4 else b}/1/0/60") for i in range(10)]
        trained={f["asset"] for f in files[:4]}
        body=dict(materials=files)
        self.assertEqual(vm.reference(body,trained),(a,[x["asset"] for x in files[:4]]))
        body["referenceSource"]=b
        self.assertEqual(vm.reference(body,trained)[0],b)
        self.assertEqual(vm.reference(dict(materials=files[:2]),trained),(None,[]))

    def test_no_forced_recommendations(self):
        refs=[np.array([1.,0.]) for _ in range(4)]
        rows=[(dict(track=1,a=0,b=80),np.array([0.,1.])),
              (dict(track=1,a=80,b=99),refs[0])]
        self.assertFalse(vm.rank(refs,rows)["recommended"])
        result=vm.rank(refs,rows+[(dict(track=2,a=0,b=50),refs[0])])
        self.assertEqual(result["recommended"],1)
        self.assertEqual(result["rows"][0]["track"],2)

    def test_pitch_does_not_change_solo_leaps(self):
        f=np.repeat([440.,220.,440.,220.,440.],10)
        np.testing.assert_array_equal(stabilize(f,f,f),f)
        clean=np.repeat([220.,440.],50)
        np.testing.assert_array_equal(stabilize(clean,clean,clean/2),clean)

    def test_pitch_switches_between_two_harmonies(self):
        top=np.full(140,440.)
        mid=top.copy()
        mid[52:85:2]=220
        mid[110:]=0
        left,right=top.copy(),top/2
        left[110:]=right[110:]=0
        y=stabilize(mid,left,right)
        self.assertEqual(len(jumps(y)),0)
        np.testing.assert_array_equal(y,left)
