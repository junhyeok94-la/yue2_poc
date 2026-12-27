'use strict';
// Profile, voice version and project casting have separate lifetimes in this preview.
const clipRoot='../../outputs/voice-test/casting/';
const sources=clips.map(([name,id,a,b,offset],i)=>({
  id:i,name,range:a.toFixed(2)+' – '+b.toFixed(2)+'초',start:offset,duration:b-a,
  url:clipRoot+id.split('_')[0]+'/'+id+'.wav'
}));
const artists=[{
  id:1,name:'서윤',gender:'여성',bio:'담담한 저음과 가벼운 숨소리. 비 오는 창가에서 시작한 목소리.',
  reference:clipRoot+'reference.wav',selected:new Set(sources),current:1,
  versions:[{number:1,origin:'비 오는 창가 · 기존 학습본',samples:[...sources]}]
}];
const albums=[];
let nextArtist=2, nextSource=sources.length, preferred=1;
function voiceOf(a){
  return a?.current?{id:a.id,name:a.name,version:a.current}:null
}
function defaultArtist(){return voiceOf(artists.find(a=>a.id===preferred))}
function inUse(){return !!song.guests?.length||song.messages.length>0||song.lines.length>0||song.notes.length>0||!!song.mood}
function updateSinger(){
  const who=song.artist;
  $('artistName').textContent=who?.name||'가수 미지정';
  $('singer').title=who?who.name+' · v'+who.version:'가수 선택';
  text.setAttribute('aria-label',who?who.name+'에게 말하기':'곡 아이디어 입력');
  chat.setAttribute('aria-label',who?who.name+'과의 대화':'작업실 대화');
  titles.talk=who?who.name+'에게 아이디어를 들려주세요':'곡의 아이디어를 들려주세요';
  if(song.input==='talk')text.placeholder=titles.talk;
  const menu=$('singerMenu');
  menu.replaceChildren();
  note(menu,who?who.name+' · v'+who.version+' 고정':'이 곡의 가수','menuHeading');
  const options=node(menu,'div','options');
  for(const a of artists.filter(a=>a.current)){
    const selected=who?.id===a.id&&who.version===a.current;
    const b=action(options,a.name+' · v'+a.current,()=>chooseArtist(a),selected?'selected':'');
    b.setAttribute('aria-pressed',String(selected))
  }
  action(options,'가수 미지정',()=>chooseArtist(null),who?'':'selected');
  action(menu,'참여 가수와 파트',studioCast,'manage','wave');
  action(menu,'내 가수 관리',()=>view(1),'manage','micStand')
}
function chooseArtist(a){
  closeMenus();
  const choice=voiceOf(a);
  if(song.artist?.id===choice?.id&&song.artist?.version===choice?.version)return;
  const apply=()=>{
    preferred=a?.id??null;
    song.artist=choice;updateSinger();$('summary').hidden=true;text.focus()
  };
  if(!inUse()){apply();return}
  ask('다른 가수로 이어쓰기','현재 곡과 목소리는 그대로 두고 가사, 곡 노트와 입력 중인 글을 복사해요. 새 대화는 '+(choice?.name||'가수 미지정')+'으로 시작해요.','새 곡으로 복사',()=>{
    const next=blank(choice);
    Object.assign(next,{title:song.title+' · '+(choice?.name||'원곡'),guests:(song.guests||[]).filter(g=>g.id!==choice?.id),lines:song.lines.map(l=>({t:l.t,notes:[...l.notes],voices:(l.voices||[]).map(id=>id===choice?.id?0:id)})),notes:[...song.notes],mood:song.mood,text:song.text});
    if(!drafts.includes(song))remember(song,song.title);
    preferred=a?.id??null;
    remember(next,next.title);loadDraft(next);toggleNotes(true)
  })
}
function startWith(a){
  preferred=a.id;
  loadDraft(blank(voiceOf(a)))
}

