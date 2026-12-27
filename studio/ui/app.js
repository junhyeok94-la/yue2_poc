'use strict';
const id=()=>crypto.randomUUID().replaceAll('-','');
const noteOverlay=matchMedia('(max-width:899px)'),railOverlay=matchMedia('(max-width:790px)');
const caption=s=>s.title||s.lyrics?.split('\n').find(l=>l.trim()&&!l.startsWith('['))?.slice(0,32)||'제목 없는 곡';
const clock=n=>Math.floor(n/60)+':'+String(Math.floor(n%60)).padStart(2,'0');
const engines={yue2:'YuE2 · F16 VAE',minimax:'MiniMax Music 3'};
const dialogueModels={'gemma4:12b':'Gemma 4 12B','qwen3:8b':'Qwen3 8B'};
let defaultChatModel='gemma4:12b',dialogueModel=defaultChatModel;
const phases={queued:'대기 중',generating:'원곡 생성 중',checking:'음원 검사 중',original:'원곡 준비 완료',separating:'보컬 분리 중',converting:'음색 변환 중',converted:'합본 검사 중',done:'완료',cancelled:'취소됨',interrupted:'중단됨',failed:'실패'};
const working=t=>!['done','cancelled','interrupted','failed'].includes(t.status);
const shortPhase=t=>({queued:'대기 중',generating:'생성 중',checking:'검사 중',original:'원곡 준비',separating:'분리 중',converting:'변환 중',converted:'검사 중'}[t.status]||phases[t.status]);
const protectedVoice=t=>t.input.voiceProcessing==='rvc-v2-articulation-5';
function takePhase(t){
  if(t.status==='generating'&&t.input.performance&&!t.input.parent)return 'ABC 작곡 · 구간 디렉 반영 중';
  if(t.status==='generating'&&t.input.cot==='full'&&!t.input.parent)return 'ABC 악보와 원곡 생성 중';
  if(t.status==='converting'&&t.input.ensemble)return '가사 정렬 · 가수별 보컬 변환 중';
  if(t.status==='converting'&&t.input.backingMode==='auto')return '화음 분석 · 주 보컬 변환 중';
  if(t.status==='converting'&&protectedVoice(t))return (t.input.keepBacking?'주 보컬':'보컬')+' 변환 · 발음 보정 중';
  return phases[t.status]
}
const fresh=(voice='',artist='',artistId='')=>({id:id(),kind:'song',rev:0,body:{title:'',lyrics:'',style:'',input:'',mode:'talk',voice,artist,artistId,engine:'yue2',directions:[],messages:[],locks:[],marks:[],stars:[],chosen:''}});
let voiceModels={},trashDays=30;
let voiceJobs=[];
let vocalSources=[],reviewAssets=null;
const voiceVersion=key=>'v'+(voiceModels[key]?.version||1);
const hasVoice=b=>!!b.voice&&Object.hasOwn(voiceModels,b.voice);
const voiceLabel=key=>voiceModels[key]?.name+' · RVC v2';
const singerLabel=b=>b.title+(b.voice?'　'+(b.title===voiceModels[b.voice].name?'RVC v2':voiceLabel(b.voice)):'');
const matchesSinger=(s,a)=>s.voice===a.body.voice&&(!s.voice||(s.artistId?s.artistId===a.id&&s.artist===a.body.title:voiceName(s)===a.body.title));
let doc=fresh(),docs=[],takes=[],past={},clips={},defaultStyle='',screen='write',selected='',timer,notifyTimer,rec,loop,watch,submitting=false;
const pending=new Set(),saves=new Map(),dirty=new Set(),saveErrors=new WeakMap();
const items=kind=>docs.filter(d=>d.kind===kind&&!d.body.hidden);
const myTakes=()=>takes.filter(t=>t.song===doc.id);
const song=()=>doc.body;
const refTake=ref=>takes.find(t=>t.id===ref?.split('/')[0]);
const version=ref=>ref.split('/')[1];
const voiceName=b=>b.artist||(b.voice==='guest-1'?'게스트':b.voice?'서윤':'가수 미지정');
function node(parent,tag,text='',cls=''){
  const n=document.createElement(tag);
  n.textContent=text;
  if(cls)n.className=cls;
  if(parent)parent.append(n);
  return n
}
const row=(p,cls='')=>node(p,'div','','row '+cls);
function pulse(parent){
  const mark=node(parent,'span','','pulse');
  mark.setAttribute('aria-hidden','true');
  for(let i=0;i<5;i++)node(mark,'i');
  return mark
}
function tickElapsed(){
  for(const label of all('[data-started]')){
    const seconds=Math.max(0,Math.floor(Date.now()/1000-Number(label.dataset.started)));
    label.textContent=clock(seconds).padStart(5,'0')
  }
}
function elapsed(parent,started){
  const label=node(parent,'span','','elapsed');
  label.dataset.started=started;label.setAttribute('aria-hidden','true')
}
const button=(p,label,fn,cls='')=>{
  const b=node(p,'button',label,cls);
  b.type='button';b.onclick=fn;return b
};
function field(p,label,value='',multiline=false){
  const l=node(p,'label',label,'field'),n=node(l,multiline?'textarea':'input');
  n.value=value;n.maxLength=multiline?12000:100;return n
}
function select(p,label,options,value){
  const l=node(p,'label',label,'field'),n=node(l,'select');
  for(const [v,name] of Object.entries(options))node(n,'option',name).value=v;
  n.value=value;return n
}
function player(p,url){
  const a=node(p,'audio');a.controls=true;a.preload='metadata';a.src=url;return a
}
document.addEventListener('play',e=>{for(const a of all('audio'))if(a!==e.target)a.pause()},true);
function toast(text,sticky=false){
  const n=$('editor').open?$('modalStatus'):$('notice');
  delete n.dataset.save;
  n.textContent=text;n.hidden=false;clearTimeout(notifyTimer);
  if(!sticky)notifyTimer=setTimeout(()=>n.hidden=true,4600)
}
window.addEventListener('unhandledrejection',e=>{
  if(e.reason?.songSave){e.preventDefault();return}
  toast(e.reason?.message||'다시 시도해 주세요.',true)
});
function modal(title){
  const m=$('editor');m.close();m.replaceChildren();m.classList.remove('previewDialog');
  const r=row(m);node(r,'h2',title).id='heading';
  const close=button(r,'',()=>m.close(),'icon push');close.append(icon('close'));close.ariaLabel='닫기';
  const n=node(m,'div','','content');
  const status=node(m,'p','','error');status.id='modalStatus';status.hidden=true;status.setAttribute('role','alert');
  m.showModal();syncRibbon();return n
}
function ok(p,text,fn){
  const btn=button(row(p,'end'),text,async()=>{
    btn.disabled=true;
    try{if(await fn()!==false&&p.isConnected)$('editor').close()}
    catch(e){if(!e?.songSave)toast(e?.message||'다시 시도해 주세요.',true)}
    finally{btn.disabled=false}
  },'primary');
  return btn
}
let workspace='main';
const workspaceKey=k=>workspace==='main'?k:workspace+'-'+k;
async function api(url,data){
  const opts=data===undefined?{}:{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)};
  if(data instanceof Blob){opts.headers={'Content-Type':data.type.split(';')[0]};opts.body=data}
  if(opts.headers)opts.headers['X-Workspace']=workspace;
  const res=await fetch(url,opts).catch(()=>{throw Error('작업실 서버에 연결할 수 없어요. 다시 실행해 주세요.')});
  const value=await res.json();
  if(!res.ok)throw Error(value.error||'요청에 실패했어요.');
  return value
}
function remember(d){
  docs=[d,...docs.filter(o=>o.id!==d.id)];
  if(d===doc)localStorage.setItem(workspaceKey('currentSong'),d.id)
}
function saveWarning(d,error){
  if(d!==doc)return;
  $('saveWarning').hidden=!error;
  $('saveReason').textContent=error?'저장하지 못했어요. '+error.message:'';
  const status=$('modalStatus');
  if(error&&$('editor').open){
    status.textContent=$('saveReason').textContent;status.hidden=false;status.dataset.save=d.id
  }else if(status?.dataset.save===d.id){
    status.hidden=true;delete status.dataset.save
  }
}
$('retrySave').onclick=async()=>{
  clearTimeout(timer);
  $('retrySave').disabled=true;
  try{await save()}finally{$('retrySave').disabled=false}
};
function save(d=doc){
  const copy=structuredClone(d.body);
  dirty.add(d);
  if(d===doc)$('saved').textContent='저장 중';
  const done=(saves.get(d)||Promise.resolve()).catch(()=>{}).then(async()=>{
    const reply=await api('/save',{id:d.id,kind:d.kind,rev:d.rev,body:copy});
    d.rev=reply.rev;remember(d);
    if(saves.get(d)===done&&d.body.input===copy.input){
      dirty.delete(d);saveErrors.delete(d);
      if(d===doc){$('saved').textContent='저장됨';saveWarning(d,null)}
      rail()
    }
  }).catch(e=>{
    if(d.kind==='song'){
      e.songSave=true;
      if(saves.get(d)===done){
        saveErrors.set(d,e);
        if(d===doc){$('saved').textContent='저장 실패';saveWarning(d,e)}
        else rail()
      }
    }
    throw e
  });
  saves.set(d,done);
  return done
}
async function flush(){
  clearTimeout(timer);
  if(dirty.has(doc))await save(doc);
  else if(saves.has(doc))await saves.get(doc)
}
window.addEventListener('beforeunload',e=>{if(dirty.size||rec){e.preventDefault();e.returnValue=''}});
function sidebar(open){
  document.body.classList.toggle('collapsed',!open&&!railOverlay.matches);
  document.body.classList.toggle('menuOpen',open&&railOverlay.matches);
  syncPanels();
  (open?$('collapse'):$('openRail')).focus()
}
function overlay(){
  if(document.body.classList.contains('menuOpen')&&railOverlay.matches)return $('rail');
  if(screen==='write'&&noteOverlay.matches&&!$('notebook').hidden)return $('notebook');
  return null
}
function syncPanels(){
  if(!railOverlay.matches)document.body.classList.remove('menuOpen');
  const panel=overlay(),menu=panel===$('rail'),notesOpen=panel===$('notebook');
  document.querySelector('main').inert=menu;
  for(const n of [document.querySelector('header'),$('conversation'),$('rail')])n.inert=notesOpen;
  $('openRail').setAttribute('aria-expanded',String(menu));
  for(const n of [$('rail'),$('notebook')]){
    if(n===panel){n.setAttribute('role','dialog');n.setAttribute('aria-modal','true')}
    else{n.removeAttribute('role');n.removeAttribute('aria-modal')}
  }
  const warning=$('saveWarning');
  if(notesOpen)$('pages').before(warning);
  else if(warning.parentElement===$('notebook'))$('takeStatus').before(warning);
  if(panel&&!panel.contains(document.activeElement)&&!$('editor').open){
    (menu?$('collapse'):$('closeNotes')).focus()
  }
  syncRibbon()
}
for(const media of [railOverlay,noteOverlay])media.addEventListener?.('change',syncPanels);
$('editor').addEventListener('close',()=>{
  if(!$('editor').open)for(const a of all('#editor audio'))if(!a.paused)a.pause();
  syncPanels()
});
function rail(){
  const list=$('drafts');list.replaceChildren();
  const songs=items('song');$('history').hidden=!songs.length;
  $('trash').hidden=!docs.some(d=>d.kind==='song'&&d.body.hidden);
  for(const s of songs){
    const t=takes.find(t=>t.song===s.id&&working(t));
    const entry=node(list,'div','','songEntry'+(s.id===doc.id?' active':''));
    const b=button(entry,'',()=>openSong(s));
    node(b,'span',caption(s.body));
    if(saveErrors.has(s))node(b,'small','저장 실패','push error');
    else if(t)node(b,'small',takeOffline?'확인 필요':shortPhase(t),'push accent').title=takeOffline?'진행 상태를 확인할 수 없어요':takePhase(t);
    else if(s.body.chosen)b.append(icon('wave'));
    const del=button(entry,'',()=>confirmSongTrash(s),'icon discard');
    del.append(icon('trash'));del.title='곡 삭제';del.setAttribute('aria-label',caption(s.body)+' 곡 삭제')
  }
  $('recent').replaceChildren();
  for(const k of ['blind-C','blind-F']){
    if(!past[k])continue;
    const b=button($('recent'),'',()=>importView(k),'take');
    node(b,'span','',k.endsWith('C')?'cover':'cover pop');
    const n=node(b,'span',past[k].title);
    node(n,'small',k.endsWith('C')?'내 선택 · 블라인드':'최고점 · 블라인드')
  }
}
function confirmSongTrash(s,restore=false){
  if(rec||pending.has(s)||submitting)return toast('진행 중인 녹음이나 요청을 마친 뒤 다시 시도해 주세요.');
  const versions=takes.filter(t=>t.song===s.id);
  if(versions.some(working))return toast('음원 생성이 끝나거나 취소된 후 삭제할 수 있어요.');
  const affected=docs.filter(a=>a.kind==='album'&&(restore?s.body._trash?.[a.id]:
    a.body.tracks.some(ref=>versions.some(t=>ref.startsWith(t.id+'/')))));
  const albums=Object.fromEntries(affected.map(a=>[a.id,a.rev]));
  const p=modal(restore?'곡을 복구할까요?':'곡을 삭제할까요?');
  node(p,'strong',caption(s.body));
  node(p,'p',restore?'대화, 가사, 곡 노트와 모든 테이크를 내 곡으로 복구해요.':
    '대화, 가사, 곡 노트와 모든 테이크를 휴지통으로 옮겨요. '+trashDays+'일 동안 복구할 수 있고 이후 자동으로 영구 삭제돼요.');
  if(affected.length){
    node(p,'p',affected.map(a=>'〈'+a.body.title+'〉').join(', ')+(restore?'에 다시 수록해요.':'의 수록곡에서도 빠져요.'));
    node(p,'p','기존 출력 파일과 발매 기록은 유지돼요. 변경된 음반은 마스터를 다시 출력해야 해요.','sub')
  }
  const actions=row(p,'end');
  const cancel=button(actions,'취소',()=>$('editor').close(),'choice');
  const go=button(actions,restore?'복구':'곡 삭제',async()=>{
    go.disabled=cancel.disabled=true;
    try{
      await flush();
      if(s!==doc&&saves.has(s))await saves.get(s);
      const result=await api('/song-trash',{id:s.id,rev:s.rev,restore,albums});
      for(const a of result.albums)Object.assign(docs.find(d=>d.id===a.id),a);
      Object.assign(s,{body:result.body,rev:result.rev});
      remember(s);
      takes=takes.filter(t=>t.song!==s.id).concat(result.takes);
      $('editor').close();
      if(!restore&&doc===s){
        watch=null;
        await openSong(items('song')[0]||fresh())
      }else{
        rail();
        if(affected.length&&screen==='album')listView('album')
      }
      toast(restore?'내 곡으로 복구했어요.':'곡 전체를 휴지통으로 옮겼어요.')
    }finally{go.disabled=cancel.disabled=false}
  },restore?'primary':'confirmDelete');
  cancel.focus()
}
function forgetSongs(ids){
  const gone=new Set(ids);
  docs=docs.filter(d=>{
    if(d.kind!=='song'||!d.body.hidden||!gone.has(d.id))return true;
    saves.delete(d);return false
  });
  rail()
}
function confirmPurge(songs,all){
  const p=modal(all?'휴지통을 비울까요?':'곡을 영구 삭제할까요?');
  node(p,'strong',all?songs.length+'곡 전체':caption(songs[0].body));
  node(p,'p','대화, 가사, 곡 노트, 녹음과 테이크를 영구 삭제해요. 삭제 후에는 복구할 수 없어요.');
  node(p,'small','다른 작업에 쓰이는 파일과 이미 출력한 음반은 남아요.');
  const expected=Object.fromEntries(songs.map(d=>[d.id,d.rev]));
  const actions=row(p,'end');
  const cancel=button(actions,'취소',showTrash,'choice');
  const go=button(actions,'영구 삭제',async()=>{
    go.disabled=cancel.disabled=true;
    try{
      const result=await api('/song-purge',{songs:expected});
      forgetSongs(result.deleted);
      if(p.isConnected){
        if($('trash').hidden)$('editor').close();else showTrash()
      }
      toast(result.deleted.length+'곡을 영구 삭제했어요.'+(result.pending?' 사용 중인 파일은 나중에 정리해요.':''))
    }finally{go.disabled=cancel.disabled=false}
  },'confirmDelete');
  cancel.focus()
}
function showTrash(){
  const p=modal('휴지통');
  const songs=docs.filter(d=>d.kind==='song'&&d.body.hidden);
  if(!songs.length)return node(p,'p','휴지통이 비어 있어요.');
  node(p,'p','삭제한 곡은 '+trashDays+'일 후 자동으로 영구 삭제돼요. 작업실이 꺼져 있으면 다음 실행 때 정리해요.','sub');
  for(const s of songs){
    const r=row(p,'trashItem'),info=node(r,'div');
    node(info,'strong',caption(s.body));
    const expires=new Date((s.body.trashedAt+trashDays*86400)*1000);
    node(info,'small',expires.toLocaleString('ko-KR',{dateStyle:'medium',timeStyle:'short'})+' 삭제 예정');
    button(r,'복구',()=>confirmSongTrash(s,true),'choice');
    button(r,'영구 삭제',()=>confirmPurge([s],false),'removeSong')
  }
  button(row(p,'end'),'휴지통 비우기',()=>confirmPurge(songs,true),'confirmDelete')
}
$('trash').onclick=showTrash;
function navigate(name,title=''){
  if(rec)throw Error('녹음을 마치거나 취소해 주세요.');
  if(screen==='takes')takeAudio.stop();
  const fromMenu=document.body.classList.contains('menuOpen');
  screen=name;
  document.body.classList.remove('menuOpen');
  $('studio').hidden=name!=='write';$('other').hidden=name==='write';
  $('other').replaceChildren();$('other').scrollTop=0;
  $('rename').hidden=$('showNotes').hidden=name!=='write';
  $('back').hidden=$('otherTitle').hidden=name==='write';$('otherTitle').textContent=title;
  for(const key of ['write','artist','album'])$(key+'Tab').classList.toggle('active',name===key);
  if(name==='write')draw();
  else $('showTakes').hidden=true;
  syncPanels();
  if(fromMenu&&!overlay())$('openRail').focus()
}
async function openSong(next){
  if(rec)return toast('녹음을 먼저 마쳐 주세요.');
  await flush();
  doc=next;selected='';loop=null;reviewing=null;
  if(next.rev)localStorage.setItem(workspaceKey('currentSong'),next.id);else localStorage.removeItem(workspaceKey('currentSong'));
  $('saved').textContent=saveErrors.has(next)?'저장 실패':dirty.has(next)?'저장 중':next.rev?'저장됨':'';
  saveWarning(next,saveErrors.get(next));
  $('text').value=song().input;toggleNotes(false);navigate('write');rail();resize()
}
function toggleNotes(open){
  const restore=!open&&!$('notebook').hidden&&$('notebook').contains(document.activeElement);
  $('notebook').hidden=!open;$('showNotes').setAttribute('aria-expanded',String(open));
  if(open)notes();
  syncPanels();
  if(restore)$('showNotes').focus()
}
function resize(){
  const n=$('text');n.style.height='auto';n.style.height=n.scrollHeight+'px';
  $('send').disabled=!n.value.trim()||pending.has(doc)||!!rec;
  syncRibbon()
}
function setMode(mode,idx=-1){
  toolsMenu(false);
  const s=song();s.mode=mode;s.idx=idx;
  if(noteOverlay.matches)toggleNotes(false);
  compose();$('text').focus()
}
function compose(){
  const s=song(),line=s.lyrics.split('\n')[s.idx];
  const name=taskLabels[s.mode]?taskLabels[s.mode]+(s.idx>0?' · '+sectionLabel(sectionsOf(s.lyrics),s.idx):''):
    {talk:'',lyrics:'가사로 담기',style:'곡 전체 분위기',note:'디렉 남기기 · '+line,line:'한 줄 제안 · '+line}[s.mode];
  $('scope').textContent=name;$('context').hidden=!name;$('context').dataset.mode=s.mode;
  $('text').placeholder={talk:'떠오른 장면이나 한 소절을 들려주세요',lyrics:'구간명과 줄바꿈을 그대로 붙여 넣으세요',style:'늦은 밤 재즈, 로즈 피아노와 브러시 드럼',note:'들을 때 확인할 디렉을 남겨주세요',line:'이 줄을 어떻게 바꿔볼까요?'}[s.mode];
  if(taskExamples[s.mode])$('text').placeholder=taskExamples[s.mode];
  $('send').ariaLabel=name||'보내기';resize()
}
function draw(){
  const s=song();$('title').textContent=caption(s);$('artistName').textContent=voiceName(s);
  $('write').classList.toggle('empty',!s.messages.length&&!s.lyrics&&!s.style);
  const chat=$('chat');chat.replaceChildren();
  for(const m of s.messages){
    const n=node(chat,'div','','entry '+m.role);
    if(m.role==='assistant'){
      const label=node(n,'div',s.artist||'음악 파트너','speaker');label.prepend(icon('wave'));
      if(taskLabels[m.mode]||m.changes?.length)node(label,'small',taskLabels[m.mode]||'작사');
      if(dialogueModels[m.chatModel])node(label,'small',dialogueModels[m.chatModel]);
    }
    if(m.label)node(n,'small',m.label);
    const said=m.role==='assistant'&&m.lyrics?m.text.replace(m.lyrics,'').trim():m.text;
    if(said)node(n,'div',said);
    if(m.asset){
      player(n,'/assets/'+m.asset);
      button(n,m.sketch?'리듬 스케치 · '+m.sketch.bpm+' BPM':'소리로 만들기',()=>sketch(m))
    }
    if(m.role==='assistant')proposalSummary(n,m);
    if(m.failed)button(n,'다시 요청',()=>retryAsk(m))
  }
  if(pending.has(doc)){
    const state=row(chat,'replyPending');
    pulse(state);node(state,'span','음악 파트너가 답변을 준비하고 있어요');
    elapsed(state,replyStarted.get(doc));tickElapsed()
  }
  if(!s.messages.length&&s.lyrics)node(chat,'div',s.lyrics,'entry');
  requestAnimationFrame(()=>chat.scrollTop=chat.scrollHeight);
  compose();notes();quick()
}
function quick(){
  $('showTakes').hidden=screen!=='write'||(!myTakes().length&&unconfirmedSong!==doc);
  const q=$('quick');q.replaceChildren();
  const active=myTakes().find(working);
  if(unconfirmedSong===doc)button(q,'상태 확인 필요 →',()=>listen(),'accent');
  else if(active){
    const live=button(q,takeOffline?'상태 확인 필요 →':takePhase(active)+' →',()=>listen(),'accent');
    if(!takeOffline&&active.status!=='queued')live.prepend(pulse(null))
  }
  else if(myTakes().length)button(q,'테이크 '+myTakes().length+'개 듣기',()=>listen(),'accent');
  if(song().lyrics.trim())button(q,'생성 전 확인',preview,'primary push')
}
function notes(){
  const s=song(),p=$('pages');p.replaceChildren();
  albumContext(p);
  if(notebookTop(p,s))return;
  const band=row(p);node(band,'h3','목소리');button(band,voiceName(s),pickSinger,'push accent');
  const style=row(p);node(style,'h3','전체 스타일');button(style,'편집',()=>editStyle(),'push accent');
  node(p,'p',s.style||defaultStyle,'sub');
  node(p,'small','YuE2는 전체 스타일과 함께 곡 노트에 저장한 구간 디렉도 반영할 수 있어요.');
  const top=row(p);node(top,'h3','가사');button(top,'이력',historyView,'push');
  button(top,s.lyrics?'편집':'작성',()=>reviewLyrics(),'accent');
  scoreView(p,s);
  const archived=s.directions.filter(v=>v.index<0);
  if(archived.length){
    const details=node(p,'details');node(details,'summary','보관한 디렉 '+archived.length);
    for(const d of archived)node(details,'p',d.line+' · '+d.text,'sub')
  }
  $('preview').hidden=!s.lyrics.trim()
}
function changeLyrics(next){
  if(next.length>12000)throw Error('한 곡에는 가사 12,000자까지 담을 수 있어요.');
  const s=song(),before=s.lyrics.split('\n'),after=next.split('\n');
  if(next===s.lyrics)return;
  // Reattach only uniquely matched lines. Keep ambiguous directions archived.
  const mapping=new Map();
  for(const l of new Set(before)){
    const a=before.flatMap((x,i)=>x===l?[i]:[]),b=after.flatMap((x,i)=>x===l?[i]:[]);
    if(a.length===b.length)a.forEach((i,k)=>mapping.set(i,b[k]))
  }
  const locked=s.locks.map(i=>mapping.get(i));
  if(locked.some(i=>i===undefined)||locked.some((v,i)=>i&&v<locked[i-1]))throw Error('잠근 줄을 유지하거나 곡 노트에서 잠금을 먼저 풀어 주세요.');
  const moved=s.directions.filter(d=>d.index>=0&&!mapping.has(d.index));
  const missing=(s.cues||[]).filter(c=>!mapping.has(c.start));
  if(missing.length&&!confirm('구성이 바뀌어 '+missing.map(c=>c.part).join(', ')+' 디렉을 연결할 수 없어요. 해당 디렉을 지우고 계속할까요?'))return false;
  if(moved.length&&!confirm('바뀐 줄의 디렉 '+moved.length+'개를 곡 노트에 따로 보관할까요?'))return false;
  s.directions.forEach(d=>d.index=mapping.get(d.index)??-1);
  s.cues=(s.cues||[]).filter(c=>mapping.has(c.start)).map(c=>({...c,start:mapping.get(c.start)}));
  delete s.undo;
  s.lyrics=next;s.locks=locked;s.mode='talk';s.idx=-1;
  if(!s.title)s.title=caption(s).slice(0,32)
}
function reviewLyrics(m={}){
  const s=song(),p=modal('가사 편집');
  let next=m.lyrics??s.lyrics;
  if(m.index>=0){
    const lines=s.lyrics.split('\n');
    if(lines[m.index]!==m.target||m.base!==s.lyrics)return node(p,'p','제안 뒤 가사가 바뀌었어요. 지금 가사를 기준으로 다시 요청해 주세요.');
    lines[m.index]=m.lyrics;next=lines.join('\n')
  }
  if(m.lyrics&&s.lyrics){
    const d=node(p,'details');node(d,'summary','현재 가사');node(d,'p',s.lyrics,'pre');
    if(m.base!==undefined&&m.base!==s.lyrics)node(p,'p','제안 이후 원문이 바뀌었어요. 내용을 대조해 주세요.','error')
  }
  const input=field(p,'적용할 전체 가사',next,true);input.rows=11;
  if(m.lyrics&&s.lyrics&&!(m.index>=0))button(p,'현재 가사 뒤에 붙이기',()=>input.value=s.lyrics+'\n\n'+m.lyrics,'choice');
  ok(p,'가사로 담기',async()=>{
    if(!input.value.trim())throw Error('가사 한 줄을 입력해 주세요.');
    if(changeLyrics(input.value)===false)return false;
    if(m.restore)s.style=m.restore.style;
    s.messages.push({role:'system',label:'곡 노트',text:'가사 '+s.lyrics.split('\n').filter(Boolean).length+'줄을 담았어요.'});
    await save();draw();toggleNotes(true)
  })
}
function editStyle(value=song().style||defaultStyle){
  const p=modal('전체 스타일'),n=field(p,'원곡에 전달할 분위기와 악기',value,true);
  n.maxLength=2000;n.rows=5;
  ok(p,'적용',async()=>{song().style=n.value.trim();await save();draw()})
}
async function historyView(){
  const p=modal('이전 초안');
  const rows=await api('/history/'+doc.id);
  if(!rows.length)node(p,'p','가사나 분위기를 바꾸면 이전 원문이 여기에 남아요.');
  for(const x of rows)button(p,'#'+x.rev+'　'+x.body.lyrics.slice(0,60)+'　'+x.body.style.slice(0,30),()=>reviewLyrics({lyrics:x.body.lyrics,restore:x.body}),'list')
}
function editLine(i){
  const s=song(),l=s.lyrics.split('\n')[i],p=modal('가사 '+(i+1)+'행');
  node(p,'p',l,'quote');
  const r=row(p);
  for(const [key,name] of [['note','디렉 남기기'],['line','AI와 수정']]){
    button(r,name,()=>{$('editor').close();setMode(key,i)},'choice').disabled=key==='line'&&s.locks.includes(i)
  }
  button(r,s.locks.includes(i)?'잠금 풀기':'줄 잠금',async()=>{
    s.locks=s.locks.includes(i)?s.locks.filter(n=>n!==i):s.locks.concat(i).sort((a,b)=>a-b);
    await save();notes();$('editor').close()
  });
  for(const d of s.directions.filter(x=>x.index===i)){
    const r=row(p);node(r,'p',d.text);
    button(r,'보관',async()=>{d.index=-1;await save();notes();editLine(i)},'accent')
  }
}
const replyStarted=new WeakMap();
async function ask(d,target='',index=-1){
  if(pending.has(d))return;
  replyStarted.set(d,Date.now()/1000);
  pending.add(d);const s=d.body,base=s.lyrics,baseStyle=s.style,baseBrief=s.brief||'',baseCues=cueKey(s);
  const {task,focus}=s.messages.at(-1);
  const request=s.messages.at(-1).text,chatModel=dialogueModel;
  if(doc===d)draw();
  try{
    await save(d);
    const {reply,...proposal}=await api('/chat',{id:d.id,rev:d.rev,target,index,model:chatModel});
    const answer={role:'assistant',text:reply,...proposal,base,baseStyle,baseBrief,baseCues,index,target,chatModel};
    s.messages.push(answer);
    if(doc===d&&screen==='write'&&hasReview(proposal)){
      reviewing=answer;
      if(matchMedia('(min-width:900px)').matches){
        $('notebook').hidden=false;$('showNotes').setAttribute('aria-expanded','true');$('pages').scrollTop=0
      }
    }
  }catch(e){s.messages.push({role:'system',text:e.message,failed:true,request,index,target,task,focus})}
  finally{pending.delete(d);try{await save(d)}finally{if(doc===d)draw()}}
}
function retryAsk(m){
  if(pending.has(doc))return;
  const s=song(),text=m.request||s.messages.slice(0,s.messages.indexOf(m)).reverse().find(v=>v.role==='user')?.text;
  if(!text)return;
  s.messages.push({role:'user',text,task:m.task,focus:m.focus});return ask(doc,m.target,m.index)
}
async function send(){
  const s=song(),text=$('text').value,mode=s.mode,index=s.idx??-1;
  if(!text.trim()||pending.has(doc)||rec)return;
  const target=s.lyrics.split('\n')[index]||'';
  if(mode==='lyrics'){
    if(changeLyrics(s.lyrics?s.lyrics+'\n\n'+text:text)===false)return;
  }else if(mode==='style'){
    if(text.length>2000)return toast('전체 스타일은 2,000자까지 담을 수 있어요.');
    s.style=text
  }else if(mode==='note')s.directions.push({index,line:target,text});
  const task=mode==='writeLyrics'?'lyrics':taskLabels[mode]?mode:undefined;
  const focus=task&&index>0?index:undefined;
  s.messages.push({role:'user',text,task,focus,label:task?$('scope').textContent:
    {lyrics:'가사로 담음',style:'전체 스타일',note:'들을 때 확인 · '+target,line:'수정 제안 · '+target}[mode]});
  s.input=$('text').value='';s.mode='talk';s.idx=-1;
  clearTimeout(timer);
  reviewing=null;
  if(task)return ask(doc);
  if(['talk','line'].includes(mode))return ask(doc,target,index);
  draw();toggleNotes(true);await save()
}
function backingNotice(p){
  node(p,'small','코러스와 화음을 자동으로 찾아요. 겹치는 구간은 주 보컬만 변환하고 코러스는 원래 음색으로 남겨요.')
}
function preview(){
  const s=song(),p=modal('생성 전 확인');
  const dialog=$('editor');dialog.classList.add('previewDialog');
  const parts=sectionsOf(s.lyrics);
  node(p,'small','보내는 가사 · '+parts.length+'구간 '+parts.reduce((sum,part)=>sum+part.rows.length,0)+'행');
  const lyrics=node(p,'div',s.lyrics,'pre quote');
  lyrics.tabIndex=0;lyrics.setAttribute('role','region');lyrics.setAttribute('aria-label','보내는 가사');
  const style=field(p,'전체 스타일',s.style||defaultStyle,true);style.maxLength=2000;
  listeningNotes(p,s);
  for(const d of s.directions.filter(x=>x.index>=0))node(p,'p','들을 때 확인 · '+d.line+' — '+d.text);
  const detail=node(p,'details'),summary=node(detail,'summary');
  const engine=select(detail,'원곡 엔진',engines,s.engine);
  const count=parts.filter(part=>{
    const cue=cueAt(s,part);
    return cue&&sectionFields.some(key=>cue[key]?.trim())
  }).length;
  const option=node(count?p:null,'label','구간 디렉 '+count+'개 반영','check');
  const use=node(option,'input');use.type='checkbox';use.checked=s.applyDirections!==false;
  const hint=node(count?p:null,'small');
  function describeEngine(){
    const supported=engine.value==='yue2';
    option.hidden=!count||!supported;
    hint.hidden=!count;
    hint.textContent=!supported?'MiniMax에서는 구간 디렉을 청취 메모로만 남겨요.':
      use.checked?'ABC 악보를 만든 뒤 디렉에 맞춰 다시 생성해 시간이 더 걸려요.':'가사와 전체 스타일로만 만들어요. 저장한 디렉은 그대로 남아요.';
    summary.textContent='고급 설정 · '+engines[engine.value]+(engine.value==='yue2'?' · ABC 자동 작곡':'')
  }
  use.onchange=describeEngine;
  engine.onchange=describeEngine;describeEngine();
  node(p,'p',s.voice?voiceName(s)+' '+voiceVersion(s.voice)+' · RVC v2 + ⑤ 발음 보정으로 변환해요. 원곡도 남아요.':'가수 미지정 · 원곡 그대로 들어요. 한 줄 디렉과 녹음은 청취 메모로 남아요.','sub');
  if(s.voice)backingNotice(p);
  const submit=async(extra={})=>{
    s.engine=engine.value;s.style=style.value.trim()||defaultStyle;
    if(count&&s.engine==='yue2')s.applyDirections=use.checked;
    await save();await generate(extra)
  };
  if(s.lyrics.trim())button(p,'피처링·듀엣으로 만들기',()=>ensembleEditor(null,submit),'accent');
  const confirm=ok(p,s.voice?'원곡 만들고 목소리 입히기':'원곡 만들기',()=>submit());
  const actions=confirm.parentElement;
  dialog.append(actions);
  actions.prepend(button(null,'돌아가기',()=>dialog.close(),'choice'))
}
async function generate(extra={}){
  if(submitting)return;
  submitting=true;
  try{
    const current=doc;
    await flush();
    const result=await api('/generate',{song:current.id,rev:current.rev,request:id(),...extra});
    if(current===doc){
      toggleNotes(false);watch=result.id;
      // A successful submission must not look like a failed one if the next read fails.
      try{
        takes=(await api('/takes')).takes;
        takeOffline=false;unconfirmedSong=null;lastTakeRead=Date.now();
        const submitted=myTakes().find(t=>t.id===result.id);
        if(submitted)$('takeStatus').textContent=(myTakes().indexOf(submitted)+1)+'번 '+takePhase(submitted)
      }catch{
        takeOffline=true;unconfirmedSong=current;
        $('takeStatus').textContent='생성을 요청했어요. 진행 상태를 확인할 수 없어요.'
      }
      if(current===doc){listen();rail()}
    }
    poll()
  }finally{submitting=false}
}
let polling=false,takeOffline=false,unconfirmedSong=null,lastTakeRead=Date.now();
const stageStarts=new Map();
function takeSteps(t){
  const input=t.input,reuse=input.parent||input.imported;
  const stages=[
    ['queued','순서 대기','앞선 작업이 끝나면 시작해요.'],
    ['generating',reuse?'원곡 불러오기':input.cot==='full'?'작곡과 원곡 생성':'원곡 생성',
      reuse?'저장해 둔 원곡을 사용해요.':input.performance?'구간 디렉을 악보에 반영해요.':'가사와 스타일을 바탕으로 음악을 만들어요.'],
    ['checking','원곡 검사','길이와 음량, 음원 파일을 확인해요.']
  ];
  if(input.voice)stages.push(
    ['separating','보컬 분리','반주와 보컬을 나눠요.'],
    ['converting',input.ensemble?'가수별 음색 변환':'음색 변환',
      input.ensemble?'가사와 파트를 맞추고 가수별로 변환해요.':voiceName(input)+'의 목소리를 입혀요.'],
    ['mixCheck','최종 검사','원곡과 변환본의 길이와 파일을 확인해요.']
  );
  stages.push(['ready','재생 준비','듣기 화면에서 바로 확인할 수 있어요.']);
  // The worker reports "checking" both before and after voice conversion.
  const key=t.status==='checking'&&input.voice&&t.output.original?'mixCheck':
    t.status==='original'?(input.voice?'checking':'ready'):t.status==='converted'?'ready':t.status;
  return {stages,index:stages.findIndex(([id])=>id===key),key}
}
const openTimelines=new Set();
function activeTake(t,i,compact){
  const box=node($('jobs'),'section','','jobCard'),head=row(box,'jobHead');
  const {stages,index,key}=takeSteps(t),step=stages[index];
  const waiting=t.status==='queued';
  if(!takeOffline&&!waiting)pulse(head);
  else node(head,'span',takeOffline?'!':'···','jobSymbol');
  const caption=node(head,'div','','jobCaption');
  node(caption,'small',(i+1)+'번 테이크'+(step&&!takeOffline?'　·　'+(index+1)+' / '+stages.length+'단계':''));
  const label=takeOffline?'진행 상태를 확인할 수 없어요':
    waiting?'생성 순서를 기다리고 있어요':
    key==='generating'&&!t.input.parent&&!t.input.imported?
      (t.input.cot==='full'?'악보와 원곡을 만들고 있어요':'원곡을 만들고 있어요'):
    (step?step[1]+' 중':takePhase(t));
  node(caption,'strong',label);
  if(takeOffline){
    node(box,'p','마지막 확인 '+new Date(lastTakeRead).toLocaleTimeString('ko-KR')+' · 연결을 다시 확인하고 있어요.','jobDetail');
    return
  }
  const cancel=button(head,'취소',()=>control(t,'cancel'),'choice push');
  cancel.ariaLabel=(i+1)+'번 생성 취소';cancel.dataset.trackFocus=t.id+'-cancel';
  const detail=row(box,'jobDetail');
  node(detail,'span',step?.[2]||'처리 중이에요.');
  const timer=node(detail,'span',waiting?'대기 ':'이 단계 ','stageTime');
  timer.title='현재 단계에서 흐른 시간';
  const prior=stageStarts.get(t.id);
  if(prior?.key!==key)stageStarts.set(t.id,{key,status:t.status,start:t.updated||Date.now()/1000});
  elapsed(timer,stageStarts.get(t.id).start);
  timer.append(' 경과');
  if(!step)return;
  const body=compact?node(box,'details','','jobProgress'):box;
  if(compact){
    const summary=node(body,'summary','단계별 진행 상황');
    summary.dataset.trackFocus=t.id+'-stages';
    const strip=node(summary,'span','','stepStrip');strip.setAttribute('aria-hidden','true');
    stages.forEach((_,n)=>node(strip,'span','',n<index?'done':n===index?'now':'next'));
    body.open=openTimelines.has(t.id);
    body.ontoggle=()=>{if(body.isConnected)body.open?openTimelines.add(t.id):openTimelines.delete(t.id)}
  }
  const steps=node(body,'ol','','jobSteps');
  steps.setAttribute('aria-label',(i+1)+'번 테이크 생성 순서');
  stages.forEach(([,name],n)=>{
    const state=n<index?'done':n===index?'now':'next';
    const li=node(steps,'li','',state);
    const dot=node(li,'span',n<index?'':n+1,'stepDot');dot.setAttribute('aria-hidden','true');
    if(n<index)dot.append(icon('check'));
    if(n===index)li.setAttribute('aria-current','step');
    node(li,'span',name);
    node(li,'small',n<index?'완료':n===index?(waiting?'대기 중':'진행 중'):'예정')
  })
}
async function poll(){
  if(polling)return;
  polling=true;
  try{
    const priorTrash=new Map(docs.filter(d=>d.kind==='song'&&d.body.hidden).map(d=>[d.id,d.rev]));
    let result;
    try{result=await api('/takes')}
    catch{
      if(!takeOffline&&takes.some(working)){
        takeOffline=true;quick();rail();
        if(myTakes().some(working))$('takeStatus').textContent='진행 상태를 확인할 수 없어요.';
        if(screen==='takes')trackList()
      }
      return
    }
    if(result.workspace&&workspace!==result.workspace){
      toast('다른 창에서 작업실을 바꿨어요. 새로고침해 주세요.',true);return
    }
    const {takes:next,trashIds}=result;
    if(trashIds){
      const gone=docs.filter(d=>d.kind==='song'&&d.body.hidden&&priorTrash.get(d.id)===d.rev&&!trashIds.includes(d.id));
      if(gone.length){
        forgetSongs(gone.map(d=>d.id));
        if($('editor').open&&$('heading')?.textContent==='휴지통')showTrash()
      }
    }
    lastTakeRead=Date.now();
    const reconnected=takeOffline;takeOffline=false;unconfirmedSong=null;
    if(reconnected||JSON.stringify(next)!==JSON.stringify(takes)){
      const prior=new Map(takes.map(t=>[t.id,t.status]));
      takes=next;
      const changes=[];
      myTakes().forEach((t,i)=>{
        if(prior.get(t.id)!==t.status||(reconnected&&working(t)))changes.push((i+1)+'번 '+takePhase(t))
      });
      if(changes.length)$('takeStatus').textContent=changes.join(', ');
      for(const id of stageStarts.keys()){
        if(!next.some(t=>t.id===id&&working(t)&&stageStarts.get(id).status===t.status))stageStarts.delete(id)
      }
      for(const id of openTimelines)if(!next.some(t=>t.id===id&&working(t)))openTimelines.delete(id);
      rail();quick();
      if(screen==='takes'){
        const list=myTakes(),t=list.find(t=>t.id===watch);
        const finished=t?.status==='done';
        if(finished)watch=null;
        if(finished&&$('player')?.paused!==false){
          playRef(t.id+'/'+(t.output.mix?'mix':'original'),true)
        }else{
          const ready=!$('player')&&list.filter(v=>v.output.original).at(-1);
          if(ready)playRef(ready.id+'/'+(ready.output.mix?'mix':'original'),false);
          else{
            trackList();
            if(compareRefs)paintComparison()
          }
        }
      }
    }
  }finally{polling=false}
}
async function control(t,action){
  await api('/control',{id:t.id,action});
  if(action==='retry')watch=t.id;
  await poll()
}
function refLabel(ref){
  const take=refTake(ref),cast=take?.output.mix?.ensemble,edit=take?.input.finish?' · 편집본':'';
  if(version(ref)!=='mix')return '원곡'+edit;
  if(cast)return (cast.singers.map(s=>s.name).join(' × ')||'반주')+edit;
  const b=take?.input.voice?take.input:song();
  return voiceName(b)+' '+voiceVersion(b.voice)+edit
}
let compareRefs=null,starredOnly=false;
const audioRefs=()=>myTakes().flatMap(t=>['original','mix'].filter(v=>t.output[v]).map(v=>t.id+'/'+v));
const takeName=ref=>(myTakes().indexOf(refTake(ref))+1)+'번 '+refLabel(ref);
const tempoOf=t=>t.output.original?.score?.headers?.Q?.replace(/^1\/4\s*=\s*(\d+)$/,'$1 BPM');
function changeComparison(ref,focusId){
  const a=$('player');
  if(!a||!compareRefs||!compareRefs.includes(ref))return;
  watch=null;
  if(selected!==ref)playRef(ref,!a.paused,a.currentTime);
  else paintComparison();
  $(focusId)?.focus({preventScroll:true})
}
function toggleComparison(){
  if(compareRefs)compareRefs=null;
  else{
    const refs=audioRefs().filter(r=>r!==selected);
    if(!refs.length)return;
    const other=refs.find(r=>refTake(r)===refTake(selected))||
      refs.find(r=>r===song().chosen)||refs.find(r=>song().stars.includes(r))||refs[0];
    compareRefs=[selected,other];watch=null
  }
  trackList();paintComparison()
}
function paintComparison(){
  const panel=$('takeCompare'),toggle=$('compareToggle'),group=$('pairSwitch');
  if(!toggle)return;
  const refs=audioRefs();
  if(compareRefs?.some(r=>!refs.includes(r)))compareRefs=null;
  toggle.hidden=refs.length<2;
  toggle.setAttribute('aria-pressed',String(!!compareRefs));
  toggle.replaceChildren(icon(compareRefs?'close':'compare'),compareRefs?'비교 끝내기':'A/B 비교');
  group.hidden=panel.hidden=!compareRefs;$('sheet').hidden=!!compareRefs;
  if(!compareRefs){group.replaceChildren();panel.replaceChildren();delete panel.dataset.sources;return}
  if(!group.childElementCount)compareRefs.forEach((ref,i)=>{
    const side=i?'B':'A';
    const b=button(group,'',()=>changeComparison(ref,'listen'+side));
    node(b,'b',side);node(b,'span',takeName(ref));
    b.id='listen'+side;b.setAttribute('aria-pressed',String(selected===ref));
    b.title=takeName(ref)+' 듣기';
  });
  // Keep the open lyric/style details and selector focus on a simple A/B switch.
  const sources=JSON.stringify([compareRefs,refs,song().chosen]);
  if(panel.dataset.sources===sources){
    [...panel.querySelectorAll('.pairChoices label')].forEach((el,i)=>el.classList.toggle('audition',selected===compareRefs[i]));
    return
  }
  const focus=panel.contains(document.activeElement)?document.activeElement.id:'';
  panel.dataset.sources=sources;panel.replaceChildren();
  const head=row(panel,'compareHead');
  node(head,'h2','테이크 비교');
  node(head,'small','같은 재생 시간에 맞춰 전환해요.');
  const choices=node(panel,'div','','pairChoices');
  const options=Object.fromEntries(refs.map(r=>[r,takeName(r)+(song().chosen===r?' · 채택':'')]));
  compareRefs.forEach((ref,i)=>{
    const side=i?'B':'A';
    const n=select(choices,side,options,ref);n.id='choose'+side;
    n.parentElement.classList.toggle('audition',selected===ref);
    for(const o of n.options)o.disabled=o.value===compareRefs[1-i];
    n.onchange=()=>{
      compareRefs[i]=n.value;changeComparison(n.value,n.id)
    }
  });
  if(focus)$(focus)?.focus({preventScroll:true});
  const [a,b]=compareRefs.map(refTake),inputs=[a.input,b.input];
  const table=node(panel,'table','','diffTable');
  table.setAttribute('aria-label','A와 B의 녹음 정보');
  const top=node(node(table,'thead'),'tr');
  for(const name of ['항목','A','B'])node(top,'th',name).scope='col';
  const body=node(table,'tbody');
  function compare(label,values){
    const tr=node(body,'tr','',values[0]!==values[1]?'different':'');
    node(tr,'th',label).scope='row';
    for(const value of values)node(tr,'td',value||'—')
  }
  compare('길이',compareRefs.map(r=>clock(refTake(r).output[version(r)].seconds)));
  compare('보컬',compareRefs.map(refLabel));
  if(tempoOf(a)||tempoOf(b))compare('템포',[tempoOf(a),tempoOf(b)]);
  const keys=[a,b].map(t=>t.output.original?.score?.headers?.K);
  if(keys.some(Boolean))compare('조성',keys);
  compare('엔진',inputs.map(s=>engines[s.engine]?.split(' · ')[0]||s.engine));
  if(inputs.some(s=>s.performance))compare('구간 디렉',inputs.map(s=>s.performance?'적용':'미적용'));
  if(inputs.some(s=>s.seed!=null))compare('시드',inputs.map(s=>s.seed!=null?String(s.seed):''));
  for(const [name,key] of [['스타일','style'],['가사','lyrics']]){
    const values=inputs.map(s=>s[key]||''),same=values[0]===values[1];
    const fold=node(panel,'details','','compareText');
    const summary=node(fold,'summary',name);
    let difference=same?'같음':'다름';
    if(!same&&key==='lyrics'){
      const [first,second]=values.map(value=>value.split('\n'));
      let line=0;
      while(line<first.length&&first[line]===second[line])line++;
      difference=(line+1)+'행부터 다름'
    }
    node(summary,'span',difference,same?'':'accent');
    if(same)node(fold,'p',values[0]||'없음','pre');
    else{
      fold.open=key==='style';
      values.forEach((value,i)=>{
        const part=node(fold,'div');node(part,'b',i?'B':'A');
        node(part,'p',value||'없음','pre')
      })
    }
  }
}
function listen(ref){
  navigate('takes','테이크');
  compareRefs=null;starredOnly=false;
  const page=$('other'),header=row(page,'takeHeader');
  node(header,'h1',caption(song()));
  const top=row(header,'takeActions');
  if(song().lyrics)button(top,'현재 초안으로 생성',preview,'choice');
  const grid=node(page,'div','','grid takeGrid'),left=node(grid,'article');
  const deck=node(left,'div','','takeDeck');
  node(deck,'div').id='jobs';node(deck,'div').id='listenBox';
  const library=node(left,'section','','takeLibrary'),bar=row(library,'takeBar');
  node(bar,'h2').id='trackCount';
  const filter=button(bar,'별표만',()=>{
    starredOnly=!starredOnly;trackList()
  },'push');
  filter.prepend(icon('star'));filter.id='starsOnly';
  node(library,'div').id='tracks';
  const side=node(grid,'aside','','takeSide');
  node(side,'section').id='sheet';
  node(side,'section').id='takeCompare';$('takeCompare').hidden=true;
  const refs=audioRefs();
  const pick=[ref,selected,song().chosen,refs.at(-1)].find(r=>refs.includes(r));
  if(pick)playRef(pick,false);
  else{
    selected='';trackList();
    const t=myTakes().at(-1);
    if(t){
      const sheet=$('sheet');
      node(sheet,'h2','보낸 내용');
      node(sheet,'small',[engines[t.input.engine],voiceName(t.input)].filter(Boolean).join(' · '));
      if(t.input.style)node(sheet,'p',t.input.style,'sub');
      node(sheet,'p',t.input.lyrics,'pre')
    }
  }
}
function takeRow(parent,t,i,v,prev){
  const ref=t.id+'/'+v,r=row(parent,'takeRow');
  const b=button(r,'',()=>{
    watch=null;
    if(compareRefs){
      if(!compareRefs.includes(ref))compareRefs[1]=ref;
      changeComparison(ref)
    }else if(ref===selected&&$('player')){
      $('togglePlay').click()
    }else playRef(ref,true)
  },ref===selected?'active':'');
  b.dataset.trackFocus=ref;b.setAttribute('aria-pressed',String(ref===selected));
  const side=compareRefs?.indexOf(ref);
  const number=node(b,'span',side>=0?(side===0?'A':'B'):String(i+1).padStart(2,'0'),'takeNumber');
  if(side>=0)number.classList.add('paired');
  const label=node(b,'span','','takeMeta');
  const title=node(label,'span',side>=0?takeName(ref):refLabel(ref),'trackName');
  if(ref===song().chosen)node(title,'b','채택','chosenBadge');
  const details=[];
  if(t.input.performance)details.push('디렉 적용');
  if(prev&&prev.lyrics!==t.input.lyrics)details.push('가사 변경');
  if(prev&&prev.style!==t.input.style)details.push('스타일 변경');
  if(prev&&prev.engine!==t.input.engine)details.push('엔진 변경');
  const score=t.output.original?.score?.headers;
  if(tempoOf(t))details.push(tempoOf(t));
  if(score?.K)details.push(score.K);
  if(!details.length&&t.input.engine)details.push(engines[t.input.engine]?.split(' · ')[0]||t.input.engine);
  if(details.length)node(label,'small',details.join(' · '));
  node(b,'span',clock(t.output[v].seconds),'trackLength');
  b.ariaLabel=takeName(ref)+(ref===song().chosen?' 채택본':'')+' 듣기';
  const favorite=song().stars.includes(ref);
  const star=button(r,'',async()=>{
    const s=song();s.stars=favorite?s.stars.filter(x=>x!==ref):s.stars.concat(ref);
    await save();if(s===song()&&screen==='takes')trackList()
  },'star');
  star.append(icon('star'));star.dataset.trackFocus=ref+'-star';
  star.ariaLabel=takeName(ref)+' 별표';star.setAttribute('aria-pressed',String(favorite))
}
function trackList(){
  const tracks=$('tracks'),jobs=$('jobs'),list=myTakes(),refs=audioRefs();
  const scroll=tracks.scrollTop,jobScroll=jobs.scrollTop,focused=document.activeElement?.dataset.trackFocus;
  tracks.replaceChildren();jobs.replaceChildren();
  if(unconfirmedSong===doc){
    const pendingJob=node(jobs,'div','','jobCard');
    node(pendingJob,'strong','생성을 요청했어요. 진행 상태를 확인할 수 없어요.');
    node(pendingJob,'div','마지막 확인 '+new Date(lastTakeRead).toLocaleTimeString('ko-KR')+' · 연결을 다시 확인하고 있어요.','jobDetail')
  }
  const stars=refs.filter(r=>song().stars.includes(r));
  if(!stars.length)starredOnly=false;
  $('starsOnly').hidden=!refs.length;
  $('starsOnly').disabled=!stars.length;
  $('starsOnly').setAttribute('aria-pressed',String(starredOnly));
  $('trackCount').textContent=starredOnly?'별표 '+stars.length+'개':'테이크 '+list.length+'개';
  const compact=refs.length>0||list.filter(working).length>1;
  list.forEach((t,i)=>{
    if(working(t))activeTake(t,i,compact);
    const failed=!working(t)&&t.status!=='done';
    const versions=['original','mix'].filter(v=>t.output[v]&&(!starredOnly||stars.includes(t.id+'/'+v)));
    if(!versions.length&&!failed)return;
    const n=node(tracks,'div');
    if(failed){
      const line=row(n,'takeFailure');
      node(line,'strong',(i+1)+'번 · '+takePhase(t));
      button(line,'다시 시도',()=>control(t,'retry'),'push mini');
      if(t.error)node(n,'small',t.error,'error')
    }
    for(const v of versions)takeRow(n,t,i,v,list[i-1]?.input)
  });
  tickElapsed();
  tracks.parentElement.hidden=!tracks.childElementCount;
  if($('compareToggle'))$('compareToggle').hidden=refs.length<2;
  tracks.scrollTop=scroll;jobs.scrollTop=jobScroll;
  if(focused)all('[data-track-focus]').find(b=>b.dataset.trackFocus===focused)?.focus({preventScroll:true})
}
function playRef(ref,start,at=0){
  const t=refTake(ref);if(!t||t.song!==doc.id||!t.output[version(ref)])return;
  takeAudio.stop();
  if(compareRefs&&!compareRefs.includes(ref))compareRefs=null;
  if(!song().stars.includes(ref))starredOnly=false;
  selected=ref;loop=null;trackList();
  const list=$('tracks'),active=list.querySelector('.active');
  if(active){
    const r=active.getBoundingClientRect(),box=list.getBoundingClientRect();
    if(r.top<box.top||r.bottom>box.bottom)list.scrollTop+=(r.top<box.top?r.top-box.top-5:r.bottom-box.bottom+5)
  }
  const box=$('listenBox'),sheet=$('sheet'),s=song();
  box.replaceChildren();sheet.replaceChildren();
  const p=node(box,'div','','playSurface');
  const n=myTakes().indexOf(t)+1;
  const header=row(p,'playTitle');
  const title=node(header,'h2',n+'번 · '+refLabel(ref));title.id='listenTitle';
  title.prepend(icon('wave'));
  button(header,'A/B 비교',toggleComparison,'choice push').id='compareToggle';
  const pair=row(p,'pairSwitch');pair.id='pairSwitch';pair.hidden=true;
  const a=takeAudio.mount(p,ref,t.output[version(ref)],at,start);
  a.setAttribute('aria-label',takeName(ref)+' 재생');
  if(version(ref)==='mix'&&protectedVoice(t)){
    const result=t.output.mix.backing;
    const detail=result?(result.detected?'화음 감지 · 원곡 코러스 유지':'겹침 미감지 · 독창 처리'):
      (t.input.keepBacking?'원곡 코러스 유지':'');
    node(sheet,'small',['RVC v2 + ⑤ 발음 보정',detail].filter(Boolean).join(' · '))
  }
  const saveBar=row(p,'saveTake');
  button(saveBar,'여기 기억',()=>mark(ref,a.currentTime),'choice').prepend(icon('bookmark'));
  node(saveBar,'div').id='adopt';adoption();
  node(p,'div').id='marks';marks();
  const r=row(box,'takeExtras');
  if(!working(t))button(r,'시작·끝 다듬기',()=>finishTake(ref),'choice');
  const edit=t.input.finish;
  if(edit){
    button(r,'편집 전 듣기',()=>playRef(edit.source,true,a.currentTime+edit.start),'choice');
    const link=node(r,'a','편집본 WAV ↓','choice');
    link.href='/audio/'+ref;link.download=caption(s)+'-'+n+'-편집본.wav';
    node(sheet,'small','편집 범위 '+edit.start.toFixed(2)+' – '+edit.end.toFixed(2)+'초 · 페이드 인 '+edit.fadeIn+'초 / 아웃 '+edit.fadeOut+'초')
  }
  if(!working(t)&&t.input.lyrics?.trim()&&typeof ensembleEditor==='function'){
    if(!edit)button(r,t.input.ensemble?'파트·타이밍 수정':'피처링·듀엣',()=>ensembleEditor(t),'choice accent');
    if(version(ref)==='mix'&&t.output.mix.ensemble){
      ensemblePlayer(p,t,a);
      saveBar.before(p.querySelector('.partSolo'))
    }
  }
  if(!edit&&version(ref)==='original')button(r,'목소리 입히기',()=>revoice(t),'choice');
  if(!t.input.ensemble&&t.output.original?.score&&!t.input.performance&&s.cues?.length)button(r,'구간 디렉으로 비교',()=>{
    const q=modal('구간 디렉으로 비교');
    node(q,'p','현재 디렉을 Gemma가 해석해 '+n+'번의 스타일과 ABC 악보에 반영해요. 가사, 가수와 시드는 유지하고 별도 테이크로 생성해요.');
    listeningNotes(q,s);
    node(q,'small','실험 기능 · 음표 길이와 쉼표는 근사값이에요. 가창·악기 지시와 실제 소리는 다를 수 있어요.');
    ok(q,'디렉 테이크 만들기',()=>generate({direct:t.id}))
  },'choice');
  if(!edit&&t.input.directedFrom){
    const base=myTakes().findIndex(x=>x.id===t.input.directedFrom);
    if(base>=0)button(r,(base+1)+'번 원본 듣기',()=>{
      const old=myTakes()[base];
      playRef(old.id+'/'+(old.output[version(ref)]?version(ref):'original'),true)
    },'choice')
  }
  const actions=document.querySelector('.takeActions');
  $('repeatTake')?.remove();
  const repeat=button(null,n+'번 입력으로 재생성',()=>{
    const q=modal(n+'번 입력으로 재생성');
    if(edit)node(q,'p','다듬기 전 녹음의 가사 전체를 사용해요.','accent');
    if(t.input.ensemble)node(q,'p','참여 가수와 줄 배정은 유지하고 시작 시점은 다시 맞춰요.','accent');
    node(q,'p',n+'번에 보낸 가사와 스타일 그대로 새로 생성해요. 지금 편집 중인 초안과 채택곡은 유지해요.');
    ok(q,'새 테이크 만들기',()=>generate({repeat:t.id}))
  },'choice');
  repeat.id='repeatTake';actions.prepend(repeat);
  sheet.prepend(node(null,'h2',n+'번에 보낸 가사'));
  if(version(ref)==='mix'&&t.output.mix.ensemble&&typeof ensembleSheet==='function')ensembleSheet(sheet,t,a);
  else node(sheet,'p',t.input.lyrics,'pre');
  node(sheet,'p',t.input.style,'sub');
  listeningNotes(sheet,t.input);
  if(t.output.original?.performance){
    const plan=t.output.original.performance,box=node(sheet,'details');
    node(box,'summary','실제로 보낸 디렉과 악보 변경');
    node(box,'p',plan.style,'sub');
    for(const part of plan.sections.filter(v=>v.tags)){
      const edits=part.actions.map(k=>({dense:'리듬 세분화',hold:'끝음 연장',breath:'짧은 쉼'}[k]));
      node(box,'p',part.name+' · '+(edits.join(', ')||'스타일로만 전달')+(part.unmatched?' (악보 구간 불일치)':''),'sub')
    }
  }
  const score=t.output.original?.score;
  if(score){
    const r=row(sheet),a=node(r,'a','ABC 악보 받기','choice');
    a.href='/score/'+t.id;a.download=caption(t.input)+'-'+n+'.abc';
    const {M,Q,K}=score.headers;
    const tempo=Q?.replace(/^1\/4\s*=\s*(\d+)$/,'$1 BPM');
    node(r,'small',[M,tempo,K].filter(Boolean).join(' · '))
  }
  for(const d of t.input.directions||[])if(d.index>=0)node(sheet,'p',d.line+' · '+d.text,'sub');
  const info=node(sheet,'details');node(info,'summary','생성 정보');
  node(info,'p',[engines[t.input.engine],t.input.model,t.input.vae,'시드 '+t.input.seed,'초안 '+t.input.revisionId,t.output[version(ref)].rate+' Hz'].filter(Boolean).join('\n'),'pre sub');
  button(sheet,'이때 가사로 이어 쓰기',()=>branch(t.input,s.voice,s.artist),'choice');
  paintComparison()
}
function revoice(t){
  const p=modal('같은 곡에 목소리 입히기');
  node(p,'p','이 녹음의 가사와 반주를 유지해요. 보컬을 분리한 뒤 RVC v2 + ⑤ 발음 보정으로 변환해요. 새 곡으로 보관하며 이전 채택은 그대로예요.');
  const choices=items('artist').filter(a=>hasVoice(a.body));
  if(!choices.length)return node(p,'p','사용할 수 있는 목소리가 없어요.');
  const choice=select(p,'가수',Object.fromEntries(choices.map(a=>[a.id,singerLabel(a.body)])),
                      choices.find(a=>a.body.voice==='seoyun-1')?.id||choices[0].id);
  backingNotice(p);
  ok(p,'음색만 변환',async()=>{
    const b=choices.find(a=>a.id===choice.value).body;
    const d=fresh(b.voice,b.title,choice.value);
    Object.assign(d.body,{title:(t.input.title+' · '+b.title).slice(0,100),lyrics:t.input.lyrics,
      style:t.input.style,engine:t.input.engine,directions:structuredClone(t.input.directions||[]),
      brief:t.input.brief||'',cues:structuredClone(t.input.cues||[])});
    await openSong(d);await save();await generate({parent:t.id+'/original'})
  })
}
function adoption(){
  const p=$('adopt'),s=song();p.replaceChildren();
  const number=myTakes().indexOf(refTake(selected))+1;
  if(s.chosen!==selected)button(p,number+'번 '+refLabel(selected)+' 채택',async()=>{
    const before=s.chosen;s.chosen=selected;
    try{await save()}catch(e){s.chosen=before;throw e}
    if(screen==='takes'&&s===song()){trackList();adoption();paintComparison()}
  },'primary');
  if(s.chosen){
    const t=refTake(s.chosen),n=myTakes().indexOf(t)+1;
    node(p,'p','채택본 · '+n+'번 '+refLabel(s.chosen),'accent');
    const r=row(p),link=node(r,'a','채택본 WAV ↓','choice');
    link.href='/audio/'+s.chosen;link.download=caption(s)+'-'+n+'-'+refLabel(s.chosen)+'.wav';
    button(r,'음반에 담기',()=>addToRecord(s.chosen),'choice');
    for(const d of relatedAlbums(doc.id))button(r,'〈'+d.body.title+'〉로 돌아가기',()=>albumView(d),'accent')
  }
}
function mark(ref,at,old){
  const p=modal('여기 기억');
  const a=field(p,'시작 초',at.toFixed(2)),b=field(p,'끝 초 · 구간 반복할 때',old?.end??''),m=field(p,'메모',old?.text||'');
  const lines=refTake(ref).input.lyrics.split('\n');
  const line=select(p,'가사 연결',{'-1':'선택 안 함',...Object.fromEntries(lines.map((l,i)=>[i,(i+1)+'　'+l]))},old?.line??-1);
  ok(p,'저장',async()=>{
    const start=Number(a.value),end=b.value?Number(b.value):null,max=refTake(ref).output[version(ref)].seconds;
    if(!(start>=0&&start<max&&(end===null||end>start&&end<=max)))throw Error('시작과 끝 시간을 확인해 주세요.');
    const data={ref,at:start,end,text:m.value,line:Number(line.value)};
    if(old)Object.assign(old,data);else song().marks.push(data);
    loop=null;await save();marks()
  })
}
function marks(){
  $('player')?.refreshPins?.();
  const p=$('marks');p.replaceChildren();
  if(markedClips().length>=2)button(p,'기억한 구간 이어 듣기',playMarks,'accent');
  for(const m of song().marks.filter(m=>m.ref===selected)){
    const r=row(p);
    button(r,(loop===m?'반복 해제　':'')+clock(m.at)+(m.end?' – '+clock(m.end)+' ↻':'')+'　'+(m.text||refTake(selected).input.lyrics.split('\n')[m.line]||'여기부터'),()=>{
      if(loop===m)loop=null;else{
        loop=m.end?m:null;$('player').currentTime=m.at;$('player').play()
      }
      marks()
    },'accent');
    button(r,'편집',()=>mark(selected,m.at,m),'mini')
  }
}
async function branch(from,voice,artist,artistId=song().artistId){
  const d=fresh(voice,artist,artistId);
  const composing=from===song()&&(from.input||from.mode!=='talk');
  Object.assign(d.body,{title:(caption(from)+' · 새 초안').slice(0,100),lyrics:from.lyrics,style:from.style,
    directions:structuredClone(from.directions||[]),brief:from.brief||'',cues:structuredClone(from.cues||[]),
    locks:[...(from.locks||[])],input:from.input||'',engine:from.engine});
  if(composing){d.body.mode=from.mode;d.body.idx=from.idx??-1}
  await openSong(d);
  if(composing)$('text').focus();else toggleNotes(true);
  await save()
}
function pickSinger(){
  const p=modal('이 곡의 가수');
  node(p,'p','지정하면 원곡 생성 후 해당 목소리를 입혀요. 작업 중인 곡에서 가수를 바꾸면 새 초안으로 이어져요.','sub');
  for(const a of [{id:'',body:{voice:'',title:'가수 미지정'}},...items('artist').filter(d=>hasVoice(d.body))]){
    const v=a.body.voice;
    const active=matchesSinger(song(),a);
    button(p,(active?'✓　':'')+singerLabel(a.body),async()=>{
      $('editor').close();if(active)return;
      const name=v?a.body.title:'';
      if(doc.rev||dirty.has(doc))return branch(song(),v,name,a.id);
      song().voice=v;song().artist=name;song().artistId=a.id;draw()
    },'list')
  }
}
function importView(key){
  navigate('past','이전 곡 가져오기');
  const p=$('other');node(p,'h1','지난 녹음');
  node(p,'p','가사와 원곡을 새 작업실에 복사해요. 이전 파일은 그대로 남아요.','sub');
  const filter=field(p,'곡 검색'),list=node(p,'div');
  function show(){
    list.replaceChildren();
    const keys=Object.keys(past).sort((a,b)=>Number(b===key)-Number(a===key));
    for(const k of keys){
      const s=past[k];if(!s.title.includes(filter.value))continue;
      const box=node(list,'div','','thin');
      const r=row(box);node(r,'strong',s.title);node(r,'small',s.date+' · '+engines[s.engine]);
      button(r,'들어보기',()=>{
        if(!box.querySelector('audio'))player(box,'/past/'+k);
        box.querySelector('audio').play()
      },'push');
      const b=button(r,'가져오기',async()=>{
        b.disabled=true;
        try{
          const d=fresh();Object.assign(d.body,{lyrics:s.lyrics,title:s.title,style:s.style,engine:s.engine});
          await openSong(d);await save();await generate({source:k})
        }finally{b.disabled=false}
      },'choice');
      if(k===key)player(box,'/past/'+k)
    }
  }
  filter.oninput=show;show()
}
async function addFile(file,d=doc){
  if(!file)return;
  if(file.name?.toLowerCase().endsWith('.txt')){
    const text=await file.text();if(d===doc)reviewLyrics({lyrics:text});return
  }
  const {asset}=await api('/upload',file);
  d.body.messages.push({role:'user',label:'오디오 메모 · 원음 보관',text:file.name||'마이크 녹음',asset});
  await save(d);if(d===doc)draw()
}
async function record(){
  if(rec)return;
  const d=doc;
  for(const a of all('audio'))a.pause();
  let stream;
  try{
    stream=await navigator.mediaDevices.getUserMedia({audio:true});
    if(d!==doc||rec){stream.getTracks().forEach(t=>t.stop());return}
    const ctx=new AudioContext(),meter=ctx.createAnalyser(),buf=new Uint8Array(meter.fftSize);
    ctx.createMediaStreamSource(stream).connect(meter);
    const r=new MediaRecorder(stream),chunks=[],start=Date.now();
    r.ondataavailable=e=>chunks.push(e.data);
    r.onstop=async()=>{
      clearInterval(tick);stream.getTracks().forEach(t=>t.stop());ctx.close();
      $('record').hidden=true;rec=null;resize();
      if(!r.discard){
        const blob=new Blob(chunks,{type:r.mimeType});
        try{await addFile(blob,d)}catch(e){
          const p=modal('녹음 저장 실패');node(p,'p',e.message);
          const link=node(p,'a','녹음 내려받기');link.href=URL.createObjectURL(blob);link.download='녹음.webm'
        }
      }
    };
    r.start();rec=r;$('record').hidden=false;resize();
    const tick=setInterval(()=>{
      meter.getByteTimeDomainData(buf);$('level').value=buf.reduce((v,b)=>Math.max(v,Math.abs(b-128)/128),0);
      $('time').textContent='● '+clock((Date.now()-start)/1000);
      if(Date.now()-start>=300000&&r.state==='recording')r.stop()
    },100)
  }catch{
    stream?.getTracks().forEach(t=>t.stop());toast('마이크를 확인하거나 ＋ 메뉴에서 오디오를 추가해 주세요.')
  }
}

