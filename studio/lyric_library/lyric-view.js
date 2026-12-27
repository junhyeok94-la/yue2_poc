'use strict';
function startLibrary({rows,genres,exercises,unresolved,studies,pending}){
const el=id=>document.getElementById(id);
function add(p,t,s){const n=document.createElement(t);n.textContent=s;p.append(n);return n}
function link(p,text,url){const a=add(p,'a',text+' ↗');a.href=url;a.target='_blank';a.rel='noopener noreferrer'}
function count(list){return new Set(list.map(r=>r.work)).size}
const category=r=>r.genre==='종합'?'올해의 노래':r.genre;
const status=r=>r.win===null?'':r.win?'수상':'후보';
const tags=r=>[...new Set([...(r.terms||[]),...r.tags])];
rows.sort((a,b)=>Number(!!b.method)-Number(!!a.method)||b.year-a.year||Number(b.win)-Number(a.win));
const byKey=new Map(studies.map(r=>[r.key,r]));
const collected=studies.filter(r=>r.year).length;
el('intro').textContent='한국대중음악상 2004–2026　·　'+count(rows)+'곡 중 '+collected+'곡 분석　·　보류 '+pending.length+'곡　·　별도 참고 '+(studies.length-collected)+'곡';
for(const g in genres)add(el('genre'),'option',g==='종합'?'올해의 노래':g).value=g;
for(const y of new Set(rows.map(r=>r.year).sort((a,b)=>b-a)))add(el('year'),'option',y);
add(el('audit'),'p','곡명을 확정하지 못해 제외한 기록');
for(const r of unresolved)link(add(el('audit'),'p',''),r.year+' '+r.raw,r.url);
add(el('audit'),'p','수상 표기와 당시 보도를 대조한 기록');
for(const r of rows.filter(r=>r.check))link(add(el('audit'),'p',''),r.year+' '+r.artist+' · '+r.song,r.check);
function card(r,btn){
  const p=el('card');p.replaceChildren();el('list').querySelector('.on')?.classList.remove('on');btn.classList.add('on');
  add(p,'small',[r.year,category(r),status(r)].filter(Boolean).join('　/　'));
  add(p,'h2',r.song);add(p,'b',r.artist);
  if(r.reason){
    add(p,'h3','분석 보류');add(p,'p',r.reason);
    if(r.source)link(p,'대조 출처',r.source);
    link(p,'공식 기록',r.url);
    return
  }
  if(r.lyricUrl){
    if(r.writer)add(p,'small','　작사 '+r.writer);
    if(r.analysis!=='editorial'){
      add(p,'p','확인 구간 · '+(r.analysis==='gemma4:12b'?'Gemma 4 자동 분석':'편집 분석'));
      add(p,'small',r.location);
      if(r.evidence){
        add(p,'h3','같은 낱말이 다시 나오는 자리');
        add(p,'small','확인한 텍스트를 낱말 수로 삼등분했어요. 앞 → 중간 → 뒤 순서예요.');
        add(p,'p',r.evidence);
      }
      add(p,'h3','가사에서 관찰한 점');
    }else add(p,'h3','가사에서 관찰한 점 · '+r.location);
    add(p,'p',r.reading);
    add(p,'h3','왜 이 대목이 남을까');add(p,'p',r.effect);
    add(p,'h3','다른 곡에 적용하기');add(p,'p',r.method);
    if(r.demo){add(p,'h3','새로 쓴 예문');add(p,'blockquote',r.demo.split(' / ').join('\n'))}
    if(r.sourceSong&&(r.sourceSong!==r.song||r.sourceArtist!==r.artist))add(p,'p','출처 표기　'+r.sourceArtist+' · '+r.sourceSong);
    const host=new URL(r.lyricUrl).hostname;
    link(p,'가사 확인 · '+({'www.genie.co.kr':'지니','music.bugs.co.kr':'벅스','lrclib.net':'LRCLIB'}[host]||host),r.lyricUrl);
    if(r.url)link(p,'수상·후보 기록',r.url);
    return
  }else if(r.method){
    add(p,'h3','선정평에서 읽은 점');add(p,'p',r.reading);
    add(p,'h3','내 곡에 써보기');add(p,'p',r.method);
    add(p,'h3','새로 쓴 예문');add(p,'blockquote',r.demo.split(' / ').join('\n'));
  }else{
    const t=Object.keys(exercises).find(t=>r.tags.includes(t));
    if(t){add(p,'h3','키워드로 해보는 연습 · '+t);add(p,'p',exercises[t]);add(p,'small','같은 키워드에 공통으로 제안하는 연습입니다.')}
    else add(p,'p','수상·후보 정보만 확인한 기록입니다.');
  }
  if(r.tags.length)add(p,'p','선정평 키워드　'+r.tags.join(' · '));
  const study=byKey.get(r.studyKey);
  if(study)buttonForStudy(p,study);
  const related=rows.filter(x=>x!==r&&x.work===r.work);
  if(related.length){
    const other=add(p,'div','같은 곡　');
    for(const x of related){
      const b=add(other,'button',category(x)+' · '+status(x));b.id='pair';
      b.onclick=()=>{reset();render(x)}
    }
  }
  link(p,'공식 기록',r.url);
  if(r.check)link(p,'수상 여부 대조 기사',r.check);
}
function buttonForStudy(p,study){
  const b=add(add(p,'p',''),'button','가사 분석 보기');
  b.onclick=()=>{reset();el('kind').value='lyrics';render(study)}
}
const ids=['q','genre','year','award','kind'];
function reset(){for(const id of ids)el(id).value=''}
function render(pick){
  const [q,g,y,w,k]=ids.map(id=>el(id).value);
  const words=q.toLowerCase().split(/\s+/).filter(Boolean);
  const lyrics=k==='lyrics'||k==='new',held=k==='pending';
  const match=r=>(!g||r.genre===g)&&(!y||r.year==y)&&(!w||status(r)===w);
  const awards=rows.filter(match);
  const linked=new Map(awards.map(r=>[lyrics?r.studyKey:r.work,r]));
  const basic=lyrics||held?(held?pending:studies).filter(r=>!r.year?match(r):linked.has(held?r.work:r.key)):awards;
  const list=basic.filter(r=>(k==='lyrics'||held||k==='new'&&r.analysis!=='editorial'||!k||k==='note'&&r.method||k==='tag'&&r.tags.length)&&words.every(t=>[r.artist,r.song,r.sourceArtist,r.sourceSong,r.writer,...(lyrics?r.terms:tags(r)),r.location,r.reading,r.effect,r.method,r.demo,r.reason].join(' ').toLowerCase().includes(t)));
  const info=el('insight');info.replaceChildren();
  add(info,'b',lyrics?'원곡에서 새 가사로':held?'작사 검색에서 제외한 곡':g||'한국대중음악상 기록');
  add(info,'p',lyrics?'노랫말을 확인한 구간을 바탕으로 썼어요. 자동 분석은 해석이 다를 수 있어요. 낱말 수와 반복 횟수는 확인한 구간에서만 계산했어요.':held?'원곡의 가사를 충분히 확인하지 못한 경우에는 선정평으로 대신 분석하지 않아요.':genres[g]||'선정평 기반 메모는 감상 자료예요. 작업실의 작사 도구는 가사를 확인한 분석만 사용해요.');
  const freq={};for(const r of basic)for(const t of r.tags)freq[t]=(freq[t]||0)+1;
  const top=Object.entries(freq).sort((a,b)=>b[1]-a[1]).slice(0,5);
  if(!lyrics&&!held&&top.length)add(info,'small','부문·연도·수상 조건 내 '+basic.length+'건의 선정평 키워드　'+top.map(([t,n])=>t+' '+n).join(' · '));
  el('count').textContent=lyrics||held?(held?'분석 보류 ':'가사 분석 ')+list.length+'곡':'결과 '+list.length+'건　/　수상 '+list.filter(r=>r.win).length+'　후보 '+list.filter(r=>!r.win).length;
  const l=el('list');l.replaceChildren();el('card').replaceChildren();
  if(!list.length){add(el('card'),'p','조건에 맞는 기록이 없어요.');const b=add(el('card'),'button','전체 기록에서 다시 검색');b.onclick=()=>{reset();el('q').value=q;render()};return}
  let target;for(const r of list){
    const award=(lyrics||held)&&!match(r)&&linked.get(held?r.work:r.key);
    const view=award?{...r,genre:award.genre,win:award.win,url:award.url}:r;
    const b=add(l,'button','');add(b,'small',[view.year,category(view),status(view),held?'보류':lyrics||r.studyKey?'가사 분석':r.method?'선정평 메모':''].filter(Boolean).join(' · '));
    add(b,'span',r.artist+'  〈'+r.song+'〉');b.onclick=()=>card(view,b);if(r===pick)target=b;
  }
  (target||l.firstChild).click();l.scrollTop=target?target.offsetTop-l.offsetTop:0;
}
for(const id of ids)el(id).oninput=()=>render();
el('reset').onclick=()=>{reset();render()};
render();
}
if(window.library)startLibrary(window.library);
else fetch('/lyric-data').then(r=>r.json()).then(startLibrary).catch(()=>{document.getElementById('intro').textContent='자료를 불러오지 못했어요.'});
