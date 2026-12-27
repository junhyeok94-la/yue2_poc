'use strict';
const page=$('other');
function listView(kind){
  const artist=kind==='artist';
  navigate(kind,artist?'가수':'음반');
  const title=row(page);
  node(title,'h1',artist?'내 가수':'내 음반');
  const edit=artist?artistForm:albumForm;
  button(title,artist?'＋ 가수 등록':'＋ 새 음반',()=>edit(),'primary push');
  const list=node(page,'div','','library');
  for(const d of items(kind)){
    const b=d.body,r=node(list,'article','','libraryRow');
    if(artist){
      const av=node(r,'div',b.title.slice(0,1),'avatar');
      if(!b.voice)av.classList.add('plain')
    }else cover(r,b);
    const text=node(r,'div','','meta');
    node(text,'h2',b.title);
    if(artist){
      const latest=artistJobs(d)[0];
      const status=latest&&isTraining(latest)?'학습 진행 중':latest?.status==='done'&&b.voice!=='rvc-'+latest.id?'학습 결과 확인':
        hasVoice(b)?voiceLabel(b.voice):b.voice?'모델 파일 없음':'학습 전';
      node(text,'small',b.gender+'　·　'+status+'　·　자료 '+materialCount(b)+'개');
      const processing=sourcesFor(d).filter(sourceActive).length;
      if(processing)node(text,'small','원본 '+processing+'개 가져오는 중');
      node(text,'p',b.description,'sub')
    }else{
      node(text,'small',[b.artist,b.type,b.tracks.length+'곡',clock(b.tracks.reduce((n,k)=>n+refTake(k).output[version(k)].seconds,0)),b.stage].filter(Boolean).join('　·　'))
    }
    const actions=row(r);
    if(artist){
      if(hasVoice(b))button(actions,'새 곡 쓰기',()=>openSong(fresh(b.voice,b.title,d.id)),'accent');
      else button(actions,artistJobs(d).length?'학습 확인':'목소리 학습',()=>artistView(d),'accent')
    }
    button(actions,artist?'관리':'음반 열기',()=>artist?artistView(d):albumView(d),'choice')
  }
  if(!list.children.length)node(list,'p',artist?'첫 가수의 이름과 목소리 소개를 남겨보세요.':'기획 중인 음반도 만들 수 있어요. 채택한 곡은 나중에 담아도 돼요.','sub')
}
function artistForm(d){
  const p=modal(d?'프로필 편집':'가수 등록');
  const b=d?.body||{gender:'미지정',voice:'',materials:[]};
  const title=field(p,'이름',b.title),sex=select(p,'성별',{미지정:'미지정',여성:'여성',남성:'남성',기타:'기타'},b.gender);
  const options={'':'새 목소리 학습 · 등록 후 보컬 자료 담기'};
  for(const key of Object.keys(voiceModels))options[key]=voiceLabel(key);
  if(b.voice&&!hasVoice(b))options[b.voice]='현재 모델 · 파일 없음';
  const voice=select(p,'목소리',options,b.voice||'');
  const preview=node(p,'div');
  const update=()=>{
    const audio=preview.querySelector('audio');
    if(audio&&!audio.paused)audio.pause();
    preview.replaceChildren();
    const model=voiceModels[voice.value];
    if(model?.preview){
      node(preview,'small',model.artistId?'학습 결과 미리 듣기':'목소리 미리 듣기 · 비 오는 창가');
      player(preview,'/voice-sample/'+voice.value).setAttribute('aria-label',model.name+' 목소리 미리 듣기')
    }
    const hint=model?'선택한 모델의 음색으로 새 곡을 부릅니다. 기존 곡은 그대로예요.':
      voice.value?'사용 가능한 모델 파일을 확인해 주세요.':
      '이 가수의 보컬만 선택해서 전용 RVC 모델을 만들어요. 기존 목소리는 필요 없어요.';
    node(preview,'small',hint)
  };
  voice.onchange=update;update();
  $('editor').addEventListener('close',()=>{
    const audio=preview.querySelector('audio');
    if(audio&&!audio.paused)audio.pause()
  },{once:true});
  const about=field(p,'음색, 음역, 어울리는 장르',b.description,true);
  ok(p,'저장',async()=>{
    if(!title.value.trim()){toast('가수 이름을 입력해 주세요.');title.focus();return false}
    const entry={id:id(),kind:'artist',rev:0,...d,body:{...b,title:title.value.trim(),gender:sex.value,voice:voice.value,description:about.value}};
    await save(entry);artistView(entry)
  })
}
function materialCount(b){
  return (b.materials||[]).length+(b.voice==='seoyun-1'?Object.keys(clips).length:0)
}
function artistView(d){
  navigate('artist','가수 관리');
  const b=d.body;
  button(page,'← 내 가수',()=>listView('artist'),'accent');
  const h=row(page);node(h,'h1',b.title);button(h,'프로필 편집',()=>artistForm(d),'choice push');
  node(page,'p',(b.gender||'미지정')+'　·　'+(b.description||'소개 없음'),'sub');
  if(hasVoice(b)){
    const r=row(page,'thin');
    node(r,'strong','현재 목소리　'+voiceLabel(b.voice));
    button(r,'새 곡 쓰기',()=>openSong(fresh(b.voice,b.title,d.id)),'primary push');
    button(r,'다른 가수로 등록',()=>{
      const p=modal('현재 목소리로 다른 가수 등록'),name=field(p,'새 이름');
      node(p,'p','같은 학습 결과를 사용해요. 프로필과 추가 자료는 독립적으로 관리해요.','sub');
      ok(p,'등록',async()=>{
        const entry={id:id(),kind:'artist',rev:0,body:{...structuredClone(b),title:name.value.trim()}};
        await save(entry);artistView(entry)
      })
    })
  }else{
    const r=row(page,'thin');
    node(r,'span',b.voice?'모델 파일을 찾을 수 없어요.':'보컬 자료를 담고 이 가수의 첫 목소리를 만들어 보세요.');
    button(r,'모델 연결',()=>artistForm(d),'choice push')
  }
  trainingView(page,d);
  if(b.voice==='seoyun-1'){
    const details=node(page,'details');
    node(details,'summary','v1 학습에 사용한 18구간 · '+Object.values(clips).reduce((n,c)=>c.seconds+n,0).toFixed(2)+'초');
    for(const [key,c] of Object.entries(clips)){
      const line=row(details,'thin');node(line,'span',c.title);node(line,'small',c.seconds.toFixed(2)+'초');
      button(line,'보컬 듣기',()=>{
        const a=line.querySelector('audio')||player(line,'/clip/'+key);a.play()
      },'push choice')
    }
  }
  button(page,'가수 등록 삭제',async()=>{
    const count=items('song').filter(s=>s.body.artistId?s.body.artistId===d.id:b.voice&&matchesSinger(s.body,d)).length;
    if(confirm('이 가수의 곡 '+count+'개와 모델 파일은 유지돼요. 목록에서 등록을 삭제할까요?')){
      b.hidden=true;await save(d);listView('artist')
    }
  },'danger')
}
const colors=[['#143535','#42a690'],['#3c4077','#96bee6'],['#792c35','#ffbf87'],['#111d24','#738893']];
function cover(parent,b,large=false){
  const canvas=node(parent,'canvas','','art'+(large?' big':''));
  canvas.width=canvas.height=1600;
  const ctx=canvas.getContext('2d'),w=1600;
  const grad=ctx.createLinearGradient(0,0,w,w);
  colors[b.theme||0].forEach((v,i)=>grad.addColorStop(i,v));
  ctx.fillStyle=grad;ctx.fillRect(0,0,w,w);
  ctx.lineWidth=3;ctx.strokeStyle='#ffffff63';
  for(let i=0;i<48;i++){
    ctx.beginPath();ctx.ellipse(1070,710,190+i*19,100+i*14,.65+i*.008,0,Math.PI*2);ctx.stroke()
  }
  function type(){
    if(b.noText)return;
    ctx.shadowColor='#0008';ctx.shadowBlur=14;ctx.fillStyle='white';
    ctx.font='bold 146px "Malgun Gothic",sans-serif';ctx.fillText(b.title,102,1340,1390);
    ctx.font='54px "Malgun Gothic",sans-serif';ctx.fillText(b.artist||'',115,1460,1380)
  }
  if(b.cover){
    const img=new Image();img.src='/assets/'+b.cover;
    canvas.ready=img.decode().then(()=>{
      const scale=w/Math.min(img.width,img.height)*(b.zoom||1);
      const x=img.width*scale,y=img.height*scale;
      ctx.drawImage(img,(w-x)*(b.x??.5),(w-y)*(b.y??.5),x,y);type()
    }).catch(()=>{canvas.failed=true;type()})
  }else type();
  return canvas
}
function albumForm(d,track){
  const p=modal(d?'음반 편집':'새 음반');
  const b=d?structuredClone(d.body):{title:'',artist:'',type:'정규 앨범',intro:'',tracks:[],lead:'',settings:{},stage:'제작 중',level:-16,history:[]};
  const box=node(p,'div');
  const name=field(p,'음반 제목',b.title),artist=field(p,'아티스트 표기',b.artist);
  const refresh=()=>{b.title=name.value;b.artist=artist.value;box.replaceChildren();cover(box,b,true)};
  name.oninput=artist.oninput=refresh;
  const r=row(p);
  colors.forEach(([c,t],i)=>{
    const chip=button(r,'',()=>{b.theme=i;b.cover='';refresh()},'chip');
    chip.style.background='linear-gradient(135deg,'+c+','+t+')';chip.ariaLabel='커버 '+(i+1)
  });
  const add=node(r,'input');add.type='file';add.accept='image/jpeg,image/png,image/webp';add.hidden=true;
  button(r,'사진 선택',()=>add.click(),'choice');
  add.onchange=async()=>{
    if(!add.files[0])return;
    const reply=await api('/upload',add.files[0]);b.cover=reply.asset;refresh()
  };
  const check=node(p,'label','제목과 이름 숨기기 ','check');const flag=node(check,'input');flag.type='checkbox';flag.checked=!!b.noText;
  flag.onchange=()=>{b.noText=flag.checked;refresh()};
  for(const [key,label] of [['zoom','확대'],['x','좌우'],['y','상하']]){
    const range=field(p,label);range.type='range';range.min=key==='zoom'?1:0;range.max=key==='zoom'?3:1;range.step=.01;
    range.value=b[key]??(key==='zoom'?1:.5);range.oninput=()=>{b[key]=Number(range.value);refresh()}
  }
  refresh();
  const type=select(p,'유형',{'정규 앨범':'정규 앨범','EP':'EP','싱글':'싱글','컴필레이션':'컴필레이션'},b.type);
  const intro=field(p,'소개와 프로듀싱 방향',b.intro,true);
  ok(p,'저장',async()=>{
    b.title=name.value.trim();b.artist=artist.value;b.type=type.value;b.intro=intro.value;
    if(track)b.tracks.push(track);
    const entry={id:id(),kind:'album',rev:0,...d,body:b};
    if(d)recheck(b);
    await save(entry);albumView(entry)
  })
}
function recheck(b){
  if(['발매 예정','발매 완료'].includes(b.stage))b.stage='변경 검토';
  delete b.exportKey
}
async function albumSave(d){
  recheck(d.body);await save(d);albumView(d)
}
function addToRecord(ref){
  const p=modal('채택본을 담을 음반');
  button(p,'＋ 새 음반',()=>albumForm(null,ref),'choice');
  for(const d of items('album')){
    const has=d.body.tracks.includes(ref);
    button(p,d.body.title+(has?' · 이미 수록됨':''),async()=>{
      d.body.tracks.push(ref);await albumSave(d);$('editor').close()
    },'list').disabled=has
  }
}
function chooseMusic(d){
  const p=modal('채택한 녹음에서 추가');
  const songs=items('song').filter(x=>x.body.chosen&&!d.body.tracks.includes(x.body.chosen));
  if(!songs.length)node(p,'p','작업실에서 테이크를 채택하면 여기에 나타나요.');
  for(const s of songs)button(p,caption(s.body),async()=>{
    d.body.tracks.push(s.body.chosen);await albumSave(d);$('editor').close()
  },'list')
}
function credit(ref){
  const t=refTake(ref);
  if(version(ref)==='mix'&&t.output.mix.ensemble)
    return t.output.mix.ensemble.singers.map(s=>s.name+' ('+s.role+' v'+s.version+')').join(' · ');
  const b=docs.find(d=>d.id===t.song).body;
  return version(ref)==='mix'?voiceName(b)+' '+voiceVersion(b.voice):'원곡 · 가수 미지정'
}
function trackForm(d,ref){
  const b=d.body,current=b.settings[ref]||{},t=refTake(ref);
  const p=modal('가사집과 크레딧');
  const title=field(p,'수록명',current.title||t.input.title),who=field(p,'참여자와 역할',current.credit??credit(ref));
  const lyrics=field(p,'실제 가창과 대조할 가사',current.lyrics??t.input.lyrics,true);lyrics.rows=8;
  player(p,'/audio/'+ref);
  const trim=field(p,'목표 음량 보정 (−12 ~ +12 dB)',current.trim||0);trim.type='number';trim.step=.5;
  ok(p,'저장',async()=>{
    if(Math.abs(Number(trim.value))>12)throw Error('보정값을 확인해 주세요.');
    b.settings[ref]={title:title.value,credit:who.value,lyrics:lyrics.value,trim:Number(trim.value)};
    await albumSave(d)
  })
}
function release(d){
  const b=d.body,p=modal('발매 관리');
  const stage=select(p,'상태',{'제작 중':'제작 중','발매 준비':'발매 준비','발매 예정':'발매 예정','발매 완료':'발매 완료','변경 검토':'변경 검토'},b.stage);
  const date=field(p,'발매일',b.date);date.type='date';const outlet=field(p,'발매처',b.outlet);
  const checks=['최종 음원 확인','참여자와 가사 확인','자료 사용 범위 확인'].map(text=>{
    const n=node(node(p,'label',text,'check'),'input');n.type='checkbox';return n
  });
  node(p,'p','개인 발매 기록이에요. 외부 유통사로 전송하지 않아요.','sub');
  for(const x of [...b.history].reverse()){
    const q=node(p,'details');node(q,'summary',x.time+' · '+x.stage);
    node(q,'p',[x.date,x.outlet,...x.titles].join('\n'),'pre');
    if(x.exportKey)zipLink(q,x.exportKey)
  }
  ok(p,'상태 기록',async()=>{
    if(['발매 예정','발매 완료'].includes(stage.value)&&(!b.exportKey||!date.value||!outlet.value.trim()||!checks.every(n=>n.checked)))
      throw Error('마스터를 출력한 뒤 발매일, 발매처와 검수 항목을 확인해 주세요.');
    Object.assign(b,{stage:stage.value,date:date.value,outlet:outlet.value});
    b.history.push({time:new Date().toLocaleString(),stage:b.stage,date:b.date,outlet:b.outlet,
      titles:b.tracks.map(k=>b.settings[k]?.title||refTake(k).input.title),checks:checks.map(n=>n.checked),
      tracks:[...b.tracks],exportKey:b.exportKey});
    await save(d);albumView(d)
  })
}
function zipLink(q,key){
  const a=node(q,'a','음반 ZIP ↓','choice');a.href='/exports/'+key+'/album.zip';a.download='album.zip'
}
async function masterAlbum(d,canvas){
  const b=d.body,p=modal('마스터링과 출력');
  const target=select(p,'목표 음량',{'-14':'−14 LUFS','-16':'−16 LUFS','-18':'−18 LUFS'},String(b.level));
  node(p,'p','곡별 게인을 조정하고 피크 여유를 확보해요. 원본은 유지하며 44.1 kHz 24비트 WAV, 커버, 가사집, 제작 정보를 새 폴더에 저장해요.');
  const state=node(p,'p','','accent');state.setAttribute('role','status');
  const run=ok(p,'마스터 출력',async()=>{
    state.textContent='음량과 피크를 분석하고 있어요…';
    state.classList.add('row');pulse(state);
    try{
      await canvas.ready;
      if(canvas.failed)throw Error('커버 사진을 확인해 주세요.');
      const coverFile=await new Promise(resolve=>canvas.toBlob(resolve,'image/png'));
      const {asset}=await api('/upload',coverFile);
      b.level=Number(target.value);
      for(const ref of b.tracks)b.settings[ref]={credit:credit(ref),...b.settings[ref]};
      recheck(b);await save(d);
      const revision=d.rev;
      const out=await api('/export',{id:d.id,rev:revision,cover:asset});
      if(d.rev!==revision)throw Error('작업 중 음반이 바뀌었어요. 다시 출력해 주세요.');
      b.exportKey=out.key;await save(d);
      if(screen==='album'&&p.isConnected)albumView(d);
      state.textContent='출력 완료';run.hidden=true;zipLink(p,out.key);
      for(const t of out.tracks)node(p,'p',t.title+' · '+t.master.measuredLUFS+' LUFS · '+t.master.peakDBTP+' dBTP','sub');
      return false
    }catch(e){state.textContent='출력하지 못했어요.';throw e}
  })
}
function albumView(d){
  navigate('album','음반 제작');
  const b=d.body;
  button(page,'← 내 음반',()=>listView('album'),'accent');
  const head=row(page,'albumHead'),canvas=cover(head,b,true),meta=node(head,'div','','meta');
  node(meta,'small',b.type+'　·　'+b.stage);
  node(meta,'h1',b.title);node(meta,'p',b.artist);node(meta,'p',b.intro,'pre sub');
  const tools=row(meta);button(tools,'정보와 커버',()=>albumForm(d),'choice');button(tools,'발매 관리',()=>release(d),'choice');
  const h=row(page,'thin');node(h,'h2','수록곡　'+b.tracks.length);button(h,'＋ 곡 추가',()=>chooseMusic(d),'push choice');
  b.tracks.forEach((ref,i)=>{
    const n=node(page,'article','','thin'),r=row(n),t=refTake(ref),info=b.settings[ref]||{};
    const lead=button(r,b.lead===ref?'★':'☆',()=>{b.lead=b.lead===ref?'':ref;return albumSave(d)},'accent');
    lead.ariaLabel=(i+1)+'번 타이틀곡 지정';
    node(r,'strong',(i+1)+'. '+(info.title||t.input.title));
    node(r,'small',info.credit??credit(ref));node(r,'small',clock(t.output[version(ref)].seconds),'push');
    const a=player(n,'/audio/'+ref);
    a.onended=()=>{const next=all('#other article audio')[i+1];if(next)next.play()};
    const controls=row(n);
    if(b.exportKey)button(controls,'마스터 듣기',e=>{
      const time=a.currentTime;
      a.src=a.src.includes('/exports/')?'/audio/'+ref:'/exports/'+b.exportKey+'/'+String(i+1).padStart(2,'0')+'.wav';
      e.currentTarget.textContent=a.src.includes('/exports/')?'원본 듣기':'마스터 듣기';a.currentTime=time;a.play()
    },'accent');
    button(controls,'가사와 크레딧',()=>trackForm(d,ref),'choice');
    for(const step of [-1,1])button(controls,step<0?'↑':'↓',()=>{
      b.tracks.splice(i,1);b.tracks.splice(i+step,0,ref);return albumSave(d)
    }).disabled=!b.tracks[i+step];
    button(controls,'빼기',async()=>{
      if(!confirm('수록 목록에서 뺄까요? 원곡은 유지돼요.'))return;
      b.tracks.splice(i,1);if(b.lead===ref)b.lead='';delete b.settings[ref];await albumSave(d)
    },'push')
  });
  const end=row(page,'end');
  if(b.exportKey)zipLink(end,b.exportKey);
  button(end,'마스터링과 출력',()=>masterAlbum(d,canvas),'primary').disabled=!b.tracks.length
}
$('artistTab').onclick=()=>listView('artist');
$('albumTab').onclick=()=>listView('album');
init();
