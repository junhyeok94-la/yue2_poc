'use strict';
const isTraining=j=>['queued','training'].includes(j.status);
const artistJobs=d=>voiceJobs.filter(j=>j.artist===d.id);
let currentTraining=null,checkingVoices=false;

async function reloadVoices(){
  const {jobs,models,sources=[]}=await api('/voice-jobs');
  vocalSources=sources;
  voiceJobs=jobs;
  voiceModels={...Object.fromEntries(Object.entries(voiceModels).filter(([k])=>!k.startsWith('rvc-'))),...models};
  if(currentTraining?.box.isConnected)currentTraining.update();
  else if(screen==='artist'&&page.querySelector('.library'))listView('artist')
}

async function checkVoices(){
  if(checkingVoices||(!voiceJobs.some(isTraining)&&!vocalSources.some(s=>sourceActive(s)||s.match?.stage==='matching')))return;
  checkingVoices=true;
  try{await reloadVoices()}catch(e){toast(e.message)}finally{checkingVoices=false}
}
setInterval(checkVoices,2200);

async function vocalUpload(file){
  if(!file.size||file.size>52428800)throw Error('파일 하나에 50MB 이하의 녹음을 담아 주세요.');
  // Keep native formats intact. Browsers can also decode phone and microphone recordings.
  if(['audio/wav','audio/x-wav','audio/mpeg','audio/mp3','audio/flac','audio/ogg'].includes(file.type)){
    return api('/upload',file)
  }
  let pcm;
  try{
    pcm=await new OfflineAudioContext(1,1,40000).decodeAudioData(await file.arrayBuffer())
  }catch{throw Error('녹음을 읽을 수 없어요. WAV, FLAC 또는 MP3로 다시 담아 주세요.')}
  if(pcm.duration>600)throw Error('10분 이내의 보컬 구간을 담아 주세요.');
  const mono=new OfflineAudioContext(1,pcm.length,pcm.sampleRate),source=mono.createBufferSource();
  source.buffer=pcm;source.connect(mono.destination);source.start();
  return api('/upload',wavBlob(await mono.startRendering()))
}

const sourceActive=s=>['queued','download','decode','separate','analyze'].includes(s.stage);
const sourcesFor=d=>vocalSources.filter(s=>s.artist===d.id);
function vocalDuration(seconds){
  const ticks=Math.round(seconds*10);
  return (ticks>=600?Math.floor(ticks/600)+'분 ':'')+(ticks%600/10).toFixed(1)+'초'
}
function addSource(d,direct){
  const panel=modal(d.body.title+' · 학습 자료 추가');
  const tabs=row(panel,'sourceTabs');
  const body=node(panel,'div','','sourceBody');
  const modes={youtube:'YouTube',file:'파일 업로드',song:'내 곡'};
  let mode,read;
  const submit=ok(panel,'가져오기',async()=>{
    const value=read();
    if(!value)throw Error('가져올 자료를 선택해 주세요.');
    const buttons=[...panel.querySelectorAll('button,input,select')];
    buttons.forEach(b=>b.disabled=true);
    try{
      let result;
      if(mode==='file'){
        if(value.size>512*1024**2)throw Error('512MB 이하의 파일을 선택해 주세요.');
        submit.textContent='업로드 중…';
        const res=await fetch('/vocal-upload',{method:'POST',headers:{'X-Workspace':workspace,'X-Artist':d.id,'X-Name':encodeURIComponent(value.name)},body:value});
        result=await res.json();
        if(!res.ok)throw Error(result.error||'업로드하지 못했어요.')
      }else result=await api('/vocal-import',{artist:d.id,kind:mode,ref:value});
      await reloadVoices();
      if(result.cached)setTimeout(()=>toast('이미 분리한 원본이에요. 구간을 바로 편집할 수 있어요.'),50)
    }finally{
      buttons.forEach(b=>b.disabled=false);submit.textContent='가져오기'
    }
  });
  function tab(key){
    mode=key;body.replaceChildren();$('modalStatus').hidden=true;
    for(const b of tabs.children)b.setAttribute('aria-pressed',String(b.dataset.mode===key));
    submit.disabled=false;
    if(key==='youtube'){
      const input=field(body,'YouTube 영상 링크');
      input.maxLength=2048;input.placeholder='https://youtu.be/…';input.autocomplete='off';
      input.onkeydown=e=>{if(e.key==='Enter'&&!e.isComposing)submit.click()};
      read=()=>input.value.trim();
      node(body,'small','공개 영상 한 개를 입력하세요. 재생목록과 실시간 방송은 지원하지 않아요.');
      input.focus()
    }else if(key==='file'){
      const input=field(body,'음원 또는 영상 파일');
      input.type='file';input.accept='.wav,.flac,.mp3,.aac,.m4a,.ogg,.opus,.webm,.mp4,.mov,.mkv,.avi,.wma,.aiff';
      read=()=>input.files[0];
      node(body,'small','WAV, MP3, M4A, MP4 등 · 파일당 최대 512MB');
      button(body,'이미 분리한 보컬 파일을 바로 담기',()=>{$('editor').close();direct.click()},'accent')
    }else{
      const options={'':'작업실에서 만든 곡 선택'};
      for(const t of [...takes].reverse()){
        const song=items('song').find(s=>s.id===t.song);
        if(!song)continue;
        for(const kind of ['original','mix'])if(t.output[kind]){
          options[t.id+'/'+kind]=caption(song.body)+' · '+(kind==='original'?'원곡':'믹스')+' · '+new Date(t.created*1000).toLocaleString('ko-KR')
        }
      }
      const input=select(body,'내 곡과 버전',options,'');
      read=()=>input.value;
      const listen=node(body,'div');
      input.onchange=()=>{listen.replaceChildren();if(read())player(listen,'/audio/'+read())};
      if(Object.keys(options).length===1){
        node(body,'small','아직 가져올 수 있는 완성 음원이 없어요.');submit.disabled=true
      }
    }
    node(body,'p','최대 60분까지 보컬을 자동 분리해요. 목소리 학습에 사용할 권한이 있는 자료만 추가하세요.','sub')
  }
  for(const [key,name] of Object.entries(modes))button(tabs,name,()=>tab(key)).dataset.mode=key;
  tab('youtube')
}

