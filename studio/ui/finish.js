'use strict';

// A preview is ephemeral. Only a confirmed edit registers a new take.
function auditionPlayer(p){
  const box=node(p,'div','','auditionPlayer'),status=node(box,'small');
  const audio=node(box,'audio');audio.controls=true;audio.hidden=true;
  const modal=$('editor');
  let url,request;
  function clear(){
    request?.abort();audio.pause();audio.hidden=true;audio.removeAttribute('src');
    if(url)URL.revokeObjectURL(url);
    url=null;status.textContent=''
  }
  function close(){
    if(p.isConnected&&modal.open)return;
    clear();modal.removeEventListener('close',close)
  }
  modal.addEventListener('close',close);
  async function hear(data,label,at=0){
    clear();
    const ctrl=request=new AbortController();
    status.textContent='미리 듣기를 준비하고 있어요…';
    try{
      const reply=await fetch('/audition',{method:'POST',signal:ctrl.signal,
        headers:{'X-Workspace':workspace,'Content-Type':'application/json'},body:JSON.stringify(data)});
      if(!reply.ok)throw Error((await reply.json()).error||'음원을 확인해 주세요.');
      const file=await reply.blob();
      if(ctrl.signal.aborted||!modal.open||!p.isConnected)return;
      url=URL.createObjectURL(file);
      audio.src=url;audio.hidden=false;audio.currentTime=Math.max(0,at);
      audio.ariaLabel=label;status.textContent=label;
      await audio.play().catch(()=>{})
    }catch(e){
      if(ctrl.signal.aborted)return;
      status.textContent=e.message||'미리 듣기를 준비하지 못했어요.'
    }
  }
  return {hear,clear,audio}
}

function finishTake(ref){
  const selectedTake=refTake(ref),prior=selectedTake.input.finish;
  const source=prior?.source||ref,meta=refTake(source).output[version(source)],max=meta.seconds;
  const saved=song().finishDrafts?.[ref]||prior;
  const format=n=>Number(n.toFixed(3));
  const p=modal('시작·끝 다듬기');p.classList.add('finishPanel');
  const top=row(p);node(top,'strong',takeName(source));node(top,'small',clock(max)+' 원본','push');
  const canvas=node(p,'canvas','','cutWave');
  const position=node(p,'small','파형에서 원하는 곳을 눌러 원본을 들어보세요.');
  const audio=player(p,'/audio/'+source);audio.ariaLabel='다듬기 전 원본';
  $('player')?.pause();
  const wrap=node(p,'div','','cutFields'),fields={};
  for(const [key,title,initial] of [['start','시작',0],['end','끝',max],['fadeIn','페이드 인',0],['fadeOut','페이드 아웃',0]]){
    const column=node(wrap,'div');
    const value=field(column,title+' (초)',String(format(saved?.[key]??initial)));
    value.type='number';value.min=0;value.max=Math.ceil(max*1000)/1000;value.step=.01;
    value.ariaLabel=title+' (초)';
    fields[key]=value;
    if(key==='start'||key==='end')button(column,'현재 위치',()=>{
      value.value=format(audio.currentTime);refresh()
    },'accent').ariaLabel='현재 위치를 '+title+'으로 지정'
  }
  const info=row(p,'editSummary'),length=node(info,'strong');
  button(info,'전체로 초기화',()=>{
    for(const [k,n] of Object.entries(fields))n.value=k==='end'?format(max):0;
    refresh()
  },'push accent');
  const tools=row(p);
  const preview=auditionPlayer(p);
  let bins;
  function get(){
    const spec=Object.fromEntries(Object.entries(fields).map(([k,v])=>[k,v.valueAsNumber]));
    if(Math.abs(spec.end-max)<.00051)spec.end=max;
    return spec
  }
  function check(){
    const s=get(),duration=s.end-s.start;
    if(!Object.values(s).every(n=>Number.isFinite(n)&&n>=0)||s.end>max||duration<1-1e-7)
      throw Error('원본 안에서 1초 이상 선택해 주세요.');
    if(s.fadeIn+s.fadeOut>duration+1e-7)throw Error('페이드 합이 선택한 길이보다 길어요.');
    return s
  }
  function draw(){
    const {start,end,fadeIn,fadeOut}=get(),w=canvas.width=1200,h=canvas.height=168,c=canvas.getContext('2d');
    const x=t=>w*t/max;
    c.fillStyle='#eef2f0';c.fillRect(0,0,w,h);
    c.fillStyle='#d2ebdf';c.fillRect(x(start),0,x(end-start),h);
    if(bins)for(let i=0;i<bins.length;i++){
      const t=i*max/bins.length,height=Math.max(2,h*bins[i]/Math.max(.01,high)*.9);
      c.fillStyle=t<start||t>end?'#b6c1ba':'#008158';
      c.fillRect(x(t),(h-height)/2,w/bins.length,height)
    }
    c.strokeStyle='#094932';c.lineWidth=4;c.beginPath();c.moveTo(x(start),h-3);
    c.lineTo(x(start+fadeIn),3);c.lineTo(x(end-fadeOut),3);c.lineTo(x(end),h-3);c.stroke();
    c.fillStyle='#1c2822';c.fillRect(x(audio.currentTime),0,3,h)
  }
  let high=0;
  const ctrl=new AbortController();
  const sourceUrl=new URL('/audio/'+source,location.href).href;
  takeAudio.envelope(sourceUrl,sourceUrl+'#'+(meta.sha256||''),ctrl.signal).then(data=>{
    if(data){bins=data;high=Math.max(...bins);draw()}
  }).catch(()=>{position.textContent='파형을 읽지 못했어요. 재생 위치나 초 단위 입력으로 다듬을 수 있어요.'});
  const modalEl=$('editor');
  function dispose(){
    if(p.isConnected&&modalEl.open)return;
    ctrl.abort();audio.pause();modalEl.removeEventListener('close',dispose)
  }
  modalEl.addEventListener('close',dispose);
  canvas.onclick=e=>{audio.currentTime=max*e.offsetX/canvas.clientWidth;audio.play().catch(()=>{})};
  audio.ontimeupdate=()=>{
    draw();position.textContent='원본 '+audio.currentTime.toFixed(2)+'초 · 현재 위치를 시작이나 끝으로 지정할 수 있어요.'
  };
  function refresh(){
    preview.clear();draw();
    try{const spec=check();length.textContent='완성 길이 '+(spec.end-spec.start).toFixed(2)+'초';length.className='accent'}
    catch(e){length.textContent=e.message;length.className='error'}
  }
  for(const n of Object.values(fields))n.oninput=refresh;
  refresh();
  function listenCut(tail){
    const edit=check();audio.pause();
    preview.hear({mode:'finish',song:doc.id,ref:source,edit},tail?'편집본 끝부분':'편집본 미리 듣기',
      tail?edit.end-edit.start-8:0)
  }
  button(tools,'처음부터 미리 듣기',()=>listenCut(false),'choice');
  button(tools,'마지막 8초',()=>listenCut(true),'choice');
  node(p,'small','범위만 저장하면 나중에 이어서 편집할 수 있어요. 새 테이크를 만들어도 원본과 기존 채택은 유지돼요.');
  const done=ok(p,'새 테이크 만들기',async()=>{
    const current=doc,edit=check();
    await flush();
    const out=await api('/finish',{song:current.id,rev:current.rev,request:id(),ref:source,edit});
    takes=(await api('/takes')).takes;
    if(current===doc){watch=null;listen(out.ref)}
  });
  done.parentElement.prepend(button(null,'범위만 저장',async()=>{
    const edit=check();
    (song().finishDrafts??={})[ref]=edit;await save();
    if(p.isConnected){$('editor').close();toast('다듬기 범위를 저장했어요.')}
  },'choice'))
}

