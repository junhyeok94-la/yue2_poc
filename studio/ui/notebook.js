'use strict';
// A suggestion stays separate from the song until the director accepts it.
let reviewing=null;
const selectedEdits=new WeakMap();
function showBooks(books){
  toolsMenu(false);
  const examples={
    making:'가사를 부르면 말의 강세가 박자랑 어긋나. 어떻게 붙일까?',
    electronic:'킥과 베이스가 겹치는데 EQ로 어떻게 나눌까?',
    weekhout:'보컬 더블링을 어떻게 녹음해야 해?',
    intro:'보컬에 컴프레서를 쓰면 뭐가 달라져?',
    berklee:'일상 사물 소리를 녹음해서 음악을 만들려면?'
  };
  const p=modal('프로듀싱 자료');
  if(!books.length){node(p,'p','아직 검색할 수 있는 자료가 없어요.');return}
  const total=books.reduce((sum,b)=>sum+b.passages,0);
  node(p,'small','내 PC에서 검색  ·  '+books.length+'권  ·  '+total+'개 구절');
  node(p,'div','음악에 관해 물으면 관련 자료를 찾아요. 아래 질문을 누르면 입력창에서 수정해 볼 수 있어요.','sub');
  for(const b of books){
    const item=node(p,'section','','bookEntry');
    node(item,'strong',b.title);
    node(item,'small','PDF '+b.total+'쪽 중 '+b.pages+'쪽 검색 가능');
    const question=examples[b.id];
    if(question)button(item,question,()=>{
      if($('text').value.trim())return toast('작성 중인 내용을 먼저 보내거나 비워 주세요.');
      $('editor').close();setMode('talk');$('text').value=question;$('text').oninput()
    },'accent')
  }
}
const sectionTitle=l=>/^\s*\[([^\]\n]+)\]\s*$/.exec(l)?.[1];
const syllables=l=>(l.match(/[가-힣]/g)||[]).length;
const stale=(s,m)=>s.lyrics!==m.base||(m.baseStyle!==undefined&&s.style!==m.baseStyle)||
  (m.baseBrief!==undefined&&(s.brief||'')!==m.baseBrief)||(m.baseCues!==undefined&&cueKey(s)!==m.baseCues);
