'use strict';
// Performers are pinned voice snapshots. An empty part uses the main vocal.
function newRecord(){
  return {tracks:[],lead:null,parts:new Map(),ideas:[],master:{levels:{},compress:false},history:[],review:{},revision:0}
}
function guestExample(){
  return {id:-1,name:'하린 (예시)',role:'피처링'}
}
function demoRecord(){
  const a={...newRecord(),name:'비 오는 창가',credit:'한 소절',intro:'피처링 기획 예시 · 두 녹음은 음색 변환 전 원곡입니다.',
    kind:'싱글',tracks:[0,1],lead:0,cover:{style:0,caption:true},direction:'같은 카페를 서로 다르게 기억하는 두 사람. 마지막 후렴은 함께 부르기.'};
  albums.push(a);
  const d=albumSource(a,0);
  d.artist=voiceOf(artists.find(v=>v.current));
  d.guests=[guestExample()];
  const lyrics=d.lines.filter(lineIsLyric);
  lyrics[1].voices=[-1];lyrics[2].voices=lyrics[3].voices=[0,-1];
  albumDetail(a,'produce')
}
const roles=['피처링','듀엣','랩','코러스'];
const lineIsLyric=l=>l.t.trim()&&!/^\s*\[.+\]\s*$/.test(l.t);
function castOf(d){
  return [{...d.artist,id:d.artist?.id??0,name:d.artist?.name||'미지정',role:'메인'},...(d.guests||[])]
}
const versionName=v=>v.name+(v.version?' · v'+v.version:'');
const credits=d=>castOf(d).map(v=>v.role+' '+versionName(v)).join('　/　');
function partNames(d,l){
  if(!lineIsLyric(l))return '';
  const ids=l.voices?.length?l.voices:[0];
  return castOf(d).filter((v,i)=>ids.includes(i?v.id:0)).map(v=>v.name).join(' + ')
}
function selectBox(parent,label,items,value){
  const box=node(parent,'select','pickBox');box.setAttribute('aria-label',label);
  for(const [id,name] of items)node(box,'option','',name).value=id;
  box.value=String(value);return box
}
function castEditor(d,onSave){
  closeMenus();
  const body=openEditor('참여 가수와 파트',true);
  node(body,'h3','',d.title||'제목 없는 곡');
  note(body,'가사 옆에서 부를 사람을 고르세요. 둘 이상 고르면 함께 불러요. 시안에서는 가창 계획만 저장해요.');
  const draft={artist:d.artist,guests:(d.guests||[]).map(v=>({...v})),lines:d.lines.map(l=>({...l,voices:[...(l.voices||[])]}))};
  const catalog=new Map(artists.filter(a=>a.current).map(a=>[a.id,voiceOf(a)]));
  for(const v of [d.artist,...draft.guests])if(v&&v.id>0)catalog.set(v.id,v);
  const roster=node(body,'div','castList'),lines=node(body,'div','partList');
  function choices(){
    const used=new Set(castOf(draft).map(v=>v.id));
    return [...catalog.values()].filter(v=>!used.has(v.id)&&artists.some(a=>a.id===v.id))
  }
  function refresh(){
    roster.replaceChildren();
    const row=node(roster,'div','row');node(row,'strong','','메인');
    if(d.artist&&!linkedAlbums(d).length)node(row,'span','',versionName(d.artist));
    else{
      const main=selectBox(row,'메인 보컬',[[0,'미지정'],...[...catalog.values()].filter(v=>!draft.guests.some(g=>g.id===v.id)).map(v=>[v.id,versionName(v)])],draft.artist?.id||0);
      main.onchange=()=>{draft.artist=catalog.get(+main.value)||null;refresh()}
    }
    for(const v of draft.guests){
      const entry=node(roster,'div','row');
      const role=selectBox(entry,v.name+' 역할',roles.map(r=>[r,r]),v.role);
      role.onchange=()=>{v.role=role.value};
      node(entry,'span','',versionName(v));
      action(entry,'제외',()=>{
        draft.guests=draft.guests.filter(g=>g!==v);
        for(const l of draft.lines)l.voices=l.voices.filter(id=>id!==v.id);
        refresh()
      },'push danger').setAttribute('aria-label',v.name+' 제외')
    }
    const available=choices();
    if(available.length){
      const entry=node(roster,'div','row');
      const pick=selectBox(entry,'참여 가수 선택',available.map(v=>[v.id,versionName(v)]),available[0].id);
      action(entry,'가수 추가',()=>{draft.guests.push({...catalog.get(+pick.value),role:'피처링'});refresh()},'tinted','plus')
    }else if(!draft.guests.length){
      note(roster,'내 가수에서 목소리를 확정하면 여기서 추가할 수 있어요.');
      action(roster,'예시 가수로 체험',()=>{draft.guests.push(guestExample());refresh()},'choice','plus')
    }
    lines.replaceChildren();
    if(!draft.lines.some(lineIsLyric))note(lines,'작업실에서 가사를 담으면 줄별로 파트를 나눌 수 있어요.');
    draft.lines.forEach((l,i)=>{
      if(!lineIsLyric(l)){if(l.t)node(lines,'small','partSection',l.t);return}
      const entry=node(lines,'div','partLine');
      node(entry,'span','',l.t);
      const buttons=node(entry,'div','partChoices');
      castOf(draft).forEach((v,k)=>{
        const id=k?v.id:0;
        const b=action(buttons,k?v.name:(draft.artist?.name||'메인'),()=>{
          const ids=new Set(l.voices.length?l.voices:[0]);
          if(ids.has(id))ids.delete(id);else ids.add(id);
          l.voices=[...ids];
          update()
        });
        b.dataset.voice=id;b.setAttribute('aria-label',(i+1)+'행 '+v.name)
      });
      function update(){
        for(const b of buttons.children)b.setAttribute('aria-pressed',String((l.voices.length?l.voices:[0]).includes(+b.dataset.voice)))
      }
      update()
    })
  }
  refresh();
  const bottom=node(body,'div','row buttons');
  action(bottom,'취소',closeEditor,'push');
  action(bottom,'파트 저장',()=>{
    d.artist=draft.artist;d.guests=draft.guests;
    d.lines.forEach((l,i)=>l.voices=draft.lines[i].voices);
    closeEditor();onSave()
  },'primary')
}
function studioCast(){
  castEditor(song,()=>{
    if(!drafts.includes(song))remember(song,song.title||'새 곡');
    draw()
  })
}
function albumSource(album,take){
  if(!album.parts.has(take)){
    const s=sessions[take];
    album.parts.set(take,{...blank(null),title:'비 오는 창가 · '+s.name,lines:s.lyrics.split('\n').map(add),mood:s.label})
  }
  return album.parts.get(take)
}
function albumPage(album,tab,root){
  const nav=node(root,'div','subtabs recordTabs');
  for(const [key,label] of [['tracks','수록곡'],['produce','프로듀싱'],['master','마스터링'],['book','가사집'],['release','발매 관리']]){
    const b=action(nav,label,()=>albumDetail(album,key),key===tab?'selected':'');
    b.setAttribute('aria-pressed',String(key===tab))
  }
  const body=node(root,'div','productionBody');
  if(tab==='produce')productionPage(album,body);
  if(tab==='master')masterPage(album,body);
  if(tab==='book')bookPage(album,body);
  if(tab==='release')releasePage(album,body)
}
function trackHeader(root,title){
  const row=node(root,'div','collectionHead compact');
  node(row,'h2','',title);return row
}
function noRecordings(album,root){
  if(album.tracks.length)return false;
  note(root,'수록곡을 먼저 담아주세요.','bare');
  action(root,'곡 선택',()=>editTracks(album),'choice full','plus');return true
}
function productionPage(album,root){
  const refresh=()=>albumDetail(album,'produce');
  const row=trackHeader(root,'앨범 기획');
  action(row,'새 곡 기획',()=>ideaForm(album,null),'primary','plus');
  const concept=field(root,'앨범 전체 디렉',album.direction||'','textarea');
  concept.placeholder='예를 들어 여름부터 가을까지, 두 사람이 번갈아 부르는 이별 이야기';
  concept.oninput=()=>{album.direction=concept.value};
  const controls=node(root,'div','row planActions');
  action(controls,'트랙 구성 예시',()=>suggestTracks(album),'choice','notebook');
  if(drafts.some(d=>!album.ideas.includes(d)&&![...album.parts.values()].includes(d))){
    action(controls,'작업실 초안 가져오기',()=>{
      const body=openEditor('작업실 초안 가져오기');
      note(body,'같은 초안을 연결해요. 작업실에서 수정한 내용도 여기에 반영돼요.');
      for(const d of drafts.filter(d=>!album.ideas.includes(d)&&![...album.parts.values()].includes(d)))
        action(body,d.title,()=>{album.ideas.push(d);closeEditor();refresh()},'choice full')
    },'choice')
  }
  function work(d){
    if(!drafts.includes(d))remember(d,d.title);
    loadDraft(d);toggleNotes(true)
  }
  function item(d,idea,i){
    const box=node(root,'div','planItem');
    const info=node(box,'div','metadata');
    node(info,'h3','',String(i+1).padStart(2,'0')+'　'+d.title);
    if(d.mood)note(info,d.mood);
    note(info,credits(d),'castCredit');
    const actions=node(box,'div','row');
    action(actions,'참여 가수와 파트',()=>castEditor(d,refresh),'choice','micStand');
    action(actions,'작업실 열기',()=>work(d),'tinted','pen');
    if(idea){
      action(actions,'기획 수정',()=>ideaForm(album,d));
      action(actions,'목록에서 빼기',()=>{album.ideas.splice(i,1);refresh()},'danger')
    }
  }
  if(album.ideas.length){
    node(root,'h3','blockTitle','기획 중 · '+album.ideas.length);
    note(root,'기획 곡은 수록곡과 발매 목록에 자동으로 들어가지 않아요.');
    album.ideas.forEach((d,i)=>item(d,true,i))
  }
  node(root,'h3','blockTitle','수록곡 가창 계획');
  note(root,'파트를 바꿔도 기존 녹음은 그대로예요. 작업실에서 줄마다 디렉을 남길 수 있어요.');
  if(!noRecordings(album,root))album.tracks.forEach((t,i)=>item(albumSource(album,t),false,i))
}
function ideaForm(album,d){
  const body=openEditor(d?'기획 수정':'새 곡 기획');
  const title=field(body,'곡 제목',d?.title||'');
  const direction=field(body,'이 곡의 역할과 분위기',d?.mood||'','textarea');
  const error=note(body,'','problem');
  action(body,'기획 저장',()=>{
    if(!title.value.trim()){error.textContent='제목을 입력하세요.';return}
    if(!d){d=blank(defaultArtist());album.ideas.push(d)}
    d.title=title.value.trim();d.mood=direction.value.trim();
    closeEditor();albumDetail(album,'produce')
  },'primary full');title.focus()
}
function suggestTracks(album){
  const body=openEditor('트랙 구성 예시');
  note(body,'세 곡의 역할을 먼저 정해보세요. 직접 고칠 수 있는 예시예요.');
  const entries=[['첫 장면','도입 · 악기를 줄이고 한 사람의 목소리로 시작'],['서로의 대답','중심곡 · 두 사람이 한 줄씩 주고받고 후렴에서 합창'],['남은 계절','엔딩 · 첫 곡의 멜로디를 느린 템포로 다시 꺼내기']];
  const values=entries.map(([title,role])=>field(body,role,title));
  action(body,'기획 목록에 추가',()=>{
    for(const [i,input] of values.entries()){
      const title=input.value.trim();if(!title)continue;
      album.ideas.push({...blank(),title,mood:entries[i][1]})
    }
    closeEditor();albumDetail(album,'produce')
  },'primary full')
}
function linkedAlbums(d){
  return albums.filter(a=>a.ideas.includes(d)||a.tracks.some(t=>a.parts.get(t)===d))
}