function renderSources(parent,d,files,chosen,refresh){
  parent.replaceChildren();
  const stages={queued:'순서 대기 중',download:'YouTube 음원 추출 중',decode:'오디오 변환 중',separate:'보컬 분리 중',analyze:'구간 분석 중',cancelled:'취소됨',failed:'가져오기 실패'};
  for(const source of sourcesFor(d)){
    const card=node(parent,'article','','sourceCard'),top=row(card);
    const meta=node(top,'div','','sourceInfo');
    const cuts=files.filter(f=>f.excerpt?.startsWith(source.key+'/'));
    const kind={youtube:'YouTube',file:'파일',song:'내 곡'}[source.kind];
    const origin=node(meta,'small',kind);
    if(source.kind==='youtube'){
      const link=node(origin,'a','원본 ↗');
      link.href='https://www.youtube.com/watch?v='+source.key;link.target='_blank';link.rel='noopener noreferrer'
    }
    node(meta,'strong',source.title);
    async function control(action){
      if(action==='remove'&&!confirm('이 가수의 원본 목록에서 뺄까요? 보관된 음원과 학습 기록은 유지돼요.'))return;
      await api('/vocal-control',{action,id:source.id});await reloadVoices()
    }
    const actions=row(top,'sourceActions');
    if(source.stage==='ready'){
      const seconds=cuts.reduce((n,f)=>n+excerptSeconds(f),0);
      node(meta,'small',source.tracks+'개 트랙 · '+(cuts.length?cuts.length+'구간 저장 · '+vocalDuration(seconds):'자동 구간 '+source.clips+'개'));
      const match=source.match;
      if(match?.stage==='reference')node(meta,'small','음색 기준 · '+match.count+'구간','sourceMatch');
      if(match?.stage==='matching')node(meta,'small','기준 '+match.count+'구간과 음색 비교 중…','sourceMatch');
      if(match?.stage==='done')node(meta,'small','음색 추천 '+match.recommended+'개 · 기준 '+match.count+'구간','sourceMatch');
      if(match?.stage==='failed')node(meta,'small','음색을 비교하지 못했어요. 선별 화면에서 다시 시도할 수 있어요.');
      const edit=node(actions,'a',cuts.length?'구간 편집':'구간 고르기','choice');
      edit.href='/vocal-review?source='+encodeURIComponent(source.key)+'&artist='+d.id;
      if(!cuts.length)button(actions,'목록에서 빼기',()=>control('remove'),'mini')
    }else{
      node(meta,'small',stages[source.stage]+(source.error?' · '+source.error:''));
      if(sourceActive(source)){
        button(actions,'취소',()=>control('cancel'),'mini');
        if(source.stage!=='queued'){
          pulse(card);
          const meter=node(card,'progress');
          meter.hidden=true;
          meter.dataset.progress=source.id;meter.setAttribute('aria-label',stages[source.stage])
        }
      }else{
        button(actions,'다시 시도',()=>control('retry'),'choice');
        if(!cuts.length)button(actions,'목록에서 빼기',()=>control('remove'),'mini')
      }
    }
    if(!cuts.length)continue;
    const bottom=row(card,'sourceBottom'),label=node(bottom,'label');
    if(cuts.length>=3&&source.stage==='ready'){
      const pinned=d.body.referenceSource===source.key;
      button(bottom,pinned?'기준 고정 해제':'이 원본을 음색 기준으로 고정',async()=>{
        const entry={...d,body:{...d.body,referenceSource:pinned?'':source.key}};
        await save(entry);await reloadVoices();artistView(entry)
      },'mini push')
    }
    const check=node(label,'input');check.type='checkbox';
    const selected=node(label,'span');
    const group=node(card,'details');
    node(group,'summary','저장한 구간 듣기');
    const sync=()=>{
      const n=cuts.filter(f=>chosen.has(f.asset)).length;
      check.checked=n===cuts.length;check.indeterminate=n>0&&!check.checked;
      selected.textContent='학습에 사용 '+n+' / '+cuts.length;
      for(const c of group.querySelectorAll('input'))c.checked=chosen.has(c.value);
      refresh()
    };
    check.onchange=()=>{for(const f of cuts)check.checked?chosen.add(f.asset):chosen.delete(f.asset);sync()};
    group.ontoggle=()=>{
      if(!group.open||group.children.length>1)return;
      for(const f of cuts){
        const line=row(group,'sourceClip'),label=node(line,'label'),c=node(label,'input');
        c.type='checkbox';c.value=f.asset;c.checked=chosen.has(f.asset);
        c.onchange=()=>{c.checked?chosen.add(f.asset):chosen.delete(f.asset);sync()};
        node(label,'span',f.name);
        player(line,'/assets/'+f.asset)
      }
    };
    sync()
  }
}
function excerptSeconds(file){
  const [, ,a,b]=file.excerpt.split('/');
  return (Number(b)-Number(a))/10
}

