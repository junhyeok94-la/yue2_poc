import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"studio"))
import director as d
import music_tools as mt
from lyric_library.build import payload
from lyric_library.analyze import evidence, location


class ToolTests(unittest.TestCase):
    def test_lyrics_only_and_separate_original(self):
        studies=mt.lyric_library.studies()
        self.assertGreater(len(studies),43)
        self.assertEqual(sum(r["analysis"]=="editorial" for r in studies.values()),43)
        for r in studies.values():
            self.assertTrue(r['effect'] and r['reading'] and r['method'] and r['location'])
            self.assertTrue(mt.lyric_library.SOURCE.fullmatch(r["lyricUrl"]))
            self.assertFalse({"body","plainLyrics","syncedLyrics","lyrics"} & set(r))
        ref,=mt.lyric_library.search("태연 INVU 작사")
        self.assertIsNone(ref["win"])
        mix,=mt.lyric_library.search("INVU Moon Kyoo Remix")
        self.assertEqual(mix["song"],"INVU (Moon Kyoo Remix)")
        self.assertNotEqual(mix["lyricUrl"],ref["lyricUrl"])
        self.assertFalse(mt.lyric_library.search("연영석 윤식이 나간다 이별 가사 분석"))
        refs=mt.lyric_library.search("한로로 〈ㅈㅣㅂ〉 가사 분석")
        self.assertEqual(len(refs),1)
        self.assertIn("지울",refs[0]["reading"])
        prompt=[{"content":""},{"content":""}]
        mt.ground(prompt,{"calls":[dict(name="search_lyrics",hits=1)]},refs,"가사 분석")
        self.assertIn(refs[0]["effect"],str(prompt))
        self.assertNotIn(studies["한로로-ㅈㅣㅂ"]["demo"],str(prompt))

    def test_extended_studies(self):
        lib=mt.lyric_library
        p=payload()
        by_id=lib.studies()
        done=[lib.work_id(r) for r in p["studies"] if r["year"]]
        pending={r["work"] for r in p["pending"]}
        self.assertEqual(len(done),len(set(done)))
        self.assertTrue(set(done).isdisjoint(pending))
        self.assertEqual(set(done)|pending,{r["work"] for r in p["rows"]})
        for row in p["rows"]:
            if row["work"] not in pending:
                self.assertEqual(lib.work_id(by_id[row["studyKey"]]),row["work"])
        for r in p["pending"]:
            self.assertTrue(r["reason"])
            self.assertNotIn(r["key"],by_id)
        self.assertFalse(lib.search("250 〈뱅버스〉 가사 분석"))
        self.assertEqual(lib.search("우희준 넓은 집 가사 분석")[0]["song"],"넓은 집")
        self.assertEqual(lib.search("윤하 〈비밀번호 486〉 가사 분석")[0]["song"],"비밀번호 486")
        self.assertEqual(lib.search("태연 INVU")[0]["song"],"INVU")
        self.assertFalse(lib.search("없는 가수의 〈없는 곡 제목〉 분석"))
        self.assertFalse(lib.SOURCE.fullmatch("https://music.bugs.co.kr.evil.example/track/45"))
        self.assertFalse(lib.SOURCE.fullmatch("https://lrclib.net/api/get/1?bad=1"))

    def test_measured_text(self):
        text="초록 유리 바닥에서 걷는 작은 동물 " * 3
        self.assertIn("초록　1 → 1 → 1회",evidence(text))
        self.assertIn("4개짜리 동일 표현 3회",location({"body":text}))
        self.assertEqual(evidence("아주 짧은 구절"),"")

    def test_archive(self):
        items=payload()["rows"]
        self.assertEqual(len(items),848)
        self.assertEqual(sum(r["win"] for r in items),168)
        self.assertEqual(sum("method" in r for r in items),44)
        self.assertEqual(len({r["work"] for r in items}),740)
        self.assertEqual(len({r["genre"] for r in items}),13)
        self.assertEqual([r["song"] for r in items if r["year"]==2010 and r["genre"]=="종합" and r["win"]],["Gee"])
        self.assertTrue(all(r["url"].startswith(mt.lyric_library.BASE) for r in items))

    def test_mixed(self):
        data={"요청":"한로로 ㅈㅣㅂ 참고해서 후렴 가사와 드럼 편곡을 같이 써줘"}
        with patch.object(mt.knowledge,"search",return_value={"page":16}) as search:
            trace,refs,source=mt.use(data,"sketch",lambda *args:{"route":"both"})
        search.assert_called_once()
        self.assertEqual(len(refs),1)
        self.assertEqual(refs[0]["song"],"ㅈㅣㅂ")
        self.assertEqual(source["page"],16)
        self.assertEqual(trace["planner"],"model")
        messages=[{"content":""},{"content":""}]
        mt.ground(messages,trace,refs,data["요청"])
        self.assertNotIn("한로로",str(messages))
        self.assertNotIn("병문안",str(messages))
        self.assertIn(refs[0]["method"],str(messages))
        doc={"messages":[{"role":"user","text":data["요청"]}],"lyrics":""}
        self.assertEqual(d.intent(doc,"")[1]["only"],"Chorus")

    def test_empty_and_invalid(self):
        self.assertEqual(mt.lyric_library.search(""),[])
        with patch.object(mt.knowledge,"search",side_effect=AssertionError):
            with patch.object(mt.lyric_library,"search",side_effect=AssertionError):
                for q in ("검색 없이 후렴 가사 써줘","방금 그 줄만 짧게 줄여줘"):
                    self.assertFalse(mt.use({"요청":q},"auto")[0]["calls"])
        self.assertEqual(mt.decide({"요청":"음반 자료 검색"},"auto",lambda *args:{"route":"exec"}),("none","rule"))

    def test_model_first(self):
        for q,mode,choice in [
            ("드럼 얘기가 아니야. '드럼'을 '북'으로 바꾸기만 해.","auto","none"),
            ("후렴 가사 써 줘.","sketch","both"),
            ("리듬 분석해 줘.","line","production"),
            ("마지막 줄만 짧게. 가사 이미지도 찾아줘.","insert","lyrics"),
            ("응","auto","none"),
        ]:
            seen=[]
            def infer(prompt,schema,model):
                seen.append((prompt,schema,model))
                return {"route":choice}
            data={"요청":q}
            self.assertEqual(mt.decide(data,mode,infer,"gemma4:12b"),(choice,"model"))
            self.assertEqual(seen,[(mt.planning_prompt(data,mode),mt.SCHEMA,"gemma4:12b")])

    def test_optout_and_failure(self):
        for q in ["검색 없이 짧게 써 줘","검색은 하지 마","도구 쓰지 마"]:
            self.assertEqual(mt.decide({"요청":q},"auto",lambda *_:self.fail("optout")),("none","optout"))
        def timeout(*_):
            raise TimeoutError()
        for planner in (timeout,lambda *_:{"route":"both","extra":"bad"},lambda *_:{"route":[]},lambda *_:None):
            self.assertEqual(mt.decide({"요청":"가사 써줘"},"sketch",planner),("lyrics","rule"))

    def test_fallback(self):
        trace,refs,source=mt.use({"요청":"첫사랑 사진을 추억하는 가사 써줘"},"sketch")
        self.assertTrue(refs)
        self.assertEqual(trace["route"],"lyrics")
        self.assertFalse(source)
        self.assertTrue(all("demo" not in r for r in refs))

    def test_tool_prompt(self):
        p=mt.planning_prompt({"요청":"말맛","가수":"가수이름","현재원고":"비공개 원고"},"auto")
        self.assertNotIn("비공개",str(p))
        self.assertNotIn("가수이름",str(p))
        self.assertEqual(json.loads(p[1]["content"])["작업"],"auto")
