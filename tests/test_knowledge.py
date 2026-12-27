"""Exercise multi-book retrieval without a live Ollama or private PDFs."""
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"studio"))
import knowledge as k


class LibraryTests(unittest.TestCase):
    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home=Path(tmp.name)
        location=patch.object(k,"INDEX",self.home/"berklee.npz")
        location.start()
        self.addCleanup(location.stop)
        embed=patch.object(k,"embed",return_value=np.array([[1.,0.]]))
        self.embed=embed.start()
        self.addCleanup(embed.stop)

    def book(self,key,page,score,legacy=False):
        headings={} if legacy else {"sections":["chapter"]}
        np.savez(self.home/(key+".npz"),model=k.MODEL,pages=[page],texts=[key],
                 vectors=[[score,(1-score**2)**.5]],**headings)

    def test_page_bonus_belongs_to_one_book_and_old_index_still_works(self):
        self.book("berklee",16,.66,True)
        self.book("weekhout",16,.62)
        self.assertEqual(len(k.library()),2)
        ref=k.search("후렴 보컬 더블링은?")
        self.assertEqual((ref["book"],ref["chapter"]),("weekhout","chapter"))
        self.embed.assert_called_once()
        self.assertEqual(k.search("같은 구성이잖아")["book"],"berklee")

    def test_low_confidence_and_non_music(self):
        self.book("making",200,.30)
        self.assertIsNone(k.search("고마워"))
        self.embed.assert_not_called()
        self.assertIsNone(k.search("가사 강세를 어떻게 맞춰?"))

    def test_missing_original_and_separate_topics(self):
        self.book("making",159,.61)
        self.book("electronic",80,.61)
        self.assertEqual(k.search("킥과 베이스가 겹쳐. 리듬으로 풀까?")["page"],159)
        self.assertEqual(k.search("킥과 베이스가 겹쳐. EQ로 풀까?")["page"],80)
        self.embed.side_effect=TimeoutError()
        self.assertIsNone(k.search("킥과 베이스가 겹쳐"))
