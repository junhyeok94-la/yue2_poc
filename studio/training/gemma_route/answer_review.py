"""Read the saved model outputs without exposing adapter labels during editorial review."""
import hashlib,json,sys
from pathlib import Path
from answer_eval import DEST, DATA, read, CONTROL
import knowledge

CASES=[c for c in read(DATA/'cases.jsonl') if c['split']=='test']
def load(i,arm):
    file=DEST/f'test-{i:03}-{arm}.json'
    if file.exists():
        return json.loads(file.read_text('utf8'))

def blind(i):
    arms=['before','after']
    if hashlib.sha256(f'listening-room:{i}'.encode()).digest()[0]%2:
        arms.reverse()
    return dict(zip('AB',arms))

def describe(r):
    ans=r['answer']
    tokens=[ans['reply'],ans.get('lyrics'),ans.get('style')]
    tokens.extend(x['part']+' '+x['cue'] for x in ans.get('arrangement',[]))
    if ans.get('plan'):
        tokens.extend([ans['plan']['brief'],ans['plan'].get('cue')])
    if ans.get('production'):
        tokens.extend([ans['production'].get(k) for k in ('principle','idea')])
    return '\n'.join(t.strip() for t in tokens if t and t.strip())

def refs(r):
    ev=r['evidence']
    items=[x['song']+' / '+x['method'] for x in ev['refs']]
    if ev['source']:
        s=ev['source']
        items.append(s['short']+str(s['page'])+' '+(knowledge.summary(s) or s['excerpt'][:200]))
    return ' | '.join(items)

if __name__=='__main__':
    for i in map(int,sys.argv[1:]):
        c=CASES[i-1]
        a,b=[load(i,v) for v in blind(i).values()]
        if not a or not b:continue
        print(i,c['request'],c['note'])
        print('근거',refs(a))
        print('A',describe(a))
        if refs(b)!=refs(a):print('근거 B',refs(b))
        print('B',describe(b) if describe(b)!=describe(a) else '=')
        if i in CONTROL and (ctrl:=load(i,'control')):
            print('검색 생략',describe(ctrl))