// DOM builders keep names, filenames and notes as plain text.
function node(parent,tag,cls='',value=''){
  const n=document.createElement(tag);n.className=cls;n.textContent=value;parent.append(n);return n
}
function note(parent,value,cls='hint'){return node(parent,'p',cls,value)}
function action(parent,label,fn,cls='',glyph=''){
  const b=node(parent,'button',cls,label);b.type='button';b.onclick=fn;
  if(glyph)b.prepend(icon(glyph));return b
}
function closeEditor(){
  const dialog=$('editor');
  dialog.querySelectorAll('audio').forEach(el=>el.pause());dialog.close()
}
function openEditor(title,wide=false){
  const dialog=$('editor');dialog.replaceChildren();dialog.classList.toggle('wide',wide);
  const head=node(dialog,'div','row dialogHead');
  node(head,'h2','',title).id='editorTitle';
  action(head,'',closeEditor,'icon push','close').setAttribute('aria-label','닫기');
  if(!dialog.open)dialog.showModal();
  const content=node(dialog,'div','dialogBody');dialog.scrollTop=0;return content
}
function ask(title,detail,label,fn,danger=false){
  const body=openEditor(title);note(body,detail);
  const row=node(body,'div','row buttons');
  const cancel=action(row,'취소',closeEditor,'push');
  action(row,label,()=>{closeEditor();fn()},danger?'danger fill':'primary');
  cancel.focus()
}
function field(parent,label,value,tag='input'){
  const block=node(parent,'label','field',label), el=node(block,tag);
  el.maxLength=tag==='textarea'?280:32;el.value=value;return el
}
function formEditor(title,original,collection,saveLabel,save,details){
  const body=openEditor(title,collection===albums);
  const f=node(body,'form');
  const name=field(f,collection===artists?'가수 이름':'음반 제목',original?.name||'');
  name.required=true;name.autocomplete='off';name.id='profileName';
  const extra=details?.(f,name);
  const error=note(f,'','problem');error.setAttribute('role','alert');
  const row=node(f,'div','row buttons');
  action(row,'취소',closeEditor,'push');
  node(row,'button','primary',saveLabel).type='submit';
  f.onsubmit=e=>{
    e.preventDefault();if(f.querySelector('button[type=submit]').disabled)return;
    const title=name.value.trim();
    if(!title||collection.some(a=>a!==original&&a.name.toLocaleLowerCase()===title.toLocaleLowerCase())){
      error.textContent=title?'이미 사용 중인 이름이에요. 다른 이름을 써주세요.':'이름을 입력하세요.';
      name.focus();return
    }
    const props={name:title,...extra?.()};closeEditor();save(props)
  };
  name.focus()
}
function page(id){
  stopMonitor();pauseAll();const root=$(id);root.replaceChildren();root.scrollTop=0;return root
}
function heading(root,title,caption,label,fn){
  const h=node(root,'div','collectionHead');
  const cell=node(h,'div');node(cell,'h1','',title);note(cell,caption);
  action(h,label,fn,'primary','plus')
}
function portrait(parent,a){
  const img=node(parent,'div','portrait',Array.from(a.name)[0]);
  img.dataset.tint=(a.id-1)%4;img.setAttribute('aria-hidden','true')
}
function stamp(parent,label,dim=false){return node(parent,'span','stamp'+(dim?' dim':''),label)}
function timeLabel(seconds){
  const n=Math.round(seconds);return Math.floor(n/60)+':'+String(n%60).padStart(2,'0')
}
function lengthOf(list){return list.reduce((sum,item)=>sum+item.duration,0)}
function indicator(a){return a.current?'v'+a.current+(a.versions[a.current-1].demo?' · 시안':' · 학습 완료'):'학습 전'}
function artistList(){
  const root=page('artists');
  heading(root,'내 가수','가수를 선택해 새 곡을 쓰거나 목소리를 관리하세요.','가수 만들기',()=>artistForm());
  const list=node(root,'div','catalog');
  for(const a of artists){
    const row=node(list,'div','profile');
    const open=action(row,'',()=>artistDetail(a),'profileOpen');
    portrait(open,a);
    const meta=node(open,'span','metadata');
    const title=node(meta,'span','itemName',a.name);stamp(title,indicator(a),!a.current);
    node(meta,'span','bio',a.bio||'가수 설명을 추가해 보세요.');
    node(meta,'small','',a.gender+'　·　학습 자료 '+a.selected.size+'개');
    const buttons=node(row,'div','row');
    action(buttons,'관리',()=>artistDetail(a),'choice');
    if(a.current)action(buttons,'새 곡 쓰기',()=>startWith(a),'tinted','pen');
    else action(buttons,'자료 담기',()=>artistDetail(a,'data'),'tinted','plus')
  }
  if(!artists.length)note(root,'등록된 가수가 없어요. 이름만으로 첫 가수를 만들 수 있어요.','bare');
  note(root,'시안에서 만든 가수와 학습 이력은 이 탭에서만 유지됩니다.','footnote')
}
function artistForm(a=null,source=null,version=null){
  const copy=!!version;
  formEditor(a?'프로필 편집':copy?'다른 가수로 등록':'가수 만들기',a,artists,a?'변경 저장':copy?'새 가수 등록':'가수 만들기',props=>{
    if(a){
      Object.assign(a,props);
      for(const d of new Set([...drafts,song]))if(d.artist?.id===a.id)d.artist.name=a.name;
      updateSinger();$('summary').hidden=true;
      artistDetail(a);return
    }
    const created={...props,id:nextArtist++,reference:copy?source.reference:null,
      selected:new Set(version?.samples||[]),current:copy?1:0,
      versions:copy?[{...version,number:1,origin:source.name+' v'+version.number+'에서 분리',samples:[...version.samples]}]:[]};
    artists.push(created);
    updateSinger();artistDetail(created,copy?'versions':'data')
  },form=>{
    if(copy)note(form,source.name+' v'+version.number+'과 같은 목소리로 출발해요. 학습 자료 선택과 이후 업데이트는 따로 관리됩니다.');
    const gender=field(form,'성별','','select');
    for(const option of ['미지정','여성','남성','논바이너리','기타'])node(gender,'option','',option);
    gender.value=a?.gender||source?.gender||'미지정';
    const bio=field(form,'가수 설명',a?.bio||source?.bio||'','textarea');
    bio.placeholder='목소리의 질감, 잘 어울리는 장르나 창법을 적어주세요.';
    note(form,'성별과 설명은 프로필 정보예요. 실제 음색은 학습 자료에 따라 달라져요.');
    return ()=>({gender:gender.value,bio:bio.value.trim()})
  })
}
function deleteArtist(a){
  const used=new Set([...drafts,song].filter(d=>d.artist?.id===a.id&&inDraft(d))).size;
  ask(a.name+' 등록 삭제', '내 가수와 새 곡 선택 목록에서 제외합니다. 진행 중인 곡 '+used+'개의 가수 기록, 음반과 원본 파일은 유지돼요. 실제 모델 파일은 지우지 않아요.','등록 삭제',()=>{
    artists.splice(artists.indexOf(a),1);
    if(preferred===a.id)preferred=null;
    if(song.artist?.id===a.id&&!inDraft(song))song.artist=null;
    updateSinger();artistList()
  },true)
}
function inDraft(d){return !!d.guests?.length||drafts.includes(d)||d.messages.length||d.text.trim()||d.lines.length}
function artistDetail(a,tab='profile'){
  const root=page('artists');
  action(root,'내 가수',artistList,'goBack','back');
  const row=node(root,'div','detailHead');
  portrait(row,a);
  const meta=node(row,'div','metadata');
  const title=node(meta,'h1','itemName',a.name);stamp(title,indicator(a),!a.current);
  node(meta,'small','',a.gender+'　·　'+a.versions.length+'개 버전');
  if(a.current)action(row,'이 가수로 새 곡 쓰기',()=>startWith(a),'primary push','pen');
  const tabs=node(root,'div','subtabs');
  for(const [key,label] of [['profile','프로필'],['data','학습 자료'],['versions','목소리 버전']]){
    const b=action(tabs,label,()=>artistDetail(a,key),key===tab?'selected':'');
    b.setAttribute('aria-pressed',String(key===tab))
  }
  if(tab==='data'){sampleList(a,root);return}
  if(tab==='versions'){versions(a,root);return}
  const summary=node(root,'div','split');
  const left=node(summary,'div');
  node(left,'h2','','가수 설명');note(left,a.bio||'등록된 설명이 없어요.','description');
  action(left,'프로필 편집',()=>artistForm(a),'choice','pen');
  const right=node(summary,'div','paper');
  node(right,'h2','','학습 자료');
  note(right,a.selected.size+'개 구간 · '+lengthOf([...a.selected]).toFixed(2)+'초');
  action(right,'보컬 선별 및 학습',()=>artistDetail(a,'data'),'tinted');
  if(a.current){
    node(left,'h3','subtitle','현재 목소리');
    note(left,'v'+a.current+' · '+a.versions[a.current-1].origin);
    action(left,'다른 가수로 등록',()=>artistForm(null,a,a.versions[a.current-1]),'choice','copy')
  }
  const danger=node(root,'div','row dangerRow');
  note(danger,'이미 작업한 곡과 녹음은 유지됩니다.');
  action(danger,'가수 등록 삭제',()=>deleteArtist(a),'danger push')
}
function sampleList(a,root){
  const head=node(root,'div','collectionHead compact');
  const info=node(head,'div');
  const count=node(info,'h2');count.id='count';
  note(info,'선택한 구간만 이번 학습에 사용해요.');
  const train=action(head,a.current?'추가 학습 미리보기':'첫 학습 미리보기',()=>training(a),'primary');
  const toolbar=node(root,'div','row pickTools');
  const file=node(toolbar,'input');file.type='file';file.hidden=true;file.multiple=true;file.accept='audio/*';
  const upload=action(toolbar,'오디오 추가',()=>file.click(),'choice','plus');
  const toggle=action(toolbar,'',()=>{a.selected=a.selected.size===available.length?new Set():new Set(available);render()},'choice');
  if(a.reference)action(toolbar,'기준 듣기 · 비 오는 창가',()=>play({url:a.reference,start:0,duration:16.65,name:'비 오는 창가'}),'accent push','wave');
  const status=note(root,'','hint');status.setAttribute('role','status');
  const player=node(root,'audio');player.id='voice';player.controls=true;player.hidden=true;
  const list=node(root,'div','samples');list.id='clips';
  // New recordings are private to this profile unless copied with a trained version.
  const available=[...new Set([...(a.uploads||[]),...[...a.selected].filter(s=>s.local),...sources])];
  a.uploads=available.filter(s=>s.local);
  function play(item){
    player.hidden=false;status.textContent=item.name+' · '+item.duration.toFixed(2)+'초';
    player.src=item.url;player.currentTime=item.start;
    player.ontimeupdate=()=>{if(player.currentTime>=item.start+item.duration)player.pause()};
    player.play().catch(e=>{if(e.name!=='AbortError')status.textContent='녹음을 열 수 없어요.'})
  }
  function update(){
    count.textContent=a.selected.size+'개 선택 · '+lengthOf([...a.selected]).toFixed(2)+'초';
    toggle.textContent=a.selected.size===available.length?'전체 해제':'전체 선택';
    train.disabled=!a.selected.size||upload.disabled
  }
  function render(){
    list.replaceChildren();
    for(const item of available){
      const row=node(list,'div','sampleRow');
      const check=node(row,'input');check.type='checkbox';check.checked=a.selected.has(item);
      check.setAttribute('aria-label',item.name+' '+item.range+' 선택');
      check.onchange=()=>{if(check.checked)a.selected.add(item);else a.selected.delete(item);update()};
      const b=action(row,item.name,()=>play(item),'','wave');b.title=item.name+' 재생';
      node(row,'small','',item.range)
    }
    update()
  }
  file.onchange=async()=>{
    const files=[...file.files];file.value='';
    if(!files.length)return;
    upload.disabled=true;update();status.textContent='오디오 길이를 확인하고 있어요.';
    let accepted=0;
    for(const file of files){
      const url=URL.createObjectURL(file);
      const duration=await audioDuration(url);
      if(!Number.isFinite(duration)||duration<=0){URL.revokeObjectURL(url);continue}
      const item={local:true,url,duration,name:file.name,start:0,range:'전체 · '+timeLabel(duration),id:nextSource++};
      available.unshift(item);a.uploads.unshift(item);a.selected.add(item);accepted++
    }
    upload.disabled=false;
    status.textContent=accepted+'개 추가'+(files.length!==accepted?' · 읽지 못한 오디오 '+(files.length-accepted)+'개':'');
    if(list.isConnected){render();list.scrollTop=0}
  };
  render();
  note(root,'목록에는 기존 프로젝트의 보컬 구간도 표시돼요. 추가한 파일은 로컬에서만 재생하며 외부로 보내지 않습니다.','footnote')
}
function audioDuration(url){
  return new Promise(resolve=>{
    const audio=new Audio();
    const finish=n=>{clearTimeout(timer);audio.onloadedmetadata=audio.onerror=null;audio.removeAttribute('src');resolve(n)};
    const timer=setTimeout(()=>finish(0),12000);
    audio.preload='metadata';audio.onloadedmetadata=()=>finish(audio.duration);
    audio.onerror=()=>finish(0);audio.src=url
  })
}
function training(a){
  const samples=[...a.selected];
  if(!samples.length)return;
  const current=a.current;
  const body=openEditor('학습 미리보기');
  node(body,'h3','subtitle',a.name+(current?' · v'+current+'에서 이어서 학습':' · 첫 학습'));
  note(body,samples.length+'개 구간 · '+lengthOf(samples).toFixed(2)+'초','description');
  note(body,'선택한 자료를 이번 버전의 목록으로 고정해요. 시안에서는 GPU 학습과 새 음성 생성을 실행하지 않습니다.');
  const row=node(body,'div','row buttons');
  action(row,'취소',closeEditor,'push');
  action(row,'학습 완료 과정 보기',()=>{
    closeEditor();
    const version={number:a.versions.length+1,demo:true,origin:current?'v'+current+'에서 추가 학습':'첫 학습',samples};
    a.versions.push(version);
    artistDetail(a,'versions');
    const result=openEditor('학습 결과 · 시뮬레이션');
    note(result,a.name+' v'+version.number+'을 후보로 저장했어요. 기존 곡의 목소리는 바뀌지 않아요.');
    action(result,current?'이 가수 업데이트':'이 가수로 확정',()=>{closeEditor();activate(a,version)},'primary full');
    action(result,'다른 가수로 등록',()=>artistForm(null,a,version),'choice full');
    action(result,'후보로 보관',closeEditor,'full')
  },'primary')
}
function activate(a,version){
  a.current=version.number;
  if(preferred===a.id&&!inDraft(song))song.artist=voiceOf(a);
  updateSinger();artistDetail(a,'versions')
}
function versions(a,root){
  const head=node(root,'div','collectionHead compact');
  note(head,'새 곡은 기본 버전으로 시작해요. 작업 중인 곡의 목소리는 그대로예요.');
  action(head,'학습 자료 관리',()=>artistDetail(a,'data'),'choice');
  if(!a.versions.length)note(root,'아직 목소리 버전이 없어요. 학습 자료를 먼저 담아주세요.','bare');
  for(const v of [...a.versions].reverse()){
    const card=node(root,'div','version');
    const info=node(card,'div','metadata');
    const title=node(info,'div','itemName','v'+v.number);
    stamp(title,v.number===a.current?'기본 버전':'보관',v.number!==a.current);
    if(v.demo)stamp(title,'시뮬레이션',true);
    note(info,v.origin+' · '+v.samples.length+'개 · '+lengthOf(v.samples).toFixed(2)+'초');
    const btns=node(card,'div','row');
    if(v.number!==a.current)action(btns,'기본으로 설정',()=>activate(a,v),'tinted');
    action(btns,'다른 가수로 등록',()=>artistForm(null,a,v),'choice','copy');
    const details=node(info,'details');node(details,'summary','','학습 내역');
    for(const s of v.samples)node(details,'p','hint',s.name+'　'+s.range)
  }
}
// Album tracks refer to individual takes, independent of the current choice.
// Album art stays local. A saved photo is shared by the detail view and shelf.
const designs=['저녁 바다','푸른 파동','귤빛 궤도','라일락'];
function photoBounds(photo){
  const w=Math.max(1,photo.aspect)*photo.zoom,h=Math.max(1,1/photo.aspect)*photo.zoom;
  return {w,h,left:(1-w)*photo.x,top:(1-h)*photo.y}
}
function positionPhoto(img,photo){
  const {w,h,left,top}=photoBounds(photo);
  Object.assign(img.style,{width:w*100+'%',height:h*100+'%',left:left*100+'%',top:top*100+'%'})
}
function jacket(parent,album){
  const frame=node(parent,'span','jacket');
  frame.setAttribute('aria-hidden','true');
  const {photo,style,caption}=album.cover;
  if(photo){
    const img=node(frame,'img');img.alt='';img.draggable=false;img.src=photo.url;
    positionPhoto(img,photo)
  }else frame.dataset.art=style;
  if(caption){
    const label=node(frame,'span','imprint');
    const title=node(label,'span','',album.name||'음반 제목');
    if(album.name.length>14)title.className='longTitle';
    if(album.credit)node(label,'span','byline',album.credit)
  }
  return frame
}
function coverEditor(form,album,name,credit){
  const panel=node(form,'div','artEditor');
  const draft={style:albums.length%designs.length,caption:true,...album?.cover};
  const saved=draft.photo?.url;
  if(saved)draft.photo={...draft.photo};
  const stage=node(panel,'div','artStage');
  const tools=node(panel,'div','cropTools');
  const zoom=node(tools,'input');zoom.type='range';zoom.min=1;zoom.max=3;zoom.step=.01;
  zoom.setAttribute('aria-label','커버 확대');
  action(tools,'위치 초기화',()=>{Object.assign(draft.photo,{zoom:1,x:.5,y:.5});paint()},'accent');
  const help=note(panel,'드래그하거나 방향키로 위치를 맞추세요.','cropHint');
  const choices=node(panel,'div','artChoices');
  const styles=designs.map((label,i)=>{
    const b=action(choices,'',()=>{discard();draft.caption=true;draft.style=i;paint()},'swatch');
    b.title=label;b.setAttribute('aria-label',label+' 커버');
    jacket(b,{cover:{style:i}});return b
  });
  const input=node(panel,'input');input.type='file';input.accept='image/jpeg,image/png,image/webp';input.hidden=true;
  const upload=action(panel,'',()=>input.click(),'choice uploadArt');
  const remove=action(panel,'사진 제거',()=>{discard();draft.caption=true;paint()},'accent removeArt');
  const caption=node(panel,'label','captionToggle');
  const show=node(caption,'input');show.type='checkbox';
  node(caption,'span','','제목과 아티스트명 표시');
  const msg=note(panel,'','problem');msg.setAttribute('role','alert');
  let pending=null,drag;
  function discard(){
    if(draft.photo&&draft.photo.url!==saved)URL.revokeObjectURL(draft.photo.url);
    draft.photo=null;msg.textContent=''
  }
  function paint(){
    const photo=draft.photo;
    stage.replaceChildren();drag=null;
    jacket(stage,{name:name.value.trim(),credit:credit.value.trim(),cover:draft});
    stage.tabIndex=photo?0:-1;
    stage.classList.toggle('movable',!!photo);
    stage.setAttribute('aria-label',photo?'커버 위치 조절 · 방향키로 이동':'커버 미리보기');
    tools.hidden=help.hidden=remove.hidden=!photo;
    zoom.value=photo?.zoom||1;
    show.checked=draft.caption;
    upload.textContent=photo?'사진 교체':'사진 불러오기';
    upload.prepend(icon('plus'));
    styles.forEach((b,i)=>b.setAttribute('aria-pressed',String(!photo&&i===draft.style)))
  }
  const clamp=n=>Math.min(1,Math.max(0,n));
  function pan(x,y,dx,dy){
    const p=draft.photo,{w,h}=photoBounds(p);
    if(w>1)p.x=clamp(x-dx/(w-1));
    if(h>1)p.y=clamp(y-dy/(h-1));
    positionPhoto(stage.querySelector('img'),p)
  }
  stage.onpointerdown=e=>{
    if(!draft.photo||e.button!==0)return;
    stage.setPointerCapture(e.pointerId);
    drag={x:draft.photo.x,y:draft.photo.y,left:e.clientX,top:e.clientY,id:e.pointerId}
  };
  stage.onpointermove=e=>{
    if(drag?.id!==e.pointerId||!drag)return;
    const size=stage.clientWidth;
    pan(drag.x,drag.y,(e.clientX-drag.left)/size,(e.clientY-drag.top)/size)
  };
  stage.onlostpointercapture=()=>drag=null;
  stage.onkeydown=e=>{
    const shift={ArrowRight:[.03,0],ArrowLeft:[-.03,0],ArrowUp:[0,-.03],ArrowDown:[0,.03]}[e.key];
    if(!shift||!draft.photo)return;
    e.preventDefault();pan(draft.photo.x,draft.photo.y,...shift)
  };
  zoom.oninput=()=>{draft.photo.zoom=Number(zoom.value);positionPhoto(stage.querySelector('img'),draft.photo)};
  name.oninput=credit.oninput=paint;
  show.onchange=()=>{draft.caption=show.checked;paint()};
  input.onchange=async()=>{
    const file=input.files[0];input.value='';
    if(!file)return;
    if(!['image/jpeg','image/png','image/webp'].includes(file.type)){
      msg.textContent='JPG, PNG 또는 WebP 파일을 골라주세요.';return
    }
    const image=new Image(),url=URL.createObjectURL(file);
    const submit=form.querySelector('button[type=submit]');
    pending=url;submit.disabled=upload.disabled=true;
    styles.forEach(b=>b.disabled=true);remove.disabled=true;
    msg.textContent='';
    try{
      image.src=url;await image.decode();
      if(pending!==url)return;
      discard();
      draft.photo={url,aspect:image.naturalWidth/image.naturalHeight,zoom:1,x:.5,y:.5};
      draft.caption=false;paint()
    }catch{
      if(pending===url)URL.revokeObjectURL(url);
      msg.textContent='이미지를 읽지 못했어요. 다른 사진을 골라주세요.'
    }finally{
      pending=null;submit.disabled=upload.disabled=false;
      styles.forEach(b=>b.disabled=false);remove.disabled=false
    }
  };
  // A cancelled edit must leave the original photo and its crop intact.
  let committed=false;
  $('editor').addEventListener('close',()=>{
    if(pending){URL.revokeObjectURL(pending);pending=null}
    if(!committed)discard()
  },{once:true});
  paint();
  return ()=>{
    committed=true;
    if(saved&&saved!==draft.photo?.url)URL.revokeObjectURL(saved);
    return draft
  }
}
function albumForm(album=null,track=null,onEdit=null){
  formEditor(album?'음반 정보와 커버 편집':'새 음반',album,albums,album?'저장':'음반 만들기',props=>{
    if(!album){album=newRecord();albums.push(album)}
    Object.assign(album,props);album.revision++;
    if(track!==null)album.tracks.push(track);
    if(onEdit)onEdit();
    else{view(2);albumDetail(album)}
  },(form,name)=>{
    form.className='albumForm';
    const fields=node(form,'div','releaseFields');fields.append(name.parentNode);
    name.placeholder='음반 제목을 입력하세요';
    const credit=field(fields,'아티스트명',album?.credit||'');
    credit.placeholder='표기할 이름 또는 그룹명';
    const kind=field(fields,'음반 유형','','select');
    for(const type of ['정규 앨범','EP','싱글','컴필레이션'])node(kind,'option','',type);
    kind.value=album?.kind||'정규 앨범';
    const intro=field(fields,'음반 소개',album?.intro||'','textarea');
    intro.placeholder='어떤 이야기를 담은 음반인가요?';
    if(track!==null)note(fields,'첫 트랙 · 비 오는 창가 / '+sessions[track].name);
    note(fields,'사진은 이 탭에서만 사용해요. 새로고침하면 음반과 커버가 초기화돼요.');
    const saveCover=coverEditor(form,album,name,credit);
    return ()=>({credit:credit.value.trim(),kind:kind.value,intro:intro.value.trim(),cover:saveCover()})
  })
}
function albumSummary(album){
  const total=album.tracks.reduce((sum,id)=>{
    const [m,s]=sessions[id].time.split(':').map(Number);return sum+60*m+s
  },0);
  return album.kind+' · '+album.tracks.length+'곡'+(total?' · '+timeLabel(total):'')
}
function chooseDestination(take){
  if(take===null)return;
  if(!albums.length){albumForm(null,take);return}
  const body=openEditor('음반에 담기');
  note(body,'비 오는 창가 · '+sessions[take].name);
  for(const album of albums){
    const has=album.tracks.includes(take);
    action(body,album.name+(has?' · 이미 수록됨':''),()=>{
      if(!has)album.tracks.push(take);
      closeEditor();view(2);albumDetail(album)
    },'choice full')
  }
  action(body,'새 음반 만들기',()=>albumForm(null,take),'primary full','plus')
}
function albumList(){
  const root=page('records');
  heading(root,'내 음반','커버를 고르고, 곡을 담아 한 장의 음반을 만드세요.','음반 만들기',()=>albumForm());
  if(!albums.length){
    const empty=node(root,'div','emptyAlbum');
    const covers=action(empty,'',()=>albumForm(),'coverStack');
    covers.setAttribute('aria-label','커버부터 고르기');
    for(const style of [1,2,0])jacket(covers,{name:'비 오는 창가',cover:{style,caption:style===0}});
    node(empty,'h2','','첫 음반은 어떤 모습일까요?');
    note(empty,'내 사진이나 기본 디자인으로 커버를 꾸밀 수 있어요.');
    action(empty,'피처링 예시 보기',demoRecord,'tinted','micStand');
    action(empty,'지난 녹음 듣기',()=>{view(0);mode(true)},'choice','wave')
  }
  const list=node(root,'div','sleeves');
  for(const album of albums){
    const b=action(list,'',()=>albumDetail(album),'sleeve');jacket(b,album);
    node(b,'b','',album.name);
    if(album.credit)node(b,'span','releaseCredit',album.credit);
    node(b,'small','',albumSummary(album));
    if(album.history.length)stamp(b,releaseStatus(album))
  }
  note(root,'음반과 커버는 이 탭에서만 유지돼요. 새로고침하면 초기화됩니다.','footnote')
}
function editTracks(album){
  const body=openEditor('수록곡 고르기');
  note(body,'지난 녹음에서 원하는 버전을 고르세요. 기존 트랙 순서는 유지돼요.');
  const selected=new Set(album.tracks);
  sessions.forEach((s,i)=>{
    const row=node(body,'label','pickTrack');
    const box=node(row,'input');box.type='checkbox';box.checked=selected.has(i);
    node(row,'span','','비 오는 창가 · '+s.name);
    node(row,'small','push',s.time);
    box.onchange=()=>{if(box.checked)selected.add(i);else selected.delete(i)}
  });
  action(body,'수록곡 저장',()=>{album.tracks=[...selected];if(!selected.has(album.lead))album.lead=null;closeEditor();albumDetail(album)},'primary full')
}
function albumDetail(album,tab='tracks'){
  const root=page('records');
  action(root,'내 음반',albumList,'goBack','back');
  const head=node(root,'div','releaseHead');
  function refreshHeader(){
    head.replaceChildren();
    const edit=()=>albumForm(album,null,tab==='tracks'?refreshHeader:()=>albumDetail(album,tab));
    const art=action(head,'',edit,'editArt');
    art.setAttribute('aria-label','커버 편집');
    jacket(art,album);
    const title=node(head,'div','metadata');
    node(title,'small','',albumSummary(album));
    node(title,'h1','',album.name);
    if(album.credit)node(title,'div','releaseCredit',album.credit);
    if(album.intro)note(title,album.intro,'liner');
    action(title,'음반 정보와 커버 편집',edit,'choice','pen')
  }
  refreshHeader();
  albumPage(album,tab,root);
  if(tab!=='tracks')return;
  const area=node(root,'div');area.id='album';
  const toolbar=node(area,'div','collectionHead compact');
  node(toolbar,'h2','','수록곡');action(toolbar,'곡 선택',()=>editTracks(album),'primary','plus');
  const tracks=album.tracks;
  if(!tracks.length)note(area,'곡 선택에서 첫 트랙을 담아보세요.','bare');
  const player=node(area,'audio');player.controls=true;player.hidden=!tracks.length;
  const status=note(area,'','hint');status.setAttribute('role','status');
  const rows=node(area,'div');
  let playing=tracks[0];
  function select(take,start){
    playing=take;player.src=sessions[take].file;
    status.textContent='비 오는 창가 · '+sessions[take].name;
    if(start)player.play().catch(()=>{status.textContent='음원 파일을 열 수 없어요.'});
    render()
  }
  function move(i,to){tracks.splice(to,0,tracks.splice(i,1)[0]);render()}
  function render(){
    rows.replaceChildren();
    tracks.forEach((take,i)=>{
      const row=node(rows,'div','albumTrack');
      node(row,'small','',String(i+1).padStart(2,'0'));
      const name='비 오는 창가 · '+sessions[take].name;
      action(row,name,()=>select(take,true),take===playing?'selected':'','wave');
      const lead=take===album.lead;
      const flag=action(row,lead?'타이틀':'',()=>{
        album.lead=lead?null:take;render()
      },lead?'leadTrack push marked':'leadTrack push','star');
      flag.title=lead?'타이틀곡 해제':'타이틀곡 지정';
      flag.setAttribute('aria-label',name+' '+flag.title);
      flag.setAttribute('aria-pressed',String(lead));
      node(row,'small','length',sessions[take].time);
      for(const [direction,pos] of [['up',i-1],['down',i+1]]){
        const b=action(row,'',()=>move(i,pos),'icon',direction);
        b.setAttribute('aria-label',name+(pos<i?' 위로':' 아래로'));b.disabled=pos<0||pos>=tracks.length
      }
    })
  }
  player.onended=()=>{const next=tracks.indexOf(playing)+1;if(next<tracks.length)select(tracks[next],true)};
  if(tracks.length)select(playing,false);
  if(tracks.length)note(area,'별을 눌러 타이틀곡을 지정하세요. 화살표로 재생 순서를 바꿀 수 있어요.','trackHelp');
  const end=node(root,'div','row dangerRow');
  note(end,'다른 버전을 채택해도 음반에 담은 녹음은 그대로예요.');
  action(end,'음반 삭제',()=>ask('음반 삭제','음반 목록에서만 삭제해요. 수록한 원본 파일은 그대로 남아요.','삭제',()=>{
    if(album.cover.photo)URL.revokeObjectURL(album.cover.photo.url);
    albums.splice(albums.indexOf(album),1);albumList()
  },true),'danger push')
}
