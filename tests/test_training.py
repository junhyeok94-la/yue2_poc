"""Validate training contracts locally without downloading PDFs or starting a model."""
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"studio"))
from training import build_dataset as corpus


class TrainingTests(unittest.TestCase):
    def test_every_target_matches_the_current_prompt_contract(self):
        records=[]
        owners={}
        for name in corpus.FILES:
            for n,row in corpus.rows(name):
                split,page=row[:2]
                self.assertEqual(owners.setdefault(page,split),split)
                for record,meta in corpus.sample(name,row,{},None):
                    self.assertEqual([m["role"] for m in record["messages"]],["system","user","assistant"])
                    self.assertTrue(json.loads(record["messages"][-1]["content"])["reply"])
                    records.append((split,meta["task"]))
        self.assertEqual(len(records),120)
        for partition in corpus.PARTITIONS:
            self.assertEqual({mode for split,mode in records if split==partition},
                             {"line","structure","insert","sketch","auto","advice"})

    def test_schema_bounds(self):
        with self.assertRaises(ValueError):
            corpus.check({"reply":"ok","style":"bad"},corpus.d.obj(reply=corpus.d.STR))
        with self.assertRaises(ValueError):
            corpus.check("other",corpus.d.PART)


if __name__=="__main__":
    unittest.main()
