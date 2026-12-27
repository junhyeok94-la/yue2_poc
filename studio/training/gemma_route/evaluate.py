"""Paired deterministic inference with one native GGUF engine and explicit LoRA scales."""
from common import *
from probe import answer
import music_tools

def evaluate():
    training=json.loads((OUT/'training.json').read_text("utf8"))
    assert training['data']==check() and training['base']==weights().name
    adapter=OUT/'music-tools-v2.gguf'
    version=hashlib.sha256(adapter.read_bytes()).hexdigest()
    cases=[r for r in read(DATA/'cases.jsonl') if r['split']=='test']
    frozen=[r for r in read(DATA/'baseline.jsonl') if r['id'].startswith('test-')]
    tests=read(DATA/'test.jsonl')
    assert len(tests)==len(cases)==len(frozen)==32
    rows=[]
    for r,original,example in zip(cases,frozen,tests):
        m=example['messages']
        assert r['id']==original['id'] and original['expected']==r['route']==json.loads(m[2]['content'])['route']
        assert m[:2]==music_tools.planning_prompt(json.loads(m[1]['content']),r["task"])
        rows.append(dict(id=r['id'],query=r['request'],expected=r['route'],original=original['model'],original_app=original['app']))
    with server('evaluation',True,adapter):
        print('Server ready',flush=True)
        for key,scale in [('before',0.0),('after',1.0)]:
            post('/lora-adapters',[dict(id=0,scale=scale)])
            active=requests.get(API+'/lora-adapters',timeout=10).json()
            print(key,active,flush=True)
            assert len(active)==1 and active[0]['scale']==scale
            for idx,(row,example) in enumerate(zip(rows,tests)):
                prompt=example['messages'][:2]
                state=json.loads(prompt[1]['content'])
                raw=answer(prompt,scale)
                try:
                    val=json.loads(raw)
                    assert set(val)=={'route'} and val['route'] in ROUTES
                    pred=val['route']
                except (AssertionError,ValueError,TypeError,KeyError):
                    pred='invalid'
                app,planner=historical_decision(frozen[idx],pred)
                row.update({key:pred,key+'_app':app,'planner':planner})
                write(OUT/'partial.json',dict(engine=version,rows=rows))
                if (idx+1)%8==0:print(key,idx+1,sum(z.get(key)==z['expected'] for z in rows),flush=True)
    write(OUT/'evaluation.json',dict(adapter=version,data=check(),base=training['base'],rows=rows))
    print({k:sum(z[k]==z['expected'] for z in rows) for k in ('original','before','after','original_app','before_app','after_app')})
if __name__=='__main__':evaluate()
