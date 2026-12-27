"""Rebuild the local Korean director SFT pilot without reading the user's projects."""
from collections import Counter
from copy import deepcopy
from difflib import SequenceMatcher
import json
from pathlib import Path
import random
import re
import sys
import zipfile

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
import director as d
import knowledge as k

OUT=k.ROOT/"outputs/training/seoyun-gemma4-v1"
BOOKS=dict(B="berklee",I="intro",W="weekhout",S="electronic",M="making")
PARTITIONS=dict(T="train",V="validation",E="test")
FILES=("production","recording","writing","composition","edits","plans","sketches")


def rows(name):
    for n,line in enumerate((HERE/(name+".psv")).read_text("utf8").splitlines(),1):
        if line and not line.startswith("#"):
            yield n,line.split("|")


def ensure(ok,message):
    if not ok:
        raise ValueError(message)


def encode(data):
    return json.dumps(data,ensure_ascii=False,separators=(",",":"))


def check(value,schema):
    kind=schema["type"]
    if kind=="string":
        ensure(isinstance(value,str) and ("enum" not in schema or value in schema["enum"]),str(value))
    elif kind=="object":
        ensure(isinstance(value,dict) and set(value)==set(schema["required"])==set(schema["properties"]),str(value))
        for key,sub in schema["properties"].items():
            check(value[key],sub)
    elif kind=="array":
        ensure(isinstance(value,list) and schema.get("minItems",0)<=len(value)<=schema["maxItems"],"array size")
        for item in value:
            check(item,schema["items"])
    else:
        raise ValueError(kind)


def catalog():
    index={}
    for key,db in k.indexes():
        headings=db["sections"] if "sections" in db else [""]*len(db["pages"])
        for page,heading,passage in zip(db["pages"],headings,db["texts"]):
            index.setdefault((key,int(page)),[]).append((str(heading),str(passage)))
    return index


def locate(index,page,anchor):
    book,num=BOOKS[page[0]],int(page[1:])
    sections=index.get((book,num),[])
    found=next(((i,h) for i,(h,t) in enumerate(sections,1) if anchor.casefold() in t.casefold()),None)
    ensure(found,f"source not found {page} {anchor}")
    return dict(book=book,title=k.BOOKS[book][0],page=num,chapter=found[1],passage=found[0])


def sample(family,row,source,reference):
    split,page,anchor,skill,request,reply,*args=row
    doc=dict(lyrics="",style="",artist="",messages=[],locks=[],directions=[])
    idx=-1
    target=""
    if family=="edits":
        mode,base,key,after,cue=args
        doc["lyrics"]=base.replace("/","\n")
        if mode=="line":
            idx=int(key)-1
            target=doc["lyrics"].splitlines()[idx]
            doc["locks"]=[i for i,l in enumerate(doc["lyrics"].splitlines()) if i!=idx and not d.HEADER.match(l)]
            doc["brief"]=cue
    if family=="plans":
        base,key,brief,choice,approval,after,follow=args
        doc["lyrics"]=base.replace("/","\n")
        cue=d.TECHNIQUES[key][int(choice)]
    if family=="sketches":
        style,verse,chorus,choice=args
        doc["style"]=style
    for turn in range(2 if family=="plans" else 1):
        doc["messages"].append(dict(role="user",text=request))
        mode,plan=d.intent(doc,target)
        parts=d.section_map(doc["lyrics"])
        plan=d.arrange(doc,mode,plan,parts)
        messages,schema,data=d.prompt_for(doc,target,parts,mode,plan)
        grounded=False
        if family=="edits":
            ensure(mode==args[0],mode)
            if mode=="line":
                result=dict(reply=reply,line=after)
            else:
                ensure(plan.get("only")==key,plan)
                result=dict(lines=after.replace("/","\n"),cue=cue,reply=reply)
        elif family=="plans":
            ensure(mode==("insert" if turn else "structure") and plan["part"]==key,plan)
            result=(dict(lines=after.replace("/","\n"),cue=cue,reply=follow) if turn else
                    dict(reply=reply,brief=brief,cue=cue))
        elif family=="sketches":
            ensure(plan.get("order")==["Intro","Verse","Chorus","Outro"],plan)
            result={part:dict(cue=d.TECHNIQUES[part][int(choice)]) for part in plan["order"]}
            result["Verse"]["lines"]=verse.replace("/","\n")
            result["Chorus"]["lines"]=chorus.replace("/","\n")
            result["reply"]=reply
        else:
            ensure(mode in ("advice","auto"),mode)
            result=dict(reply=reply) if mode=="advice" else dict(reply=reply,sections=[],style="")
            if mode=="advice":
                d.check_advice(reply)
            if reference and not (page=="I1" and anchor!="presets" or page=="I5" and anchor!="dynamic range"
                                  or page=="B11" and anchor=="climax" or page=="I7" and anchor=="guideline"):
                ref={name:source[name] for name in ("book","title","page","chapter")}
                ref.update(short=k.BOOKS[source["book"]][1],excerpt=reference)
                d.add_reference(messages,ref)
                grounded=True
        check(result,schema)
        answer=d.build(doc,mode,plan,idx,deepcopy(result))
        changes=answer["changes"]
        if mode in ("advice","auto","structure"):
            ensure(not changes and not answer["style"],"unsolicited edit")
        if mode=="line":
            ensure(len(changes)==1 and changes[0]["start"]==idx and changes[0]["end"]==idx+1,"line scope")
        if family=="edits" and mode=="sketch":
            ensure([c["part"] for c in changes]==[key],"section scope")
        if mode=="insert":
            ensure(len(changes)==1 and changes[0]["start"]==changes[0]["end"]==parts[-1]["start"],"insert position")
        if mode=="sketch" or mode=="insert":
            ensure(answer["lyrics"] and all(2<=len(d.words(x["body"]))<=4 for x in d.section_map(answer["lyrics"])
                                            if x["part"] not in d.INSTRUMENTAL),"line count")
        messages.append(dict(role="assistant",content=encode(result)))
        yield dict(messages=messages),dict(request=request,task=mode,focus=skill,context=doc["lyrics"],
              plan=plan.get("brief",""),locked=doc["locks"],selected_index=idx,
              selected=target,grounded=grounded,source=source,turn=turn+1)
        if mode=="structure":
            doc["messages"].append(dict(answer,role="assistant",text=reply,base=doc["lyrics"]))
            request=approval


