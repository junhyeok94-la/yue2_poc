"""Local music library. Only the CLI reads the supplied PDFs."""
import json
from pathlib import Path
import re
import sys
from zipfile import BadZipFile
from urllib.request import Request, urlopen

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
INDEX = ROOT / "outputs/studio-v1/knowledge/berklee.npz"
MODEL = "bge-m3"
TITLE = "Berklee Online · Music Production Handbook"
# Short editorial summaries, tied to verified passages rather than page numbers alone.
NOTES = {
    "Make a single duplicate": "원본을 복제해 한 가지를 바꾸고, 그 결과를 다시 복제해 다른 한 가지를 바꾸면 변주가 쌓여요.",
    "partials reduce, and the level meter": "음량 엔벌로프는 소리가 시작되고 줄어들다가 유지된 뒤 사라지는 과정을 조절해요. 서스테인은 시간 대신 유지할 음량을 정해요.",
    "Duplicate the initial idea": "같은 구절을 복제한 뒤 한 번에 한 가지씩만 바꿔 보면 어떤 변화가 효과적인지 비교하기 쉬워요.",
    "Part of the reason writing melodies": "기억에 남는 짧은 음형 한두 개를 씨앗으로 삼아 긴 멜로디를 만들 수 있어요.",
    "Scansion is the study": "가사를 소리 내 읽으면서 힘이 실리는 음절과 가볍게 지나가는 음절을 표시해 봐요.",
    "It’s boring, but it": "말에서 힘이 실리는 부분을 강한 박에 두거나 음을 높이고 길게 끌어 강조할 수 있어요.",
    "1. Start with the foundation.": "곡 전체가 떠오르지 않아도 드럼과 베이스처럼 리듬을 받치는 소리부터 시작할 수 있어요.",
    "For example, maybe you have a melodic idea": "무심코 흥얼거린 선율이나 탁자를 두드리던 리듬도 곡의 출발점이 돼요.",
    "Rather than thinking of your kick": "킥과 베이스를 한 줄의 리듬으로 생각하고, 킥이 쉬는 박에 베이스를 배치해 보는 방법이에요.",
    "Ghost notes are": "고스트 노트는 주요 타격 사이를 아주 작은 소리로 채우는 음이에요. 보통 스네어로 연주해요.",
    "Solutions: Apply Quantization": "연주 타이밍을 격자에 완전히 맞추기보다 보정 강도를 낮춰 원래의 박자감을 남길 수 있어요.",
    "The term contour": "음이 올라가고 머물고 내려오는 흐름을 따라가면 멜로디의 윤곽을 볼 수 있어요.",
    "Now that you’ve filled the timeline": "재료를 먼저 곡 전체에 펼쳐 놓고 구간마다 소리를 덜어 내며 편곡할 수 있어요.",
    "DOUBLE-TRACKING": "같은 파트를 별도 트랙에 한 번 더 연주하거나 불러서 소리를 두껍고 넓게 만드는 방법이에요.",
    "Doubling doesn’t add": "같은 파트를 겹치면 새 음을 보태지 않고도 소리의 두께를 바꿀 수 있어요.",
    "LOW FREQUENCIES: STANDING WAVES": "방의 크기에 따라 특정 저음이 유난히 크게 들리거나 길게 남을 수 있어요.",
    "In case you grab an EQ": "방의 울림 때문에 약하게 들리는 저음을 믹스에서 키우면 다른 환경에서는 저음이 지나칠 수 있어요.",
    "Why Use EQ?": "킥과 베이스처럼 같은 대역을 많이 쓰는 두 소리는 EQ로 주파수 균형을 조절해 서로 더 잘 들리게 할 수 있어요.",
    "There are many different ways to approach using an EQ": "원하는 대역을 키우기 전에 덜어 낼 수 있는 대역부터 들어보는 방법이 있어요.",
    "- Compression Compression": "컴프레서는 연주의 음량 차이를 줄여 다른 악기 사이에서 더 고르게 들리도록 도와줘요.",
    "Mixing Once you have": "믹싱은 여러 트랙을 합치면서 음량과 음색, 공간감을 조절해 서로 어울리게 하는 과정이에요.",
    "- Wavetable Synthesizer": "웨이브테이블 합성은 미리 준비한 주기적인 파형으로 악기 소리를 만들어요.",
    "Contrast:": "악기의 수나 음색, 강약에 차이를 두면 반복 속에서도 긴장과 이완을 만들 수 있어요.",
    "Every emotional arc": "감정이 가장 높아지는 지점을 정하고 그 순간을 어떻게 강조할지 계획해요.",
    "Arrangement Actually": "책에 나온 곡은 벌스와 후렴의 코드 진행을 유지하고 브리지에서 화성과 리듬을 바꿔요.",
    "So how does the track": "악기를 한꺼번에 넣지 않고, 베이스가 들어오는 시점을 늦춰 한 번 더 고조되는 순간을 만들어요.",
    "Besides arrangement": "가사의 각운을 어디에 배치하느냐에 따라 긴장과 이완이 달라져요.",
    "If we think of some of the great singers": "보컬의 개성은 정확한 음정과 박자 외에도 음색과 감정 표현에서 드러나요.",
    "Mix Example Questions": "킥의 강약이 얼마나 살아 있는지, 하이햇이 얼마나 밝게 들리는지 나눠서 들어봐요.",
    "Loosen up your concept": "평소에 악기로 여기지 않던 물건이나 낯선 녹음 장소에서 새로운 소리를 찾아볼 수 있어요.",
    "A musical idea": "드럼과 베이스의 짧은 패턴만으로도 곡을 시작할 수 있어요.",
    "Mastering:": "마스터링은 완성한 스테레오 믹스의 전체 소리를 최종 조정해 배포할 형태로 준비하는 단계예요.",
    "Prepared Improvisation": "즉흥 연주도 미리 연주 환경을 마련해 두는 게 중요해요.",
}