async function init(){
  const state=await api('/state');
  workspace=state.workspace||'main';
  if(workspace!=='main')$('archives').append(node(null,'strong','사본 작업 중','accent'));
  trashDays=state.trashDays||30;
  voiceModels=state.voiceModels||{};
  voiceJobs=state.voiceJobs||[];
  vocalSources=state.vocalSources||[];
  if(Object.hasOwn(dialogueModels,state.defaultChatModel))defaultChatModel=state.defaultChatModel;
  dialogueModel=defaultChatModel;
  $('modelName').textContent=dialogueModels[dialogueModel];
  docs=state.docs;takes=state.takes;clips=state.clips;defaultStyle=state.defaultStyle;
  $('books').onclick=()=>showBooks(state.books||[]);
  $('lyricLibrary').onclick=()=>{toolsMenu(false);window.open('/lyric-library','_blank','noopener')};
  const last=items('song').find(d=>d.id===localStorage.getItem(workspaceKey('currentSong')));
  await openSong(last||doc);
  if(last?.body.chosen&&!last.body.input)listen(last.body.chosen);
  const target=items('artist').find(a=>location.hash==='#artist-'+a.id);
  if(target){
    const selectedFiles=sessionStorage.getItem(workspaceKey('review-'+target.id));
    if(selectedFiles)reviewAssets={artist:target.id,assets:JSON.parse(selectedFiles)};
    sessionStorage.removeItem(workspaceKey('review-'+target.id));
    artistView(target)
  }
  past=await api('/previous');rail();
  setInterval(poll,2400);
  setInterval(tickElapsed,1000)
}
$('text').oninput=()=>{
  song().input=$('text').value;dirty.add(doc);$('saved').textContent='저장 중';
  clearTimeout(timer);timer=setTimeout(()=>save(),450);resize()
};
$('text').onkeydown=e=>{
  if(e.isComposing||e.keyCode===229||e.key!=='Enter'||e.shiftKey)return;
  if(song().mode==='lyrics'&&!e.ctrlKey&&!e.metaKey)return;
  e.preventDefault();send()
};
$('send').onclick=send;
function placeTools(){
  const menu=$('toolsMenu');
  if(menu.hidden)return;
  const r=$('plus').getBoundingClientRect(),view=window.visualViewport;
  const top=(view?.offsetTop||0)+8,bottom=top+(view?.height||innerHeight)-16;
  const above=r.top-top-8,below=bottom-r.bottom-8;
  menu.style.maxHeight=Math.max(80,Math.max(above,below))+'px';
  menu.style.left=Math.max(8,Math.min(r.left,innerWidth-menu.offsetWidth-8))+'px';
  menu.style.top=Math.max(top,above>=below?r.top-menu.offsetHeight-8:r.bottom+8)+'px'
}
function toolsMenu(open){
  const menu=$('toolsMenu');
  if(menu.hidden===!open)return;
  menu.hidden=!open;$('plus').setAttribute('aria-expanded',String(open));
  if(open){menu.scrollTop=0;placeTools()}
  else if(menu.contains(document.activeElement))$('plus').focus();
  syncRibbon()
}
window.addEventListener('resize',placeTools);
window.visualViewport?.addEventListener('resize',placeTools);
$('conversation').addEventListener('scroll',placeTools);
$('plus').onclick=()=>toolsMenu($('toolsMenu').hidden);
document.addEventListener('click',e=>{
  if(!e.target.closest('#plus,#toolsMenu'))toolsMenu(false)
});
document.addEventListener('keydown',e=>{
  if($('editor').open||e.isComposing)return;
  if(e.key==='Escape'){
    if(!$('toolsMenu').hidden){toolsMenu(false);$('plus').focus()}
    else if(document.body.classList.contains('menuOpen'))sidebar(false);
    else if(!$('notebook').hidden)toggleNotes(false);
    return
  }
  const panel=overlay();
  if(e.key!=='Tab'||!panel)return;
  const stops=[...panel.querySelectorAll('button:enabled,a[href],input:enabled,textarea:enabled,select:enabled,summary,audio[controls],[tabindex="0"]')]
    .filter(el=>el.getClientRects().length);
  const first=stops[0],last=stops.at(-1);
  if(!panel.contains(document.activeElement)||document.activeElement===(e.shiftKey?first:last)){
    e.preventDefault();(e.shiftKey?last:first)?.focus()
  }
});
$('attach').onclick=()=>{toolsMenu(false);$('file').click()};
$('dialogueModel').onclick=()=>{
  toolsMenu(false);
  const p=modal('대화 모델');
  const choice=select(p,'이 탭에서 사용할 로컬 모델',dialogueModels,dialogueModel);
  node(p,'small','다음 메시지부터 적용해요. 첫 응답은 모델을 불러오느라 시간이 걸릴 수 있어요.');
  node(p,'div','가수의 목소리와 음악 생성 설정은 유지돼요. 새로고침하면 '+dialogueModels[defaultChatModel]+'로 돌아와요.','sub');
  ok(p,'선택하기',()=>{dialogueModel=choice.value;$('modelName').textContent=dialogueModels[dialogueModel]})
};
$('file').onchange=()=>{addFile($('file').files[0]);$('file').value=''};
$('mic').onclick=$('hum').onclick=record;
$('finish').onclick=()=>rec.stop();$('discard').onclick=()=>{rec.discard=true;rec.stop()};
for(const b of all('button[data-mode]'))b.onclick=()=>setMode(b.dataset.mode);
$('clear').onclick=()=>setMode('talk');
$('idea').onclick=()=>{
  setMode('talk');
  if(!$('text').value){$('text').value='떠오른 장면을 바탕으로 후렴을 같이 써보자. ';$('text').oninput()}
};
$('singer').onclick=pickSinger;
$('taskMenu').onclick=()=>taskMenu();
$('preview').onclick=preview;
$('showNotes').onclick=()=>toggleNotes($('notebook').hidden);
$('closeNotes').onclick=()=>toggleNotes(false);
$('showTakes').onclick=()=>listen();
$('collapse').onclick=$('veil').onclick=()=>sidebar(false);
$('openRail').onclick=()=>sidebar(true);
$('new').onclick=()=>openSong(fresh());
$('writeTab').onclick=$('back').onclick=()=>navigate('write');
$('listenTab').onclick=()=>importView();
$('rename').onclick=()=>{
  const p=modal('곡 제목 바꾸기'),n=field(p,'곡 제목',song().title);
  ok(p,'저장',async()=>{song().title=n.value.trim();await save();draw()});n.focus();n.select()
};
$('about').onclick=()=>{
  const p=modal('한 소절 · 개발판');
  for(const line of ['가사가 있으면 가사 쓰기로 시작해요. Ctrl + Enter로 담고 곡 노트에서 생성을 확인하세요.',
    '대화는 내 PC의 Ollama를 사용해요. Enter로 전송하고 Shift + Enter로 줄을 바꿔요. 제안은 검토 후 직접 적용해요.',
    '녹음 아래 소리로 만들기를 누르면 4마디 리듬을 만들 수 있어요. 허밍 분석과 음성 전사는 아직 연결되지 않았어요.',
    '가수 → 관리 → 자료 추가에서 YouTube, 파일, 내 곡을 가져오세요. 분리가 끝나면 구간을 골라 저장하고 목소리 학습을 시작할 수 있어요.',
    '저장 위치는 outputs/studio-v1이에요. 발매 상태는 개인 기록이며 외부로 전송하지 않아요.'])node(p,'p',line)
};
