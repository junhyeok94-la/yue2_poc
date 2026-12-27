'use strict';

const linkedSong=(key)=>items('song').find(s=>s.id===key);
const relatedAlbums=key=>items('album').filter(d=>d.body.plans?.some(p=>p.song===key)||
  d.body.tracks.some(k=>refTake(k)?.song===key));
const onRecord=(b,key)=>b.tracks.find(k=>refTake(k)?.song===key);
const sourceTitle=ref=>{
  const t=refTake(ref),n=takes.filter(x=>x.song===t.song).indexOf(t)+1;
  return n+'번 '+refLabel(ref)
};

async function updateRecord(d,apply,tab='tracks',invalidate=true){
  const next=structuredClone(d);
  apply(next.body);
  if(invalidate)recheck(next.body);
  await save(next);
  albumView(next,tab)
}

function albumContext(p){
  for(const d of relatedAlbums(doc.id)){
    const b=d.body,plan=b.plans?.find(k=>k.song===doc.id);
    const card=node(p,'section','','recordContext');
    node(card,'small','음반 프로듀싱');
    node(card,'strong',b.title);
    if(b.direction||b.intro)node(card,'p',b.direction||b.intro,'pre');
    if(plan?.role)node(card,'p','이 곡의 역할 · '+plan.role,'pre');
    const r=row(card);
    button(r,'← 음반으로 돌아가기',async()=>{await flush();toggleNotes(false);albumView(d,plan?'plans':'tracks')},'accent');
    const current=onRecord(b,doc.id);
    if(song().chosen&&!b.tracks.includes(song().chosen)){
      button(r,current?'수록본 비교':'채택본 수록',async()=>{
        await flush();if(current)replaceTrack(d,current,song().chosen);
        else await updateRecord(d,b=>b.tracks.push(song().chosen))
      },'choice')
    }
  }
}

function planForm(d,prior=null){
  const p=modal(prior?'기획 수정':'새 곡 기획'),b=d.body;
  const title=field(p,'곡 제목',prior?.title||'');
  const role=field(p,'이 곡의 역할과 분위기',prior?.role||'',true);role.maxLength=1000;
  role.placeholder='첫 곡 · 빗소리로 문을 열고 피아노 한 대로 시작';
  const available=items('song').filter(s=>!b.plans?.some(k=>k.id!==prior?.id&&k.song===s.id));
  const choices={'':'작업실에서 새로 시작',...Object.fromEntries(available.map(s=>[s.id,caption(s.body)]))};
  const linked=select(p,'작업실 초안 연결',choices,prior?.song||'');
  linked.ariaLabel='작업실 초안 연결';
  linked.onchange=()=>{
    if(!title.value.trim()&&linked.value)title.value=caption(linkedSong(linked.value).body)
  };
  node(p,'small','연결한 곡의 가사와 방향은 그대로 유지해요. 채택 후 직접 수록해야 발매 목록에 들어가요.');
  ok(p,'기획 저장',async()=>{
    if(!title.value.trim())throw Error('곡 제목을 입력해 주세요.');
    const plan={id:prior?.id||id(),title:title.value.trim(),role:role.value.trim(),song:linked.value};
    await updateRecord(d,b=>{
      const list=b.plans??=[];
      if(prior)list[list.findIndex(k=>k.id===prior.id)]=plan;else list.push(plan)
    },'plans',false)
  })
}

async function enterPlan(s){
  await openSong(s);
  if(s===doc){toggleNotes(true);$('pages').scrollTop=0}
}
function startPlannedSong(d,plan){
  if(plan.song&&linkedSong(plan.song))return enterPlan(linkedSong(plan.song));
  if(plan.song)return toast('초안이 휴지통에 있거나 삭제됐어요. 기획 수정에서 연결을 변경해 주세요.');
  const p=modal('작업실에서 시작');
  node(p,'h3',plan.title);
  const roster=items('artist').filter(a=>hasVoice(a.body));
  const choice=select(p,'이 곡의 가수',{'':'가수 미지정',...Object.fromEntries(roster.map(a=>[a.id,singerLabel(a.body)]))},'');
  const brief=field(p,'곡의 방향',[d.body.direction||d.body.intro,plan.role].filter(Boolean).join('\n').slice(0,1000),true);
  brief.maxLength=1000;
  node(p,'small','이 내용으로 새 곡 노트를 만들어요. 작업실에서 편집해도 음반 기획은 유지돼요.');
  ok(p,'새 초안 열기',async()=>{
    if(rec)throw Error('녹음을 먼저 마쳐 주세요.');
    await flush();
    const a=roster.find(s=>s.id===choice.value),s=fresh(a?.body.voice,a?.body.title,a?.id);
    Object.assign(s.body,{title:plan.title,brief:brief.value});
    const result=await api('/plan-song',{album:d.id,rev:d.rev,plan:plan.id,body:s.body});
    Object.assign(d,{body:result.body,rev:result.rev});remember(d);
    Object.assign(s,{id:result.song,rev:1});remember(s);
    await enterPlan(s)
  })
}

