"""Read-only local index. Text supplied to the singer is separated from bibliographic metadata."""
from functools import lru_cache
from pathlib import Path
from urllib.parse import quote
import json
import re

HERE=Path(__file__).resolve().parent
BASE="https://koreanmusicawards.com/project/"
EXERCISES={
    "비유":"뜻을 직접 말하는 문장 하나를 사물의 움직임으로 치환한다.",
    "대비":"앞줄과 끝줄에 같은 낱말을 두고 그 사이 일어난 사건으로 뜻을 바꾼다.",
    "화자":"같은 장면에서 누구의 눈으로 보는지 정하고 그 사람이 알 수 있는 것만 쓴다.",
    "말맛":"소리 내어 읽으며 강세가 붙는 두 단어의 자리를 마디마다 맞춰 본다.",
    "장면":"카메라에 담기는 물건 하나와 손동작 하나로 시작한다.",
    "이야기":"첫 장면에 둔 물건 하나를 마지막에 다시 꺼내고, 달라진 점 하나로 시간을 보여준다.",
    "반복":"제목을 두 번 부르되 두 번째에만 누구에게 하는 말인지 밝힌다.",
    "시간":"지금 들리는 소리 하나로 지나간 장면을 불러낸다.",
    "관계":"같은 말에 두 사람이 전혀 다르게 답하도록 한 줄씩 교대한다.",
    "위로":"추상적인 격려를 지우고 곁에 있는 사람이 해 줄 수 있는 행동 하나를 쓴다.",
    "사회":"큰 주제를 일터에서 매일 듣는 한마디로 좁힌다.",
    "말과 글":"평소 쓰지 않을 문어체를 지우고 한 호흡 안에 실제로 말할 수 있게 고친다.",
    "박자":"말을 먼저 두드리고 쉬는 자리에 맞춰 조사를 덜어 낸다.",
    "목소리":"길게 노래할 마지막 음절을 먼저 고르고 그 앞의 문장을 짧게 만든다.",
    "선율":"가장 높은 음에 조사 대신 의미가 가장 큰 단어를 놓는다.",
    "편곡":"반주가 대답할 수 있도록 끝말 뒤 한 박을 비운다.",
}

def norm(s):
    return re.sub(r"[\W_]+","",s.casefold())

def work_id(r):
    artist=r["artist"].split("(")[0] or r["artist"]
    return str(r["year"])+"-"+norm(artist)+"-"+norm(r["song"])

SOURCE=re.compile(r"https://(?:(?:music\.bugs\.co\.kr/track/|www\.genie\.co\.kr/detail/songInfo\?xgnm=|lrclib\.net/api/get/)\d+|(?:[a-z0-9-]+\.bandcamp\.com|gasazip\.com|lyricstranslate\.com|mykpop\.jspinyin\.net|allklyrics\.com|www\.lyrics\.co\.kr)/[^\s]+)")

@lru_cache(maxsize=1)
def catalog():
    notes={}
    for line in (HERE/"notes.psv").read_text("utf8").splitlines():
        key,tags,reading,method,demo=line.split("|")
        if key in notes:
            raise ValueError(key)
        notes[key]=dict(terms=tags.split(),reading=reading,method=method,demo=demo)
    out=[]
    for raw in (HERE/"records.jsonl").read_text("utf8").splitlines():
        r=json.loads(raw)
        r["url"]=BASE+quote(r["key"],safe="")+"/"
        if r["key"] in notes:
            r.update(notes.pop(r["key"]))
        out.append(r)
    if notes:
        raise ValueError(list(notes))
    return out

@lru_cache(maxsize=1)
def studies():
    """Only verified lyric readings are searchable by the assistant. No KMA tags or demos."""
    works={r["key"]:r for r in catalog()}
    works["taeyeon-invu-original"]=dict(key="taeyeon-invu-original",artist="태연",song="INVU",
        genre="별도 참고곡",year=None,win=None,url="",tags=[])
    out={}
    for line in (HERE/"lyric_studies.psv").read_text("utf8").splitlines():
        key,track,writer,location,terms,reading,effect,method,demo=line.split("|")
        if key in out or not re.fullmatch("g?[0-9]+",track) or not all((reading,effect,method,demo)):
            raise ValueError(key)
        url=("https://www.genie.co.kr/detail/songInfo?xgnm="+track[1:] if track.startswith("g")
             else "https://music.bugs.co.kr/track/"+track)
        out[key]=dict(works[key],kind="lyrics",lyricUrl=url,writer=writer,location=location,analysis="editorial",
                      terms=terms.split(),reading=reading,effect=effect,method=method,demo=demo)
    new=HERE/"derived.jsonl"
    seen={work_id(r) for r in out.values()}
    for line in new.read_text("utf8").splitlines():
        row=json.loads(line)
        key=row["key"]
        item=works[key]
        wid=work_id(item)
        if wid in seen or not SOURCE.fullmatch(row["lyricUrl"]) or not all(row[k] for k in
                ("sourceArtist","sourceSong","location","analysis","reading","effect","method","terms")):
            raise ValueError(key)
        seen.add(wid)
        row["terms"]=row["terms"].split()
        out[key]=dict({k:v for k,v in item.items() if k not in ("demo","reading","terms","method")},kind="lyrics",**row)
    return out

