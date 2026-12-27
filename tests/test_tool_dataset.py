import json
from collections import Counter,defaultdict
from pathlib import Path
import sys
import unittest
from tempfile import TemporaryDirectory
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"studio"))
from training import build_tools_v2 as v2


class ToolDatasetTests(unittest.TestCase):
    def test_runtime_prompts_and_partitions(self):
        with TemporaryDirectory() as d,patch.object(v2,"OUT",Path(d)):
            rows=v2.build()
            seen=set()
            groups={}
            contrasts=defaultdict(set)
            for split in v2.SPLITS:
                items=v2.read(Path(d)/(split+".jsonl"))
                cases=[r for r in rows if r["split"]==split]
                self.assertEqual(len(items),len(cases))
                self.assertEqual(Counter(r["route"] for r in cases),
                                 {k:(56 if split=="train" else 8) for k in v2.tools.ROUTES})
                for item,case in zip(items,cases):
                    msgs=item["messages"]
                    self.assertEqual([r["role"] for r in msgs],["system","user","assistant"])
                    state=json.loads(msgs[1]["content"])
                    self.assertEqual(msgs[:2],v2.tools.planning_prompt(state,case["task"]))
                    self.assertEqual(json.loads(msgs[-1]["content"]),dict(route=case["route"]))
                    self.assertEqual(case["calls"],list(v2.tools.ROUTES[case["route"]]))
                    self.assertEqual(set(state),{"요청","선택행","작업","곡메모"})
                    self.assertNotIn("http",msgs[1]["content"])
                    self.assertNotIn("서윤",msgs[1]["content"])
                    self.assertNotIn(state["요청"],seen)
                    seen.add(state["요청"])
                    self.assertEqual(groups.setdefault(case["scene"],split),split)
                    if split=="train" and state["선택행"]:
                        contrasts[(state["선택행"],state["곡메모"])].add(case["route"])
            self.assertGreaterEqual(sum(len(c)==4 for c in contrasts.values()),8)