function productionPlans(d,root){
  const b=d.body,plans=b.plans||[];
  const concept=node(root,'section','','recordBrief'),head=row(concept);
  node(head,'strong','음반 전체 디렉');
  button(head,b.direction?'디렉 수정':'디렉 쓰기',()=>{
    const p=modal('음반 전체 디렉');
    const input=field(p,'전체 흐름과 사운드',b.direction??b.intro??'',true);
    input.maxLength=2000;input.rows=6;
    node(p,'small','연결한 모든 곡 노트에서 보여요. 가사집에는 음반 소개만 실려요.');
    ok(p,'저장',()=>updateRecord(d,b=>b.direction=input.value.trim(),'plans',false))
  },'push accent');
  node(concept,'p',b.direction||b.intro||'앨범이 어떤 장면에서 시작해 어디에서 끝나는지 적어보세요.','pre');
  const title=row(root,'recordTools');
  node(title,'h2','트랙 기획 '+plans.length);
  button(title,'＋ 새 곡 기획',()=>planForm(d),'choice push');
  node(root,'small','새 곡을 기획하거나 기존 초안을 연결하고, 채택한 녹음을 수록하세요.');
  for(const [i,plan] of plans.entries()){
    const item=node(root,'section','','planRow'),info=node(item,'div'),s=linkedSong(plan.song);
    const current=s&&onRecord(b,s.id),chosen=s?.body.chosen;
    const status=current?'수록 중':chosen?'채택 완료':s?'작업 중':plan.song?'연결 확인':'기획 중';
    node(info,'small',String(i+1).padStart(2,'0')+'　'+status,'accent');
    node(info,'strong',plan.title);
    if(plan.role)node(info,'p',plan.role,'pre');
    if(s&&s.body.title!==plan.title)node(info,'small','연결한 곡 · '+caption(s.body));
    const actions=row(item);
    if(chosen&&!b.tracks.includes(chosen))button(actions,current?'수록본 비교':'채택본 수록',()=>
      current?replaceTrack(d,current,chosen):updateRecord(d,b=>b.tracks.push(chosen)),'primary');
    button(actions,'작업실 열기',()=>startPlannedSong(d,plan),'choice');
    button(actions,'기획 수정',()=>planForm(d,plan),'accent');
    button(actions,'기획 빼기',async()=>{
      if(confirm('이 기획만 뺄까요? 연결한 곡과 수록본은 유지돼요.'))
        await updateRecord(d,b=>b.plans.splice(i,1),'plans',false)
    },'sub')
  }
}

function removeRecord(d){
  const p=modal('음반 삭제');
  node(p,'strong',d.body.title);
  node(p,'p','내 음반에서 숨겨요. 연결한 작업실 곡, 원본, 출력 파일과 발매 기록은 유지되고 삭제한 음반 목록에서 복구할 수 있어요.');
  ok(p,'음반 삭제',async()=>{
    const next=structuredClone(d);next.body.hidden=true;await save(next);listView('album')
  })
}
function removedRecords(root){
  const removed=docs.filter(d=>d.kind==='album'&&d.body.hidden);
  if(!removed.length)return;
  const box=node(root,'details','','removedRecords');
  node(box,'summary','삭제한 음반 '+removed.length);
  for(const d of removed){
    const r=row(box);node(r,'strong',d.body.title);
    button(r,'음반 복구',()=>updateRecord(d,b=>delete b.hidden,'tracks',false),'choice push')
  }
}

