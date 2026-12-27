'use strict';
const $=id=>document.getElementById(id);
const ids=[...'ABCDEF'],criteria=['한국어 발음','가사 정확도','음악성','음질'];
const nameOf=family=>family==='minimax'?'MiniMax Music 3':'YuE2 · F16 VAE';
const p=$('audio');
let session,key,data,current='A';
const positions=new Map();
function el(parent,tag,value){
  const n=document.createElement(tag);n.textContent=value;parent.append(n);return n
}
function save(){
  try{localStorage.setItem(key,JSON.stringify(data))}
  catch{$('feedback').textContent='자동 저장을 사용할 수 없어요. 평가가 끝날 때까지 이 탭을 유지하세요.'}
}
function complete(id){return data.votes[id].every(n=>n>0)}
const buttons={},matrix=[];
function init(){
  for(const id of ids){
    const b=el($('tracks'),'button',id);el(b,'small','');
    b.onclick=()=>load(id,true);buttons[id]=b
  }
  for(const [index,c] of criteria.entries()){
    const row=el($('scores'),'div','');row.className='rate';
    row.setAttribute('role','group');row.setAttribute('aria-label',c);
    el(row,'strong',c);
    matrix.push([1,2,3,4,5].map(score=>{
      const b=el(row,'button',score);
      b.setAttribute('aria-label',c+' '+score+'점');
      b.onclick=()=>{
        if(data.result)return;
        data.votes[current][index]=score;save();refresh()
      };return b
    }))
  }
  for(const l of session.lyrics.split('\n')){
    if(l.startsWith('['))el($('lyrics'),'b',l);else $('lyrics').append(document.createTextNode(l));
    $('lyrics').append(document.createTextNode('\n'))
  }
  $('level').textContent='음량 일치　'+session.target.toFixed(1)+' LUFS';
  $('style').textContent=session.style;
  $('lyricsButton').onclick=()=>{
    const visible=$('lyrics').hidden;
    $('lyrics').hidden=!visible;$('firstPass').hidden=visible;
    $('lyricsButton').setAttribute('aria-expanded',String(visible));
    $('lyricsButton').textContent=visible?'가리기':'가사 보기'
  };
  $('memo').oninput=()=>{data.notes[current]=$('memo').value;save()};
  $('restart').onclick=()=>{p.currentTime=0;listen()};
  $('favorite').onclick=()=>{if(!data.result){data.favorite=data.favorite===current?'':current;save();refresh()}};
  $('next').onclick=()=>{
    const sequence=ids.slice(ids.indexOf(current)+1).concat(ids.slice(0,ids.indexOf(current)));
    load(sequence.find(id=>!complete(id))||sequence[0],true)
  };
  $('reveal').onclick=()=>$('confirm').showModal();
  $('cancel').onclick=()=>$('confirm').close();
  $('open').onclick=async()=>{
    $('open').disabled=true;
    try{
      const r=await fetch('/reveal',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({id:session.id,votes:data.votes})});
      if(!r.ok)throw Error();
      data.result=await r.json();save();refresh();results();$('results').scrollIntoView({behavior:'smooth'})
    }catch{$('feedback').textContent='결과를 불러오지 못했어요. 로컬 서버 연결을 확인한 뒤 다시 시도하세요.'}
    finally{$('confirm').close();$('open').disabled=false}
  };
  p.onerror=()=>{$('feedback').textContent='음원을 열 수 없어요. 로컬 서버가 실행 중인지 확인하세요.'};
  load(data.last||'A',false);
  if(data.result)results()
}
function listen(){
  p.play().catch(err=>{if(err.name!=='AbortError')$('feedback').textContent='재생 버튼을 눌러주세요.'})
}
function load(id,start){
  if(p.readyState)positions.set(current,p.ended?0:p.currentTime);
  current=id;data.last=id;
  p.src='/'+id+'.wav';$('download').href=p.src;
  if(positions.has(id))p.currentTime=positions.get(id);
  $('memo').value=data.notes[id]||'';
  $('feedback').textContent='';refresh();save();
  if(start)listen()
}
function refresh(){
  const done=ids.filter(complete).length,locked=!!data.result;
  $('count').textContent=done+' / 6곡 평가';
  for(const id of ids){
    buttons[id].setAttribute('aria-pressed',String(current===id));
    buttons[id].lastChild.textContent=(id===data.favorite?'★ ':'')+(complete(id)?'완료':data.votes[id].filter(Boolean).length+'/4')
  }
  $('title').textContent=locked?current+' · '+nameOf(data.result[current].family):'트랙 '+current;
  $('rating').textContent=current+' 평가';
  $('favorite').setAttribute('aria-pressed',String(current===data.favorite));
  $('favorite').textContent=current===data.favorite?'★ 내 선택':'☆ 내 선택';
  $('favorite').disabled=locked;
  $('memo').readOnly=locked;
  matrix.forEach((row,i)=>row.forEach((b,j)=>{
    b.setAttribute('aria-pressed',String(data.votes[current][i]===j+1));b.disabled=locked
  }));
  $('reveal').disabled=done!==6||locked;
  $('reveal').textContent=locked?'평가 완료':'모델 공개';
  $('status').textContent=locked?'평가가 확정됐어요.':done===6?'평가 완료 · 가장 좋은 한 곡에 별을 줄 수 있어요.':'남은 평가 '+(24-Object.values(data.votes).flat().filter(Boolean).length)+'개　·　곡을 누르면 재생돼요.'
}
function results(){
  $('results').hidden=false;
  const mean=xs=>xs.reduce((a,b)=>a+b,0)/xs.length;
  const table=el($('table'),'table','');
  const head=el(table,'tr','');
  for(const label of ['모델 및 트랙',...criteria,'평균'])el(head,'th',label);
  const averages=[];
  for(const family of ['yue2','minimax']){
    const members=ids.filter(id=>data.result[id].family===family);
    const scores=criteria.map((_,i)=>mean(members.map(id=>data.votes[id][i])));
    const r=el(table,'tr','');el(r,'th',nameOf(family)+'　'+members.join(' · '));
    for(const s of [...scores,mean(scores)])el(r,'td',s.toFixed(2));
    averages.push({name:nameOf(family),score:mean(scores)})
  }
  const pref=data.favorite;
  const top=averages.sort((a,b)=>b.score-a.score);
  $('winner').textContent=(pref?'내 선택은 '+pref+' · '+nameOf(data.result[pref].family)+'. ':'')+(top[0].score.toFixed(2)===top[1].score.toFixed(2)?'두 모델의 평균이 같아요.':'세 곡 평균은 '+top[0].name+' 쪽이 높아요.');
  for(const id of ids){
    const row=el(table,'tr','');
    if(id===pref)row.className='best';
    el(row,'td',(id===pref?'★ ':'')+id+' · '+nameOf(data.result[id].family));
    for(const n of data.votes[id])el(row,'td',n);el(row,'td',mean(data.votes[id]).toFixed(2))
  }
  const notes=el($('results'),'details','');el(notes,'summary','실행 설정과 내 메모');
  el(notes,'p','YuE2 3B Q4_0 + F16 VAE · MiniMax Music 3 GGUF Q4_0 / Q8_0 / Q4_0');
  for(const id of ids)el(notes,'p',id+' · 시드 '+data.result[id].seed+' · 생성 '+data.result[id].wall+'초　'+(data.notes[id]||''));
  const json=JSON.stringify({session,criteria,...data},null,2);
  $('export').href=URL.createObjectURL(new Blob([json],{type:'application/json'}))
}
async function start(){
  session=await (await fetch('/session')).json();
  key='rain-blind-'+session.id;
  try{data=JSON.parse(localStorage.getItem(key))}catch{}
  data??={last:'A',favorite:'',votes:Object.fromEntries(ids.map(id=>[id,[0,0,0,0]])),notes:{}};
  init()
}
start().catch(()=>{$('feedback').textContent='청취실을 불러오지 못했어요. 서버 주소에서 다시 열어주세요.'});
