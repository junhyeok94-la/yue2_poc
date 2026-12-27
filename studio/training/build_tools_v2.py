"""Rebuild the route-only Gemma SFT set. Only --replay calls local Ollama."""
import argparse
from collections import Counter
from pathlib import Path
import hashlib,json,random,sys,zipfile
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
import music_tools as tools
import knowledge as books
import lyric_library as lyrics

BASE=HERE.parents[1]/"outputs/training"
OUT=BASE/"music-tools-v2"
ROUTES={"N":"none","L":"lyrics","P":"production","B":"both"}
SPLITS=("train","validation","test")
PREVIOUS={"L":[1,4,8,11,13,17,20,25,28,37,40,48,51,57,65,77,79,80,83,84,85,87,88,89,91,92,95,96,97,99,109,111],"P":[2,6,7,15,19,22,23,27,31,34,35,39,43,45,49,55,59,61,63,71,72,75,82,100],"N":[5,12,18,26,29,33,38,41,46,50,52,53,54,58,60,62,67,68,69,74,78,81,86,90,93,98,102,103,104,105,106,107]}
# Summaries of the existing invented sessions, excluding assistant drafts and book extracts.
BRIEFS={
"한 바퀴만 더":"현관 앞에서 조금 더 같이 걷고 싶은 두 사람. 툭 따따 툭.",
"퇴근길":"퇴근길에 개찰구 소리가 난다.",
"안 읽은 밤":"상대의 메시지에 신경 안 쓰는 척.",
"정전":"한여름에 갑자기 불이 나간 아파트.",
"냉장고 불":"혼자 사는 집에서 흥얼거리다 불을 켰다.",
"새벽 배송":"두 악기로만 새벽 도로를 그리는 중.",
"나란히":"두 가수가 한 우산을 쓰고 걷는다.",
"잔돈":"동전이 도는 소리로 시작한다.",
"발끝":"춤추기 직전. 둘이 대화를 나눈다.",
"다 식었다":"웃으며 헤어지는 두 사람.",
"두 번째 계단":"두 번째 후렴에서 힘이 빠진다. 악기 전개를 고민 중.",
"창문 닫아":"들키지 않으려고 창문을 닫는 장면.",
"좋은 일":"사라진 사람을 끝까지 언급하지 않는다.",
"빛바랜 청바지":"오래된 테이프처럼 따뜻한 음색.",
"옆자리":"한 사람의 목소리로 폭을 넓히고 싶다.",
"눈치":"구두 소리를 리듬으로 쓴다.",
"먼저 가":"한 명이 떠나고 한 명이 남는다.",
"파도 말고":"바다에서 따 온 소리로 시작.",
"종이비행기":"도 미 솔 미를 부르며 구상 중.",
"다행이다":"잘 지내는 전 연인을 보니 서운하기도 하다.",
"옷핀":"졸업식에 겁먹은 친구 둘.",
"정숙":"도서관에서 끝나는 관계.",
"전입신고":"독립했는데 아직 임시로 사는 것 같다.",
"안 찍힌 여름":"사진 속 수영장에 한 사람만 없다.",
"졌다":"먼저 좋아한다고 한 사람이 지는 게임."}

def dump(path,obj):
    path.write_text(json.dumps(obj,ensure_ascii=False,indent=2)+"\n","utf8")

def lines(path,items):
    path.write_text("".join(json.dumps(r,ensure_ascii=False)+"\n" for r in items),"utf8")

def read(path):
    return list(map(json.loads,path.read_text("utf8").splitlines()))

def fingerprint():
    h=hashlib.sha256()
    for name in (*SPLITS,"cases"):
        h.update((OUT/(name+".jsonl")).read_bytes())
    return h.hexdigest()