def summary(source):
    return next((note for prefix,note in NOTES.items() if source["excerpt"].startswith(prefix)),None)


# Page numbers in the 92-page edition. Exclude course ads, bios and interviews.
LESSONS = [(6,20), (23,27), (31,33), (46,54), (70,75), (82,82), (84,87)]
BOOKS = {
    "berklee": (TITLE,"Berklee · 프로듀싱",92,1,"Music Production Digital Handbook",LESSONS),
    "intro": ("W.A. Production · Intro to Music Production","W.A. Production",8,1,"Synthesizers Nice to meet you",[(i,i) for i in (1,3,5,7)]),
    "weekhout": ("Hans Weekhout · Music Production, 3rd ed. (발췌)","Weekhout · 녹음",40,4,"Hans Weekhout Third Edition",[(14,40)]),
    "electronic": ("Berklee Online · Electronic Music Production & Sound Design","Berklee · 사운드 디자인",
                   100,1,"Electronic Music Production & Sound Design",[(6,20),(23,32),(34,40),(44,57),(68,74),(79,88)]),
    "making": ("Dennis DeSantis · Making Music","Making Music",293,1,"Making Music 74 Creative Strategies",[(13,90),(92,257),(259,292)]),
}
CHAPTERS = {
    "intro": {1:"Synthesizers",3:"Song-writing",5:"Mixing",7:"Mastering"},
    "weekhout": {14:"Production",18:"In the Studio",24:"Analog Recording",32:"Speakers and Acoustics"},
    "electronic": {6:"Synthesizer Basics",23:"Art & History of Sampling",34:"Halloween Theme",44:"MIDI and Vintage Gear",
                   68:"Writer’s Block",79:"Shaping the Sounds of Your Mix with EQ"},
}


def chapters(book,reader):
    if book!="making":
        return CHAPTERS.get(book,{})
    def bookmarks(items):
        for item in items:
            if isinstance(item,list):
                yield from bookmarks(item)
            else:
                n=reader.get_destination_page_number(item)+1
                if n>=13 and n not in (91,258):
                    yield n," ".join(item.title.split())
    return dict(bookmarks(reader.outline))


