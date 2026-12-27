'use strict';
const noteFields={brief:'곡의 방향',style:'전체 스타일',vocal:'가창',emotion:'감정',melody:'선율과 코드',rhythm:'리듬',arrangement:'편곡',harmony:'화음',cue:'연출 메모'};
const taskLabels={writeLyrics:'작사',compose:'작곡',arrange:'편곡',vocal:'보컬 디렉팅',direct:'구간 디렉팅',summary:'곡 노트 정리'};
const taskExamples={
  writeLyrics:'두 사람이 헤어진 날의 장면을 벌스 가사로 써줘',
  compose:'후렴 첫 두 마디의 멜로디와 코드 진행을 제안해줘',
  arrange:'프리코러스에서 드럼을 빼고 건반만 남겨줘',
  vocal:'첫 마디를 속삭이듯 시작하고 마지막 음에서만 힘을 줘',
  direct:'가창, 감정, 리듬과 악기 구성을 제안해줘'
};
const sectionFields=['vocal','emotion','melody','rhythm','arrangement','harmony','cue'];
const cueAt=(s,part)=>(s.cues||[]).find(c=>c.start===part.i&&c.part===part.title);
const cueKey=s=>JSON.stringify(s.cues||[]);
const notesKey=s=>JSON.stringify([s.lyrics,s.brief||'',s.style,s.cues||[]]);
const hasReview=m=>m.changes?.length||m.noteEdits?.length;
function sectionLabel(parts,n){
  const title=parts[n-1]?.title||'가사';
  const count=parts.filter(p=>p.title===title).length;
  return count>1?title+' '+parts.slice(0,n).filter(p=>p.title===title).length+'/'+count:title
}
function taskMenu(number=-1){
  toolsMenu(false);
  const p=modal(number>0?sectionLabel(sectionsOf(song().lyrics),number)+' 디렉':'어떤 작업을 할까요?');
  node(p,'small','이번 메시지에만 적용돼요. 평소에는 대화 내용에 맞춰 제안해요.');
  for(const key of number>0?['direct','vocal','compose','arrange']:['writeLyrics','compose','arrange','vocal']){
    const b=button(p,'',()=>{$('editor').close();setMode(key,number)},'taskChoice');
    node(b,'strong',taskLabels[key]);node(b,'small',taskExamples[key])
  }
}
function listeningNotes(p,s){
  if(!s.brief&&!s.cues?.length)return;
  const box=node(p,'details');node(box,'summary','곡의 방향과 구간 디렉');
  if(s.brief)node(box,'p',s.brief,'pre');
  const parts=sectionsOf(s.lyrics);
  parts.forEach((part,i)=>{
    const cue=cueAt(s,part);if(!cue)return;
    node(box,'strong',sectionLabel(parts,i+1));
    for(const key of sectionFields)if(cue[key])node(box,'p',noteFields[key]+' · '+cue[key],'sub')
  })
}
function summarizeNotes(){
  if(pending.has(doc)||rec)return toast('진행 중인 작업을 먼저 마쳐 주세요.');
  if($('text').value.trim())return toast('작성 중인 메시지를 먼저 보내거나 비워주세요.');
  setMode('summary');
  $('text').value='지금까지 대화와 원고에서 정한 곡의 방향과 전체 스타일을 정리해줘.';
  return send()
}
function editCues(part,number){
  const s=song(),base=notesKey(s);
  const p=modal(sectionLabel(sectionsOf(s.lyrics),number)+' 디렉');
  if(part.rows.length)node(p,'p',part.rows[0].line,'quote');
  node(p,'small','저장한 구간 디렉은 YuE2로 새 테이크를 만들 때 스타일과 ABC 악보에 반영해요. 생성 전 확인에서 끌 수 있어요.');
  const prior=cueAt(s,part),inputs={};
  const examples=['첫 음은 숨을 섞고 끝음은 가볍게','태연한 척하다 마지막에 흔들리기','하행 선율, 마지막 마디는 반종지','첫 음을 반 박 늦게','둘째 줄부터 베이스 진입','마지막 두 음에만 3도 위 화음','그 밖에 기억할 것'];
  for(const [i,k] of sectionFields.entries()){
    const input=inputs[k]=field(p,noteFields[k],prior?.[k]||'',true);
    input.className='cueInput';input.rows=2;input.maxLength=k==='cue'?1000:300;input.placeholder=examples[i]
  }
  ok(p,'디렉 저장',async()=>{
    if(s!==song()||notesKey(s)!==base)throw Error('원고가 바뀌었어요. 구간을 다시 열어 주세요.');
    const cue={start:part.i,part:part.title};
    for(const [k,v] of Object.entries(inputs))if(v.value.trim())cue[k]=v.value.trim();
    const cues=(s.cues||[]).filter(c=>c!==prior);
    if(sectionFields.some(k=>cue[k]))cues.push(cue);
    await saveNotes({cues})
  })
}
function showCues(panel,s,parts,part){
  const n=parts.indexOf(part)+1,head=row(panel,'partHead');
  node(head,'strong',sectionLabel(parts,n));
  const saved=cueAt(s,part);
  button(head,saved?'디렉 수정':'＋ 디렉',()=>editCues(part,n),'push');
  button(head,'AI와 디렉',()=>taskMenu(n),'accent');
  if(!saved)return;
  const box=node(panel,'dl','','cueSheet');
  for(const key of sectionFields)if(saved[key]){
    node(box,'dt',noteFields[key]);node(box,'dd',saved[key])
  }
}
function notesCopy(s){
  return {brief:s.brief||'',style:s.style,cues:structuredClone(s.cues||[])}
}
async function saveNotes(patch,m=null,decision='',undo=false){
  const d=doc,s=song(),before=structuredClone(s),scroll=$('pages').scrollTop;
  const previous=notesCopy(s);
  if(m){
    if(undo)delete m.decision;
    else{m.proposalId=m.proposalId||id();m.decision=decision}
    s.messages.push({role:'system',label:'곡 노트',text:undo?'직전 디렉 제안을 적용하기 전으로 돌렸어요.':decision})
  }
  Object.assign(s,patch);
  if(m&&!undo)s.noteUndo={previous,guard:notesKey(s),proposalId:m.proposalId};
  else delete s.noteUndo;
  if(patch.cues)delete s.undo;
  try{await save(d)}catch(e){d.body=before;if(doc===d){reviewing=null;draw()}throw e}
  if(doc===d){reviewing=null;draw();$('pages').scrollTop=m?0:scroll}
}
function reviewNotes(p,s,m){
  const closed=!!m.decision||stale(s,m);
  const parts=sectionsOf(s.lyrics),items=[];
  node(p,'strong',taskLabels[m.mode]||'곡 노트 제안');
  node(p,'p',m.decision||(closed?'제안 뒤 원고나 디렉이 변경됐어요. 다시 요청해 주세요.':'반영할 항목을 고르고 내용을 다듬어 주세요. 가사는 그대로 유지돼요.'),'sub');
  const refresh=()=>{const n=items.filter(x=>x.check.checked).length;apply.disabled=!n;apply.textContent=n?'선택한 '+n+'개 반영':'항목을 선택해 주세요'};
  for(const edit of m.noteEdits){
    const block=node(p,'div','','reviewBlock'),label=node(block,'label','','editLabel');
    const check=node(label,'input');check.type='checkbox';check.checked=true;check.disabled=closed;
    const title=(edit.number?sectionLabel(sectionsOf(m.base),edit.number)+' · ':'')+noteFields[edit.field];
    node(label,'strong',title);
    if(edit.before)node(block,'div',edit.before,'originalLines');
    const value=node(block,'textarea','','noteProposal');
    value.setAttribute('aria-label',title+' 제안');value.rows=Math.min(6,Math.max(2,Math.ceil(edit.after.length/28)+1));
    value.value=edit.after;value.readOnly=closed;
    value.maxLength=edit.field==='brief'?1000:edit.field==='style'?2000:300;
    check.onchange=()=>{value.disabled=!check.checked;refresh()};
    items.push({edit,check,value,title})
  }
  if(closed)return;
  const bar=node(p,'div','','reviewBar');
  const apply=button(bar,'',async()=>{
    if(stale(s,m)||m.decision||s!==song())return toast('곡 노트가 바뀌었어요. 다시 요청해 주세요.');
    const next=notesCopy(s),chosen=items.filter(x=>x.check.checked);
    for(const {edit:e,value} of chosen){
      const text=value.value.trim();
      if(!text){value.focus();return toast('빈 항목은 선택을 해제해 주세요.')}
      let target=next;
      if(e.number){
        const part=parts[e.number-1];
        if(!part||part.i!==e.start||part.title!==e.part||!sectionFields.includes(e.field))throw Error('구간이 변경됐어요.');
        target=cueAt(next,part);
        if(!target){target={start:part.i,part:part.title};next.cues.push(target)}
      }else if(!['brief','style'].includes(e.field))throw Error('곡 노트 항목을 확인해 주세요.');
      if((target[e.field]||'')!==e.before)throw Error('기존 디렉이 바뀌었어요.');
      target[e.field]=text
    }
    apply.disabled=true;
    try{await saveNotes(next,m,chosen.map(x=>x.title).join(', ')+' 반영함')}finally{apply.disabled=false}
  },'primary');
  button(bar,'이번 제안 넘기기',async()=>{m.decision='반영하지 않음';reviewing=null;await save();draw()},'skipNotes');
  refresh()
}