def examples():
    old={r["line"]:r for r in read(BASE/"music-director-v3/sources.jsonl") if r["split"]=="train"}
    chosen={n:c for c,nums in PREVIOUS.items() for n in nums}
    assert len(chosen)==88
    for n,c in chosen.items():
        r=old[n]
        name=r.get("title") or f"단독 연습 {n}"
        memo=BRIEFS.get(name,"") if r.get("turn",1)>1 else ""
        yield "train",name,c,r["request"],memo,r.get("selected",""),r["task"],"","",f"v3/train/{n}"
    for n,row in enumerate((HERE/"tool_cases.psv").read_text("utf8").splitlines(),1):
        if not row.strip():continue
        if row.startswith("["):
            split=row[1:-1]
            assert split in SPLITS
            continue
        if row.startswith("@"):
            name,memo=row[1:].split("|")
            line=""
            continue
        if row.startswith(">"):
            line=row[1:]
            continue
        prompt_note="" if row.startswith("~") else memo
        c,q,song,topic,selected=(row.lstrip("~")+"||||").split("|")[:5]
        selected=selected or line
        yield split,name,c,q,prompt_note,selected,"line" if selected else "auto",song,topic,f"tool_cases.psv/{n}"

def build():
    OUT.mkdir(exist_ok=True,parents=True)
    corpus=books.library()
    assert {r["id"] for r in corpus}==set(books.BOOKS)
    pages={book:set(map(int,db["pages"])) for book,db in books.indexes()}
    available={lyrics.norm(r["song"].split("(")[0]) for r in lyrics.studies().values()}
    seen=set()
    grouped={}
    all_rows=[]
    counts={}
    cases=list(examples())
    for split in SPLITS:
        pack=[]
        for s,scene,c,q,memo,target,mode,song,topic,origin in cases:
            if s!=split:continue
            identity=lyrics.norm(q)
            assert identity not in seen and identity, q
            seen.add(identity)
            for key in ("scene/"+scene,"song/"+lyrics.norm(song) if song else "", "note/"+memo if memo else ""):
                if key:assert grouped.setdefault(key,s)==s,key
            route=ROUTES[c]
            assert not song or c in "LB"
            assert not topic or c in "PB"
            if song:assert (lyrics.norm(song) in available)!=song.startswith("!"),song
            if topic:
                book,span=topic.split(":")
                limits=list(map(int,span.split("-")))
                assert {limits[0],limits[-1]}<=pages[book],topic
            data=dict(요청=q,곡메모=memo,선택행=target)
            prompt=tools.planning_prompt(data,mode)
            prompt.append(dict(role="assistant",content=json.dumps({"route":route})))
            pack.append((dict(messages=prompt),dict(scene=scene,origin=origin,split=s,task=mode,
                        request=q,note=memo,selected=target,route=route,calls=list(tools.ROUTES[route]),
                        song=song,topic=topic)))
        random.Random(124).shuffle(pack)
        counts[split]=dict(Counter(x["route"] for _,x in pack))
        assert counts[split]=={r:(56 if split=="train" else 8) for r in ROUTES.values()},counts
        lines(OUT/(split+".jsonl"),[x for x,_ in pack])
        all_rows.extend(dict(r,id=split+"-%03d"%i) for i,(_,r) in enumerate(pack,1))
    lines(OUT/"cases.jsonl",all_rows)
    dump(OUT/"manifest.json",dict(model="gemma4:12b",schema=tools.SCHEMA,tools=tools.ROUTES,
          splits=counts,studies=len(lyrics.studies()),books=corpus,embedding=books.MODEL))
    print(counts,flush=True)
    return all_rows

def replay(rows):
    import director
    results=[]
    for row in rows:
        if row["split"]=="train":continue
        data=dict(요청=row["request"],곡메모=row["note"],선택행=row["selected"])
        prompt=tools.planning_prompt(data,row["task"])
        # Measure the unadapted model on every row, including decisions bypassed in the app.
        answer=director.infer(prompt,tools.SCHEMA,"gemma4:12b")
        assert answer.get("route") in tools.ROUTES
        decision,planner=tools.decide(data,row["task"],lambda *_:answer)
        results.append(dict(id=row["id"],expected=row["route"],model=answer["route"],app=decision,planner=planner))
        if len(results)%8==0:
            print("baseline",len(results),flush=True)
            lines(OUT/"baseline.jsonl",results)
    (OUT/"baseline.sha256").write_text(fingerprint(),"ascii")
    for split in ("validation","test"):
        batch=[r for r in results if r["id"].startswith(split+"-")]
        print(split,{k:sum(r[k]==r["expected"] for r in batch) for k in ("model","app")})