def extract(reader,book):
    headings=chapters(book,reader)
    for first,last in BOOKS[book][-1]:
        for i in range(first,last+1):
            title=headings.get(max((n for n in headings if n<=i),default=0),"")
            page=reader.pages[i-1].extract_text()
            if book=="making":
                page=" ".join(page.split())
                page=re.sub(rf"^(?:(?:Problem|Solution): )?{i}\s+(?:(?:Problem|Solution): )?","",page)
                page=re.sub(r"Problems of (Beginning|Progressing|Finishing)","",page).strip()
                page=page.removeprefix(title).removesuffix(title)
            elif book=="weekhout":
                page=re.sub(r"^\s*\d+\s*(?:(?:PART I\s+Recording)|(?:[a-zA-Z &]+\s*CHAPTER\s*\d+))?","",page)
                page=page.replace("�",".")
            elif book=="intro":
                page=page.partition("Have no idea on how")[0]
            for t in passages(page,i):
                yield i,title,t


# Bilingual retrieval cues. The chapter bonus is scoped to a book, never a global page number.
SUBJECTS = [
    (r"더블링|더블\s*트래킹|겹쳐\s*부|두껍게.{0,5}부|double.tracking", "Double-tracking the same vocal performance for a wider sound", "weekhout", (16,)),
    (r"룸\s*(모드|어쿠스틱)|정재파|베이스 트랩|방.{0,12}(저음|저역|울려)|저음.{0,10}(방에서|울려|울리)", "Standing waves room low frequencies bass traps", "weekhout", (33,34,35)),
    (r"모니터 스피커|스피커|헤드폰|헤드셋|청취 위치", "Monitor speaker placement headphones listening position", "weekhout", range(32,41)),
    (r"아날로그 녹음|릴테이프|테이프 녹음", "Analog tape recording workflow", "weekhout", range(24,32)),
    (r"컴프레[서셔]|컴프레션|압축기|compression|compressor", "Compression controls dynamic range of a performance in the mix", "intro", (5,)),
    (r"웨이브테이블|wavetable", "Wavetable synthesizer", "intro", (1,)),
    (r"디스토션|오버드라이브|distortion", "Distortion and overdrive on instruments", "intro", (5,)),
    (r"믹싱이란|믹싱.{0,4}(뭐|뜻|정의|기초)", "Mixing combines multiple tracks using audio processing", "intro", (5,)),
    (r"이큐|(?<![a-z])eq(?![a-z])|이퀄라|마스킹|주파수|저역.{0,7}(겹|충돌|뭉)|저음.{0,6}뭉", "EQ for balance, blending tracks with overlapping frequencies, kick and bass", "electronic", range(79,89)),
    (r"adsr|엔벨로프|엔벌로프", "Synthesizer amplitude envelope attack decay sustain release parameters", "electronic", (12,13)),
    (r"신디|신스|합성기|필터|컷오프|오실레이터|엔벨로프|엔벌로프|adsr|synth|oscillator", "Synthesizer amplifier filter cutoff envelope attack decay sustain release", "electronic", range(6,21)),
    (r"미디 장비|외장 미디|아날로그 장비|midi sequenc", "Recording hardware MIDI synthesizers in Ableton Live", "electronic", range(44,58)),
    (r"가사.{0,20}(붙|발음|리듬|박자|말맛|강세|음절|멜로디|억양)|(?:멜로디|박자|리듬).{0,18}가사|말붙임|음절|강세", "The rhythm of lyrics: scansion, natural text accents and musical beats", "making", (200,201,202)),
    (r"킥.{0,12}베이스|베이스.{0,12}킥|kick.{0,12}bass", "Bass lines and kick drums as a single composite monophonic rhythm", "making", range(159,163)),
    (r"고스트\s*노트|ghost notes", "Quiet snare ghost notes between accented notes", "making", (150,151,152)),
    (r"퀀타|퀀티|quantiz|드럼.{0,12}(기계|딱딱|자연|사람|느슨)", "Programming beats looseness by applying quantization in small amounts", "making", range(139,144)),
    (r"심심|지루|변주|변화가 없", "Creating variation by duplicating an idea then editing one meaningful change", "making", (105,107)),
    (r"허밍|흥얼|곡.{0,8}(시작|막막)|뭐부터 시작|아이디어가 없", "Three ways to start with a hummed melodic idea or a tapped rhythm", "making", (14,15)),
    (r"곡.{0,10}(끝내|마무리)|엔딩|아웃트로|아우트로", "Three ways to end a track or song", "making", (281,282)),
    (r"편곡.{0,8}(빼|덜|막혀)|빼면서|덜어내|루프.{0,12}(곡|전개|편곡)", "Arranging as a subtractive process, removing layers", "making", (260,261,262)),
    (r"멜로디|선율|모티[프브]|음정|동기 변", "Creating melodies contour motives melodic shape", "making", (179,180,181,183,184,185)),
    (r"코드 전위|보이스 리딩|보이싱|성부 진행|voice leading", "Voice leading and chord inversions", "making", range(226,229)),
    (r"폴리리듬|고스트|루프|비트|미디 드럼|3\+3\+2|변주|화음|화성|코드 진행|샘플링|슬럼프|작곡.{0,6}막|곡을 못 끝", "Creative strategies for electronic music producers", "making", ()),
]
TOPICS = [
    (r"마스터링|mastering", "Mastering the finished stereo mix for distribution", (71,82)),
    (r"믹스|믹싱|mix\b|이큐|리버브|컴프레서|패닝", "Mix balance, placement, reverb and EQ", (27,70)),
    (r"사물|필드 녹음|자연의 소리|샘플링|소리.{0,6}녹음", "Creative recording unusual objects as instruments and sound sources", (31,)),
    (r"즉흥|improvis|에이블톤|ableton", "Prepared improvisation Ableton Live", (84,85,86,87)),
    (r"라임|운율|각운|화성|코드 진행|chord", "Rhyme scheme and harmonic tension, chord changes", (14,15,17,18,26)),
    (r"창법|가창|발성|감정 표현|노래.{0,5}부르|보컬", "Vocal performance emotion and meaning in singing", (19,20,32)),
    (r"같은 구성|똑같|단조|쌓|드럼|베이스|악기|빌드업", "How does the arrangement progressively build to avoid monotony?", (16,)),
    (r"후렴|벌스|chorus|verse", "Arrangement and chord pattern in a verse and chorus", (15,16)),
    (r"구성|전개|대비|반복", "Musical arc of new and repeated sections, intensity, texture, tension and release", (11,)),
    (r"구성|전개|반복|대비|편곡|쌓|후렴|벌스|브리지|드럼|베이스|chorus|verse|bridge|악기|빌드업|로파이|lo.fi", "Arrangement: contrast and repetition, how instruments enter to build the verse and chorus", (10,11,15,16)),
    (r"프로듀서|디렉팅|테이크|세션|녹음", "Producing musicians in recording sessions, choosing takes", tuple(range(46,55))),
    (r"프로듀싱|제작 과정|작곡|리듬|멜로디|오케스트레이션|핸드북|버클리|berklee", "Music production process, musical ideas and arrangement", (26,70,71,72)),
]


