'use strict';
const icons = {
  star:'M12 2.6 15 9l7 .8-5.2 4.9 1.4 6.8L12 18l-6.2 3.5 1.4-6.8L2 9.8 9 9Z',
  panel:'M5 3.5h14q2 0 2 2v13q0 2-2 2H5q-2 0-2-2v-13q0-2 2-2M9 4v16',
  plus:'M12 5v14M5 12h14',close:'M6 6l12 12M6 18 18 6',
  sliders:'M5 3v4m0 4v10M12 3v10m0 4v4M19 3v6m0 4v8M3 7h4v4H3zM10 13h4v4h-4zM17 9h4v4h-4z',
  micStand:'M8 11 3 19l2 2 8-5M10 7l7 7M21 9a6 6 0 1 1-12 0 6 6 0 1 1 12 0',
  disc:'M22 12A10 10 0 1 1 2 12a10 10 0 1 1 20 0M15 12a3 3 0 1 1-6 0 3 3 0 1 1 6 0M5.5 12A6.5 6.5 0 0 1 12 5.5',
  right:'m9 6 6 6-6 6',back:'M20 12H4m7-7-7 7 7 7',chevron:'m6 9 6 6 6-6',
  info:'M22 12A10 10 0 1 1 2 12a10 10 0 1 1 20 0M12 8h.01M12 11v5',
  pen:'m15 5 4 4M4 20l4.5-1L21 6.5a1.4 1.4 0 0 0 0-2L19.5 3a1.4 1.4 0 0 0-2 0L5 15.5Z',
  notebook:'M5 5a2 2 0 0 1 2-2h11a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2ZM3 8h4M3 12h4M3 16h4M11 8h5M11 12h4',
  lyrics:'M12 3H6a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V9l-6-6h-2m2 0v6h6M8 13h8m-8 4h5',
  wave:'M3 10v4m4.5-8v12M12 3v18m4.5-14v10m4.5-7v4',
  sun:'M17 12A5 5 0 1 1 7 12a5 5 0 1 1 10 0M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1.5 1.5m11 11L19 19M5 19l1.5-1.5m11-11L19 5',
  chat:'M3 6q0-3 3-3h12q3 0 3 3v10q0 3-3 3H9l-6 3ZM8 9h8m-8 5h5',
  up:'M12 20V4m-7 7 7-7 7 7',down:'M12 4v16m-7-7 7 7 7-7',
  mic:'M15.5 6a3.5 3.5 0 0 0-7 0v5a3.5 3.5 0 0 0 7 0ZM5 10v1a7 7 0 0 0 14 0v-1M12 18v4',
  copy:'M10 8h9q2 0 2 2v9q0 2-2 2h-9q-2 0-2-2v-9q0-2 2-2M4 16q-1 0-1-2V5q0-2 2-2h9q2 0 2 2',
  clip:'m8 12 7-7a4 4 0 0 1 6 6L11 21a6 6 0 0 1-8-9l10-10M7 15l9-9a1.7 1.7 0 0 1 2.5 2.5l-9 9A1.8 1.8 0 0 1 7 15'
};
function icon(name) {
  const svg=document.createElementNS('http://www.w3.org/2000/svg','svg');
  svg.setAttribute('viewBox','0 0 24 24');
  svg.setAttribute('aria-hidden','true');
  svg.innerHTML='<path stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" fill="none" d="'+icons[name]+'"/>';
  return svg;
}
const $=id=>document.getElementById(id),all=q=>[...document.querySelectorAll(q)];
all('[data-icon]').forEach(el=>{
  el.prepend(icon(el.dataset.icon));
  if(el.ariaLabel)el.title=el.ariaLabel;
});
for(let i=0;i<16;i++){
  const p=document.createElementNS('http://www.w3.org/2000/svg','path'), t=i/15;
  p.setAttribute('d',`M4 ${45+3*t} C23 ${45+8*t} 27 ${7+30*t} 45 ${7+30*t} S66 ${75-31*t} 83 ${75-31*t} S102 ${18+36*t} 119 ${18+36*t} S137 ${40-8*t} 146 ${40-3*t}`);
  $('threads').append(p);
}
let rec, current=0, adopted=null;
const marks=[[],[]];
const sessions=[{"name":"카페의 재즈","label":"로즈 피아노 · 브러시 드럼","time":"0:55","file":"../../outputs/2026-09-23/220859-4c201d1a/audio.wav","lyrics":"[Verse]\n창문 위에 빗방울이 노래하면\n따뜻한 잔에 오늘을 내려놓아\n[Chorus]\n천천히 흘러가도 좋아\n이 순간은 우리 곁에 머물러"},{"name":"밝은 인디 팝","label":"어쿠스틱 기타 · 라이브 드럼","time":"1:23","file":"../../outputs/2026-09-24/003146-6d69370e/audio.wav","lyrics":"[Verse]\n창문 위에 빗방울이 노래하면\n따뜻한 잔에 오늘을 내려놓아\n소년과 소녀의 목소리로\n둘만의 drama를 볼거야 함께\n\n[Pre-Chorus]\n천천히 흘러가도 좋아 난\n순간은 우리 곁에 머물러\n\n[Chorus]\nLalala la blowing my mind\nyou always be my heart\nLalala la cleaning another guys\ncheck in my girl\n\n[Bridge]\n천천히 흘러가도 좋아 난\n순간은 우리 곁에 머물러\n\n[Breakdown]\n이 시간에 이 순간에 널 보며\n\n[Outro]\n아프지만 슬피 울지 마"}];
const drafts=[];
function blank(artist=defaultArtist()){
  return {artist,title:'',lines:[],notes:[],messages:[],mood:'',text:'',input:'talk',idx:-1,step:0,hook:null};
}
let song=blank();
const text=$('text'), chat=$('chat');
const titles={talk:'곡의 아이디어를 들려주세요',lyrics:'가사를 입력하거나 붙여 넣으세요',mood:'어떤 장면이나 감정이 떠오르나요?',line:'이 줄을 어떻게 부를까요?'};
const small=()=>window.innerWidth<=790;
const overlay=()=>window.innerWidth<=1060;
function sidebar(show){
  document.body.classList.toggle('menuOpen',show&&small());
  document.body.classList.toggle('collapsed',!show&&!small());
  $('rail').inert=small()&&!show;
  if(small())document.querySelector('main').inert=show;
}
function closeSidebar(){if(small())sidebar(false)}
function pauseAll(){all('audio').forEach(a=>a.pause())}
document.addEventListener('play',e=>all('audio').forEach(a=>{if(a!==e.target)a.pause()}),true);
function view(i){
  stopMonitor();
  endRecording(false);pauseAll();closeMenus();closeSidebar();
  all('section').forEach((s,k)=>s.hidden=i!==k);
  all('nav button').forEach((s,k)=>s.classList.toggle('active',i===k));
  if(i===1)artistList();
  if(i===2)albumList();
  bar();
}
function bar(){
  updateSinger();
  const other=[$('studio').hidden?'':'작업실','가수','음반'];
  const i=all('section').findIndex(el=>!el.hidden);
  const writing=i===0&&$('takes').hidden;
  $('otherTitle').hidden=writing;
  $('otherTitle').textContent=i===0?'지난 녹음':other[i];
  $('rename').hidden=$('showNotes').hidden=!writing;
  $('back').hidden=writing;
  $('title').textContent=song.title||'제목 없는 곡';
  $('listenTab').classList.toggle('active',i===0&&!writing);
  all('.take').forEach((b,k)=>b.classList.toggle('active',i===0&&!writing&&k===current));
  $('drafts').replaceChildren();
  $('history').hidden=!drafts.length;
  drafts.forEach(d=>{
    const b=put('drafts','',writing&&d===song?'active':'','button');
    const label=document.createElement('span');label.textContent=d.title;
    b.append(icon('chat'),label);b.onclick=()=>loadDraft(d);
  });
}
function mode(listen){
  endRecording(false);pauseAll();closeMenus();closeSidebar();
  $('takes').hidden=!listen;$('write').hidden=listen;
  if(listen)selectTake(current,false);
  else resizeInput();
  bar();
}
function openTake(i){current=i;view(0);mode(true)}
function put(id,t,c='',tag='p'){
  const el=document.createElement(tag);el.textContent=t;el.className=c;$(id).append(el);return el;
}
function remember(d,title){
  if(!d.title)d.title=title.trim().split('\n')[0].slice(0,32)||'제목 없는 곡';
  const old=drafts.indexOf(d);if(old>=0)drafts.splice(old,1);
  drafts.unshift(d);bar();
}
function renameSong(){
  $('name').value=song.title;$('titleDialog').showModal();$('name').select()
}
$('titleForm').onsubmit=e=>{
  e.preventDefault();const t=$('name').value.trim();if(!t)return;
  song.title=t;remember(song,t);$('titleDialog').close()
};
function loadDraft(d){
  if(text.value.trim()&&!drafts.includes(song))remember(song,text.value);
  view(0);mode(false);song=d;
  chat.replaceChildren();song.messages.forEach(message);
  text.value=song.text;toggleNotes(false);draw();resizeInput();bottom();text.focus();
}
function newSong(){loadDraft(blank())}
function toggleNotes(open=$('notebook').hidden){
  $('notebook').hidden=!open;
  $('showNotes').setAttribute('aria-expanded',String(open));
  $('conversation').inert=open&&overlay();
  if(open&&overlay())$('notebook').querySelector('button').focus();
  if(!open)$('showNotes').focus();
  resizeInput();
}
function target(i){setMode(i<0?'talk':'line',i)}
function setMode(input,i=-1){
  closeMenus();song.idx=i;song.input=input;$('status').textContent='';
  if(overlay()&&!$('notebook').hidden)toggleNotes(false);
  updateScope();resizeInput();text.focus();
}
function updateScope(){
  $('context').hidden=song.input==='talk';
  $('scope').textContent=song.idx>=0?(song.idx+1)+'행 · '+song.lines[song.idx].t:({talk:'곡 전체',lyrics:'가사로 담기',mood:'분위기 잡기'})[song.input];
  $('context').dataset.mode=song.input;
  text.placeholder=titles[song.input];
  $('send').title=song.input==='lyrics'?'가사로 담기 (Ctrl + Enter)':'보내기 (Enter)';
  $('send').setAttribute('aria-label',song.input==='lyrics'?'가사로 담기':'보내기');
  all('#words button').forEach((b,k)=>b.classList.toggle('active',k===song.idx));
}
function resizeInput(){
  text.style.height='auto';text.style.height=text.scrollHeight+'px';
  $('send').disabled=!text.value.trim()||!!rec;
}
text.oninput=()=>{song.text=text.value;resizeInput();$('status').textContent=''};
text.onkeydown=e=>{
  if(e.isComposing||e.keyCode===229)return;
  if(e.key==='Enter'&&!e.shiftKey&&(song.input!=='lyrics'||e.ctrlKey||e.metaKey)){
    e.preventDefault();send()
  }
};
function draw(){
  const {lines,notes,mood}=song;
  $('write').classList.toggle('empty',!song.messages.length);
  $('preview').hidden=!lines.length;$('summary').hidden=true;
  $('empty').hidden=!!(lines.length||notes.length||mood);
  const links=$('albumLinks');links.replaceChildren();
  for(const a of linkedAlbums(song)){
    action(links,a.name+' · 프로듀싱',()=>{view(2);albumDetail(a,'produce')},'accent','back');
    if(a.direction)note(links,a.direction)
  }
  $('castSummary').textContent=credits(song);
  $('mood').replaceChildren();$('words').replaceChildren();$('log').replaceChildren();
  if(mood){put('mood','곡의 분위기','','h3');put('mood',mood)}
  if(lines.length)put('words','가사 · 한 줄을 눌러 디렉하기','','h3');
  lines.forEach((l,i)=>{
    const b=put('words',l.t||'　','','button');
    const n=document.createElement('span');n.textContent=String(i+1).padStart(2,'0');b.prepend(n);
    if(song.guests?.length&&lineIsLyric(l))node(b,'small','push',partNames(song,l));
    b.onclick=()=>target(i);l.notes.forEach(note=>put('words',note))
  });
  if(notes.length)put('log','곡 전체 디렉','','h3');
  notes.forEach(n=>put('log',n));
  $('guide').hidden=song.step<=0||song.step>=prompts.length;
  $('example').textContent='예시 계속　'+(prompts[song.step]||'');
  updateScope();bar()
}
function bottom(){chat.scrollTop=chat.scrollHeight;$('latest').hidden=true}
chat.onscroll=()=>{$('latest').hidden=chat.scrollHeight-chat.scrollTop-chat.clientHeight<80};
function message(m){
  const el=put('chat','','entry '+m.role,'div');
  if(m.role==='reply'){
    const name=document.createElement('div');name.className='speaker';name.textContent=m.speaker||'작업실';name.prepend(icon('wave'));el.append(name)
  }
  if(m.label){const l=document.createElement('small');l.textContent=m.label;el.append(l)}
  if(m.text)el.append(document.createTextNode(m.text));
  if(m.audio){const a=document.createElement('audio');a.controls=true;a.src=m.audio;el.append(a)}
  if(m.role==='reply'){
    const actions=document.createElement('div');
    function action(symbol,label,fn){
      const b=document.createElement('button');b.append(icon(symbol),label);b.onclick=()=>fn(b);actions.append(b)
    }
    action('copy','복사',async b=>{
      try{await navigator.clipboard.writeText(m.text);b.textContent='복사됨'}
      catch{b.textContent='복사할 수 없어요'}
    });
    action('notebook','곡 노트',()=>toggleNotes(true));el.append(actions)
  }
}
function post(d,user,reply){
  const items=[{role:'user',...user},{role:'reply',speaker:d.artist?.name||'작업실',text:reply}];
  d.messages.push(...items);remember(d,user.text||user.label);
  if(song!==d)return;
  items.forEach(message);draw();resizeInput();bottom()
}
function add(t){return {t,notes:[]}}
function send(){
  const t=text.value.trim();if(!t||rec)return;
  closeMenus();
  const kind=song.input, label=$('scope').textContent;
  let response;
  if(kind==='lyrics'){
    song.lines.push(...t.split(/\r?\n/).map(add));
    response='가사를 곡 노트에 담았어요. 한 줄을 골라 어떻게 부르면 좋을지 알려주세요.'
  }else if(kind==='mood'){
    song.mood=t;response='곡의 분위기로 적어뒀어요. 떠오르는 가사도 있나요?'
  }else{
    (song.idx<0?song.notes:song.lines[song.idx].notes).push(t);
    response=song.idx<0?'곡 전체 디렉에 남겼어요.':'이 줄에만 디렉을 남겼어요.'
  }
  text.value=song.text='';
  if(kind!=='line')setMode('talk');
  post(song,{text:t,label:kind==='talk'?'':label},response);
  if(kind==='lyrics'||(kind==='line'&&!overlay()))toggleNotes(true);
}
function preview(){
 toggleNotes(true);
 const {lines,notes}=song;
 $('payload').replaceChildren();
 put('payload','보내는 가사\n'+lines.map(l=>l.t).join('\n'));
 put('payload','참고할 방향　'+(song.mood||'한국어 보컬 · 자유 편곡'));
 const memo=notes.concat(lines.flatMap((l,i)=>l.notes.map(n=>(i+1)+'행 · '+n)));
 put('payload','들을 때 확인　'+(memo.join('\n')||'가사 누락과 반복'));
 for(const a of linkedAlbums(song))if(a.direction)put('payload','앨범 디렉　'+a.direction);
 if(song.guests?.length){
   put('payload','가창 계획　'+credits(song));
   put('payload',lines.map((l,i)=>lineIsLyric(l)?(i+1)+'행 · '+partNames(song,l):'').filter(Boolean).join('\n'))
 }else put('payload',song.artist?'YuE2 원곡 생성 → '+song.artist.name+' · v'+song.artist.version+' 음색 적용':'YuE2 원곡 생성 · 가수 미지정');
 $('summary').hidden=false;
 $('summary').scrollIntoView?.({block:'nearest'})
}
const prompts=['비가 와. 카페에서 내 속도로 쉬어 가는 노래를 쓰자.','후렴은 “천천히 흘러가도 좋아”. 이걸로 두 줄 써봐.','첫 줄을 부르기 직전에 한숨 돌렸으면 좋겠어.','앞에 1절을 붙이고, 로즈 피아노랑 브러시 드럼으로 가자.','이번에 보낼 내용 보여줘.'];
function example(){
  const i=song.step;
  if(i>=prompts.length||rec)return;
  let r='';
  if(i===0){song.title='비 오는 창가';song.mood='비 오는 카페 · 느긋한 재즈';r='창밖은 바쁘고 카페 안에서만 시간이 느리게 가는 느낌이네요. 후렴에 남기고 싶은 한마디가 있나요?'}
  if(i===1){
    song.hook=song.lines.length;song.lines.push(add('천천히 흘러가도 좋아'),add('이 순간은 우리 곁에 머물러'));
    r='천천히 흘러가도 좋아\n이 순간은 우리 곁에 머물러\n\n두 번째 줄에는 함께 있는 사람을 남겨 봤어요.'
  }
  if(i===2){song.lines[song.hook].notes.push('시작 직전, 한숨 돌리기');r='후렴 첫 줄에 적었어요. 노래가 나오면 숨이 들리는지 같이 확인해요.'}
  if(i===3){
    song.lines.splice(song.hook,0,add('창문 위에 빗방울이 노래하면'),add('따뜻한 잔에 오늘을 내려놓아'));
    song.mood='비 오는 카페 · 로파이 재즈 · 로즈 피아노 · 브러시 드럼';
    song.idx=-1;song.input='talk';
    r='창문 위에 빗방울이 노래하면\n따뜻한 잔에 오늘을 내려놓아\n\n창밖의 빗소리로 시작해요. 후렴 앞의 호흡 메모는 남겨뒀어요.'
  }
  if(i===4)r='한 곡 전체를 새로 만드는 설정이에요. 호흡은 들을 때 확인할게요.';
  song.step++;
  post(song,{text:prompts[i],label:'예시 대화'},r);
  if(i===1&&!overlay()){toggleNotes(true);target(song.hook)}
  if(i===4)preview()
}
function closeMenus(){
  for(const id of ['plus','singer']){
    const b=$(id);$(b.getAttribute('aria-controls')).hidden=true;b.setAttribute('aria-expanded','false')
  }
}
for(const id of ['plus','singer']){
  const b=$(id),menu=$(b.getAttribute('aria-controls'));
  b.onclick=()=>{
    const open=menu.hidden;closeMenus();menu.hidden=!open;b.setAttribute('aria-expanded',String(open))
  }
}
document.addEventListener('click',e=>{if(!e.target.closest('#plus,#singer,.floatMenu'))closeMenus()});
document.addEventListener('keydown',e=>{
  if(e.key!=='Escape'||e.isComposing||document.querySelector('dialog[open]'))return;
  if(document.body.classList.contains('menuOpen'))sidebar(false);
  else if(document.querySelector('.floatMenu:not([hidden])'))closeMenus();
  else if(!$('notebook').hidden)toggleNotes(false);
  else if(song.input!=='talk')setMode('talk')
});
function attach(){closeMenus();$('file').click()}
$('file').onchange=async e=>{
  const file=e.target.files[0],d=song;e.target.value='';if(!file)return;
  if(file.type.startsWith('audio/')){
    const label=$('scope').textContent;
    (d.idx<0?d.notes:d.lines[d.idx].notes).push('첨부 음원 · '+file.name);
    post(d,{audio:URL.createObjectURL(file),text:file.name,label},'시범 음원을 대화에 담았어요. 어떤 부분을 참고할까요?')
  }else if(/\.txt$/i.test(file.name)){
    try{
      const value=await file.text();d.text=[d.text,value].filter(Boolean).join('\n');
      if(song===d){text.value=d.text;setMode('lyrics')}
    }catch{$('status').textContent='가사 파일을 읽지 못했어요.'}
  }else $('status').textContent='오디오 또는 TXT 파일을 선택하세요.'
};
function endRecording(cancel){
  if(!rec)return;
  rec.cancel=cancel;
  clearInterval(rec.clock);
  if(rec.device?.state==='recording')rec.device.stop();
  rec=null;$('record').hidden=true;$('mic').disabled=false;resizeInput()
}
async function startRecording(){
  if(rec)return;
  pauseAll();closeMenus();$('status').textContent='';
  const d=song,label=$('scope').textContent,notes=d.idx<0?d.notes:d.lines[d.idx].notes;
  const take=rec={};$('mic').disabled=true;resizeInput();
  let stream;
  try{
    stream=await navigator.mediaDevices.getUserMedia({audio:true});
    if(rec!==take){stream.getTracks().forEach(t=>t.stop());return}
    const device=take.device=new MediaRecorder(stream),pieces=[];
    device.ondataavailable=e=>pieces.push(e.data);
    device.onstop=()=>{
      stream.getTracks().forEach(t=>t.stop());
      if(take===rec)endRecording(false);
      if(take.cancel||!pieces.length)return;
      const audio=URL.createObjectURL(new Blob(pieces,{type:device.mimeType}));
      notes.push('시범 녹음');post(d,{audio,label,text:'시범 녹음'},'녹음을 담았어요. 들려준 느낌을 한마디로 남겨주세요.')
    };
    device.start();$('record').hidden=false;$('time').textContent='● 녹음 중　0:00';
    const start=Date.now();
    take.clock=setInterval(()=>{
      const s=Math.floor((Date.now()-start)/1000);
      $('time').textContent='● 녹음 중　'+Math.floor(s/60)+':'+String(s%60).padStart(2,'0')
    },500)
  }catch{
    stream?.getTracks().forEach(t=>t.stop());
    if(rec===take){endRecording(true);$('status').textContent='마이크를 사용할 수 없어요. 권한을 확인하거나 + 에서 오디오를 추가하세요.'}
  }
}
$('mic').onclick=startRecording;
window.addEventListener('resize',()=>{
  if(!small()){document.body.classList.remove('menuOpen');$('rail').inert=false;document.querySelector('main').inert=false}
  $('conversation').inert=overlay()&&!$('notebook').hidden;resizeInput()
});
function redrawTakes(){
 $('tracks').replaceChildren();
 sessions.forEach((s,i)=>{
   const row=put('tracks','','row','div');
   const b=document.createElement('button');
   b.textContent='0'+(i+1)+'　'+s.name;
   b.classList.toggle('active',i===current);
   b.onclick=()=>selectTake(i,true);
   const meta=document.createElement('small');meta.textContent=s.label;b.append(meta);
   row.append(b,document.createTextNode(i===adopted?'채택':s.time))
 });
 $('choose').disabled=current===adopted;
 $('choose').textContent=current===adopted?'채택한 곡':'이 곡 채택';
 $('approval').hidden=adopted===null;
 if(adopted!==null)$('winner').textContent='채택　·　'+sessions[adopted].name;
 $('marks').replaceChildren();
 marks[current].forEach(t=>{
   const b=put('marks','↳　'+t.toFixed(1)+'초부터 다시 듣기','red','button');
   b.onclick=()=>{$('player').currentTime=t;playCurrent()}
 })
}
function playCurrent(){
 $('player').play().catch(e=>{if(e.name!=='AbortError')$('message').textContent='이 PC의 원곡 파일을 열 수 없어요.'})
}
function selectTake(i,start){
 const s=sessions[i];current=i;bar();
 $('player').src=s.file;
 $('message').textContent='';
 $('listenTitle').textContent=s.name;
 $('sheet').replaceChildren();
 s.lyrics.split('\n').filter(Boolean).forEach(t=>put('sheet',t,t.startsWith('[')?'red':''));
 redrawTakes();if(start)playCurrent()
}
$('mark').onclick=()=>{marks[current].push($('player').currentTime);redrawTakes()};
$('choose').onclick=()=>{adopted=current;redrawTakes()};
$('toAlbum').onclick=()=>chooseDestination(adopted);
draw();resizeInput();