function sectionsOf(text){
  const parts=[];
  text.split('\n').forEach((line,i)=>{
    if(!line.trim())return;
    const part=sectionTitle(line);
    if(part||!parts.length)parts.push({title:part||'가사',i,rows:[]});
    if(!part)parts.at(-1).rows.push({i,line})
  });
  return parts
}
function partPosition(m){
  const parts=sectionsOf(m.base),at=m.plan.after;
  if(!parts.length)return '첫 구간';
  if(at===parts.length)return '곡 끝';
  return (at+1)+'번째 구간 '+parts[at]?.title+' 앞'
}
function proposalSummary(n,m){
  const s=song(),old=stale(s,m);
  if(m.lyricRefs?.length){
    const box=node(n,'details','','reference');
    node(box,'summary','작사 참고  ·  '+m.lyricRefs.map(r=>'〈'+r.song+'〉').join(' '));
    for(const r of m.lyricRefs){
      const label=r.artist+' 〈'+r.song+'〉 · '+(r.year?r.year+' '+(r.genre==='종합'?'올해의 노래':r.genre)+' '+(r.win?'수상':'후보'):'별도 참고곡');
      if(/^https:\/\/koreanmusicawards\.com\/project\//.test(r.url)){
        const a=node(box,'a',label);a.href=r.url;a.target='_blank';a.rel='noopener noreferrer'
      }else node(box,'strong',label);
      if(r.location)node(box,'strong',(r.analysis==='gemma4:12b'?'가사 자동 분석 · 확인 구간 · ':'가사 분석 · ')+r.location);
      if(r.reading)node(box,'p',r.reading);
      if(r.effect)node(box,'p','해석　'+r.effect);
      node(box,'p',(r.reading?'작사 제안　':'키워드 연습　')+r.method)
      if(/^https:\/\/((music\.bugs\.co\.kr\/track\/|www\.genie\.co\.kr\/detail\/songInfo\?xgnm=|lrclib\.net\/api\/get\/)\d+|([a-z0-9-]+\.bandcamp\.com|gasazip\.com|lyricstranslate\.com|mykpop\.jspinyin\.net|allklyrics\.com|www\.lyrics\.co\.kr)\/[^\s]+)$/.test(r.lyricUrl)){
        const a=node(box,'a','가사 확인 ↗');a.href=r.lyricUrl;a.target='_blank';a.rel='noopener noreferrer'
      }
    }
  }
  if(m.toolTrace?.calls?.some(c=>!c.hits)){
    node(n,'small',m.toolTrace.calls.filter(c=>!c.hits).map(c=>c.name==='search_lyrics'?'작사 자료':'교재').join(' · ')+'에서 관련 내용을 찾지 못했어요.','sub')
  }
  if(m.production?.source){
    const {principle,idea,source}=m.production;
    const box=node(n,'details','','reference');
    node(box,'summary',(principle?'프로듀싱 메모':'참고 자료')+'  ·  '+(source.short||source.title)+'  ·  PDF '+source.page+'쪽');
    if(principle)node(box,'p',principle);
    if(idea){
      node(box,'strong','이 곡에 적용한다면');
      node(box,'p',idea)
    }
    const origin=node(box,'details');
    node(origin,'summary',[source.title,source.chapter,'PDF '+source.page+'쪽'].filter(Boolean).join('  ·  '));
    node(origin,'blockquote',source.excerpt).lang='en'
  }
  if(m.plan){
    const b=node(n,'div','','nextPlan');
    node(b,'strong',m.plan.part+'  ·  '+partPosition(m));
    node(b,'div',m.plan.brief);
    if(m.plan.cue)node(b,'div',m.plan.cue,'cue');
    const latest=s.messages.filter(x=>x.role==='assistant'||x.role==='user').at(-1)===m;
    if(!old&&latest&&!m.decision&&!pending.has(doc)){
      button(b,'이 방향으로 진행',()=>{
        if($('text').value.trim())return toast('입력 중인 내용을 먼저 보내거나 비워주세요.');
        setMode('talk');$('text').value='진행해';send()
      })
    }
  }
  if(hasReview(m)){
    const card=button(n,'',()=>{reviewing=m;toggleNotes(true);$('pages').scrollTop=0},'proposalLink');
    const box=node(card,'span');
    node(box,'strong',m.decision|| (old?'이전 제안 보기':'곡 노트에서 검토'));
    node(box,'small',m.noteEdits?[...new Set(m.noteEdits.map(c=>c.number?sectionLabel(sectionsOf(m.base),c.number):noteFields[c.field]))].join('  ·  '):
      m.changes.map(c=>c.part).join('  ·  '));
    card.append(icon('right'))
  }else if(m.lyrics&&!m.changes){
    const legacy=node(n,'details');node(legacy,'summary','이전 가사 제안 보기');
    node(legacy,'p',m.lyrics,'proposal');
    if(!old&&m.lyrics!==s.lyrics)button(n,m.index>=0?'이 줄에 적용':'가사 검토',()=>reviewLyrics(m))
  }
  if(m.style&&m.style!==s.style&&!old)button(n,'스타일 검토',()=>editStyle(m.style))
  const review=button(n,m.feedback?'피드백 수정':'피드백',()=>feedbackFor(m),'feedback');
  review.ariaLabel='이 답변에 피드백 남기기'
}
function feedbackFor(m){
  const p=modal('이 답변에 피드백 남기기');
  node(p,'div',m.text,'sub');
  const rating=select(p,'음악적으로 도움이 됐나요?',{'':'선택 안 함',good:'좋았어요',mixed:'일부만 좋았어요',bad:'다시 써야 해요'},m.feedback?.rating||'');
  const why=field(p,'좋았던 점 또는 고칠 점',m.feedback?.why||'',true);
  const better=field(p,'내가 원한 답이나 가사',m.feedback?.better||'',true);
  const use=node(node(p,'label','내가 고친 답을 학습 후보로 표시 ','check'),'input');
  use.type='checkbox';use.checked=m.feedback?.candidate===true;
  node(p,'small','선택한 경우에만 직전 요청, 당시 원고와 스타일, 내가 고친 답이 로컬 학습 후보에 포함돼요. 자동 학습이나 외부 전송은 없어요.');
  ok(p,'기록 저장',async()=>{
    if(use.checked&&!better.value.trim()){toast('학습 후보로 남길 답을 직접 적어 주세요.');better.focus();return false}
    if(rating.value||why.value.trim()||better.value.trim())m.feedback={rating:rating.value,why:why.value.trim(),better:better.value.trim(),candidate:use.checked};
    else delete m.feedback;
    await save();draw()
  })
}
function notebookTop(p,s){
  const recent=[...s.messages].reverse().find(m=>hasReview(m)&&!m.decision&&!stale(s,m));
  if(reviewing&&!s.messages.includes(reviewing))reviewing=null;
  if(recent||reviewing){
    const tabs=row(p,'noteTabs');
    button(tabs,'현재 원고',()=>{reviewing=null;notes()},!reviewing?'active':'');
    button(tabs,reviewing?.decision||'제안 검토',()=>{reviewing=reviewing||recent;notes()},reviewing?'active':'')
  }
  if(reviewing){
    $('preview').hidden=true;
    if(reviewing.noteEdits)reviewNotes(p,s,reviewing);else review(p,s,reviewing);
    return true
  }
  const tools=row(p,'noteTools');
  button(tools,'대화에서 정리',summarizeNotes,'choice').disabled=pending.has(doc)||!(s.messages.length||s.lyrics);
  node(tools,'small','곡의 방향과 스타일을 검토한 뒤 반영해요.');
  if(s.noteUndo&&notesKey(s)===s.noteUndo.guard){
    const undo=s.noteUndo,answer=s.messages.find(m=>m.proposalId===undo.proposalId);
    if(answer)button(p,'직전 디렉 반영 취소',()=>saveNotes(undo.previous,answer,'',true),'undo')
  }
  const b=row(p,'briefTop');
  node(b,'h3','곡의 방향');button(b,s.brief?'수정':'＋ 메모',()=>{
    const q=modal('곡의 방향'),t=field(q,'대화 내내 기억할 장면, 감정, 편곡과 지킬 것',s.brief||'',true);
    t.maxLength=1000;t.rows=5;
    node(q,'small','곡의 방향은 대화할 때 참고해요. 생성에 반영할 내용은 전체 스타일이나 구간 디렉에 적어 주세요.');
    ok(q,'저장',async()=>{s.brief=t.value.trim();await save();draw()})
  },'push accent');
  if(s.brief)node(p,'div',s.brief,'briefText');
  else node(p,'small','대화에서 기억할 장면과 감정선, 지키고 싶은 것');
  if(s.undo&&s.lyrics===s.undo.after){
    button(p,'직전 제안 적용 취소',async()=>{
      const u=s.undo;
      if(JSON.stringify([s.directions,s.locks])!==u.guard)return toast('디렉이나 잠금이 바뀌었어요. 이력에서 원고를 확인해 주세요.');
      s.lyrics=u.lyrics;s.locks=u.locks;s.directions=u.directions;s.cues=u.cues;
      const m=s.messages.find(m=>m.proposalId===u.proposalId);
      if(m)delete m.decision;
      delete s.undo;s.messages.push({role:'system',text:'직전 제안을 적용하기 전으로 돌렸어요.'});
      await save();draw()
    },'undo')
  }
  return false
}
function scoreView(p,s){
  const parts=sectionsOf(s.lyrics);
  const words=node(p,'div');words.id='words';
  if(!parts.length){node(words,'small','가사를 담으면 한 줄씩 디렉을 남길 수 있어요.');return}
  const chart=node(words,'div','','formMap');
  const total=parts.reduce((n,v)=>n+v.rows.length,0);
  node(words,'small',parts.length+'구간 · 가사 '+total+'행　/　오른쪽은 한글 음절 수');
  for(const part of parts){
    const panel=node(words,'div','','notePart');
    showCues(panel,s,parts,part);
    const nav=button(chart,sectionLabel(parts,parts.indexOf(part)+1),()=>panel.scrollIntoView({block:'nearest',behavior:'smooth'}));
    nav.title=part.title+' 구간으로 이동';
    for(const {line,i} of part.rows){
      const b=button(panel,'',()=>editLine(i),'scoreLine');
      node(b,'span',s.locks.includes(i)?'잠금':String(i+1).padStart(2,'0'));
      node(b,'b',line);node(b,'span',syllables(line)||'','push');
      for(const d of s.directions.filter(v=>v.index===i))node(panel,'p',d.text)
    }
  }
}
function review(p,s,m){
  const closed=!!m.decision||stale(s,m);
  const edits=m.changes;
  if(!selectedEdits.has(m))selectedEdits.set(m,new Set(edits));
  const chosen=selectedEdits.get(m);
  const selectable=!closed;
  const reason=m.decision||(closed?'원고나 곡의 방향이 바뀌어 이전 제안은 읽기만 가능해요.':'반영할 부분을 고르세요. 현재 원고는 그대로예요.');
  node(p,'div',reason,'sub reviewInfo');
  if(m.kept?.length)node(p,'small','잠금 유지 · '+m.kept.join(', '));
  for(const c of edits){
    const block=node(p,'div','','reviewBlock');
    const label=node(block,'label','','editLabel');
    const checked=node(label,'input');checked.type='checkbox';checked.checked=chosen.has(c);
    checked.disabled=closed;
    const action=c.start===c.end?'추가':'수정';
    node(label,'strong',c.part);node(label,'small',action+(action==='추가'&&m.base?' · '+(c.start===m.base.split('\n').length?'맨 뒤':(c.start+1)+'행 앞'):''));
    checked.onchange=()=>{if(checked.checked)chosen.add(c);else chosen.delete(c);refresh()};
    function lyrics(value,cls){
      const a=node(block,'div','',cls);
      for(const l of value.trim().split('\n'))if(!sectionTitle(l)&&l.trim()){
        const r=row(a);node(r,'div',l);
        if(syllables(l))node(r,'small',syllables(l),'push')
      }
      if(!a.children.length)node(a,'small','연주 구간')
    }
    if(c.before)lyrics(c.before,'originalLines');
    lyrics(c.after,'proposedLines');
    if(c.cue)node(block,'div',c.cue,'cue')
  }
  if(!selectable)return;
  const controls=node(p,'div','','reviewBar');
  const apply=button(controls,'',()=>commit(m,[...chosen]),'primary');
  const extra=row(controls);
  if(m.mode==='sketch'&&m.base)button(extra,'원고 뒤에 전체 안 붙이기',()=>commit(m,edits,true),'accent');
  button(extra,'제안 넘기기',async()=>{
    m.decision='넘긴 제안';reviewing=null;await save();draw()
  },'push');
  function refresh(){
    apply.textContent=chosen.size+'개 반영하기';apply.disabled=!chosen.size;
    const append=extra.querySelector('.accent');
    if(append)append.disabled=chosen.size!==edits.length||!!m.kept?.length
  }
  refresh()
}
function mergeEdits(s,chosen){
  const lines=s.lyrics?s.lyrics.split('\n'):[];
  const out=[],map=new Map(),cues=[];
  let cursor=0;
  function keep(until){
    while(cursor<until){map.set(cursor,out.length);out.push(lines[cursor++])}
  }
  for(const c of chosen){
    if(!Number.isInteger(c.start)||!Number.isInteger(c.end)||cursor>c.start||c.start>c.end||c.end>lines.length||
        lines.slice(c.start,c.end).join('\n')!==c.before)throw Error('적용할 위치가 바뀌었어요. 원고를 다시 확인하세요.');
    keep(c.start);
    const next=c.after.split('\n'),offset=out.length;
    if(c.cue)cues.push({part:c.part,start:offset+Math.max(0,next.findIndex(l=>!!sectionTitle(l))),cue:c.cue});
    // Match identical rows within this replacement only. Repeated choruses stay independent.
    let j=0;
    for(let i=c.start;i<c.end;i++){
      const k=next.indexOf(lines[i],j);
      if(k!==-1){map.set(i,offset+k);j=k+1}
    }
    out.push(...next);cursor=c.end
  }
  keep(lines.length);
  for(const c of s.cues||[])if(map.has(c.start)){
    const start=map.get(c.start),at=cues.findIndex(t=>t.start===start&&t.part===c.part);
    if(at<0)cues.push({...c,start});else cues[at]={...c,...cues[at]}
  }
  const locks=s.locks.map(i=>map.get(i));
  if(locks.some(i=>i===undefined))throw Error('잠금 행을 바꾸는 제안은 적용할 수 없어요.');
  const lyrics=out.join('\n');
  if(lyrics.length>12000||!lyrics.trim())throw Error('가사 길이를 확인해 주세요.');
  const directions=s.directions.map(d=>({...d,index:map.get(d.index)??-1}));
  return {lyrics,locks,directions,cues}
}
async function commit(m,chosen,append=false){
  const s=song();
  if(m.decision||stale(s,m)||!chosen.length)return;
  const changes=m.changes.filter(c=>chosen.includes(c));
  let next;
  if(append){
    const end=s.lyrics.split('\n').length;
    next=mergeEdits(s,[{start:end,end,before:'',after:'\n'+m.lyrics}]);
    const appended=sectionsOf(m.lyrics);
    appended.forEach((part,i)=>{
      const cue=m.arrangement?.[i]?.cue;
      if(cue)next.cues.push({start:end+1+part.i,part:part.title,cue})
    })
  }else next=mergeEdits(s,changes);
  const moved=next.directions.filter((d,i)=>d.index<0&&s.directions[i].index>=0);
  if(moved.length&&!confirm('사라질 행의 디렉 '+moved.length+'개를 보관함으로 옮길까요?'))return;
  const backup=structuredClone(s);
  m.proposalId=m.proposalId||id();
  s.undo={lyrics:s.lyrics,directions:s.directions,locks:s.locks,cues:s.cues||[],after:next.lyrics,
          guard:JSON.stringify([next.directions,next.locks]),proposalId:m.proposalId};
  Object.assign(s,next,{mode:'talk',idx:-1});
  m.decision=append?'원고 뒤에 추가함':changes.map(c=>c.part).join(' · ')+' 반영함';
  s.messages.push({role:'system',label:'곡 노트',text:m.decision});
  if(!s.title)s.title=caption(s);
  reviewing=null;
  try{await save()}catch(e){Object.assign(s,backup);if(!backup.undo)delete s.undo;draw();throw e}
  draw();$('pages').scrollTop=0
}