function replaceTrack(d,ref,next){
  const p=modal('수록본 비교'),index=d.body.tracks.indexOf(ref);
  if(index<0||!next||refTake(next)?.song!==refTake(ref)?.song||d.body.tracks.includes(next))
    return node(p,'p','현재 채택본과 수록 목록을 확인해 주세요.');
  const refs=[ref,next],old=d.body.settings[ref]||{};
  const detail=row(p,'compareSources');
  let active=0;
  const sourceTime=k=>refTake(k).input.finish?.start||0;
  const original=k=>refTake(k).input.finish?.source||k;
  const audio=player(p,'/audio/'+ref);
  refs.forEach((k,i)=>{
    const t=refTake(k),meta=t.output[version(k)];
    const b=button(detail,'',()=>{
      const offset=original(ref)===original(next)?sourceTime(refs[active])-sourceTime(k):0;
      const pos=audio.currentTime;
      if(active!==i){audio.src='/audio/'+k;audio.currentTime=Math.min(meta.seconds-.1,Math.max(0,pos+offset))}
      active=i;
      for(const btn of detail.children)btn.setAttribute('aria-pressed',String(btn===b));
      audio.play().catch(()=>{})
    });
    b.setAttribute('aria-pressed',String(!i));
    node(b,'small',i?'새 채택본':'현재 수록본');node(b,'strong',sourceTitle(k));
    node(b,'small',clock(meta.seconds)+' · '+credit(k))
  });
  const same=original(ref)===original(next)&&credit(ref)===credit(next);
  node(p,'p','수록 순서와 타이틀 지정, 곡명과 마스터 설정은 유지해요. 교체 후에는 마스터를 다시 출력하세요.','sub');
  const copy=node(p,'label','기존에 편집한 가사와 크레딧 유지','check');
  const keep=node(copy,'input');keep.type='checkbox';keep.checked=same;
  copy.hidden=old.lyrics===undefined&&old.credit===undefined;
  if(!same)node(p,'small','새 녹음의 가사와 참여자가 다를 수 있어요. 기본값은 새 채택본의 정보예요.');
  ok(p,'새 채택본으로 교체',()=>updateRecord(d,b=>{
    b.tracks[index]=next;
    if(b.lead===ref)b.lead=next;
    b.settings[next]={...old};
    if(!keep.checked){delete b.settings[next].lyrics;delete b.settings[next].credit}
    delete b.settings[ref]
  }))
}

function transition(d,index){
  const b=d.body,p=modal('곡 사이 듣기');
  const name=i=>b.settings[b.tracks[i]]?.title||refTake(b.tracks[i]).input.title;
  node(p,'strong',name(index)+'  →  '+name(index+1));
  node(p,'small','앞 곡의 마지막 8초와 다음 곡의 첫 8초를 공백 없이 이어 들어요. 짧은 곡은 전체를 사용해요.');
  const bar=row(p),preview=auditionPlayer(p);
  function play(variant){
    preview.hear({mode:'album',id:d.id,rev:d.rev,index,pair:true,variant},
      variant==='master'?'출력한 마스터 · 전환':'수록본 · 전환')
  }
  button(bar,'수록본 전환 듣기',()=>play('source'),'choice');
  if(b.exportKey)button(bar,'마스터 전환 듣기',()=>play('master'),'choice');
  play(b.exportKey?'master':'source')
}

