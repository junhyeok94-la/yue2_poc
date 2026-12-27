'use strict';
// A four-bar sketch runs offline and never changes the source recording or take.
function wavBlob(buffer){
  const n=buffer.length,channels=buffer.numberOfChannels,bytes=2*n*channels;
  const data=new DataView(new ArrayBuffer(44+bytes));
  const tag=(at,s)=>[...s].forEach((c,i)=>data.setUint8(at+i,c.charCodeAt(0)));
  const u32=(at,x)=>data.setUint32(at,x,true),u16=(at,x)=>data.setUint16(at,x,true);
  tag(0,'RIFF');u32(4,36+bytes);tag(8,'WAVE');tag(12,'fmt ');u32(16,16);u16(20,1);
  u16(22,channels);u32(24,buffer.sampleRate);u32(28,buffer.sampleRate*channels*2);
  u16(32,channels*2);u16(34,16);tag(36,'data');u32(40,bytes);
  const samples=Array.from({length:channels},(_,i)=>buffer.getChannelData(i));
  let peak=1;
  for(const ch of samples)for(const x of ch)peak=Math.max(peak,Math.abs(x));
  for(let i=0;i<n;i++)samples.forEach((ch,c)=>data.setInt16(44+2*(i*channels+c),Math.round(31000*ch[i]/peak),true));
  return new Blob([data.buffer],{type:'audio/wav'})
}
async function sketch(m){
  const p=modal('소리로 만들기'),s=m.sketch||{};
  const a=player(p,'/assets/'+m.asset);
  const state=node(p,'small','원음을 읽고 있어요.');
  const decode=new OfflineAudioContext(2,1,44100);
  async function read(url){
    const response=await fetch(url);
    if(!response.ok)throw Error('오디오 파일을 찾을 수 없어요.');
    return decode.decodeAudioData(await response.arrayBuffer())
  }
  let buffer;
  try{buffer=await read(a.src)}catch{return state.textContent='이 파일을 분석할 수 없어요. WAV나 MP3로 가져와 주세요.'}
  if(!p.isConnected)return;
  state.textContent='원음 '+buffer.duration.toFixed(2)+'초 · 시작 지점을 찾고 짧은 구간을 반복해 보세요.';
  const wave=node(p,'canvas','','waveform');wave.width=840;wave.height=104;
  const ctx=wave.getContext('2d'),samples=buffer.getChannelData(0);
  const settings=node(p,'div','','sampleFields');
  function number(label,value,min,max,step){
    const n=field(settings,label);Object.assign(n,{type:'number',min,max,step,value});return n
  }
  const start=number('시작 초',s.start??0,0,buffer.duration,'any');
  const size=number('길이 초',s.size??Math.min(.36,buffer.duration),.01,20,'any');
  const bpm=number('BPM',s.bpm??92,40,240,'any');
  const tune=number('반음',s.tune??0,-24,24,1);
  function paint(){
    ctx.clearRect(0,0,840,104);ctx.fillStyle='#bbebd4';
    ctx.fillRect(start.value/buffer.duration*840,0,size.value/buffer.duration*840,104);
    ctx.fillStyle='#00764e';
    for(let i=0;i<420;i++){
      let amp=0;
      for(let j=Math.floor(i*samples.length/420);j<(i+1)*samples.length/420;j+=4)amp=Math.max(amp,Math.abs(samples[j]));
      ctx.fillRect(2*i,52-50*amp,1,1+100*amp)
    }
  }
  function move(sec){start.value=sec.toFixed(3);a.currentTime=sec;paint()}
  wave.onclick=e=>move(e.offsetX/wave.clientWidth*buffer.duration);
  start.oninput=size.oninput=paint;paint();
  button(p,'재생 위치를 시작점으로',()=>move(a.currentTime),'choice');
  const steps=new Set(s.steps||[4,12]);
  node(p,'small','한 마디를 16칸으로 나눠요. 누른 칸에서 소리가 나요.');
  const pads=node(p,'div','','pads');
  for(let i=0;i<16;i++){
    const pad=button(pads,i%4?'·':String(i/4+1),()=>{
      if(steps.has(i))steps.delete(i);else steps.add(i);
      pad.setAttribute('aria-pressed',String(steps.has(i)))
    });
    pad.ariaLabel=(i+1)+'번째 칸';pad.setAttribute('aria-pressed',String(steps.has(i)))
  }
  const refs={'':'샘플만'};
  for(const [i,t] of myTakes().entries())for(const v of Object.keys(t.output))refs[t.id+'/'+v]=(i+1)+'번 '+refLabel(t.id+'/'+v);
  const ref=select(p,'함께 들을 녹음',refs,s.ref||'');
  const from=field(p,'녹음에서 시작할 초',s.from||0);from.type='number';from.min=0;from.step='any';
  const output=node(p,'div');let src='';
  $('editor').addEventListener('close',()=>{if(src)URL.revokeObjectURL(src)},{once:true});
  function values(){
    if(!steps.size||![start,size,bpm,tune,from].every(n=>n.value!==''&&n.checkValidity())||+start.value>=buffer.duration)
      throw Error('시간, 음높이와 리듬 칸을 확인해 주세요.');
    return {start:+start.value,size:Math.min(+size.value,buffer.duration-start.value),bpm:+bpm.value,tune:+tune.value,
            steps:[...steps],ref:ref.value,from:+from.value}
  }
  const play=button(p,'4마디 들어보기',async()=>{
    const v=values();play.disabled=true;
    try{
      const step=15/v.bpm,context=new OfflineAudioContext(2,Math.round(64*step*44100),44100);
      if(v.ref){
        const backing=context.createBufferSource();backing.buffer=await read('/audio/'+v.ref);
        if(v.from>=backing.buffer.duration)throw Error('녹음의 시작 위치를 확인해 주세요.');
        backing.connect(context.destination);backing.start(0,v.from)
      }
      for(let i=0;i<64;i++)if(steps.has(i%16)){
        const hit=context.createBufferSource(),env=context.createGain();
        hit.buffer=buffer;hit.playbackRate.value=2**(v.tune/12);
        const at=i*step,end=at+v.size/hit.playbackRate.value,fade=Math.min(.008,(end-at)/3);
        env.gain.setValueAtTime(0,at);env.gain.linearRampToValueAtTime(.66,at+fade);
        env.gain.setValueAtTime(.66,end-fade);env.gain.linearRampToValueAtTime(0,end);
        hit.connect(env).connect(context.destination);hit.start(at,v.start);hit.stop(end)
      }
      const rendered=await context.startRendering();
      if(!p.isConnected)return;
      if(src)URL.revokeObjectURL(src);src=URL.createObjectURL(wavBlob(rendered));output.replaceChildren();
      const preview=player(output,src),link=node(output,'a','4마디 WAV ↓');link.href=src;link.download='리듬 스케치.wav';
      preview.play().catch(()=>{})
    }finally{play.disabled=false}
  },'choice');
  ok(p,'스케치 저장',async()=>{m.sketch=values();await save();draw()})
}

