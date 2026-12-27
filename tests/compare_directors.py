"""Opt-in local comparison. Model overrides live only in this test process."""
import copy
import json
from pathlib import Path
import subprocess
import sys
import time
from urllib.request import Request,urlopen
from unittest.mock import patch
from replay_momentom import fixture,ROOT,director as d

CASES=[
    ("말붙임","가사를 부르면 말의 강세가 박자랑 어긋나. 어떻게 붙일까?"),
    ("리듬","킥과 베이스가 겹치는데 리듬으로 풀려면?"),
    ("믹싱","킥과 베이스가 겹치는데 EQ로 어떻게 나눌까?"),
    ("보컬 녹음","보컬 더블링을 어떻게 녹음해야 해?"),
    ("다이내믹","보컬에 컴프레서를 쓰면 뭐가 달라져?"),
    ("편곡","곡이 심심한데 뭐부터 바꿔야 할까?"),
    ("가사 구성",0),("다시 쓰기",1),("구성 설명",2),("맥락 유지",3),
    ("감정 디렉","가사는 건드리지 말고, 슬프다고 말하지 않으면서 비가 그친 뒤 혼자 남은 느낌을 어떻게 표현하면 좋을까?"),
    ("새 후렴","여기서 새 후렴 가사만 써줘. 젖은 소매를 짜는 장면으로 아쉬움을 표현하고 ‘사랑’, ‘추억’, ‘눈물’은 쓰지 마.")
]
MODELS=["qwen3:8b","gemma4:12b"]


def inputs():
    doc,turns,_,context=fixture()
    for label,index in CASES:
        item=copy.deepcopy(context if index in (2,3) else doc)
        if isinstance(index,int):
            item["messages"]=copy.deepcopy(context["messages"][:[0,2,5,7][index]])
            if index==3:
                item["messages"][-1].update(base=item["lyrics"],plan=dict(
                    part="Bridge",after=3,brief="두 번째 후렴 직전에 감정의 시점이 한 번 바뀌는 짧은 브리지를 제안해 주세요."))
            query=turns[index]
        else:
            query=index
        item["messages"].append(dict(role="user",text=query))
        yield label,item


def local(endpoint,payload):
    req=Request("http://127.0.0.1:11434/api/"+endpoint,json.dumps(payload).encode(),{"Content-Type":"application/json"})
    with urlopen(req,timeout=180) as r:
        return json.load(r)


def unload(model):
    local("generate",dict(model=model,keep_alive=0,stream=False))


def prepare(folder):
    folder.mkdir(parents=True,exist_ok=False)
    rows=[]
    for label,doc in inputs():
        q=doc["messages"][-1]["text"]
        ref=d.knowledge.search(q) if q!="진행해" else None
        rows.append(dict(label=label,doc=doc,ref=ref))
    (folder/"inputs.json").write_text(json.dumps(rows,ensure_ascii=False),encoding="utf8")
    unload("bge-m3")


def run(folder,model):
    rows=json.loads((folder/"inputs.json").read_text(encoding="utf8"))
    tag=model.split(":")[0]
    save=folder/(tag+".json")
    results=[]
    with patch.object(d,"MODEL",model):
        try:
            start=time.monotonic()
            warm=d.infer([dict(role="user",content="한국어로 인사 한마디만.")],d.obj(reply=d.STR))
            print(model,"warm",round(time.monotonic()-start,1),warm,flush=True)
            ps=subprocess.check_output(["ollama","ps"]).decode("utf8","replace")
            print(ps,flush=True)
            (folder/(tag+"-device.txt")).write_text(ps,encoding="utf8")
            for row in rows:
                start=time.monotonic()
                with patch.object(d.knowledge,"search",return_value=row["ref"]):
                    answer=d.chat(row["doc"])
                seconds=round(time.monotonic()-start,2)
                print(model,row["label"],seconds,answer["mode"],answer["reply"][:32],flush=True)
                results.append(dict(seconds=seconds,answer=answer))
                save.write_text(json.dumps(results,ensure_ascii=False,indent=2),encoding="utf8")
        finally:
            unload(model)


if __name__=="__main__":
    folder=Path(sys.argv[1])
    if not (folder/"inputs.json").exists():
        prepare(folder)
    for name in sys.argv[2:] or MODELS:
        assert name in MODELS
        run(folder,name)
