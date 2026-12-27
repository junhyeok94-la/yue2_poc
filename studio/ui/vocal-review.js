'use strict';
const $=id=>document.getElementById(id);
const params=new URLSearchParams(location.search),key=params.get('source');
const storage=()=> 'vocal-cuts-'+(data?.workspace&&data.workspace!=='main'?data.workspace+'-':'')+key+'-'+$('artist').value;
const currentArtist=()=>data.artists.find(x=>x.id===$('artist').value);
let editing=null;
const audio=new Audio(),canvas=$('plot').querySelector('canvas');
let data,track,mode='vocal',a,b,cuts=[],preview=false,drag=null,saving=false;
const seconds=t=>(t/10).toFixed(1);
const time=t=>Math.floor(t/600)+':'+seconds(t%600).padStart(4,'0');
const range=c=>time(c.a)+' – '+time(c.b);
const duration=list=>list.reduce((n,c)=>n+c.b-c.a,0);
const here=()=>({track:track.id,a,b});
const same=(c,d)=>c.track===d.track&&c.a===d.a&&c.b===d.b;
const selected=c=>cuts.some(d=>same(c,d));
let matches=null,ranked=false,visible=[],generation=0;
let touched=false;
for(const event of ['pointerdown','keydown'])document.addEventListener(event,()=>{touched=true},{once:true});
function showMode(mode){
  ranked=mode;render()
}
$('ranked').onclick=()=>showMode(true);
$('allClips').onclick=()=>showMode(false);
$('retry').onclick=()=>matchVoice(true);
async function matchVoice(retry=false){
  const artist=currentArtist(),token=++generation;
  ranked=false;matches=null;$('match').hidden=true;
  if(!artist)return;
  const query=async()=>{
    if(token!==generation)return;
    let result;
    try{
      result=await request('/vocal-match',{method:'POST',headers:{'Content-Type':'application/json'},
                          body:JSON.stringify({artist:artist.id,key,retry})});
      retry=false
    }catch{result={stage:'failed'}}
    if(token!==generation||result.stage==='none')return;
    const ready=result.stage==='done';
    $('match').hidden=false;
    $('retry').hidden=result.stage!=='failed';
    $('matchTabs').hidden=!ready;
    $('matchTitle').textContent={
      reference:artist.title+' · 음색 기준 '+result.count+'구간',
      matching:artist.title+'의 목소리와 비교 중…',
      failed:'음색을 비교하지 못했어요.',
      done:artist.title+' · 음색 추천 '+result.recommended+'개'
    }[result.stage];
    $('matchNote').textContent=result.stage==='reference'?'다른 원본의 자동 구간을 이 기준과 비교해요.':
      result.stage==='failed'?'직접 듣고 고르거나 다시 비교하세요.':
      result.title+'에서 고른 '+result.count+'구간 기준'+(ready?' · 숫자는 음색 유사도예요. 화음과 멘트는 직접 확인하세요.':'');
    if(result.stage==='matching')setTimeout(query,1800);
    if(ready){
      matches=result;
      ranked=result.recommended>0&&audio.paused&&!editing&&!drag;
      $('ranked').textContent='전체 추천 '+result.recommended;
      $('ranked').disabled=!result.recommended;
      if(ranked&&!touched){
        const first=result.rows[0];
        if(first.track!==track.id)choose(data.tracks[first.track-1]);
        mark(first.a,first.b)
      }
      renderClips()
    }
  };
  await query()
}
function element(parent,tag,text,cls=''){
  const el=document.createElement(tag);
  el.textContent=text;el.className=cls;parent.append(el);return el
}
function button(parent,text,action){
  const el=element(parent,'button',text);
  el.onclick=action;return el
}
function error(message=''){
  $('error').textContent=message;$('error').hidden=!message
}
async function request(path,opts){
  if(opts?.headers)opts.headers['X-Workspace']=data?.workspace||'main';
  const res=await fetch(path,opts),json=await res.json();
  if(!res.ok)throw Error(json.error||'요청을 처리하지 못했어요.');
  return json
}
function draw(){
  if(!track)return;
  const ratio=window.devicePixelRatio||1,w=canvas.clientWidth,h=canvas.clientHeight;
  canvas.width=w*ratio;canvas.height=h*ratio;
  const g=canvas.getContext('2d'),x=w/track.length;
  g.scale(ratio,ratio);
  g.fillStyle='#c5ebd9';g.fillRect(x*a,0,x*(b-a),h);
  for(let i=0;i<w;i+=3){
    const lo=Math.floor(i/x*2),hi=Math.ceil((i+3)/x*2);
    const height=Math.max(2,Math.max(...track.wave.slice(lo,hi))*h*.0086);
    g.fillStyle=i>=x*a&&i<x*b?'#006b4a':'#7daca0';
    g.fillRect(i,(h-height)/2,2,height)
  }
  g.fillStyle='#007451';
  for(const n of [a,b])g.fillRect(Math.min(w-2,n*x),0,2,h);
  for(const c of cuts)if(c.track===track.id)g.fillRect(c.a*x,h-5,(c.b-c.a)*x,5)
}
function update(){
  if(!track)return;
  const t=Math.round(audio.currentTime*10);
  $('cursor').style.left=Math.min(100,t*100/track.length)+'%';
  $('clock').textContent=time(t)+' / '+time(track.length);
  $('play').textContent=audio.paused?'▶ 재생':'Ⅱ 정지';
  $('preview').textContent=preview&&!audio.paused?'Ⅱ 구간 정지':'▶ 구간 듣기';
}
let frame;
function tick(){
  if(preview&&audio.currentTime>=b/10){
    if($('loop').checked)audio.currentTime=a/10;
    else{audio.pause();audio.currentTime=b/10;preview=false}
  }
  update();
  cancelAnimationFrame(frame);
  if(!audio.paused)frame=requestAnimationFrame(tick)
}
audio.onplay=tick;audio.onpause=update;audio.ontimeupdate=tick;
audio.onended=()=>{
  if(preview&&$('loop').checked)play(true);
  else{preview=false;update()}
};
audio.onerror=()=>error('음원을 불러오지 못했어요. 새로고침 후 다시 시도해 주세요.');
function resume(){
  audio.play().catch(e=>{if(e.name!=='AbortError')error('재생을 시작할 수 없어요. 다시 눌러 주세요.')})
}
function play(part){
  preview=part;
  if(part)audio.currentTime=a/10;
  else if(audio.currentTime>=track.length/10)audio.currentTime=0;
  resume()
}
function stop(){
  audio.pause();preview=false;update()
}
function loadAudio(next,reset=false){
  const playing=!audio.paused&&!reset,t=reset?0:audio.currentTime;
  audio.pause();mode=next;
  audio.src='/vocal-audio/'+key+'/'+track.id+'-'+mode+'.wav';
  audio.currentTime=t;
  for(const id of ['vocal','mix'])$(id).setAttribute('aria-pressed',String(mode===id));
  if(playing)resume();
  update()
}
for(const id of ['vocal','mix'])$(id).onclick=()=>{if(mode!==id)loadAudio(id)};
$('play').onclick=()=>audio.paused?play(false):stop();
$('preview').onclick=()=>preview&&!audio.paused?stop():play(true);
function mark(start,end){
  a=start;b=end;
  $('a').value=seconds(a);$('b').value=seconds(b);
  $('position').textContent='영상 '+range({a:a+track.start,b:b+track.start})+'　·　'+seconds(b-a)+'초';
  $('add').textContent=selected(here())?'✓ 담김 · 빼기':'＋ 담기';
  $('edit').hidden=!editing||same(here(),editing)||!selected(editing);
  for(const [i,c] of visible.entries()){
    $('clips').children[i]?.classList.toggle('active',same(c,here()))
  }
  draw()
}
function listen(c){
  if(track.id!==c.track)choose(data.tracks[c.track-1]);
  editing=selected(c)?c:null;
  stop();mark(c.a,c.b);play(true)
}
function choose(t){
  stop();track=t;editing=null;error();
  $('song').value=t.id;
  $('index').textContent=String(t.id).padStart(2,'0')+'　/　영상 '+time(t.start);
  $('title').textContent=t.title;
  for(const [i,btn] of [...$('tracks').children].entries())btn.classList.toggle('active',i+1===t.id);
  $('a').max=seconds(t.length-15);$('b').max=seconds(t.length);
  loadAudio(mode,true);
  $('clips').replaceChildren();
  const first=t.clips.find(c=>c.pick)||{a:0,b:Math.min(t.length,100)};
  mark(first.a,first.b);render()
}
function renderClips(){
  $('clips').replaceChildren();
  $('ranked').setAttribute('aria-pressed',String(ranked));
  $('allClips').setAttribute('aria-pressed',String(!ranked));
  visible=ranked?matches.rows.filter(r=>r.recommended):track.clips.map(c=>({track:track.id,a:c.a,b:c.b}));
  $('phrases').textContent=(ranked?'모든 트랙 · 유사도순':'자동 구간')+'　'+visible.length;
  $('clipHint').hidden=!!matches;
  for(const [i,clip] of visible.entries()){
    const c={track:clip.track,a:clip.a,b:clip.b};
    const score=matches?.rows.find(r=>same(r,c));
    const row=element($('clips'),'div','','clip');
    const play=button(row,'▶  '+range(c),()=>listen(c));
    if(ranked&&data.tracks.length>1)element(play,'span',data.tracks[c.track-1].title,'trackLabel');
    row.classList.toggle('active',same(c,here()));
    element(row,'small',seconds(c.b-c.a)+'초');
    if(score)element(row,'span',(score.recommended?'추천 ':'')+score.score.toFixed(2),score.recommended?'':'score');
    else if(track.clips[i]?.pick)element(row,'span','먼저 듣기');
    button(row,selected(c)?'✓ 빼기':'＋ 담기',()=>toggle(c))
  }
}
function render(){
  renderClips();$('cuts').replaceChildren();
  mark(a,b);
  $('total').textContent=cuts.length+'개 · '+time(duration(cuts));
  if(!cuts.length)element($('cuts'),'p','구간을 듣고 ＋ 담기를 눌러 보세요.');
  for(const c of cuts){
    const row=element($('cuts'),'div','','cut');
    const btn=button(row,'▶  '+data.tracks[c.track-1].title,()=>listen(c));
    element(btn,'small',range(c));
    button(row,'✕',()=>toggle(c)).setAttribute('aria-label','선택에서 빼기')
  }
  const original=currentArtist()?.cuts||[];
  const changed=cuts.length!==original.length||!original.every(selected);
  $('save').disabled=saving||!changed||!$('artist').value;
  $('reset').hidden=!changed;
  $('save').textContent=original.length?'선택 변경 저장':'학습 자료에 추가';
  $('open').hidden=true;
  $('status').textContent=changed?'변경 내용은 이 브라우저에 임시 저장돼요. 저장하면 이 원본의 선택만 바뀌어요.':'구간을 저장해도 학습은 따로 시작해야 해요.'
}
function toggle(c,replacing=null){
  if(saving)return;
  error();
  if(!replacing&&selected(c))cuts=cuts.filter(d=>!same(c,d));
  else{
    const remaining=replacing?cuts.filter(d=>!same(d,replacing)):cuts.slice();
    if(remaining.some(d=>c.track===d.track&&d.b>c.a&&c.b>d.a))
      return error('이미 담은 구간과 겹쳐요. 기존 구간을 빼거나 시간을 조정해 주세요.');
    if(remaining.length>=200||duration(remaining)+c.b-c.a>6000)return error('최대 200개, 합계 10분까지 담을 수 있어요.');
    cuts=remaining.concat(c).sort((x,y)=>x.track-y.track||x.a-y.a)
  }
  editing=selected(here())?here():null;
  render();
  try{localStorage.setItem(storage(),JSON.stringify({cuts,rev:currentArtist()?.rev}))}catch{error('이 브라우저에서 선택을 저장할 수 없어요. 창을 닫기 전에 가수에게 추가해 주세요.')}
}
$('edit').onclick=()=>toggle(here(),editing);
$('reset').onclick=()=>{
  if(saving||!confirm('저장하지 않은 구간 변경을 되돌릴까요?'))return;
  localStorage.removeItem(storage());restore();render()
};
$('add').onclick=()=>toggle(here());
for(const id of ['a','b'])$(id).onchange=()=>{
  stop();error();
  const x=Math.round($('a').valueAsNumber*10),y=Math.round($('b').valueAsNumber*10);
  if(x>=0&&y<=track.length&&y-x>=15)mark(x,y);
  else{mark(a,b);error('곡 안에서 최소 1.5초를 지정해 주세요.')}
};
const point=e=>Math.round(track.length*Math.max(0,Math.min(1,(e.clientX-canvas.getBoundingClientRect().left)/canvas.clientWidth)));
canvas.onpointerdown=e=>{
  if(e.button!==0)return;
  error();canvas.setPointerCapture(e.pointerId);
  drag={t:point(e),playing:!audio.paused,moved:false};stop()
};
canvas.onpointermove=e=>{
  if(!drag)return;
  const t=point(e);
  if(Math.abs(t-drag.t)>=15){
    drag.moved=true;mark(Math.min(t,drag.t),Math.max(t,drag.t))
  }
};
canvas.onpointerup=e=>{
  if(!drag)return;
  audio.currentTime=(drag.moved?a:point(e))/10;
  if(!drag.moved&&drag.playing)resume();
  drag=null;update()
};
canvas.onpointercancel=()=>{drag=null};
window.addEventListener('resize',draw);
$('artist').onchange=()=>{restore();matchVoice();render()};
$('save').onclick=async()=>{
  if(saving)return;
  const artist=data.artists.find(x=>x.id===$('artist').value);
  if(!cuts.length&&!confirm('이 원본에서 고른 구간을 모두 뺄까요? 학습 기록은 유지돼요.'))return;
  saving=true;error();$('save').disabled=true;$('artist').disabled=true;
  $('status').textContent='분리한 보컬을 저장하는 중이에요.';
  try{
    const result=await request('/vocal-selection',{method:'POST',headers:{'Content-Type':'application/json'},
      body:JSON.stringify({key,cuts,artist:artist.id,rev:artist.rev,replace:true})});
    artist.rev=result.rev;
    artist.cuts=cuts.slice();
    try{localStorage.removeItem(storage())}catch{}
    $('reset').hidden=true;
    $('status').textContent=artist.title+' · '+cuts.length+'구간 저장 완료. 학습은 시작하지 않았어요.';
    $('open').href='/#artist-'+artist.id;
    $('open').onclick=()=>sessionStorage.setItem((data.workspace&&data.workspace!=='main'?data.workspace+'-':'')+'review-'+artist.id,JSON.stringify(result.assets));
    $('open').hidden=false
  }catch(e){$('status').textContent=e.message}
  finally{saving=false;$('artist').disabled=params.has('artist');$('save').disabled=!$('open').hidden}
};
function restore(){
  editing=null;
  const artist=currentArtist();
  cuts=artist?.cuts.slice()||[];
  try{
    const draft=JSON.parse(localStorage.getItem(storage()));
    if(draft&&draft.rev===artist?.rev&&Array.isArray(draft.cuts)&&draft.cuts.every(c=>Number.isInteger(c.track)&&
       Number.isInteger(c.a)&&Number.isInteger(c.b)&&c.a>=0&&c.b-c.a>=15&&c.b<=data.tracks[c.track-1]?.length))cuts=draft.cuts
  }catch{}
}
async function init(){
  if(!/^(?:[\w-]{11}|[a-f0-9]{32})$/.test(key))throw Error('가수 화면에서 원본을 선택해 주세요.');
  data=await request('/vocal-data/'+key);
  document.title=data.title+' · 보컬 선별';
  $('source').textContent=data.title;
  $('count').textContent=data.tracks.length+'개 트랙 · 원본 시작 시각';
  for(const t of data.tracks){
    $('song').add(new Option(t.title+'　·　'+time(t.start).slice(0,-2),t.id));
    const btn=button($('tracks'),t.title,()=>{ranked=false;choose(t)});
    element(btn,'small',time(t.start).slice(0,-2))
  }
  $('song').onchange=()=>{ranked=false;choose(data.tracks[$('song').value-1])};
  const name=data.title.split(' · ')[0];
  $('artist').add(new Option('가수 선택',''));
  for(const artist of data.artists)$('artist').add(new Option(artist.title,artist.id));
  const target=data.artists.find(x=>params.has('artist')?x.id===params.get('artist'):x.title===name);
  if(target){
    $('artist').value=target.id;
    $('back').href='/#artist-'+target.id;$('back').textContent='가수 관리로 돌아가기'
  }
  if(params.has('artist')&&!target)throw Error('가수 정보를 찾지 못했어요.');
  $('artist').disabled=params.has('artist');
  restore();
  document.querySelector('main').hidden=false;
  choose(data.tracks[0]);matchVoice()
}
init().catch(e=>error(e.message));