ALIASES={"청춘":"젊 스물 졸업 어른","이별":"헤어 이별 떠나 끝난","불안":"불안 겁 두렵 떨리",
         "시간":"기억 과거 시계 시간","위로":"위로 지친 힘들","장소":"공간 도서관 방안 집앞",
         "그리움":"그립 그리운 보고싶 그리움","모순":"양가 모순 서운 다행 질투",
         "추억":"추억 그때 사진 어린시절 학창","대화":"대화 통화 전화","말맛":"말하듯 구어체 입에붙",
         "반복":"훅 반복","가족":"엄마 아빠 부모 가족","대비":"반전 대비 뒤집",
         "연대":"함께 같이 연대","선언":"선언 당당","설렘":"설레 두근 설렘",
         "비":"비오 비가오 빗소리 빗물 빗방울 비내 창밖에비 장마 소나기",
         "비유":"비유 은유 상징","반전":"반전 뒤집 반대로","질문":"질문 물음 의문문 물어",
         "나열":"나열 열거 늘어놓","봄":"봄날 봄바람 벚꽃","후렴":"후렴구 훅으로"}
GENRES={"케이팝":"케이팝 kpop","포크":"포크 folk","알앤비&소울":"알앤비 rnb 소울",
        "랩&힙합":"힙합 hiphop 랩","모던록":"모던록 인디록 밴드","얼터너티브 록":"얼터너티브",
        "록":"록 rock","팝":"팝 pop","일렉트로닉":"전자음 일렉트로닉","재즈&크로스오버":"재즈 jazz"}

def search(query,context="",limit=2):
    """Resolve an explicit work before ranking verified techniques by the user's direction."""
    q=norm(query)
    if not q:
        return []
    c=norm(context[:600])
    genre=next((g for g,terms in GENRES.items() if any(t in q for t in terms.split())),None)
    cues={k for k,v in ALIASES.items() if any(word in q for word in v.split())}
    ranked=[]
    selected=studies()
    artist_query=re.sub(r"[^가-힣a-z0-9 ]","",query.casefold())
    @lru_cache(maxsize=None)
    def artist_match(a):
        value=norm(a)
        if len(value)<2 or value not in q:
            return False
        if not value.isascii() or " " in a:
            return True
        return bool(re.search(r"(?<![a-z0-9])"+re.escape(value)+r"(?![a-z0-9])",artist_query))
    def named(r):
        a=r["artist"]
        names=[a.split("(")[0] or a,*re.findall(r"\(([^)]+)\)",a)]
        return any(artist_match(x.strip()) for x in names)
    quoted=re.findall(r"[〈《‘“]([^〉》’”]+)[〉》’”]",query)
    exact={norm(t) for t in quoted if norm(t)}
    remix=bool(re.search("remix|리믹스",q))
    def match(r):
        full=norm(r["song"])
        title=norm(r["song"].split("(")[0]) or full
        if not title or title not in q or bool(re.search("remix|리믹스",full))!=remix:
            return False
        if full in exact or title in exact or q in (title,full):
            return True
        if named(r):
            return len(title)>1 or title in q.replace(norm(r["artist"].split("(")[0]),"")
        return len(title)>=3 and bool(re.search(re.escape(title)+r"(?:처럼|같이|참고|레퍼|의가사|가사분석|분석|리믹스|remix)",q))
    records=[*catalog(),*(r for r in selected.values() if not r["year"])]
    targets=[r for r in records if named(r) and match(r)]
    if not targets:
        targets=[r for r in records if match(r)]
    if targets:
        longest=max(len(norm(r["song"].split("(")[0])) for r in targets)
        targets=[r for r in targets if len(norm(r["song"].split("(")[0]))==longest]
    specified={work_id(r) for r in targets}
    for r in selected.values():
        specific=match(r)
        by_artist=named(r)
        if exact and not any(title==norm(r["song"]) or title==norm(r["song"].split("(")[0]) for title in exact) and re.search("〈|《",query):
            continue
        if specified and work_id(r) not in specified:
            continue
        if not remix and "remix" in norm(r["song"]):
            continue
        terms=r.get("terms",[])
        matched=sum(3 if t in cues else 2 if len(t)>1 and norm(t) in q else 0 for t in set(terms))
        descriptions=norm(r["reading"]+r["effect"])
        matched+=sum(1.25 for cue in cues if len(cue)>1 and cue in descriptions)
        if "비" in cues and re.search("비가|빗물|빗방울|빗소리|장마|비오는|비내리|소나기",descriptions):
            matched+=4
        score=matched+sum(.25 for t in terms if len(t)>1 and norm(t) in c)
        if genre and genre==r["genre"]:
            score+=3
        if not (score or by_artist or specific):
            continue
        priority=100*int(specific)+40*int(by_artist)+score+(min(len(norm(r["song"])),30) if specific else 0)
        ranked.append((priority,specific,by_artist,r))
    ranked.sort(key=lambda row:-row[0])
    out=[]
    for _,specific,by_artist,r in ranked:
        if ranked[0][1] and not specific or ranked[0][2] and not by_artist:
            continue
        if any((norm(h["song"]),norm(h["artist"]))==(norm(r["song"]),norm(r["artist"])) for h in out):
            continue
        hit={k:r[k] for k in ("artist","song","year","genre","win","url","lyricUrl","writer",
                               "location","reading","effect","method","kind","analysis")}
        out.append(hit)
        if len(out)>=limit:
            break
    return out