function masterAlbum(d,canvas){
  const b=d.body,p=modal('마스터링과 출력');
  p.classList.add('mixDesk');
  const target=select(p,'목표 음량',{'-14':'−14 LUFS','-16':'−16 LUFS','-18':'−18 LUFS'},String(b.level||-16));
  node(p,'small','압축은 큰 소리를 눌러 곡 안의 음량 차이를 줄여요. 출력 시 곡마다 음량을 맞추고 피크 여유를 확보해요.');
  const list=node(p,'div','','mixList'),settings={};
  const options={0:'사용 안 함',1:'약하게',2:'강하게'};
  const preview=auditionPlayer(p);
  target.onchange=preview.clear;
  const controls=[];
  let last='';
  for(const [i,ref] of b.tracks.entries()){
    const t=refTake(ref),info=settings[ref]={credit:credit(ref),...b.settings[ref]};
    const track=node(list,'section','','mixRow'),meta=node(track,'div');
    const name=info.title||t.input.title;
    node(meta,'strong',String(i+1).padStart(2,'0')+'　'+name);
    node(meta,'small',sourceTitle(ref));
    const trim=field(track,'음량 보정 (dB)',String(info.trim??0));
    Object.assign(trim,{type:'number',min:-12,max:12,step:.5});
    const amount=select(track,'큰 소리 압축',options,String(info.compression||0));
    amount.ariaLabel='큰 소리 압축';
    controls.push({trim,amount,info});
    trim.oninput=amount.onchange=preview.clear;
    const buttons=row(track);
    function hear(raw,pair=false){
      getSettings();
      const key=i+'/'+pair,at=last===key?preview.audio.currentTime:0;
      last=key;
      const label=pair?'앞뒤 8초 전환':raw?'수록본':'마스터 미리 듣기';
      preview.hear({mode:'album',id:d.id,rev:d.rev,variant:raw?'source':'preview',
        level:Number(target.value),settings,index:i,pair},name+' · '+label,at)
    }
    button(buttons,'수록본',()=>hear(true),'choice');
    button(buttons,'마스터 미리 듣기',()=>hear(false),'choice');
    if(i+1<b.tracks.length)button(buttons,'전환 미리 듣기',()=>hear(false,true),'accent')
  }
  function getSettings(){
    for(const {trim,amount,info} of controls){
      if(!trim.value||!trim.checkValidity())throw Error('음량 보정값은 −12~12 dB 사이에서 0.5 단위로 적어 주세요.');
      Object.assign(info,{trim:Number(trim.value),compression:Number(amount.value)})
    }
    return {level:Number(target.value),settings}
  }
  node(p,'small','44.1 kHz · 24비트 WAV, 커버, 가사집, 제작 정보를 새 폴더에 출력해요.');
  const status=node(p,'small','','accent');status.setAttribute('role','status');
  const run=ok(p,'마스터 출력',async()=>{
    const changes=getSettings(),next=structuredClone(d);
    preview.clear();
    status.textContent='음량과 피크를 분석하고 있어요…';
    const form=[...p.querySelectorAll('button,select,input')];
    form.forEach(el=>el.disabled=true);
    try{
      await canvas.ready;
      if(canvas.failed)throw Error('커버 사진을 확인해 주세요.');
      const image=await new Promise(resolve=>canvas.toBlob(resolve,'image/png'));
      if(!image)throw Error('커버 파일을 만들 수 없어요.');
      const {asset}=await api('/upload',image);
      const out=await api('/export',{id:next.id,rev:next.rev,cover:asset,...changes});
      if(d.rev!==next.rev)throw Error('출력 중에 음반이 바뀌었어요. 수록 목록을 확인해 주세요.');
      recheck(next.body);
      Object.assign(next.body,changes,{exportKey:out.key});
      await save(next);
      if(screen==='album'&&p.isConnected)albumView(next);
      p.replaceChildren();
      node(p,'h3','마스터 출력 완료');
      for(const t of out.tracks){
        const box=node(p,'div','','mixResult');
        node(box,'strong',t.title);
        node(box,'small',t.master.measuredLUFS+' LUFS · '+t.master.peakDBTP+' dBTP · 최대 압축 '+t.master.reductionDB+' dB')
      }
      zipLink(p,out.key);
      return false
    }catch(e){
      form.forEach(el=>el.disabled=false);
      status.textContent='출력하지 못했어요. 이전 수록본은 그대로예요.';
      throw e
    }
  });
  run.parentElement.prepend(button(null,'설정 저장',async()=>{
    const changes=getSettings();
    await updateRecord(d,b=>Object.assign(b,changes));
    if(p.isConnected)$('editor').close()
  },'choice'))
}

