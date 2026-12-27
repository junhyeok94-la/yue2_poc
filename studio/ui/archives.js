'use strict';
$('archives').onclick=async()=>{
  if(rec||pending.size)return toast('녹음과 답변을 마친 뒤 열어 주세요.');
  await flush();
  const p=modal('백업·복원');
  const date=t=>new Date(t*1000).toLocaleString('ko-KR');
  const size=n=>n>=1073741824?(n/1073741824).toFixed(2)+' GB':Math.max(1,Math.round(n/1048576))+' MB';
  const command=async body=>{
    await api('/archives',body);
    if(body.action==='open')return location.reload();
    await load();
  };
  function switchTo(box,key){
    if(key===workspace)return node(box,'small','사용 중','push accent');
    button(box,'열기',async()=>{
      if(dirty.size)return toast('저장되지 않은 내용을 확인해 주세요.');
      if(confirm('이 PC의 작업실을 전환할까요? 기존 작업실은 그대로 두며 다른 탭은 새로고침이 필요해요.'))
        await command({action:'open',key})
    },'choice push')
  }
  async function load(){
    if(!p.isConnected||!$('editor').open)return;
    const data=await api('/archives');
    if(!p.isConnected||!$('editor').open)return;
    p.replaceChildren();
    if(data.active!==workspace){node(p,'p','작업실이 바뀌었어요. 새로고침해 주세요.');return}
    const {job}=data;
    if(job.running){
      const state=row(p);pulse(state);node(state,'strong',job.phase);
      if(job.total){
        const progress=node(p,'progress');progress.max=job.total;progress.value=job.bytes;progress.style.width='100%';
        node(p,'small',size(job.bytes)+' / '+size(job.total))
      }
      node(p,'small','서버를 켜 두세요. 백업 중에는 새 저장 요청이 기다릴 수 있어요.');
      setTimeout(load,900);return
    }
    if(job.error||job.phase)node(p,'p',job.error||job.phase,job.error?'error':'accent');
    const header=row(p);node(header,'strong',workspace==='main'?'기본 작업실':'복원한 작업실');
    button(header,'지금 백업',()=>command({action:'create'}),'primary push');
    node(p,'p','곡·휴지통·가수·학습 자료·음반과 출력물을 저장해요. 앱과 공용 AI 모델은 별도예요.','sub');
    const label=node(p,'label','변경된 날 자동 백업 ','check');
    const auto=node(label,'input');auto.type='checkbox';auto.checked=data.auto;
    auto.onchange=()=>command({action:'auto',enabled:auto.checked});
    node(p,'small','서버가 켜져 있고 작업이 없을 때 24시간 간격으로 확인해요. 자동 백업 3개가 쌓이면 보관 위치를 정리할 때까지 멈춰요.');
    if(data.copies.length){
      const home=row(p,'thin');node(home,'strong','기본 작업실');switchTo(home,'main')
    }
    for(const c of data.copies){
      const r=row(p);node(r,'span','사본 · '+date(c.created));switchTo(r,c.key)
    }
    node(p,'h3','저장한 백업');
    if(!data.archives.length)node(p,'p','아직 백업이 없어요.','sub');
    for(const a of data.archives){
      const box=node(p,'article','','thin'),r=row(box);
      node(r,'strong',date(a.created));
      const link=node(r,'a','ZIP ↓','choice push');link.href='/archives/'+a.key+'.zip';link.download=a.key+'.zip';
      const side=node(r,'a','JSON ↓','choice');side.href='/archives/'+a.key+'.json';side.download=a.key+'.json';
      button(r,'사본 복원',async()=>{
        if(confirm('새 폴더에 약 '+size(a.size)+'를 복원할까요? 원본은 그대로 두고 사본 휴지통은 30일간 다시 보관해요.'))
          await command({action:'restore',key:a.key})
      },'choice');
      node(box,'small',[(a.auto?'자동':'직접'),a.workspace==='main'?'기본':'사본',size(a.size),'곡 '+(a.counts.song||0),'가수 '+(a.counts.artist||0),'음반 '+(a.counts.album||0)].join(' · '))
    }
    node(p,'small','다른 디스크에 보관할 때는 ZIP과 JSON을 함께 저장하세요.');
    const info=node(p,'details');node(info,'summary','보관 위치와 주의사항');
    const path=node(info,'p',data.path);path.style.overflowWrap='anywhere';
    node(info,'p','개인 대화와 음성이 포함돼요. 이 PC의 같은 드라이브에 저장하므로 다른 디스크에 같은 이름의 ZIP과 JSON을 함께 복사해 두세요. 신뢰하는 내 백업만 이 폴더에 넣어 주세요.','sub')
  }
  await load()
}