function trainingView(parent,d){
  const box=node(parent,'section','','vocalTraining');
  const runs=node(null,'div');
  const files=d.body.materials||[];
  const header=row(box);
  node(header,'h2','보컬 학습 자료　'+files.length);
  const input=node(header,'input');
  input.type='file';input.multiple=true;input.hidden=true;input.accept='audio/*,.wav,.flac,.mp3,.ogg,.m4a';
  const add=button(header,'＋ 자료 추가',()=>addSource(d,input),'choice push');
  node(box,'p','YouTube, 파일, 내 곡에서 보컬을 분리하고 쓸 구간만 고르세요. 학습은 선택 합계 8초~10분까지 가능해요.','sub');
  const sources=node(box,'div','','sourceList');
  const chosen=new Set(files.map(f=>f.asset).filter(key=>reviewAssets?.artist!==d.id||reviewAssets.assets.includes(key)));
  if(reviewAssets?.artist===d.id)node(box,'p','방금 담은 구간만 체크했어요. 이전 녹음은 필요할 때 함께 선택하세요.','sub');
  const items=node(box,'div'),durations=new Map();
  for(const file of files)if(file.excerpt)durations.set(file.asset,excerptSeconds(file));
  const separate=new Set(artistJobs(d)[0]?.inputs.separate||[]);
  const controls=row(box,'vocalControls'),count=node(controls,'span');
  const train=button(controls,'목소리 학습 시작',confirmTraining,'primary push');
  box.append(runs);
  let busy=false;
  const running=()=>artistJobs(d).some(isTraining);
  function updateCount(){
    const seconds=[...chosen].reduce((n,key)=>n+(durations.get(key)||0),0);
    const known=[...chosen].every(k=>durations.has(k));
    count.textContent=chosen.size+'개 선택'+(chosen.size&&known?' · '+vocalDuration(seconds):'');
    if(chosen.size>200)count.textContent+=' · 최대 200개';
    else if(chosen.size&&known&&(seconds<7.999||seconds>600.001))count.textContent+=' · 합계 8초~10분 필요';
    train.disabled=busy||running()||!chosen.size||chosen.size>200||(known&&(seconds<7.999||seconds>600.001));
    add.disabled=busy||running();
    for(const c of items.querySelectorAll('button,input'))c.disabled=add.disabled||!!(c.dataset.file&&!chosen.has(c.dataset.file))
  }
  async function replaceFiles(next){
    const entry={...d,body:{...d.body,materials:next}};
    await save(entry);
    if(box.isConnected)artistView(entry)
  }
  input.onchange=async()=>{
    const incoming=[...input.files];input.value='';
    if(!incoming.length||busy||running())return;
    busy=true;updateCount();
    const added=[];
    let error;
    try{
      for(const file of incoming){
        add.textContent='담는 중 '+(added.length+1)+' / '+incoming.length;
        const {asset}=await vocalUpload(file);
        added.push({asset,name:file.name})
      }
    }catch(e){error=e}
    finally{
      busy=false;add.textContent='＋ 자료 추가';updateCount()
    }
    if(added.length)await replaceFiles(files.concat(added));
    if(error)toast(error.message,true)
  };
  for(const file of files){
    if(file.excerpt&&sourcesFor(d).some(s=>file.excerpt.startsWith(s.key+'/')))continue;
    const r=node(items,'div','','vocalFile'),meta=node(r,'div'),label=node(meta,'label');
    const check=node(label,'input');check.type='checkbox';check.checked=chosen.has(file.asset);
    node(label,'span',file.name||file.asset);
    check.onchange=()=>{if(check.checked)chosen.add(file.asset);else chosen.delete(file.asset);updateCount()};
    const split=node(meta,'label','','vocalSplit'),toggle=node(split,'input');
    toggle.type='checkbox';toggle.checked=separate.has(file.asset);toggle.dataset.file=file.asset;
    if(file.excerpt){split.hidden=true;separate.delete(file.asset)}
    node(split,'span','보컬 분리');
    toggle.onchange=()=>{if(toggle.checked)separate.add(file.asset);else separate.delete(file.asset)};
    const audio=player(r,'/assets/'+file.asset);
    audio.onloadedmetadata=()=>{if(Number.isFinite(audio.duration))durations.set(file.asset,audio.duration);updateCount()};
    button(r,'빼기',async()=>{
      if(confirm('이 가수의 학습 자료 목록에서 뺄까요? 이미 만든 모델은 유지돼요.')){
        await replaceFiles(files.filter(f=>f.asset!==file.asset))
      }
    },'mini')
  }
  function confirmTraining(){
    const assets=files.filter(f=>chosen.has(f.asset)).map(f=>f.asset);
    const stems=assets.filter(key=>separate.has(key));
    const p=modal(d.body.title+' · 목소리 학습');
    node(p,'strong',count.textContent+'　/　RVC v2 · 320단계');
    if(stems.length)node(p,'p',stems.length+'개 파일은 먼저 반주를 분리해요. 원본은 그대로 보관해요.');
    node(p,'p','선택한 보컬만 사용해 기본 가중치에서 새 모델을 학습해요. 이전 자료도 반영하려면 함께 선택하세요.');
    node(p,'p','이 PC에서 진행해요. 작업실 서버를 켜 두세요. 완료 후 미리 듣고 적용하기 전까지 현재 목소리와 곡은 유지돼요.','sub');
    ok(p,'학습 시작',async()=>{
      await api('/train-voice',{artist:d.id,rev:d.rev,assets,separate:stems});
      await reloadVoices()
    })
  }
  let previous='',lastSources='';
  const meters=new Map();
  function updateCounters(jobs){
    for(const job of jobs)meters.get(job.id)?.(job.progress)
  }
  function update(){
    const sourceState=JSON.stringify(sourcesFor(d),(k,v)=>k==='percent'?undefined:v);
    if(lastSources!==sourceState){
      lastSources=sourceState;renderSources(sources,d,files,chosen,updateCount)
    }
    for(const s of sourcesFor(d)){
      const meter=sources.querySelector('[data-progress="'+s.id+'"]');
      if(meter){
        const measured=s.stage==='separate'&&Number.isFinite(s.percent);
        meter.hidden=!measured;meter.previousElementSibling.hidden=measured;
        if(measured){meter.max=100;meter.value=s.percent}
        meter.parentElement.querySelector('.sourceInfo small:last-child').textContent=
          meter.getAttribute('aria-label')+(measured?' · 약 '+s.percent+'%':'')
      }
    }
    const jobs=artistJobs(d);
    updateCount();
    // Preserve keyboard focus and the live status while only the counters change.
    const signature=JSON.stringify(jobs,(key,value)=>
      (key==='step'||key==='file')&&Number.isFinite(value)?'count':value);
    if(signature===previous)return updateCounters(jobs);
    previous=signature;
    runs.replaceChildren();meters.clear();
    for(const job of jobs){
      const key='rvc-'+job.id,active=d.body.voice===key,info=job.progress||{};
      const wrap=node(runs,job===jobs[0]?'div':'details','','vocalJob');
      if(wrap.tagName==='DETAILS')node(wrap,'summary','v'+job.version+'　·　'+(active?'사용 중':job.status==='done'?'이전 학습':'학습 기록'));
      const line=row(wrap);
      const phase={queued:'대기 중',training:'준비 중',done:active?'현재 사용 중':'학습 완료',cancelled:'취소됨',interrupted:'서버 중단',failed:'학습 실패'};
      const steps={starting:'모델 준비 중',features:'보컬 분석 중',train:'목소리 학습 중',preview:'미리 듣기 생성 중',separating:'보컬 분리 중'};
      const status=job.status==='training'&&steps[info.phase]||phase[job.status];
      const measured=info.phase==='train'&&Number.isFinite(info.step)&&Number.isFinite(info.total)&&info.total>0;
      if(job.status==='training'&&!measured)pulse(line);
      node(line,'strong','v'+job.version+'　'+status).setAttribute('role','status');
      if(isTraining(job)){
        if(['features','separating'].includes(info.phase)&&info.files&&Number.isFinite(info.file)){
          const count=node(line,'span','','stageTime');
          meters.set(job.id,v=>{count.textContent=v.file+' / '+v.files})
        }
        button(line,'학습 취소',async()=>{
          if(!confirm('이번 학습을 취소할까요? 이전에 만든 목소리는 유지돼요.'))return;
          await api('/cancel-voice',{id:job.id});await reloadVoices()
        },'choice push');
        if(measured&&job.status==='training'){
          const progress=node(wrap,'progress');progress.max=info.total;
          progress.setAttribute('aria-label',status);
          const detail=row(wrap,'jobDetail');
          const count=node(detail,'span'),percent=node(detail,'strong','','stageTime');
          meters.set(job.id,v=>{
            progress.value=v.step;
            count.textContent='학습 단계 '+v.step+' / '+v.total;
            percent.textContent=Math.floor(100*progress.position)+'%'
          })
        }
      }else if(job.status==='done'){
        if(!active)button(line,'이 목소리 적용',async()=>{
          const entry={...d,body:{...d.body,voice:key}};
          await save(entry);artistView(entry);toast('새 곡부터 선택한 목소리를 사용해요.')
        },'primary push');
        const sample=player(wrap,'/voice-sample/'+key);
        sample.setAttribute('aria-label','v'+job.version+' 학습 결과 미리 듣기')
      }else node(wrap,'p',job.error||'자료를 다시 선택해서 학습을 시작할 수 있어요.','sub');
      const meta=node(wrap,'details');
      node(meta,'summary',job.inputs.names.length+'개 · 원음 '+job.inputs.seconds+'초'+(info.voiced?' · 유성 구간 '+info.voiced+'초':''));
      job.inputs.names.forEach((name,i)=>node(meta,'small',name+(job.inputs.separate?.includes(job.inputs.assets[i])?' · 보컬 분리':'')))
    }
    updateCounters(jobs)
  }
  currentTraining={box,update};update()
}