// Keep the mastering audition separate from the recorded takes and exports.
let disposeMonitor=null;
function stopMonitor(){
  if(disposeMonitor)disposeMonitor();
  disposeMonitor=null
}
function masterPage(album,root){
  trackHeader(root,'음량과 곡 사이 확인');
  if(noRecordings(album,root))return;
  const settings=album.master;
  const session=node(root,'div','monitor');
  const heading=node(session,'div','row');
  const title=node(heading,'strong');
  const bypass=action(heading,'원본 비교',()=>{
    dry=!dry;apply();bypass.textContent=dry?'조정본 듣기':'원본 비교'
  },'choice push');
  const player=node(session,'audio');player.controls=true;
  const status=note(session,'','hint');status.setAttribute('role','status');
  const controls=node(root,'div','row');
  const soft=checkField(controls,'큰 소리 압축',settings.compress);
  let ctx,source,gain,compressor,dry=false,active=0,transition=false,stopAt=null;
  const items=[];
  const clean=()=>{transition=false;stopAt=null};
  function connect(){
    if(ctx)return;
    if(!window.AudioContext||location.protocol==='file:'){
      status.textContent='음량 조절은 로컬 미리보기 서버에서 사용할 수 있어요. 지금은 원본으로 재생해요.';return
    }
    try{
      ctx=new AudioContext();
      gain=ctx.createGain();compressor=ctx.createDynamicsCompressor();
      compressor.threshold.value=-14;compressor.ratio.value=3;compressor.knee.value=8;
      source=ctx.createMediaElementSource(player);
      source.connect(gain);compressor.connect(ctx.destination);route()
    }catch{
      status.textContent='이 브라우저에서는 조정본을 들을 수 없어요.';
      if(source)source.connect(ctx.destination)
    }
  }
  function route(){
    if(!gain)return;
    gain.disconnect();gain.connect(settings.compress&&!dry?compressor:ctx.destination)
  }
  function apply(){
    const db=settings.levels[album.tracks[active]]||0;
    if(gain)gain.gain.setTargetAtTime(dry?1:10**(db/20),ctx.currentTime,.012);
    route();
    title.textContent=sessions[album.tracks[active]].name+(dry?' · 원본':' · 조정본');
    items.forEach((item,i)=>item.classList.toggle('nowPlaying',i===active))
  }
  soft.onchange=()=>{settings.compress=soft.checked;apply()};
  function play(){
    connect();ctx?.resume();
    player.play().catch(e=>{if(e.name!=='AbortError')status.textContent='녹음을 열 수 없어요.'})
  }
  function load(i){
    active=i;player.src=sessions[album.tracks[i]].file;
    player.onloadedmetadata=null;apply()
  }
  player.onplay=()=>{connect();ctx?.resume();apply()};
  player.onended=()=>{
    if(active+1>=album.tracks.length){clean();return}
    if(transition){stopAt=8;transition=false}
    load(active+1);play()
  };
  player.ontimeupdate=()=>{
    if(stopAt!==null&&player.currentTime>=stopAt){player.pause();clean();status.textContent='곡 전환을 확인했어요.'}
  };
  album.tracks.forEach((t,i)=>{
    const item=node(root,'div','levelRow');items.push(item);
    const name=sessions[t].name;
    action(item,name,()=>{clean();status.textContent='';load(i);play()},'','wave');
    const slider=node(item,'input');slider.type='range';slider.min=-12;slider.max=6;slider.step=.5;
    slider.value=settings.levels[t]||0;slider.setAttribute('aria-label',name+' 음량');
    const out=node(item,'output','',Number(slider.value).toFixed(1)+' dB');
    slider.oninput=()=>{settings.levels[t]=Number(slider.value);out.textContent=settings.levels[t].toFixed(1)+' dB';apply()};
    action(item,'초기화',()=>{slider.value=0;slider.oninput()},'accent');
    if(i+1<album.tracks.length)action(root,'곡 사이 듣기 · 앞뒤 8초',()=>{
      clean();transition=true;load(i);status.textContent=name+' → '+sessions[album.tracks[i+1]].name;
      player.onloadedmetadata=()=>{if(transition)player.currentTime=Math.max(0,player.duration-8)};
      play()
    },'boundary','right')
  });
  load(0);
  note(root,'이 화면에서만 음량과 압축을 미리 들어요. 원본과 발매 파일에 적용되지는 않아요.','footnote');
  disposeMonitor=()=>{player.pause();player.onended=player.ontimeupdate=player.onloadedmetadata=player.onplay=null;ctx?.close()}
}
function checkField(parent,title,checked){
  const l=node(parent,'label','checkField');
  const box=node(l,'input');box.type='checkbox';box.checked=!!checked;
  node(l,'span','',title);return box
}
function bookPage(album,root){
  const row=trackHeader(root,'가사집과 참여 가수');
  if(noRecordings(album,root))return;
  action(row,'인쇄 / PDF 저장',()=>window.print(),'choice');
  note(root,'기존 녹음에 입력했던 가사와 앞으로의 가창 계획이에요. 실제로 부른 가사와 다를 수 있어요.');
  album.tracks.forEach((t,i)=>{
    const d=albumSource(album,t);
    const page=node(root,'article','lyricPage');
    const head=trackHeader(page,String(i+1).padStart(2,'0')+'　'+d.title);
    action(head,'참여 가수와 파트',()=>castEditor(d,()=>albumDetail(album,'book')),'choice');
    note(page,'가창 계획　'+credits(d),'castCredit');
    for(const l of d.lines){
      if(!lineIsLyric(l)){if(l.t)node(page,'strong','partSection',l.t);continue}
      const line=node(page,'div','bookLine');
      node(line,'span','',l.t);
      node(line,'small','',partNames(d,l))
    }
  })
}