def embed(texts, lifetime="3m"):
    body=json.dumps(dict(model=MODEL,input=texts,keep_alive=lifetime,truncate=False)).encode()
    req=Request("http://127.0.0.1:11434/api/embed",body,{"Content-Type":"application/json"})
    with urlopen(req,timeout=150 if len(texts)>1 else 60) as response:
        values=np.asarray(json.load(response)["embeddings"],dtype=np.float32)
    norms=np.linalg.norm(values,axis=1,keepdims=True)
    if len(values)!=len(texts) or not np.all(np.isfinite(norms) & (norms>0)):
        raise ValueError("Invalid embeddings")
    return values/norms


def passages(text,number):
    text=re.sub(r"(\w)-\n(\w)",r"\1\2",text)
    text=" ".join(re.sub(r"[\ue000-\uf8ff]","",text).split())
    text=re.split(fr"\s{number} online\.berklee\.edu",text,1)[0].strip()
    while len(text)>1100:
        stop=text.rfind(". ",500,1100)+1
        if not stop:
            stop=text.rfind(" ",500,1100)
        if stop<1:
            stop=1100
        yield text[:stop]
        text=text[stop:].strip()
    if len(text)>45:
        yield text


def index(pdf):
    sys.path.insert(0,str(ROOT/"runtime/studio-pdf"))
    from pypdf import PdfReader
    reader=PdfReader(pdf)
    book=next((key for key,(_,_,count,page,needle,_) in BOOKS.items() if len(reader.pages)==count
               and needle in " ".join(reader.pages[page-1].extract_text().split())),None)
    if not book:
        raise ValueError("등록된 음악 교재 판본인지 확인해 주세요.")
    pages,sections,texts=zip(*extract(reader,book))
    print(f"{book}: {len(set(pages))} pages, {len(texts)} passages",flush=True)
    inputs=[f"{heading}\n{text}" if heading else text for heading,text in zip(sections,texts)]
    batches=[]
    for i in range(0,len(inputs),8):
        batches.append(embed(inputs[i:i+8]))
        if i%80==0:
            print(book,i+len(batches[-1]),flush=True)
    vectors=np.vstack(batches)
    INDEX.parent.mkdir(exist_ok=True,parents=True)
    target=INDEX.with_name(book+".npz")
    tmp=target.with_suffix(".tmp.npz")
    np.savez_compressed(tmp,model=MODEL,pages=pages,sections=sections,texts=texts,vectors=vectors)
    tmp.replace(target)
    print(target)