function albumView(d,tab='tracks'){
  navigate('album','음반 제작');
  const b=d.body;
  const nav=row(page,'recordNav');
  button(nav,'← 내 음반',()=>listView('album'),'accent');
  button(nav,'음반 삭제',()=>removeRecord(d),'push sub');
  const head=row(page,'albumHead'),canvas=cover(head,b,true),meta=node(head,'div','','meta');
  const seconds=b.tracks.reduce((n,k)=>n+refTake(k).output[version(k)].seconds,0);
  node(meta,'small',[b.type,b.stage,b.tracks.length+'곡',clock(seconds)].join('　·　'));
  node(meta,'h1',b.title);if(b.artist)node(meta,'p',b.artist);
  if(b.intro)node(meta,'p',b.intro,'pre sub');
  const tools=row(meta);button(tools,'정보와 커버',()=>albumForm(d),'choice');button(tools,'발매 관리',()=>release(d),'choice');
  const tabs=row(page,'recordTabs');
  for(const [key,name] of [['tracks','수록곡'],['plans','프로듀싱']]){
    const el=button(tabs,name,()=>albumView(d,key));
    el.setAttribute('aria-pressed',String(tab===key));
    node(el,'small',String((key==='tracks'?b.tracks:b.plans||[]).length))
  }
  button(tabs,'마스터링과 출력',()=>masterAlbum(d,canvas),'primary push').disabled=!b.tracks.length;
  if(tab==='plans')return productionPlans(d,page);
  const h=row(page,'recordTools');
  if(b.exportKey)zipLink(h,b.exportKey);
  button(h,'＋ 새 곡 기획',()=>planForm(d),'accent push');
  button(h,'＋ 곡 추가',()=>chooseMusic(d),'choice');
  if(!b.tracks.length){
    const empty=node(page,'div','','emptyRecord');
    node(empty,'h2','첫 곡을 담아보세요');
    node(empty,'p','이미 채택한 녹음을 담거나, 음반의 첫 장면부터 기획할 수 있어요.','sub');
    button(empty,b.plans?.length?'기획한 곡 보기':'프로듀싱 시작',()=>albumView(d,'plans'),'choice')
  }
  function move(from,to){
    if(from===to||![from,to].every(i=>Number.isInteger(i)&&b.tracks[i]))return;
    return updateRecord(d,b=>b.tracks.splice(to,0,...b.tracks.splice(from,1)))
  }
  let dragging=-1;
  b.tracks.forEach((ref,i)=>{
    const n=node(page,'article','','recordTrack'),r=row(n,'recordTrackTop'),t=refTake(ref),info=b.settings[ref]||{};
    const grip=node(r,'span','⠿','grip');grip.draggable=true;grip.title='끌어서 순서 바꾸기';
    grip.ondragstart=e=>{dragging=i;e.dataTransfer.setData('text/plain',String(i));e.dataTransfer.effectAllowed='move'};
    grip.ondragend=()=>{dragging=-1;for(const el of all('.recordTrack'))el.classList.remove('dropHere')};
    n.ondragover=e=>{if(dragging>=0){e.preventDefault();n.classList.add('dropHere')}};
    n.ondragleave=e=>{if(!n.contains(e.relatedTarget))n.classList.remove('dropHere')};
    n.ondrop=e=>{e.preventDefault();n.classList.remove('dropHere');return move(dragging,i)};
    const lead=button(r,b.lead===ref?'★':'☆',()=>updateRecord(d,b=>b.lead=b.lead===ref?'':ref),'accent');
    lead.ariaLabel=(i+1)+'번 타이틀곡 지정';lead.setAttribute('aria-pressed',String(b.lead===ref));
    const text=node(r,'div','','meta');
    node(text,'strong',String(i+1).padStart(2,'0')+'　'+(info.title||t.input.title));
    node(text,'small',[info.credit??credit(ref),sourceTitle(ref)].filter(Boolean).join(' · '));
    node(r,'small',clock(t.output[version(ref)].seconds),'push');
    for(const step of [-1,1])button(r,step<0?'↑':'↓',()=>move(i,i+step),'sortStep').disabled=!b.tracks[i+step];
    const a=player(n,'/audio/'+ref);a.ariaLabel=(i+1)+'번 수록곡';
    a.onended=()=>{
      const next=all('#other .recordTrack audio')[i+1];
      if(!next)return;
      const master=a.src.includes('/exports/');
      if(master!==next.src.includes('/exports/')){
        next.src=master?'/exports/'+b.exportKey+'/'+String(i+2).padStart(2,'0')+'.wav':'/audio/'+b.tracks[i+1];
        next.closest('.recordTrack').querySelector('.masterSwitch').textContent=master?'원본 듣기':'마스터 듣기'
      }
      next.currentTime=0;next.play().catch(()=>toast('다음 곡의 재생 버튼을 눌러주세요.'))
    };
    const controls=row(n,'recordControls');
    if(b.exportKey)button(controls,'마스터 듣기',e=>{
      const time=a.currentTime;
      a.src=a.src.includes('/exports/')?'/audio/'+ref:'/exports/'+b.exportKey+'/'+String(i+1).padStart(2,'0')+'.wav';
      e.currentTarget.textContent=a.src.includes('/exports/')?'원본 듣기':'마스터 듣기';a.currentTime=time;a.play()
    },'accent masterSwitch');
    const s=linkedSong(t.song),next=s?.body.chosen;
    if(next&&!b.tracks.includes(next))button(controls,'새 채택본 비교',()=>replaceTrack(d,ref,next),'accent choice');
    if(s)button(controls,'작업실 열기',()=>enterPlan(s),'choice');
    button(controls,'가사와 크레딧',()=>trackForm(d,ref),'choice');
    if(i+1<b.tracks.length)button(controls,'곡 사이 듣기 · 8초',()=>transition(d,i),'choice');
    button(controls,'빼기',async()=>{
      if(!confirm('수록 목록에서 뺄까요? 원곡은 유지돼요.'))return;
      await updateRecord(d,b=>{b.tracks.splice(i,1);if(b.lead===ref)b.lead='';delete b.settings[ref]})
    },'push sub')
  })
}
