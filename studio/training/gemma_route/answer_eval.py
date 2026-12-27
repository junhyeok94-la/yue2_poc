"""Paired end-to-end evaluation in disposable documents. No writes to the studio DB."""
from common import *
from unittest.mock import patch
import director
import music_tools
import knowledge

DEST=OUT.parent/'gemma-answers-v2'
DEST.mkdir(exist_ok=True)
CONTROL=(10,12,22,26,28,32)
SEED=124

def query(messages,schema,scale,planning):
    body=dict(model='gemma4',messages=messages,seed=SEED,temperature=0,
              max_tokens=48 if planning else 1450,
              chat_template_kwargs={'enable_thinking':False},
              response_format={'type':'json_schema','json_schema':dict(
                  name='route' if planning else 'response',strict=True,schema=schema)},
              lora=[dict(id=0,scale=scale)])
    if not planning:
        body['repeat_penalty']=1.08
    response=post('/v1/chat/completions',body)['choices'][0]
    if response['finish_reason']=='length':
        raise ValueError('제안이 너무 길어요. 구간을 나눠 요청해 주세요.')
    return json.loads(response['message']['content'])

def generate(case,scale,disable=False):
    selected=case['selected']
    doc=dict(messages=[dict(role="user",text=case["request"])],lyrics=selected,style="",
             title="",artist="",brief=case["note"],locks=[],directions=[])
    calls=[]
    evidence={}
    def infer(messages,schema,model):
        planning=schema is music_tools.SCHEMA
        digest=hashlib.sha256(json.dumps([messages,schema],ensure_ascii=False).encode()).hexdigest()
        calls.append(dict(kind='route' if planning else 'write',sha256=digest))
        if disable and planning:
            return {'route':'none'}
        return query(messages,schema,scale,planning)
    use=music_tools.use
    def capture(*args):
        trace,refs,source=use(*args)
        if disable:
            trace['planner']='control'
        evidence.update(trace=trace,refs=refs,source=source,task=args[1])
        return trace,refs,source
    with patch.object(director,'infer',infer),patch.object(music_tools,'use',capture):
        result=director.chat(doc,selected,0 if selected else -1)
    for key in ('lyricRefs','toolTrace','changes'):
        result.pop(key,None)
    if 'production' in result:
        result['production'].pop('source',None)
    return dict(id=case['id'],scale=scale,control=disable,evidence=evidence,answer=result,calls=calls)

def run():
    base=json.loads((OUT/'evaluation.json').read_text('utf8'))
    assert base['data']==check() and base['base']==weights().name
    assert base['adapter']==hashlib.sha256((OUT/'music-tools-v2.gguf').read_bytes()).hexdigest()
    cases=[c for c in read(DATA/'cases.jsonl') if c['split']=='test']
    assert [c['id'] for c in cases]==[r['id'] for r in base['rows']] and len(cases)==32
    meta=dict(data=check(),base=base['base'],adapter=base['adapter'],seed=SEED,temp=0,controls=CONTROL,
              books=knowledge.library(),script=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    meta=json.loads(json.dumps(meta))
    if (DEST/'run.json').exists():
        assert json.loads((DEST/'run.json').read_text('utf8'))==meta
    write(DEST/'run.json',meta)
    order=list(CONTROL)+[i for i in range(1,33) if i not in CONTROL]
    for side,scale,subset in [('before',0.,order),('after',1.,order),('control',0.,CONTROL)]:
        post('/lora-adapters',[dict(id=0,scale=scale)])
        active=requests.get(API+'/lora-adapters',timeout=10).json()
        assert len(active)==1 and active[0]['scale']==scale
        for i in subset:
            case=cases[i-1]
            file=DEST/(case['id']+'-'+side+'.json')
            if file.exists():
                continue
            t=time.time()
            row=generate(case,scale,side=='control')
            trace=row['evidence']['trace']
            assert trace['planner'] in ('model','optout','control'),trace
            tmp=file.with_suffix('.tmp')
            write(tmp,row)
            tmp.replace(file)
            print(side,i,trace['route'],trace['calls'],row['answer']['mode'],round(time.time()-t,1),flush=True)
if __name__=='__main__':
    with server('answer-eval',True,OUT/'music-tools-v2.gguf'):
        run()