def topic_for(query):
    for pattern,hint,book,pages in SUBJECTS:
        if re.search(pattern,query,re.I):
            return hint,book,pages
    for pattern,hint,pages in TOPICS:
        if re.search(pattern,query,re.I):
            return hint,"berklee",pages
    return None


UNAVAILABLE=(OSError,ValueError,KeyError,TypeError,IndexError,EOFError,BadZipFile)


def indexes():
    for key in BOOKS:
        path=INDEX.with_name(key+".npz")
        if not path.is_file():
            continue
        try:
            with np.load(path,allow_pickle=False) as db:
                if str(db["model"])==MODEL:
                    yield key,db
        except UNAVAILABLE as exc:
            print("Index unavailable:",key,type(exc).__name__,file=sys.stderr)


def library():
    return [dict(id=key,title=BOOKS[key][0],pages=len(set(db["pages"])),total=BOOKS[key][2],
                 passages=len(db["pages"])) for key,db in indexes()]


def search(query, *, semantic=False):
    topic=topic_for(query)
    if (not topic and not semantic) or not any(INDEX.with_name(key+".npz").exists() for key in BOOKS):
        return None
    hint,preferred,pages=topic or ("","",())
    try:
        q=embed([query[:500]+"\n"+hint])[0]
    except UNAVAILABLE:
        return None
    result=None
    high=-1
    for key,db in indexes():
        try:
            scores=db["vectors"]@q
            ranked=scores.copy()
            if key==preferred:
                ranked+=.10*np.isin(db["pages"],list(pages)) if pages else .025
            ranked[scores<(.36 if topic else .49)]=-1
            i=int(np.argmax(ranked))
            if ranked[i]>high:
                ref=dict(title=BOOKS[key][0],short=BOOKS[key][1],book=key,
                         page=int(db["pages"][i]),excerpt=str(db["texts"][i]),
                         chapter=str(db["sections"][i]) if "sections" in db else "")
                high,result=ranked[i],ref
        except UNAVAILABLE as exc:
            print("Reference unavailable:",key,type(exc).__name__,file=sys.stderr)
    return result


if __name__=="__main__":
    for path in sys.argv[1:]:
        index(path)
