"""Package a local, self-contained blind comparison of two Studio runs."""
import json
from pathlib import Path
import random
import statistics
import sys

folder=Path(sys.argv[1])
def read(name):
    return json.loads((folder/name).read_text(encoding="utf8"))

cases=read("inputs.json")
models={"Qwen3 8B":read("qwen3.json"),"Gemma 4 12B":read("gemma4.json")}
schedule=[0,1]*(len(cases)//2)
if (folder/"order.json").exists():
    schedule=read("order.json")
else:
    random.SystemRandom().shuffle(schedule)
    (folder/"order.json").write_text(json.dumps(schedule),encoding="utf8")
stats={}
for model,res in models.items():
    assert len(res)==len(cases)
    stats[model]=dict(median=round(statistics.median(x["seconds"] for x in res),1),
                      blocked=sum(x["answer"]["mode"]=="blocked" for x in res))
    print(model,stats[model])
output=[]
for i,row in enumerate(cases):
    doc=row["doc"]
    messages=doc["messages"]
    context=doc["lyrics"]
    if row["label"]=="다시 쓰기":
        context+="\n\n직전 답변\n"+messages[-2]["text"]
    if row["label"]=="맥락 유지":
        context+="\n\n공통으로 지정한 계획\n"+messages[-2]["plan"]["brief"]
    replies=[]
    for name in list(models)[::(-1 if schedule[i] else 1)]:
        result=models[name][i]
        a=result["answer"]
        lines=[a["reply"]]
        if a.get("lyrics"):
            lines.append(a["lyrics"])
        if p:=a.get("plan"):
            lines.extend([p["part"]+" · "+p["brief"],p.get("cue","")])
        if a.get("arrangement"):
            lines.append("\n".join(s["part"]+" · "+s["cue"] for s in a["arrangement"]))
        if a.get("style"):
            lines.append(a["style"])
        if x:=a.get("production",{}).get("idea"):
            lines.append("프로듀싱 메모 · "+x)
        entry=dict(model=name,seconds=result["seconds"],text="\n\n".join(lines))
        filename=("qwen3" if name.startswith("Qwen") else "gemma4")+"-chorus.json"
        if row["label"]=="새 후렴" and (folder/filename).is_file():
            entry["revision"]=read(filename)["lyrics"]
        replies.append(entry)
    ref=row["ref"]
    source=(ref["title"]+" · PDF "+str(ref["page"])+"쪽") if ref else ""
    output.append(dict(label=row["label"],query=messages[-1]["text"],context=context,
                       source=source,replies=replies))
template=Path(__file__).with_name("director_report.html").read_text(encoding="utf8")
data=json.dumps(dict(rows=output,stats=stats,id=folder.name),ensure_ascii=False).replace("<",r"\u003c")
(folder/"comparison.html").write_text(template.replace("/*DATA*/",data),encoding="utf8")
