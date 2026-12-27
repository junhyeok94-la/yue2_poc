"""Review-only data for supervised tuning. No trainer, network or database writes."""
import argparse
import json
from pathlib import Path
import sqlite3

HOME=Path(__file__).resolve().parents[1]/"outputs/studio-v1"


def selected(doc):
    if doc.get("hidden") or doc.get("title","").strip().casefold()=="momentom":
        return
    rows=doc.get("messages",[])
    for request,answer in zip(rows,rows[1:]):
        if request.get("role")!="user" or answer.get("role")!="assistant":
            continue
        feedback=answer.get("feedback") or {}
        if feedback.get("candidate") is not True or not feedback.get("better","").strip():
            continue
        prompt=dict(요청=request["text"],원고=answer.get("base",""),스타일=answer.get("baseStyle",""))
        yield dict(messages=[dict(role="user",content=json.dumps(prompt,ensure_ascii=False)),
                             dict(role="assistant",content=feedback["better"].strip())])


def collect(home):
    with sqlite3.connect((home/"studio.sqlite").as_uri()+"?mode=ro",uri=True) as db:
        rows=db.execute("SELECT body FROM docs WHERE kind='song'")
        return list(dict.fromkeys(json.dumps(item,ensure_ascii=False) for (body,) in rows
                                  for item in selected(json.loads(body))))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--export",action="store_true",help="Write the current selection to a local JSONL file")
    args=parser.parse_args()
    records=collect(HOME)
    print("학습 검토 후보",len(records))
    if args.export:
        path=HOME/"feedback-review.jsonl"
        path.write_text("".join(row+"\n" for row in records),encoding="utf8")
        print(path)