function markedClips(){
  return song().marks.filter(m=>m.end>m.at&&refTake(m.ref)?.song===doc.id)
}
function playMarks(){
  const p=modal('기억한 구간 이어 듣기');
  $('player')?.pause();
  node(p,'small','이 곡에 표시한 구간을 순서대로 들어요. 원본과 메모 순서는 유지돼요.');
  const clips=markedClips().map(m=>({...m,include:true}));
  const list=node(p,'div'),preview=auditionPlayer(p);
  function paint(){
    list.replaceChildren();preview.clear();
    clips.forEach((m,i)=>{
      const r=row(list,'montage'),l=node(r,'label'),box=node(l,'input');
      box.type='checkbox';box.checked=m.include;
      box.onchange=()=>{m.include=box.checked;preview.clear()};
      const title=node(l,'div');
      node(title,'strong',takeName(m.ref)+'　'+clock(m.at)+' – '+clock(m.end));
      node(title,'small',m.text||refTake(m.ref).input.lyrics.split('\n')[m.line]||'');
      for(const step of [-1,1])button(r,step<0?'↑':'↓',()=>{
        clips.splice(i,1);clips.splice(i+step,0,m);paint()
      },'choice').disabled=!clips[i+step]
    })
  }
  paint();
  button(p,'선택 구간 이어 듣기',()=>{
    const segments=clips.filter(m=>m.include).map(({ref,at,end})=>({ref,at,end}));
    if(!segments.length||segments.length>32)return toast('1~32개 구간을 선택해 주세요.');
    preview.hear({mode:'sequence',song:doc.id,segments},segments.length+'개 구간 · '+clock(segments.reduce((n,m)=>n+m.end-m.at,0)))
  },'primary')
}
