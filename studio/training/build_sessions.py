"""v3 distills the materials into work on songs. No private history or inference."""
from copy import deepcopy
import json
from itertools import chain
from build_dataset import (HERE,PARTITIONS,FILES,k,d,rows,encode,check,ensure,catalog,locate,
                           sample,package)

OUT=k.ROOT/"outputs/training/music-director-v3"


def evidence(index):
    result={"M282":("E",locate(index,"M282","fade out"))}
    for name in FILES:
        for _,(split,page,anchor,*_) in rows(name):
            if page not in result:
                result[page]=(split,locate(index,page,anchor))
    return result


def turn(doc,n,fields,source,title,history):
    page,focus,q,reply,*extra=fields
    action=extra[0] if extra else ""
    idx=-1
    target=""
    parts=d.section_map(doc["lyrics"])
    part_index=-1
    if ":" in action:
        section,action=action.split(":")
        part_index=int(section)-1
    if action.isdigit():
        # An explicit UI selection. Unqualified rows belong to the last section.
        part=parts[part_index]
        idx=part["start"]+int(action)
        ensure(part["start"]<idx<part["end"],(q,part,idx))
        target=doc["lyrics"].splitlines()[idx]
    doc["messages"].append(dict(role="user",text=q))
    mode,plan=d.intent(doc,target)
    plan=d.arrange(doc,mode,plan,parts)
    messages,schema,_=d.prompt_for(doc,target,parts,mode,plan)
    result=dict(reply=reply)
    if action in ("","style"):
        ensure(mode=="auto",(q,mode))
        result.update(sections=[],style=extra[1] if action else "")
    elif action.isdigit():
        ensure(mode=="line",mode)
        result["line"]=extra[1]
    else:
        key,lines,cue=extra
        section=dict(lines=lines.replace("/","\n"),cue=cue)
        if mode=="insert" or plan.get("only"):
            ensure((plan.get("part") or plan.get("only"))==key,(plan,key))
            result.update(section)
        else:
            result["sections"]=[dict(part=key,**section)]
            if mode=="auto":
                result["style"]=""
    check(result,schema)
    proposal=d.build(doc,mode,plan,idx,deepcopy(result))
    changes=proposal["changes"]
    before=doc["lyrics"]
    if not action or action=="style":
        ensure(not changes and bool(proposal["style"])==bool(action),q)
    else:
        ensure(len(changes)==1,(q,changes))
        c=changes[0]
        lines=before.split("\n") if before else []
        start,end=c["start"],c["end"]
        ensure(c["before"]=="\n".join(lines[start:end]),c)
        if action.isdigit():
            ensure((start,end)==(idx,idx+1),c)
        else:
            ensure(c["part"]==action,c)
        if mode=="insert":
            ensure(start==end,c)
        lines[start:end]=c["after"].split("\n")
        doc["lyrics"]="\n".join(lines)
    messages.append(dict(role="assistant",content=encode(result)))
    meta=dict(request=q,task=mode,focus=focus,context=before,selected=target,selected_index=idx,
              grounded=False,source=source,turn=n,title=title,history=list(history),action=action,
              style=doc["style"],plan="",locked=[])
    item=dict(proposal,role="assistant",text=proposal["reply"],base=before,baseStyle=doc["style"])
    if target:
        item["target"]=target
    if action:
        item["decision"]="스타일 반영함" if action=="style" else changes[0]["part"]+" 반영함"
    if action=="style":
        doc["style"]=proposal["style"]
    doc["messages"].append(item)
    history.append(dict(request=q,reply=item["text"],lyrics=proposal["lyrics"],cue=changes[0]["cue"] if changes else "",
                        style=proposal["style"],decision=item.get("decision","")))
    return dict(messages=messages),meta


def collect_sessions(index):
    bundles={split:[] for split in PARTITIONS.values()}
    refs=evidence(index)
    for _,fields in chain(rows("sessions"),rows("lyric_sessions")):
        if fields[0].startswith("@"):
            code=fields[0][1:]
            title=fields[1]
            doc=dict(lyrics=fields[2].replace("/","\n") if len(fields)>2 else "",
                     artist="",style="",messages=[],locks=[],directions=[])
            history=[]
            continue
        expected,source=refs[fields[0]]
        ensure(code==expected,(fields[0],expected,code))
        record,meta=turn(doc,len(history)+1,fields,source,title,history)
        meta["id"]=f"session-{code}-{len(bundles[PARTITIONS[code]])+1:03}"
        bundles[PARTITIONS[code]].append((record,meta))
    ensure([len(v) for v in bundles.values()]==[102,9,10],"session split")
    for name in ("edits","plans","sketches"):
        for n,row in rows(name):
            code,page,anchor=row[:3]
            for record,meta in sample(name,row,locate(index,page,anchor),None):
                meta["id"]=f"{name}-{n:03}-{meta['turn']}"
                bundles[PARTITIONS[code]].append((record,meta))
    seen=set()
    contexts={}
    for split,items in bundles.items():
        for i,(record,m) in enumerate(items,1):
            m.update(split=split,line=i)
            ensure(m["task"]!="advice","teacher turn")
            ensure(m["id"] not in seen and record["messages"][-1]["content"] not in seen,"duplicate")
            seen.update([m["id"],record["messages"][-1]["content"]])
            for field in (m["context"],m.get("title"),(m["source"]["book"],m["source"]["page"])):
                if field:
                    ensure(contexts.setdefault(field,split)==split,"split leak")
            content=encode(record).casefold()
            for term in ("momentom","서윤","seoyun","한로로","태연","invu","혁오","tomboy","newjeans","ditto"):
                ensure(term not in content,(m["id"],term))
    return bundles


def references_for(bundles):
    refs=json.loads((HERE/"references.json").read_text(encoding="utf8"))
    titles={m.get("title") for cases in bundles.values() for _,m in cases}
    covered=set()
    for ref in refs:
        ensure(ref["url"].startswith("https://"),ref["work"])
        for title in ref["songs"]:
            ensure(title in titles and title not in covered,title)
            covered.add(title)
    for _,fields in rows("lyric_sessions"):
        if fields[0].startswith("@"):
            ensure(fields[1] in covered,fields[1])
    return refs


if __name__=="__main__":
    corpus=collect_sessions(catalog())
    print("session count",len({m["title"] for cases in corpus.values() for _,m in cases if m.get("title")}))
    package(corpus,OUT,"3.0-lyrics","music-director-v3.zip","SESSIONS.md",references_for(corpus))
