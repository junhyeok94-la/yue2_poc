'use strict';
const $=id=>document.getElementById(id),ctx=new AudioContext({sampleRate:44100});
const graph=document.querySelector('canvas'),options=[...document.querySelectorAll('[data-id]')];
const regions={},modes={full:'믹스',solo:'보컬',before:'변환 전',music:'반주'};
const buffers=new Map();
let info,selected='A',mode='full',section='all',position=0,offset=0,source=null,volume=null,frame=0;
function load(key){
  if(!buffers.has(key))buffers.set(key,fetch(key+'.wav').then(r=>{
    if(!r.ok)throw Error('음원을 가져오지 못했어요.');
    return r.arrayBuffer()
  }).then(bytes=>ctx.decodeAudioData(bytes)).catch(e=>{buffers.delete(key);throw e}));
  return buffers.get(key)
}
function id(){
  if(mode==='music')return 'BC'.includes(selected)?'bed':'base';
  return selected+({full:'',solo:'-vocal',before:'-before'})[mode]
}
function now(){
  if(!source)return position;
  let t=ctx.currentTime-offset;
  if(section!=='all'){
    const [a,b]=regions[section];t=a+(t-a)%(b-a)
  }
  return Math.max(0,Math.min(info.duration,t))
}
function retire(){
  if(!source)return;
  const time=ctx.currentTime;
  source.onended=null;
  volume.gain.cancelAndHoldAtTime(time);
  volume.gain.linearRampToValueAtTime(0,time+.022);
  source.stop(time+.025);
  source=null
}
let serial=0;
async function play(start){
  const ticket=++serial;
  try{
    for(const el of document.querySelectorAll('audio'))el.pause();
    await ctx.resume();
    const key=id();
    if(!buffers.has(key))$('status').textContent='음원을 준비하고 있어요…';
    const audio=await load(key);
    if(ticket!==serial)return;
    $('status').textContent='';
    let t=start??now();
    if(t>=info.duration-.005)t=0;
    if(section!=='all'&&(t<regions[section][0]||t>=regions[section][1]))t=regions[section][0];
    retire();
    source=ctx.createBufferSource();source.buffer=audio;
    volume=ctx.createGain();source.connect(volume);volume.connect(ctx.destination);
    if(section!=='all'){
      source.loop=true;
      [source.loopStart,source.loopEnd]=regions[section]
    }
    const when=ctx.currentTime;
    volume.gain.setValueAtTime(0,when);
    volume.gain.linearRampToValueAtTime(1,when+.022);
    offset=when-t;source.start(when,t);
    source.onended=()=>{source=null;position=0;draw()};
    draw()
  }catch(e){$('status').textContent='재생하지 못했어요. 창을 새로고침해 주세요.';console.error(e)}
}
function toggle(){
  if(!info)return;
  if(source){
    ++serial;position=now();retire();draw()
  }else play(position)
}
function choose(key,next){
  if(key===selected&&next===mode)return;
  selected=key;mode=next;
  for(const el of options)el.setAttribute('aria-pressed',String(el.dataset.id===selected));
  for(const k in modes)$(k).setAttribute('aria-pressed',String(mode===k));
  $('download').href=id()+'.wav';
  $('download').download='미정-ABC-'+key+'-'+modes[mode]+'.wav';
  $('download').textContent=key+' '+modes[mode]+' WAV ↓';
  if(source)play();
}
function region(name){
  section=name;
  for(const el of document.querySelectorAll('[data-section]'))el.setAttribute('aria-pressed',String(el.dataset.section===name));
  $('hint').textContent=name==='all'?'후반 반복을 누르면 “눈이 내리면 모든 게 지워질까”를 비교할 수 있어요.':
    regions[name].map(stamp).join(' – ')+(name==='bridge'?'　·　눈이 내리면 모든 게 지워질까':'　·　후렴과 반주의 박자를 비교해 보세요.')
}
function stamp(t){return Math.floor(t/60)+':'+(t%60).toFixed(1).padStart(4,'0')}
function draw(){
  if(!info)return;
  const t=now(),w=graph.clientWidth,h=graph.clientHeight,z=window.devicePixelRatio||1;
  const g=graph.getContext('2d');
  if(graph.width!==Math.round(w*z)||graph.height!==Math.round(h*z)){
    graph.width=Math.round(w*z);graph.height=Math.round(h*z)
  }
  g.setTransform(z,0,0,z,0,0);g.clearRect(0,0,w,h);
  const unit=w/info.duration;
  if(section!=='all'){
    const [a,b]=regions[section];g.fillStyle='#c8ebdd';g.fillRect(a*unit,0,(b-a)*unit,h)
  }
  for(let x=0;x<w;x+=3){
    const size=Math.max(2,h*.93*info.wave[Math.floor(x/w*info.wave.length)]);
    g.fillStyle=x<t*unit?'#007451':'#8cb3a7';g.fillRect(x,(h-size)/2,2,size)
  }
  g.fillStyle='#14352a';g.fillRect(t*unit,0,2,h);
  $('time').textContent=stamp(t)+' / '+stamp(info.duration);
  $('play').textContent=source?'Ⅱ 일시정지':'▶ 재생';
  $('seek').value=t;
  cancelAnimationFrame(frame);
  if(source)frame=requestAnimationFrame(draw)
}
$('play').onclick=toggle;
for(const k in modes)$(k).onclick=()=>choose(selected,k);
for(const el of options)el.onclick=()=>choose(el.dataset.id,mode);
for(const el of document.querySelectorAll('[data-section]'))el.onclick=()=>{
  if(!info)return;
  const name=el.dataset.section;
  region(name);position=name==='all'?0:regions[name][0];play(position)
};
$('seek').oninput=e=>{
  if(!info)return;
  position=+e.target.value;
  if(section!=='all'&&(position<regions[section][0]||position>=regions[section][1]))region('all');
  if(source)play(position);else draw()
};
document.addEventListener('keydown',e=>{
  if(e.target.closest("audio,summary"))return;
  if(e.ctrlKey||e.altKey||e.metaKey||e.repeat)return;
  if(e.code==='Space'){e.preventDefault();toggle()}
  else if(/^[1-4]$/.test(e.key))choose('ABCD'[+e.key-1],mode)
});
window.addEventListener('resize',draw);
async function init(){
  info=await (await fetch('mix.json')).json();
  $('seek').max=info.duration;draw();
  regions.bridge=[info.duration*.75,info.duration*.89];
  regions.chorus=[info.duration*.50,info.duration*.73];
  $('loud').textContent='44.1 kHz　/　믹스 '+info.tracks.A.lufs.toFixed(1)+' LUFS　/　보컬 '+info.tracks['A-vocal'].lufs.toFixed(1)+' LUFS';
  $('lyric').textContent=info.style+'\n\n'+info.lyrics;
  const raw={reference:'기준곡',solo:'독창 요청',guide:'리드 보컬 요청',arranged:'반주 · 악기로 멜로디 연주',mr:'반주 · 코드만',backing:'첫 반주 시도 · 목소리 혼입'};
  $('pick').textContent='B와 C의 자동 선택 결과는 ‘'+raw[info.selected]+'’예요. 두 반주 후보의 코드 유사도와 보컬 혼입 정도를 비교했어요.';
  for(const [key,name] of Object.entries(raw)){
    const row=document.createElement('div');row.className='raw';
    row.innerHTML='<span>'+name+' · '+stamp(info.raw[key])+'</span><audio controls preload="none" src="'+key+'.wav"></audio><a href="'+key+'.wav" download>WAV ↓</a><a href="'+key+'.abc" download>ABC ↓</a>';
    row.querySelector('audio').onplay=e=>{
      ++serial;position=now();retire();draw();
      for(const a of document.querySelectorAll('audio'))if(a!==e.target)a.pause()
    };
    $('raw').append(row)
  }
  $('download').download='미정-ABC-A-믹스.wav';
  $('download').textContent='A 믹스 WAV ↓';
  await load('A');
  $('play').disabled=false;$('status').textContent='';
  for(const key of 'BCD')await load(key)
}
init().catch(e=>{$('status').textContent='일부 음원을 불러오지 못했어요. 새로고침해 주세요.';console.error(e)});