function releaseData(a){
  return {
    title:a.name,artist:a.credit,type:a.kind,description:a.intro,
    artwork:{design:a.cover.photo?'사용자 사진':designs[a.cover.style],caption:a.cover.caption,
      revision:a.revision},
    tracks:a.tracks.map(t=>{
      const d=albumSource(a,t);
      return {title:d.title,recording:sessions[t].file,duration:sessions[t].time,lead:a.lead===t,
        plannedVoices:castOf(d),lyrics:d.lines.map(l=>({text:l.t,singers:partNames(d,l)})),
        monitorGainDb:a.master.levels[t]||0}
    }),monitorCompression:a.master.compress
  }
}
function releaseStatus(a){
  const last=a.history.at(-1);
  if(!last)return '제작 중';
  return JSON.stringify(last.album)===JSON.stringify(releaseData(a))?last.status:'변경 검토'
}
function releasePage(a,root){
  const row=trackHeader(root,'발매 관리');
  stamp(row,releaseStatus(a));
  note(root,'일정과 검수 결과를 이 탭에 기록해요. 유통사에 전송하거나 예약 발매하지 않아요.');
  const current=releaseData(a),last=a.history.at(-1);
  const revision=JSON.stringify(current);
  if(a.review.revision!==revision)a.review={revision,checks:{}};
  const review=a.review;
  const grid=node(root,'div','releaseGrid');
  const date=field(grid,'발매일','','input');date.type='date';date.value=a.date||'';
  const where=field(grid,'발매처',a.channel||'');where.placeholder='유통사 또는 공개 채널';
  const stages=['제작 중','발매 준비','발매 예정','발매 완료'];
  const status=selectBox(node(root,'div','row stageSelect'),'발매 상태',stages.map(s=>[s,s]),last?.status||stages[0]);
  status.parentNode.prepend('발매 상태');
  node(root,'h3','blockTitle','발매 전 확인');
  for(const [label,ok] of [['수록곡',a.tracks.length],['앨범 아티스트명',a.credit],['앨범 커버',a.cover]]){
    const item=node(root,'div','checkField');
    node(item,'span',ok?'checkOk':'checkMissing',ok?'확인':'미입력');
    node(item,'span','',label)
  }
  for(const key of ['최종 음원과 곡 전환 청취','가사와 실제 참여 가수 대조','음원·목소리·커버의 사용 범위 확인']){
    const box=checkField(root,key,review.checks[key]);
    review.checks[key]=box.checked;
    box.onchange=()=>{review.checks[key]=box.checked;validate()}
  }
  const hint=note(root,'','hint');hint.setAttribute('role','status');
  const save=action(root,'발매 기록 저장',()=>{
    validate();if(save.disabled)return;
    a.history.push({status:status.value,date:a.date,channel:a.channel,recordedAt:new Date().toISOString(),
      checks:{...review.checks},album:current});
    albumDetail(a,'release')
  },'primary');
  function validate(){
    a.date=date.value;a.channel=where.value.trim();
    const final=stages.indexOf(status.value)>=2;
    const missing=[];
    if(final){
      if(!a.tracks.length)missing.push('수록곡');
      if(!a.credit)missing.push('아티스트명');
      if(!a.date)missing.push('발매일');
      if(!a.channel)missing.push('발매처');
      if(!Object.values(review.checks).every(Boolean))missing.push('검수 항목');
      const now=new Date();
      const today=new Date(now.getTime()-now.getTimezoneOffset()*60000).toISOString().slice(0,10);
      if(a.date&&status.value==='발매 완료'&&a.date>today)missing.push('실제 발매일 확인')
    }
    hint.textContent=missing.length?'남은 항목　'+missing.join(' · '):'음반 구성이 바뀌면 다시 검수해요.';
    save.disabled=!!missing.length
  }
  status.onchange=date.oninput=where.oninput=validate;validate();
  node(root,'h3','blockTitle','기록 이력');
  note(root,'새로고침 전에 기록을 내려받으세요. JSON에는 가사, 가창 계획, 검수 내역과 설정이 담겨요. 음원과 이미지 파일은 제외돼요.');
  if(!last)note(root,'아직 저장한 기록이 없어요.','footnote');
  [...a.history].reverse().forEach((snapshot,i)=>{
    const entry=node(root,'div','row releaseLog');
    node(entry,'strong','',snapshot.status);
    node(entry,'span','', [snapshot.date,snapshot.channel,snapshot.album.tracks.length+'곡'].filter(Boolean).join(' · '));
    action(entry,'기록 다운로드',()=>{
      const blob=new Blob([JSON.stringify(snapshot,null,2)],{type:'application/json'});
      const link=node(entry,'a');link.href=URL.createObjectURL(blob);
      link.download=snapshot.album.title+'-release-'+(a.history.length-i)+'.json';
      link.click();link.remove();setTimeout(()=>URL.revokeObjectURL(link.href),30000)
    },'choice push')
  })
}
