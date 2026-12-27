from common import *
import csv,zipfile
from html import escape

def build():
    (OUT/'README.md').write_bytes(Path(__file__).with_name('README.md').read_bytes())
    obj=json.loads((OUT/'evaluation.json').read_text('utf8'))
    cfg=json.loads((OUT/'training.json').read_text('utf8'))
    assert cfg["data"]==obj["data"]==check()
    assert obj['adapter']==hashlib.sha256((OUT/'music-tools-v2.gguf').read_bytes()).hexdigest()
    rows=obj['rows']
    assert len(rows)==len({r['id'] for r in rows})==32
    names=dict(lyrics="작사",production="교재",both="둘 다",none="생략",invalid="형식 오류")
    def score(key,group=rows):return sum(r[key]==r["expected"] for r in group)
    fields=("original","before","after","original_app","before_app","after_app")
    groups={k:[r for r in rows if r["expected"]==k] for k in ROUTES}
    summary={k:dict(total=score(k),**{g:score(k,v) for g,v in groups.items()}) for k in fields}
    changes=["유지","개선","하락","오답 유지"]
    def change(r,suffix):
        a=r["before"+suffix]==r["expected"]
        b=r["after"+suffix]==r["expected"]
        return changes[0 if a and b else 1 if b else 2 if a else 3]
    for extra in ('','_app'):
        summary['changes'+extra]={k:sum(change(r,extra)==k for r in rows) for k in changes}
    summary['rules_after']={
        'fixed':sum(r['after_app']==r['expected']!=r['after'] for r in rows),
        'lost':sum(r['after']==r['expected']!=r['after_app'] for r in rows),
    }
    write(OUT/'scores.json',summary)
    print(json.dumps(summary,ensure_ascii=False))
    cases={r['id']:r for r in read(DATA/'cases.jsonl')}
    with (OUT/'comparison.csv').open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.writer(f)
        w.writerow(['문항','요청','곡 메모','선택행','정답','기존 Gemma','동일 엔진 학습 전','동일 엔진 학습 후','기존 앱','규칙 포함 전','규칙 포함 후','앱 판단 주체','단독 변화','규칙 포함 변화'])
        for r in rows:
            c=cases[r['id']]
            w.writerow([r['id'],r['query'],c['note'],c['selected'],r['expected'],*(r[k] for k in fields),r['planner'],change(r,''),change(r,'_app')])
    html="""<!doctype html><html lang="ko"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>도구 선택 평가 · 한 소절</title>
<style>
*{box-sizing:border-box}body{max-width:1050px;padding:34px 4%;margin:auto;font:15px/1.6 'Malgun Gothic',sans-serif;color:#152f26;word-break:keep-all}h1,h2,p{margin:0}h1{font-size:29px;letter-spacing:-.05em;margin:10px 0}small,summary{color:#526a60}summary{cursor:pointer}b,.good{color:#006f4b}.bad{color:#a2451d}header,nav,.flex{display:flex;align-items:center;gap:12px;flex-wrap:wrap}header{justify-content:space-between}nav{margin:25px 0 10px}button,select,input{font:inherit;color:inherit;padding:8px 12px;background:white;border:1px solid #d4e1db;border-radius:9px;max-width:100%}input{flex:1;min-width:150px}button,select{cursor:pointer}button.on{background:#006b4b;color:white}.panel{background:#edf7f2;border-radius:15px;padding:18px 22px;margin:18px 0}h2{font-size:22px;letter-spacing:-.03em}.bar{height:9px;width:100%;background:#dcebe3;border-radius:9px;overflow:hidden;display:flex}.bar i{background:#00835a}.cols{display:grid;grid-template-columns:repeat(4,1fr);gap:15px;margin-top:20px}p{margin:8px 0}article{padding:15px 0;border-top:1px solid #d4e1db}article p{font-size:17px}footer{margin-top:24px}details{margin:7px 0} @media(max-width:640px){.cols{grid-template-columns:1fr 1fr}body{padding:20px}}
</style>
<header><b>한 소절　 /　 도구 선택</b><small>GEMMA 4 12B　·　LoRA v2</small></header>
<h1>같은 디렉 32건, 학습 전후 비교</h1>
<div class="flex"><button id="model">모델 단독</button><button id="app">작업실 규칙 포함</button></div>
<div class="panel" id="score"></div><p id="explain"></p>
<nav><input id="q" placeholder="디렉 검색" aria-label="디렉 검색"><select id="type" aria-label="결과 필터"><option value="">전체 변화</option><option>개선</option><option>하락</option><option>오답 유지</option><option>유지</option></select><select id="who" aria-label="작업실 판단 주체" hidden><option value="">판단 주체 전체</option><option value="model">모델</option><option value="rule">규칙</option></select><small id="count"></small></nav>
<main id="items"></main>
<footer><p>같은 GGUF와 동일한 생성 조건에서 어댑터 강도만 0에서 1로 바꿨어요. ‘기존’은 이전 Ollama 측정이며, 실행 환경에 따라 결과가 달라질 수 있어요. 작업실 규칙 포함 결과는 현재 분기 코드를 재실행한 값이에요. 원래 앱 설정은 유지했어요.</p>
<small>작사는 작사 레퍼런스 검색, 교재는 프로듀싱 교재 검색, 생략은 검색 없이 답하는 경우예요. 이 평가는 네 가지 검색 경로의 정확 일치만 측정해요. 참고 자료의 적합성이나 작사 실력은 별도 평가가 필요해요.</small></footer>
<script>
const {scores,names,rows}=__DATA__;
const $=id=>document.getElementById(id);
function add(p,t,s,cls=''){const n=document.createElement(t);n.textContent=s;n.className=cls;p.append(n);return n}
let suffix='';
function draw(){
 $('model').className=suffix?'':'on';$('app').className=suffix?'on':'';
 const x=scores['before'+suffix],y=scores['after'+suffix],z=scores['original'+suffix],m=scores['changes'+suffix];
 $('who').hidden=!suffix;const p=$('score');p.replaceChildren();
 add(p,'h2',x.total+'/32 ('+(100*x.total/32).toFixed(1)+'%) → '+y.total+'/32 ('+(100*y.total/32).toFixed(1)+'%)');
 add(p,'p','개선 '+m['개선']+'건　·　하락 '+m['하락']+'건　·　두 번 모두 오답 '+m['오답 유지']+'건');
 if(suffix)add(p,'p','학습 후 모델 단독과 비교하면 규칙으로 '+scores.rules_after.fixed+'건을 더 맞히고 '+scores.rules_after.lost+'건을 놓쳤어요.');
 const d=add(p,'div','','cols');
 for(const k of ['lyrics','production','both','none']){
  const a=add(d,'div','');add(a,'b',names[k]+'　'+x[k]+' → '+y[k]+' / 8');
  add(add(a,'div','','bar'),'i','').style.width=y[k]*12.5+'%';
 }
 $('explain').textContent='기존 Ollama 측정 '+z.total+'/32　·　'+(suffix?'규칙이 먼저 결정한 '+rows.filter(r=>r.planner==='rule').length+'건은 모델의 예측을 쓰지 않아요.':'앱의 사전 규칙을 거치지 않고 모델이 직접 고른 결과예요.');
 const list=$('items');list.replaceChildren();
 for(const r of rows){
  const c=r['change'+suffix];
  if((suffix&&$('who').value&&r.planner!==$('who').value)||($('type').value&&c!==$('type').value)||!r.query.toLowerCase().includes($('q').value.toLowerCase()))continue;
  const a=add(list,'article','');
  add(a,'small',r.id+'　/　'+c+(suffix?'　/　'+(r.planner==='rule'?'규칙':'모델'):''));
  add(a,'p',r.query);
  const t=add(a,'div','','flex');add(t,'b','정답　'+names[r.expected]);
  for(const [k,n] of [['before','학습 전'],['after','학습 후']]){const v=r[k+suffix];add(t,'span',n+'　'+names[v],v===r.expected?'good':'bad')}
  if(suffix&&r.planner==='rule'&&r.after!==r.after_app)add(a,'div','학습 후 모델이 직접 골랐다면　'+names[r.after],r.after===r.expected?'good':'bad');
  const e=add(a,'details','');add(e,'summary','입력과 이전 측정');add(e,'small','곡 메모　'+(r.note||'없음')+'　·　선택행　'+(r.selected||'없음')+'　·　기존　'+names[r['original'+suffix]]);
 }
 $('count').textContent=list.children.length+'건';
}
$('model').onclick=()=>{suffix='';draw()};$('app').onclick=()=>{suffix='_app';draw()};$('q').oninput=$('type').oninput=$('who').oninput=draw;draw();
</script></html>"""
    info=[dict(r,change=change(r,''),change_app=change(r,'_app'),note=cases[r['id']]['note'],selected=cases[r['id']]['selected']) for r in rows]
    contents=json.dumps(dict(scores=summary,names=names,rows=info),ensure_ascii=False).replace('<',r'\u003c')
    (OUT/'comparison.html').write_text(html.replace('__DATA__',contents),'utf8')
    with zipfile.ZipFile(OUT/'gemma-route-v2.zip','w',zipfile.ZIP_DEFLATED) as z:
        for f in ['music-tools-v2.gguf','training.json','evaluation.json','scores.json','comparison.html','comparison.csv','route-lora.safetensors','README.md']:
            z.write(OUT/f,f)
if __name__=='__main__':build()
