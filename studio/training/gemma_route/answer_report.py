"""Build a local-only paired review with no book excerpts or model weights."""
import csv
from collections import Counter
from answer_review import CASES,blind,load,describe
from answer_eval import DEST,CONTROL
from common import *
import knowledge

HERE=Path(__file__).parent
ARMS=('before','after')
def public(r):
    ev=r['evidence']
    s=ev['source']
    refs=[dict(name=ref['artist']+' 〈'+ref['song']+'〉',body=ref['method'],effect=ref['effect']) for ref in ev['refs']]
    if s:
        refs.append(dict(name=s['short']+' · PDF '+str(s['page'])+'쪽',body=knowledge.summary(s) or s.get('chapter','')))
    return dict(route=ev['trace']['route'],planner=ev['trace']['planner'],task=ev['task'],calls=ev['trace']['calls'],
                refs=refs,answer=r['answer'])

def review():
    notes={}
    for line in (HERE/'review.psv').read_text('utf8').splitlines():
        if not line or line.startswith('#'): continue
        number,left,right,comment=line.split('|')
        i=int(number)
        assert i not in notes
        def parse(raw):
            if raw=='-':return []
            scores=list(map(int,raw))
            assert len(scores)==3 and max(scores)<=2
            return scores
        scores={arm:parse(raw) for arm,raw in zip(blind(i).values(),(left,right))}
        notes[i]=dict(scores=scores,comment=comment)
    assert len(notes)==32
    return notes

def build():
    meta=json.loads((DEST/'run.json').read_text('utf8'))
    assert meta['data']==check()
    assert meta['adapter']==hashlib.sha256((OUT/'music-tools-v2.gguf').read_bytes()).hexdigest()
    assert meta['script']==hashlib.sha256((HERE/'answer_eval.py').read_bytes()).hexdigest()
    notes=review()
    controls={int(x.split('|')[0]):x.split('|')[1] for x in (HERE/'control.psv').read_text('utf8').splitlines() if x}
    assert set(controls)==set(CONTROL)
    data=[]
    for i,c in enumerate(CASES,1):
        pair=dict(num=i,question=c['request'],note=c['note'],line=c['selected'],target=c['route'],
                  order=blind(i),**notes[i])
        for k in (*ARMS,'control'):
            r=load(i,k)
            if k=='control' and i not in CONTROL:
                assert not r
                continue
            assert r['id']==c['id'] and r['scale']==float(k=='after') and r['control']==(k=='control')
            assert r['answer']['reply'] and any(x['kind']=='write' for x in r['calls'])
            ev=r['evidence']
            assert ev['trace']['planner'] in ('model','optout','control')
            if k=='control':
                assert not ev['trace']['calls']
                pair['controlNote']=controls[i]
            else:
                assert bool(pair['scores'][k])==(c['route']!='none')
            pair[k]=public(r)
        if pair['before']['answer']==pair['after']['answer'] and pair['before']['refs']==pair['after']['refs']:
            assert pair['scores']['before']==pair['scores']['after'],i
        pair['delta']=sum(pair['scores']['after'])-sum(pair['scores']['before'])
        data.append(pair)
    scored=[r for r in data if r['target']!='none']
    assert len(data)==32 and len(scored)==24
    totals={}
    for k in ARMS:
        totals[k]=dict(routes=sum(r[k]['route']==r['target'] for r in data),
            owners=dict(Counter(r[k]['planner'] for r in data)),
            metrics=[sum(r['scores'][k][a] for r in scored) for a in range(3)],
            groups={g:sum(sum(r['scores'][k]) for r in scored if r['target']==g) for g in ROUTES[:3]},
            returned={tool:sum(c['hits']>0 for r in data for c in r[k]['calls'] if c['name']==tool)
                      for tool in ['search_lyrics','search_production']},
            requested=dict(Counter(c['name'] for r in data for c in r[k]['calls'])))
    totals.update(better=sum(r['delta']>0 for r in scored),worse=sum(r['delta']<0 for r in scored),
        tied=sum(r['delta']==0 for r in scored),sameRoute=sum(r['before']['route']==r['after']['route'] for r in data))
    print(json.dumps(totals,ensure_ascii=False,indent=2))
    bundle=dict(totals=totals,rows=data)
    write(DEST/'results.json',bundle)
    with (DEST/'results.csv').open('w',encoding='utf-8-sig',newline='') as out:
        w=csv.writer(out)
        w.writerow(['번호','디렉','정답','도구 전','도구 후','요청 전','구체성 전','자료 전','요청 후','구체성 후','자료 후','평가','학습 전','학습 후','검색 생략','검색 영향'])
        for r in data:
            i=r['num']
            w.writerow([i,r['question'],r['target'],*(r[k]['route'] for k in ARMS),
                 *(s for k in ARMS for s in (r['scores'][k] or ['']*3)),r['comment'],
                 *(describe(load(i,k)) for k in ARMS),describe(load(i,'control')) if i in CONTROL else '',controls.get(i,'')])
    html=(HERE/'answers.html').read_text('utf8')
    (DEST/'comparison.html').write_text(html.replace('__BUNDLE__',json.dumps(bundle,ensure_ascii=False).replace('<',r'\u003c')),'utf8')
    (DEST/'README.md').write_bytes((HERE/'answer_eval.md').read_bytes())

if __name__=='__main__':build()