def lookup(rows):
    """Run the two read-only tools with the labelled route, independent of planner accuracy."""
    results=[]
    for r in rows:
        q=r["request"]
        evidence=dict(id=r["id"],songs=[],book=None)
        if "search_lyrics" in r["calls"]:
            hits=lyrics.search(q,r["note"])
            evidence["songs"]=[{k:x[k] for k in ("artist","song","lyricUrl")} for x in hits]
            if r["song"]:
                evidence["songOK"]=not hits if r["song"].startswith("!") else any(
                    lyrics.norm(x["song"].split("(")[0])==lyrics.norm(r["song"]) for x in hits)
        if "search_production" in r["calls"]:
            hit=books.search(q,semantic=True)
            evidence["book"]={k:hit[k] for k in ("book","page","chapter")} if hit else None
            if r["topic"]:
                key,span=r["topic"].split(":")
                ns=list(map(int,span.split("-")))
                evidence["pageOK"]=bool(hit and hit["book"]==key and ns[0]<=hit["page"]<=ns[-1])
        results.append(evidence)
        if len(results)%64==0:print("tools",len(results),flush=True)
    if not any(r["book"] for r in results):
        raise RuntimeError("Check bge-m3 and the five local indexes.")
    lines(OUT/"lookups.jsonl",results)
    (OUT/"lookups.sha256").write_text(fingerprint(),"ascii")
    for field in ("songOK","pageOK"):
        print(field,sum(r.get(field,False) for r in results),"/",sum(field in r for r in results))

def package(rows):
    version=fingerprint()
    for k in ("baseline","lookups"):
        if (OUT/(k+".sha256")).read_text("ascii")!=version:
            raise ValueError("학습 자료가 변경됐어요. --replay --lookup으로 다시 측정하세요.")
    baseline={r["id"]:r for r in read(OUT/"baseline.jsonl")}
    results={r["id"]:r for r in read(OUT/"lookups.jsonl")}
    assert set(baseline)=={r["id"] for r in rows if r["split"]!="train"}
    assert set(results)=={r["id"] for r in rows}
    examples=[r["messages"] for split in SPLITS for r in read(OUT/(split+".jsonl"))]
    assert len(examples)==len(rows)
    view=[]
    for row,messages in zip(rows,examples):
        assert json.loads(messages[1]["content"])["요청"]==row["request"]
        assert json.loads(messages[2]["content"])=={"route":row["route"]}
        key=row["id"]
        view.append(dict(row,base=baseline.get(key),result=results[key],tail=messages[1:]))
    test=[r for r in baseline.values() if r["id"].startswith("test-")]
    correct=lambda k:sum(r[k]==r["expected"] for r in test)
    stats=(f"학습 224건　·　검증 32건　·　평가 32건　/　평가 정답 수　Gemma 단독 {correct('model')}/32　작업실 {correct('app')}/32")
    payload=dict(rows=view,stats=stats,system=tools.SYSTEM,version=version,
                 books={k:b[1] for k,b in books.BOOKS.items()})
    html=(HERE/"tool_review.html").read_text("utf8").replace("__TOOL_REVIEW__",json.dumps(payload,ensure_ascii=False).replace("<",r"\u003c"))
    (OUT/"review.html").write_text(html,"utf8")
    (OUT/"README.md").write_bytes((HERE/"TOOLS_V2.md").read_bytes())
    with zipfile.ZipFile(OUT/"music-tools-v2.zip","w",zipfile.ZIP_DEFLATED) as z:
        for name in [*(s+".jsonl" for s in SPLITS),"README.md","review.html","cases.jsonl","manifest.json",
                     "baseline.jsonl","lookups.jsonl","baseline.sha256","lookups.sha256"]:
            z.write(OUT/name,name)
    print(stats)

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--replay",action="store_true")
    parser.add_argument("--lookup",action="store_true")
    parser.add_argument("--package",action="store_true")
    args=parser.parse_args()
    rows=build()
    if args.replay:replay(rows)
    if args.lookup:lookup(rows)
    if args.package:package(rows)
