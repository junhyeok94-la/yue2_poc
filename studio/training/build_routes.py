"""Route-only supervision. No assistant drafts, excerpts, song snippets or private chat."""
from pathlib import Path
import json,sys
from collections import Counter
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import music_tools as tools
from lyric_library import HERE

BASE=HERE.parents[1]/"outputs/training"
OUT=BASE/"music-tools-v1"
# Hand-labelled decisions by v3 split and conversational turn. Unlisted = local edit/continuation.
LABELS={
 "train":{
  "lyrics":{1,4,8,11,13,17,20,25,28,32,40,47,48,51,57,64,65,76,77,79,80,83,84,85,87,88,89,91,92,95,96,97,99,101,108,109,110,112,120},
  "production":{2,6,7,14,15,16,19,22,23,24,27,31,34,35,39,43,44,45,49,55,56,59,61,63,70,71,72,75,82,100,113,115,117},
  "both":{3,21,36,37,73,111,119}},
 "validation":{"lyrics":{1,3,7,8,12},"production":{4,9,14},"both":{13}},
 "test":{"lyrics":{1,8,9,12,13},"production":{4,5,6,14},"both":set()}
}
EXTRA={
 "train":[
 ("both","내가 적은 네 음에 붙일 가사랑 한국어 강세를 같이 제안해줘."),
 ("both","불안한 졸업식 후렴을 쓰고 어떤 악기를 빼면 말이 잘 들릴지도 교재에서 찾아줘."),
 ("both","같은 단어가 두 번 다르게 들리는 훅이랑 두 번째에 바뀔 리듬을 제안해줘."),
 ("both","재즈로 한 장면을 써줘. 노랫말 사이에 기타가 받는 편곡도 같이."),
 ("none","자료 검색 없이 지금 적어 둔 구절의 띄어쓰기만 봐 줘."),
 ("none","반주는 그대로 두자. 제목 후보 중에 두 번째가 좋아."),
 ("lyrics","포크 후보작 중 전화 한 통으로 이야기를 끌고 가는 레퍼런스가 있을까?"),
 ("production","교재에서 보컬이 반주에 묻힐 때 대처법을 찾아줘.")],
 "validation":[("both","엇박에 걸리는 고백 한 줄이랑 베이스 진입을 함께 잡아줘.")],
 "test":[("both","새벽 버스 얘기로 랩 가사를 쓰고 어디에 쉼을 둘지 리듬도 잡아줘."),
         ("lyrics","록 수상곡을 참고해서 한 사람의 일상으로 세대 얘기를 해보자."),
         ("none","방금 그 줄, 검색 없이 존댓말로만 바꿔.")]}
def build():
    OUT.mkdir(parents=True,exist_ok=True)
    seen=set()
    for split,labels in LABELS.items():
        def example(q,mode,route,target=""):
            data={"요청":q,"선택행":target}
            assert q not in seen and route in tools.ROUTES
            seen.add(q)
            messages=tools.planning_prompt(data,mode)
            messages.append(dict(role="assistant",content=json.dumps(dict(route=route))))
            return json.dumps(dict(messages=messages),ensure_ascii=False)
        cases=[]
        totals=Counter()
        for line in (BASE/"music-director-v3/sources.jsonl").read_text("utf8").splitlines():
            r=json.loads(line)
            if r["split"]!=split:
                continue
            choices=[k for k,v in labels.items() if r["line"] in v]
            assert len(choices)<=1 and r["line"]==len(cases)+1
            route=choices[0] if choices else "none"
            cases.append(example(r["request"],r["task"],route,r.get("selected","")))
            totals[route]+=1
        assert len(cases)==(120 if split=="train" else 15)
        for route,q in EXTRA[split]:
            cases.append(example(q,"auto",route))
            totals[route]+=1
        print(split,totals)
        (OUT/(split+".jsonl")).write_text("\n".join(cases)+"\n","utf8")
if __name__=="__main__":
    build()
