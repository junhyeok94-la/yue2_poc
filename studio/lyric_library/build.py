"""Rebuild the standalone review and machine-readable extracts. Does not fetch pages."""
from pathlib import Path
import json, csv, sys, zipfile
from collections import Counter
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from lyric_library import HERE,EXERCISES,catalog,studies,work_id

OUT=HERE.parents[1]/"outputs/lyrics-kma"

def payload():
    rows=[]
    cards=list(studies().values())
    by_work={work_id(r):r for r in cards if r["year"]}
    gaps=HERE/"pending.jsonl"
    pending={r["key"]:r for r in map(json.loads,gaps.read_text("utf8").splitlines())} if gaps.exists() else {}
    seen=set()
    missing=[]
    for record in catalog():
        r=record.copy()
        wid=r["work"]=work_id(r)
        if wid in by_work:
            r["studyKey"]=by_work[wid]["key"]
        elif r["key"] in pending:
            missing.append(dict(r,**pending[r["key"]]))
            seen.add(wid)
        rows.append(r)
    if len(seen)!=len(pending) or len(seen)+len(by_work)!=len({r["work"] for r in rows}):
        raise ValueError("분석 결과와 보류 목록의 작품 키를 확인하세요.")
    genres=json.loads((HERE/"genres.json").read_text("utf8"))
    data=dict(rows=rows,genres=genres,exercises=EXERCISES,studies=cards,pending=missing,
              unresolved=json.loads((HERE/"unresolved.json").read_text("utf8")))
    assert set(genres)=={r["genre"] for r in rows}
    assert len({r["key"] for r in rows})==len(rows)
    assert set(range(2004,2027))=={r["year"] for r in rows}
    assert all(n==1 for n in Counter((r["year"],r["genre"]) for r in rows if r["win"]).values())
    assert {(r["year"],r["genre"]) for r in rows}=={(r["year"],r["genre"]) for r in rows if r["win"]}
    return data

def build():
    OUT.mkdir(parents=True,exist_ok=True)
    data=payload()
    rows,genres=data["rows"],data["genres"]
    script="window.library="+json.dumps(data,ensure_ascii=False).replace("<",r"\u003c")+";"
    html=(HERE/"library.html").read_text("utf8")
    html=html.replace('<script src="lyric-view.js"></script>',"<script>"+script+"\n"+(HERE/"lyric-view.js").read_text("utf8")+"</script>")
    (OUT/"index.html").write_text(html,"utf8")
    (OUT/"works.jsonl").write_text("".join(json.dumps(r,ensure_ascii=False)+"\n" for r in rows),"utf8")
    (OUT/"lyric-studies.jsonl").write_text("".join(json.dumps(r,ensure_ascii=False)+"\n" for r in data["studies"]),"utf8")
    with (OUT/"pending.csv").open("w",encoding="utf-8-sig",newline="") as f:
        writer=csv.writer(f)
        writer.writerow(["연도","부문","가수","곡","보류 사유","공식 기록","대조 출처"])
        for r in data["pending"]:
            writer.writerow([r["year"],r["genre"],r["artist"],r["song"],r["reason"],r["url"],r.get("source","")])
    with (OUT/"genres.csv").open("w",encoding="utf-8-sig",newline="") as f:
        writer=csv.writer(f)
        writer.writerow(["부문","기록","수상","후보","키워드 있음","작사 메모","가사 분석 연결",*EXERCISES,"작사 관점"])
        for g,note in genres.items():
            group=[r for r in rows if r["genre"]==g]
            freq=Counter(t for r in group for t in r["tags"])
            wins=sum(r["win"] for r in group)
            writer.writerow([g,len(group),wins,len(group)-wins,sum(bool(r["tags"]) for r in group),
                             sum("method" in r for r in group),sum("studyKey" in r for r in group),*(freq[t] for t in EXERCISES),note])
    with zipfile.ZipFile(OUT/"kma-lyrics.zip","w",zipfile.ZIP_DEFLATED) as z:
        for name in ["index.html","works.jsonl","genres.csv","lyric-studies.jsonl","pending.csv"]:
            z.write(OUT/name,name)
        z.write(HERE/"unresolved.json","unresolved.json")
    print("records, unique, awards, notes",len(rows),len({r["work"] for r in rows}),sum(r["win"] for r in rows),sum("method" in r for r in rows))
    print("studies (including INVU), pending",len(data["studies"]),len(data["pending"]))

if __name__=="__main__":
    build()