def collect():
    index=catalog()
    refs=dict(record for _,record in rows("grounding"))
    bundles={split:[] for split in PARTITIONS.values()}
    source_splits={}
    failures=[]
    for family in FILES:
        for n,row in rows(family):
            try:
                split,page,anchor=row[:3]
                ensure(source_splits.setdefault(page,split)==split,"shared source page")
                source=locate(index,page,anchor)
                for data,meta in sample(family,row,source,refs.get(page)):
                    meta["id"]=f"{family}-{n:03}-{meta['turn']}"
                    meta["split"]=PARTITIONS[split]
                    bundles[meta["split"]].append((data,meta))
            except Exception as exc:
                failures.append(f"{family}:{n} {row[4]} {type(exc).__name__} {exc}")
    ensure(not failures,"\n".join(failures))
    seen=set()
    outputs=set()
    pairs=[]
    for split,items in bundles.items():
        random.Random(718).shuffle(items)
        for number,(data,meta) in enumerate(items,1):
            meta["line"]=number
            messages=data["messages"]
            q=d.norm(messages[1]["content"])
            a=d.norm(messages[2]["content"])
            ensure(q not in seen and a not in outputs,meta["id"]+" duplicate")
            seen.add(q)
            outputs.add(a)
            ensure("momentom" not in encode(data).lower(),"holdout contamination")
            for prev,prev_meta in pairs:
                if split!=prev_meta["split"]:
                    ensure(SequenceMatcher(None,a,prev,autojunk=False).ratio()<.86,"near duplicate targets")
                    ensure(not meta["context"] or meta["context"]!=prev_meta["context"],"shared score")
            pairs.append((a,meta))
    return bundles


def write_jsonl(path,records):
    path.write_text("".join(encode(r)+"\n" for r in records),encoding="utf8",newline="\n")
    return [json.loads(line) for line in path.read_text(encoding="utf8").splitlines()]


def build(dest=OUT):
    return package(collect(),dest)


def package(bundles,dest,version="1.0-pilot",archive_name="seoyun-gemma4-v1.zip",readme="README.md",references=None):
    dest.mkdir(parents=True,exist_ok=True)
    meta=[]
    files=[]
    for split,items in bundles.items():
        name=split+".jsonl"
        data=write_jsonl(dest/name,[data for data,_ in items])
        ensure(data==[r for r,_ in items],"round trip")
        files.append(name)
        meta.extend(m for _,m in items)
    manifest=dict(version=version,base="gemma4:12b",examples=len(meta),splits=Counter(m["split"] for m in meta),
        tasks=Counter(m["task"] for m in meta),books=Counter(m["source"]["title"] for m in meta),
        pages=len({(m["source"]["book"],m["source"]["page"]) for m in meta}),
        paraphrased_context=sum(m["grounded"] for m in meta),review="synthetic_unrated")
    print(json.dumps(manifest,ensure_ascii=False,indent=2))
    write_jsonl(dest/"sources.jsonl",meta)
    (dest/"manifest.json").write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding="utf8")
    files.extend(["sources.jsonl","manifest.json"])
    rows=[dict(**m,record=record,answer=record["messages"][-1]["content"])
          for items in bundles.values() for record,m in items]
    payload=dict(rows=rows,version=manifest["version"],splits=manifest["splits"],
                 books={key:v[1] for key,v in k.BOOKS.items()})
    if references:
        payload["references"]=references
        (dest/"references.json").write_text(json.dumps(references,ensure_ascii=False,indent=2),encoding="utf8")
        files.append("references.json")
    html=(HERE/"review.html").read_text(encoding="utf8")
    (dest/"review.html").write_text(html.replace("/*DATA*/",encode(payload).replace("<",r"\u003c")),encoding="utf8")
    files.append("review.html")
    (dest/"README.md").write_text((HERE/readme).read_text(encoding="utf8"),encoding="utf8")
    files.append("README.md")
    with zipfile.ZipFile(dest/archive_name,"w",zipfile.ZIP_DEFLATED) as archive:
        for file in files:
            archive.write(dest/file,file)
    return files,bundles,manifest


if __name__=="__main__":
    build()
