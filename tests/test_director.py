"""Fast regression checks for context, section identity and local model boundaries."""
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"studio"))
import director as d


class DirectorTests(unittest.TestCase):
    def setUp(self):
        lookup=patch.object(d.knowledge,"search",return_value=None)
        self.search=lookup.start()
        self.addCleanup(lookup.stop)
        self.song=dict(lyrics="[Verse]\n별 아래\n\n[Chorus]\n집으로\n\n[Verse]\n저 강을 건너\n\n[Chorus]\n집으로",
                       style="Korean pop",artist="서윤",locks=[1],directions=[],messages=[])

    def say(self,text):
        self.song["messages"].append(dict(role="user",text=text))

    def test_directing_intents_and_repeated_hook(self):
        for request,mode,focus in [
            ("가사는 그대로 두고 마지막 후렴에서 가성으로 시작해줘","vocal",4),
            ("첫 번째 후렴에 드럼을 넣어줘","arrange",2),
            ("두 번째 벌스의 코드 진행을 제안해줘","compose",3),
            ("지금까지 대화에서 곡의 방향과 전체 스타일을 정리해줘","summary",None),
        ]:
            self.say(request)
            actual,plan=d.intent(self.song,"")
            self.assertEqual((actual,plan.get("focus")),(mode,focus))
        self.say("후렴에 드럼을 넣고 가사를 다시 써줘")
        self.assertEqual(d.intent(self.song,"")[0],"sketch")

    def test_focused_direction_cannot_rewrite_lyrics_or_style(self):
        self.song["cues"]=[dict(start=9,part="Chorus",vocal="낮게",emotion="덤덤하게")]
        self.song["messages"].append(dict(role="user",task="vocal",focus=4,text="더 가까이"))
        with patch.object(d,"infer",side_effect=[dict(route="none"),dict(reply="가까이 불러봐요.",
                style="wrong",sections=[dict(number=4,vocal="나직이",lines="다른 말",arrangement="악기")])]) as infer:
            result=d.chat(self.song)
        self.assertEqual(result["noteEdits"],[dict(number=4,part="Chorus",start=9,field="vocal",before="낮게",after="나직이")])
        self.assertFalse(result["lyrics"] or result["style"] or result["changes"])
        self.assertEqual(self.song["cues"][0]["vocal"],"낮게")
        prompt,schema,_=infer.call_args.args
        self.assertIn("덤덤하게",prompt[1]["content"])
        self.assertNotIn("style",schema["properties"])
        self.assertEqual(schema["properties"]["sections"]["items"]["properties"]["number"]["enum"],[4])
        with self.assertRaises(ValueError):
            d.build(self.song,"vocal",dict(focus=4),-1,dict(reply="응",sections=[dict(number=2,vocal="낮게")]))

    def test_summary_without_lyrics_keeps_draft(self):
        self.song.update(lyrics="",locks=[],brief="겨울")
        self.say("지금까지 대화에서 곡 노트 정리해줘")
        with patch.object(d,"infer",side_effect=[dict(route="none"),
            dict(reply="겨울을 배경으로 제안할게요.",brief="겨울 창가",style="Korean jazz, Rhodes")]):
            answer=d.chat(self.song)
        self.assertEqual([c["field"] for c in answer["noteEdits"]],["brief","style"])
        self.assertEqual(self.song["brief"],"겨울")
        self.assertEqual(self.song["style"],"Korean pop")
        self.assertEqual(answer["changes"],[])

    def test_chat_model_is_local_and_request_scoped(self):
        self.say("소감은?")
        with self.assertRaises(ValueError):
            d.chat(self.song,model="external:cloud")
        with patch.object(d,"infer",return_value=dict(reply="좋아요")) as model:
            d.chat(self.song,model="qwen3:8b")
            self.assertEqual(model.call_args.args[2],"qwen3:8b")
            d.chat(self.song)
            self.assertEqual(model.call_args.args[2],"gemma4:12b")

    def test_chorus_only(self):
        self.say("여기서 새 후렴 가사만 써줘.")
        with patch.object(d,"infer",return_value=dict(reply="새 후렴",lines="젖은 두 손\n마주 잡자",cue="나직이")) as model:
            ans=d.chat(self.song)
        self.assertEqual([c["part"] for c in ans["changes"]],["Chorus"])
        self.assertNotIn("sections",model.call_args.args[1]["properties"])
        self.assertTrue(ans["lyrics"].startswith("[Chorus]"))

    def test_music_questions_do_not_trigger_writing_from_empty_score(self):
        self.song["lyrics"]=""
        for q in ("리듬은 못 바꿔.", "신스는 어떻게 만들어?", "여기 가사를 어떻게 붙여?", "보이싱만 바꿔도 돼?"):
            self.say(q)
            self.assertIn(d.intent(self.song,"")[0],("auto","advice"))
        self.say("리듬은 못 바꿔. 가사만 고쳐 줘")
        self.assertEqual(d.intent(self.song,"")[0],"sketch")

    def test_references_do_not_edit_song(self):
        self.say("마스터링이 뭐야?")
        self.search.return_value=dict(page=71,excerpt="Stereo mix",title="Book")
        with patch.object(d,"infer",side_effect=[dict(route="production"),dict(reply="설명",sections=[],style=""),
            dict(principle="완성된 믹스를 다뤄요.",idea="곡별 음량을 비교해 보세요.")]) as model:
            ans=d.chat(self.song)
        self.assertEqual(ans["changes"],[])
        self.assertEqual(ans["production"]["source"]["page"],71)
        self.assertIn("Stereo mix",model.call_args_list[1].args[0][-1]["content"])

    def test_optional_note_failure_keeps_answer(self):
        self.say("보컬은 어때?")
        self.search.return_value=dict(page=19,excerpt="Vocal",title="Book")
        with patch.object(d,"infer",side_effect=[dict(route="production"),dict(reply="작게",sections=[],style=""),TimeoutError()]):
            ans=d.chat(self.song)
        self.assertEqual(ans["reply"],"작게")
        self.assertEqual(ans["production"]["source"]["page"],19)
        self.assertFalse(ans["production"]["idea"])

    def test_advice_retries_without_adding_a_song_section(self):
        self.say("후렴 보컬 더블링을 어떻게 녹음해야 해?")
        self.search.return_value=dict(book="weekhout",page=16,title="Music Production",excerpt="DOUBLE-TRACKING Example.")
        with patch.object(d,"infer",side_effect=[dict(route="production"),dict(reply="재演唱"),dict(reply="같은 구절을 한 번 더 불러요.")]) as model:
            ans=d.chat(self.song)
        self.assertEqual(model.call_count,3)
        self.assertEqual(ans["mode"],"advice")
        self.assertEqual(ans["changes"],[])
        self.assertEqual(ans["production"]["source"]["book"],"weekhout")
        self.assertNotIn("plan",ans)
        with self.assertRaises(ValueError):
            d.check_advice("보컬을 250Hz에서 깎으세요.")
        self.say("곡이 심심한데 뭐부터 바꿔야 할까?")
        self.assertEqual(d.intent(self.song,"")[0],"advice")
        self.say("가사를 바꿔줘")
        self.assertEqual(d.intent(self.song,"")[0],"sketch")

    def test_editorial_note_survives_malformed_suggestion(self):
        self.say("곡을 어떻게 전개할까?")
        source=dict(page=11,excerpt="Contrast: contrast",title="Book")
        self.search.return_value=source
        with patch.object(d,"infer",side_effect=[dict(route="production"),dict(reply="제안",brief="비가 그치면 어때요?"),dict(idea="카outer")]):
            ans=d.chat(self.song)
        self.assertEqual(ans["production"]["idea"],"")
        self.assertEqual(ans["production"]["principle"],d.knowledge.summary(source))
        self.assertEqual(d.korean_parts("Pre-Chorus부터 Chorus까지"),"프리코러스부터 후렴까지")

    def test_candidates_only_explicit_corrections(self):
        from candidates import selected
        self.say("보컬 디렉")
        fb=dict(better="두 번째는 작게")
        self.song["messages"].append(dict(role="assistant",text="AI output",feedback=fb,
            production=dict(source=dict(excerpt="not for training"))))
        self.assertFalse(list(selected(self.song)))
        fb["candidate"]=True
        examples=list(selected(self.song))
        self.assertEqual(len(examples),1)
        self.assertNotIn("AI output",str(examples))
        self.assertNotIn("not for training",str(examples))
        self.assertEqual(examples[0]["messages"][1]["content"],fb["better"])
        self.song["title"]="Momentom"
        self.assertFalse(list(selected(self.song)))

    def test_approval_inserts_only_one_new_section(self):
        self.say("구성이 너무 반복되는 것 같은데 다른 방법 없을까?")
        with patch.object(d,"infer",return_value=dict(reply="의견",brief="마지막 후렴 직전 악기를 줄여 주세요.")):
            ans=d.chat(self.song)
        self.assertEqual(ans["plan"]["part"],"Bridge")
        self.assertEqual(ans["changes"],[])
        self.song["messages"].append(dict(ans,role="assistant",base=self.song["lyrics"],text=ans["reply"]))
        self.say("좋아, 그렇게 해줘")
        with patch.object(d,"infer",return_value=dict(reply="새 장면이에요.",lines="발끝이 차네\n강물은 따뜻해",cue="여리게")):
            insert=d.chat(self.song)["changes"][0]
        self.assertEqual((insert["start"],insert["end"]),(9,9))
        self.song["lyrics"]+="\n다른 가사"
        with patch.object(d,"infer") as gen:
            self.assertEqual(d.chat(self.song)["mode"],"stale")
            gen.assert_not_called()

    def test_relabel_is_blocked(self):
        self.say("브리지 추가해줘")
        with patch.object(d,"infer",return_value=dict(reply="제안",lines="집으로",cue="쉬기")) as mock:
            ans=d.chat(self.song)
        self.assertEqual(mock.call_count,3)
        self.assertFalse(ans["changes"])

    def test_repeated_line_uses_index_and_locks(self):
        self.say("이 행 수정")
        with patch.object(d,"infer",return_value=dict(reply="제안",line="내게로")):
            ans=d.chat(self.song,"집으로",10)
            self.assertEqual(ans["changes"][0]["start"],10)
            with self.assertRaises(ValueError):
                d.chat(self.song,"별 아래",1)

    def test_original_and_rejected_ideas_are_separate(self):
        self.song["messages"].append(dict(role="assistant",text="아이디어",lyrics="[Verse]\n노란 구두",decision="넘긴 제안"))
        self.say("전개를 바꿔줘")
        c=d.context(self.song,"",d.section_map(self.song["lyrics"]))
        self.assertIn("노란 구두",c["이전대화"][-1]["lyrics"])
        self.assertNotIn("노란 구두",c["현재원고"])
        self.assertEqual(c["잠금"],["별 아래"])

    def test_repair_only_the_repeated_hook(self):
        self.say("새로운 가사 구성")
        take={"Verse":{"lines":"밤이 깊네"},"Chorus":{"lines":"저 강을 건너"}}
        with patch.object(d,"infer",return_value={"Chorus":"같이 갈래"}) as generate:
            d.repair_repeats(self.song,{"order":list(take)},take)
            self.assertEqual(set(generate.call_args.args[1]["properties"]),{"Chorus"})
        self.assertEqual(take["Verse"]["lines"],"밤이 깊네")
        self.assertEqual(take["Chorus"]["lines"],"같이 갈래")

    def test_breath_keeps_words(self):
        text="어디까지 걸어야 우리 집이 나올까"
        self.assertIn("\n",d.breathe(text))
        self.assertEqual(text.split(),d.breathe(text).split())


if __name__=="__main__":
    unittest.main()