// Keep playback independent of analysis. Only the small envelopes survive a take switch.
const takeAudio=(()=>{
  const cache=new Map();
  let volume=1,muted=false,dispose=null;
  async function envelope(url,key,signal){
    if(cache.has(key))return cache.get(key);
    if(!window.OfflineAudioContext)throw Error('decode');
    const response=await fetch(url,{signal});
    if(!response.ok)throw Error('read');
    const bytes=await response.arrayBuffer();
    if(signal.aborted)return;
    const audio=await new OfflineAudioContext(1,1,16000).decodeAudioData(bytes);
    if(signal.aborted)return;
    const bins=new Float32Array(900);
    for(let c=0;c<audio.numberOfChannels;c++){
      const data=audio.getChannelData(c);
      for(let i=0;i<bins.length;i++){
        const from=Math.floor(i*data.length/bins.length),to=Math.floor((i+1)*data.length/bins.length);
        let energy=0,peak=0;
        for(let j=from;j<to;j++){
          energy+=data[j]*data[j];peak=Math.max(peak,Math.abs(data[j]))
        }
        const value=.75*Math.sqrt(energy/Math.max(1,to-from))+.25*peak;
        bins[i]=Math.max(bins[i],value)
      }
    }
    if(cache.size>=24)cache.delete(cache.keys().next().value);
    cache.set(key,bins);return bins
  }
  function stop(){
    if(dispose)dispose();
    dispose=null
  }
  function mount(parent,ref,meta,at,start){
    stop();
    const a=player(parent,'/audio/'+ref);
    a.id='player';a.controls=false;a.hidden=true;a.muted=muted;a.volume=volume;
    const box=node(parent,'div','','transport');
    const wave=node(box,'div','','soundWave');
    const graph=document.createElementNS('http://www.w3.org/2000/svg','svg');
    graph.setAttribute('preserveAspectRatio','none');graph.setAttribute('aria-hidden','true');
    wave.append(graph);
    const pins=node(wave,'div','','wavePins');
    pins.setAttribute('aria-hidden','true');
    node(wave,'span','','needle');
    const seek=node(wave,'input');seek.id='waveSeek';seek.ariaLabel='재생 위치';
    Object.assign(seek,{type:'range',min:0,max:meta.seconds,step:.01,value:0});
    const hover=node(wave,'span','','waveTooltip');hover.hidden=true;hover.setAttribute('aria-hidden','true');
    const controls=row(box,'transportBar');
    const clockBox=node(controls,'div','','playerTime');
    const current=node(clockBox,'strong','0:00'),total=node(clockBox,'span',' / '+clock(meta.seconds));
    const keys=row(controls,'playKeys');
    function label(b,title,symbol){
      b.ariaLabel=b.title=title;b.replaceChildren(icon(symbol))
    }
    function key(p,title,symbol,fn){
      const b=button(p,'',fn,'playerKey');
      label(b,title,symbol);return b
    }
    const duration=()=>Number.isFinite(a.duration)&&a.duration>0?a.duration:meta.seconds;
    const clamp=seconds=>Math.min(duration(),Math.max(0,seconds));
    let frame=0,request,peaks,source='',observer;
    function sync(){
      if(!a.isConnected)return;
      const now=clamp(a.currentTime);
      const stamp=clock(now);
      if(stamp!==current.textContent)current.textContent=stamp;
      const description=stamp+' / '+clock(duration());
      if(seek.getAttribute('aria-valuetext')!==description)seek.setAttribute('aria-valuetext',description);
      seek.value=now;
      wave.style.setProperty('--at',100*now/duration()+'%')
    }
    function seekTo(pos){
      if(loop&&(pos<loop.at||pos>=loop.end)){loop=null;marks()}
      a.currentTime=clamp(pos);sync()
    }
    function play(){
      a.play().catch(e=>{
        if(a.isConnected&&e.name!=='AbortError'&&!a.error)toast('재생 버튼을 눌러 주세요.')
      })
    }
    function skip(label,symbol,amount){
      const b=key(keys,label,symbol,()=>seekTo(a.currentTime+amount));
      node(b,'span','5').setAttribute('aria-hidden','true')
    }
    skip('5초 뒤로','rewind',-5);
    const toggle=key(keys,'재생','play',()=>a.paused?play():a.pause());toggle.id='togglePlay';
    skip('5초 앞으로','forward',5);
    const levels=row(controls,'playerVolume');
    const mute=key(levels,'음소거','volume',()=>{
      const quiet=a.muted||a.volume===0;
      if(!a.volume)a.volume=.7;
      a.muted=!quiet
    });
    const slider=node(levels,'input');slider.ariaLabel='재생 음량';
    Object.assign(slider,{type:'range',min:0,max:100,step:1});
    function volumeState(){
      volume=a.volume;muted=a.muted;
      const quiet=muted||volume===0;
      label(mute,quiet?'소리 켜기':'음소거',quiet?'muted':'volume');
      slider.value=quiet?0:Math.round(100*volume);
      slider.setAttribute('aria-valuetext',slider.value+'%')
    }
    slider.oninput=()=>{a.volume=Number(slider.value)/100;a.muted=false};
    a.onvolumechange=volumeState;volumeState();
    const message=node(box,'small','파형을 읽고 있어요.','waveMessage');
    message.setAttribute('role','status');
    function draw(){
      if(!peaks||!wave.clientWidth)return;
      const count=Math.max(50,Math.min(240,Math.round(wave.clientWidth/3.6)));
      const scale=35/(Math.max(...peaks)||1);
      let d='';
      for(let i=0;i<count;i++){
        const from=Math.floor(i*peaks.length/count),to=Math.floor((i+1)*peaks.length/count);
        const chunk=peaks.subarray(from,to);
        const h=Math.max(.45,(Math.max(...chunk)+chunk.reduce((s,x)=>s+x,0)/chunk.length)*.5*scale);
        d+='M'+(i*4+2)+' '+(40-h).toFixed(1)+'v'+(2*h).toFixed(1)
      }
      graph.setAttribute('viewBox','0 0 '+count*4+' 80');
      const path=document.createElementNS(graph.namespaceURI,'path');path.setAttribute('d',d);
      graph.replaceChildren(path,path.cloneNode());
      wave.classList.add('ready')
    }
    async function loadWave(){
      if(source===a.src||!a.isConnected)return;
      source=a.src;request?.abort();request=new AbortController();
      const {signal}=request;
      peaks=null;graph.replaceChildren();wave.classList.remove('ready');
      message.hidden=true;message.textContent='';
      const slow=setTimeout(()=>{
        if(!signal.aborted&&!a.error){message.hidden=false;message.textContent='파형을 읽고 있어요.'}
      },500);
      try{
        const bins=await envelope(source,source+'#'+(meta.sha256||''),signal);
        if(signal.aborted||a.error)return;
        peaks=bins;draw();message.hidden=true
      }catch{
        if(!signal.aborted&&!a.error){message.hidden=false;message.textContent='파형을 읽지 못했어요. 재생 막대로 이동할 수 있어요.'}
      }finally{clearTimeout(slow)}
    }
    function showPins(){
      pins.replaceChildren();
      for(const m of song().marks.filter(m=>m.ref===ref)){
        const pin=node(pins,'span');
        pin.style.left=100*m.at/duration()+'%';
        if(m.end)pin.style.width=100*(m.end-m.at)/duration()+'%';
        pin.classList.toggle('repeating',loop===m)
      }
    }
    function tick(){
      if(!a.isConnected||a.paused)return;
      if(loop&&a.currentTime>=loop.end)a.currentTime=loop.at;
      sync();frame=requestAnimationFrame(tick)
    }
    a.onplay=()=>{
      label(toggle,'일시 정지','pause');
      cancelAnimationFrame(frame);tick()
    };
    a.onpause=()=>{cancelAnimationFrame(frame);label(toggle,'재생','play');sync()};
    a.ontimeupdate=()=>{
      if(!a.paused&&loop&&a.currentTime>=loop.end)a.currentTime=loop.at;
      sync()
    };
    a.onended=()=>{if(loop){a.currentTime=loop.at;play()}};
    a.onerror=()=>{
      if(!a.isConnected)return;
      message.hidden=false;message.textContent='음원 파일을 열 수 없어요.';
      button(message,'다시 불러오기',()=>{source='';a.load()},'accent')
    };
    a.onloadedmetadata=()=>{
      seek.max=duration();total.textContent=' / '+clock(duration());showPins();sync()
    };
    a.onloadstart=loadWave;
    seek.oninput=()=>seekTo(+seek.value);
    seek.onkeydown=e=>{
      if(['ArrowRight','ArrowLeft','ArrowDown','ArrowUp',' '].includes(e.key)){
        e.preventDefault();
        if(e.key===' ')toggle.click();
        else seekTo(a.currentTime+(['ArrowRight','ArrowUp'].includes(e.key)?1:-1)*(e.shiftKey?5:1))
      }
    };
    seek.onpointermove=e=>{
      const r=wave.getBoundingClientRect(),fraction=Math.max(0,Math.min(1,(e.clientX-r.left)/r.width));
      hover.hidden=false;hover.textContent=clock(duration()*fraction);
      hover.style.left='clamp(24px,'+fraction*100+'%,100% - 24px)'
    };
    seek.onpointerleave=seek.onpointercancel=()=>{hover.hidden=true};
    if(window.ResizeObserver){observer=new ResizeObserver(draw);observer.observe(wave)}
    dispose=()=>{
      cancelAnimationFrame(frame);request?.abort();observer?.disconnect();
      if(!a.paused)a.pause()
    };
    a.refreshPins=showPins;
    // When B is shorter, keep the last playable second instead of restarting at zero.
    if(at>0)a.currentTime=at<meta.seconds?at:Math.max(0,meta.seconds-1);
    sync();showPins();loadWave();
    if(start)play();
    return a
  }
  return {mount,stop,envelope}
})();
