"""Propose changes to production notes, independently from the lyric editor."""
import re

FIELDS = {
    "vocal": "가창 · 발성과 호흡, 발음, 끝음 처리",
    "emotion": "감정 · 화자의 태도와 강약 변화",
    "melody": "선율과 코드 · 음정 진행, 음역, 화성",
    "rhythm": "리듬 · 가사 붙임새, 쉼과 진입 박자",
    "arrangement": "편곡 · 악기 구성과 진입, 빠지는 시점",
    "harmony": "화음 · 코러스, 더블링이나 화성부 위치",
}
ROLES = {
    "vocal": ("보컬 디렉팅", ("vocal", "emotion", "rhythm", "harmony")),
    "compose": ("작곡", ("melody", "rhythm")),
    "arrange": ("편곡", ("arrangement", "harmony", "rhythm")),
    "direct": ("구간 디렉팅", tuple(FIELDS)),
    "summary": ("곡 노트 정리", ()),
}
SUMMARY = re.compile(r"곡\s*노트|곡의?\s*방향|전체\s*스타일|대화.{0,15}정리|지금까지.{0,14}정리")
CATEGORIES = {
    "vocal": r"보컬|디렉|가창|창법|부르|불러|부를|발성|발음|호흡|가성|진성|속삭|벨팅|비브라토|숨소리|힘을?\s*빼|말하듯|끝음",
    "compose": r"작곡|선율|멜로디|코드|리듬|박자|엇박|화성|음정|음역|전조|템포|bpm",
    "arrange": r"편곡|반주|세션|화음|악기|피아노|기타|스트링|드럼|베이스|신스|건반|더블링|사운드",
}


def plan_for(doc, last):
    message = doc["messages"][-1]
    query = message["text"]
    task = message.get("task")
    if isinstance(task,str) and task in ROLES:
        return dict(role=task, focus=message.get("focus"))
    if task == "lyrics":
        return None
    if re.search(r"가사|작사|노랫말", query) and not re.search(
            r"(?:가사|노랫말)(?:는|를)?\s*(?:그대로|유지|말고|빼고|건드리지|바꾸지|수정하지|안\s*바)|(?:가사|노랫말).{0,12}(?:불러|부르|부를|어울리)",query):
        if not SUMMARY.search(query):
            return None
    if (SUMMARY.search(query) and not re.search(r"뭐야|무슨 뜻|차이|어디서",query)
            and (not re.search(r"후렴|벌스|프리코러스|브리지|verse|chorus|bridge",query,re.I)
                 or re.search(r"정리|요약|전체\s*스타일",query))):
        return dict(role="summary")
    if re.search(r"뭐야|차이|뜻이|원리|어떻게\s*녹음|어떻게\s*만들어\?|바꿔도\s*돼|못\s*바꿔",query):
        return None
    # Without any song context, technical questions should stay conversational.
    if (not doc["lyrics"] and not doc.get("brief") and not doc.get("style")
            and not re.search(r"작곡|편곡|스케치|만들어\s*줘|짜\s*줘|제안해|잡아\s*줘|곡을|스타일|bpm",query,re.I)):
        return None
    roles = [key for key, pattern in CATEGORIES.items() if re.search(pattern,query,re.I)]
    if roles and (re.search(r"줘|보자|제안|짜[봐볼]|추천|만들|스케치|변경|설계|부르|부를|불러|바꿔|해봐|해줘|했으면|하고 싶|넣|뺄까|빼|줄여|올려|내려|살려|더\s|말하듯|가볍게|세게|추가|빼면|줄이면|낮춰|잡아|해볼까|해줄래",query)
                  or re.search(r"(?:\d+\s*bpm|가성|진성|피아노|템포).{0,15}(?:가자|해볼래|으로|하자|좋겠)",query,re.I)
                  or (doc["lyrics"] and re.search(r"후렴|벌스|프리코러스|브리지|verse|chorus|bridge|구간",query,re.I))):
        return dict(role=roles[0] if len(roles)==1 else "direct")
    if doc["lyrics"] and re.search(r"가사(?:는|를)?\s*(?:그대로|유지|건드리지|바꾸지|수정하지)",query):
        return dict(role="direct")
    if last.get("noteEdits") and re.search(r"다른|다시|대신|좀 더|덜 |더 |그럼|그렇게|반대로",query):
        return dict(role=last["mode"],focus=last.get("focus"))
    return None


def current(doc, sections):
    cues = {(c["start"],c["part"]):c for c in doc.get("cues",[])}
    result = []
    for i, part in enumerate(sections,1):
        cue = cues.get((part["start"],part["part"]),{})
        result.append(dict(번호=i,구간=part["part"],디렉={k:cue[k] for k in (*FIELDS,"cue") if cue.get(k)}))
    return result


def scope(doc, plan, parts, aliases):
    """Resolve unambiguous named sections, including repeated hooks, before inference."""
    if plan["role"]=="summary" or plan.get("focus") is not None or not parts:
        return plan
    q=doc["messages"][-1]["text"]
    remaining=q
    selected=[]
    for name,pattern in aliases.items():
        if re.search(pattern,remaining,re.I):
            selected.append(name)
            remaining=re.sub(pattern,"",remaining,flags=re.I)
    if len(selected)!=1 or re.search(r"전체|각각|각 구간|구간별|모든|전부",q):
        return plan
    hits=[]
    for i,p in enumerate(parts,1):
        kind=next((k for k,v in aliases.items() if re.search(v,p["part"],re.I)),None)
        if kind==selected[0]:
            hits.append(i)
    if hits:
        plan["allowed"]=hits
    if len(hits)==1 or hits and re.search(r"(?:마지막|최종|final)\s*(?:"+aliases[selected[0]]+r")|끝\s*후렴",q,re.I):
        plan["focus"]=hits[-1]
    elif hits:
        ordinal=re.search(r"(첫|두|세|네|\d+)\s*(?:번\s*째|번째|번)?\s*(?:"+
                          aliases[selected[0]]+r")|(?:"+aliases[selected[0]]+r")\s*(\d+)",q,re.I)
        if ordinal:
            raw=ordinal[1] or ordinal[2]
            n=int(raw) if raw.isdigit() else "첫두세네".index(raw)+1
            if 1<=n<=len(hits):
                plan["focus"]=hits[n-1]
    return plan


def spec(mode, plan, parts, obj, string):
    role, keys = ROLES[mode]
    focus = plan.get("focus")
    if focus is not None and (type(focus) is not int or not 1 <= focus <= len(parts)):
        raise ValueError("선택한 구간이 변경됐어요. 구간을 다시 선택해 주세요.")
    instruction = f"""이번 작업은 {role}이다. 현재 원고와 승인한 구간 디렉을 읽고 직전 대화와 마지막 요청을 우선한다.
가사는 한 글자도 고치지 않는다. reply는 실제로 들릴 변화와 이유를 한국어로 짧게 제안한다. 아직 승인되지 않았으므로 저장했다고 말하지 마라.
brief는 곡의 장면, 감정선과 지켜야 할 약속을 담은 한국어 메모 전체다.
style은 원곡 생성에 사용할 영어 키워드 전체다. 장르, 템포, 악기, 보컬 질감에 대해 합의한 사항을 보존한다. 빈 값이나 변경 없는 필드는 빈 문자열로 둔다.
"""
    if not keys or not parts:
        return (instruction+"""가장 최근의 대화에서 정한 내용을 곡의 방향과 전체 스타일로 정리한다.
사용자가 한 항목만 요청하면 해당 항목만 작성한다. 다른 경우 두 항목을 함께 제안한다. 거절된 아이디어와 임의의 수치를 넣지 마라.""",
                obj(reply=string,brief=string,style=string))
    numbers = [focus] if focus else plan.get("allowed") or list(range(1,len(parts)+1))
    instruction += """구간 하나에만 해당하는 변경은 brief와 style에 옮기지 않는다. 전체 변경을 요청한 경우에만 작성한다.
sections에는 구간 디렉의 번호를 그대로 사용한다. 같은 이름이 반복되어도 순서가 다르다. 마지막 요청에 해당하는 구간만 담는다.
각 필드는 해당 가사나 마디에 맞는 60자 이내 한국어 지시 한 가지다. 변경하지 않을 필드는 빈 문자열이다. 가사 인용만으로 채우지 마라.
""" + "\n".join(f"{key}는 {FIELDS[key]}" for key in keys)
    if "melody" in keys:
        instruction+="\n코드 진행 요청은 조성과 구체적인 코드 이름을 순서대로 제안한다. 멜로디는 음이름이나 도수, 길이와 연결해 설명한다."
    if focus:
        instruction += f"\n선택한 {focus}번 {parts[focus-1]['part']}만 제안한다."
    item = obj(number={"type":"integer","enum":numbers}, **{key:string for key in keys})
    global_fields={} if focus or plan.get("allowed") else dict(brief=string,style=string)
    return instruction, obj(reply=string,**global_fields,
                            sections=dict(type="array",items=item,maxItems=min(len(numbers),12)))


def changes(doc, parts, mode, plan, result):
    patches = []
    def add(field, before, value, limit, **location):
        if not isinstance(value,str) or len(value)>limit or "\0" in value:
            raise ValueError("짧고 구체적인 디렉만 작성하라.")
        value = value.strip()
        if value and value!=before.strip():
            patches.append(dict(field=field, before=before, after=value, **location))
    if not plan.get("focus") and not plan.get("allowed"):
        for field,limit in (("brief",1000),("style",2000)):
            add(field,doc.get(field,""),result.get(field,""),limit)
    notes = current(doc,parts)
    seen = set()
    for row in result.get("sections",[]):
        n = row["number"]
        if (type(n) is not int or not 1<=n<=len(notes) or n in seen or plan.get("allowed") and n not in plan["allowed"]
                or plan.get("focus") and n!=plan["focus"]):
            raise ValueError("요청한 구간 번호를 확인하고 같은 구간은 한 번만 작성하라.")
        seen.add(n)
        part = parts[n-1]
        if mode=="compose" and "코드" in doc["messages"][-1]["text"] and not re.search(
                r"[A-GⅠ-Ⅶ]|[도레미파솔라시](?:장조|단조)|\d도",row.get("melody","")):
            raise ValueError("melody에 코드 이름을 순서대로 구체적으로 적어라.")
        for field in ROLES[mode][1]:
            add(field,notes[n-1]["디렉"].get(field,""),row.get(field,""),300,
                number=n,start=part["start"],part=part["part"])
    if not patches:
        raise ValueError("요청한 항목에 실제로 변경할 내용 한 가지 이상을 제안하라.")
    return patches
