'use strict';

function ensemblePlayer(p,t,a){
  const box=row(p,'partSolo');
  const sources=[['전체 믹스','/audio/'+t.id+'/mix'],...t.output.mix.ensemble.singers.map((s,i)=>
    [s.name+'만','/part/'+t.id+'/'+i])];
  sources.forEach(([name,url],index)=>{
    const b=button(box,name,()=>{
      if(b.getAttribute('aria-pressed')==='true')return;
      const at=a.currentTime,playing=!a.paused;
      for(const el of box.children)el.setAttribute('aria-pressed',String(el===b));
      a.src=url;a.currentTime=at;a.setAttribute('aria-label',name+' 재생');
      if(playing)a.play().catch(()=>toast('재생 버튼을 눌러주세요.'))
    });
    b.setAttribute('aria-pressed',String(!index))
  })
}

function ensembleSheet(p,t,a){
  const result=t.output.mix.ensemble;
  node(p,'small',result.singers.map(s=>s.name+' v'+s.version+' · '+s.role).join('　'),'partCredits');
  node(p,'small','줄을 누르면 교대 직전부터 들어요. 예상 시점은 직접 확인해 주세요.');
  const listeners=[];
  for(const line of t.input.ensemble.lines){
    const marker=t.input.lyrics.split('\n')[line.line-1]?.trim();
    if(marker?.startsWith('['))node(p,'strong',line.section,'partHeading');
    const r=result.lines.find(k=>k.line===line.line);
    if(!r){node(p,'small','건너뜀 · '+line.text);continue}
    const b=button(p,'',()=>{
      loop=null;a.currentTime=Math.max(0,r.start-1);a.play().catch(()=>toast('재생 버튼을 눌러주세요.'))
    },'partSeek');
    node(b,'small',[clock(r.start),r.parts.map(i=>result.singers[i].name).join(' + '),
      r.method==='예상'?'예상 시점':'',r.quiet?'보컬 확인':''].filter(Boolean).join(' · '));
    node(b,'span',r.text);listeners.push([r,b])
  }
  a.addEventListener('timeupdate',()=>{
    for(const [r,b] of listeners)b.classList.toggle('sounding',a.currentTime>=r.start&&a.currentTime<r.end)
  })
}

function ensembleEditor(t,submit){
  const old=t?.input.ensemble,result=t?.output.mix?.ensemble;
  const source=t?.input||song();
  const p=modal('피처링·듀엣'),dialog=$('editor');
  p.classList.add('castEditor');
  const roster=items('artist').filter(d=>hasVoice(d.body)).map(d=>({
    artistId:d.id,name:d.body.title,voice:d.body.voice,version:voiceModels[d.body.voice].version||1
  }));
  const saved=old?.singers||[];
  const fixed=source.voice;
  const owner=source.artistId||song().artistId;
  const first=saved[0]||(fixed?{
    artistId:owner||roster.find(x=>x.voice===fixed&&x.name===source.artist)?.artistId||
      roster.find(x=>x.voice===fixed)?.artistId,
    voice:fixed,name:source.artist||song().artist||voiceName(source),version:voiceModels[fixed]?.version||1
  }:roster[0]);
  const same=(x,y)=>x.artistId===y.artistId&&x.voice===y.voice;
  const choices=[];
  for(const x of [first,...saved,...roster]){
    if(x?.artistId&&!choices.some(k=>same(k,x)))choices.push(x)
  }
  if(!first?.artistId||new Set(choices.map(x=>x.voice)).size<2){
    node(p,'p','목소리가 다른 가수 두 명이 필요해요. 가수 메뉴에서 학습한 목소리를 먼저 적용해 주세요.');return
  }
  const singers=old?structuredClone(saved):[{...first,role:'메인',gain:0,shift:0}];
  function available(){
    return choices.find(x=>!singers.some(s=>s.voice===x.voice||s.artistId===x.artistId))
  }
  function add(){
    const next=available();
    if(next)singers.push({...next,role:'피처링',gain:0,shift:0})
  }
  if(!old)add();
  const lines=[],groups=[];
  let section;
  source.lyrics.split('\n').forEach((str,line)=>{
    const text=str.trim();
    if(!text)return;
    if(/^\[[^\]]*\]$/.test(text)){section={name:text.slice(1,-1),rows:[]};return}
    if(!section)section={name:'가사',rows:[]};
    if(!section.rows.length)groups.push(section);
    const prev=old?.lines.find(r=>r.line===line),timed=result?.lines.find(r=>r.line===line);
    const r={line,number:lines.length+1,text,parts:prev?.parts.slice()||[0],skip:prev?.skip||false,
      start:timed?.start??prev?.start??'',method:timed?.method,quiet:timed?.quiet};
    lines.push(r);section.rows.push(r)
  });
  if(!lines.length){node(p,'p','파트를 나눌 가사부터 적어 주세요.');return}
  if(!old&&lines.length>1)alternate();
  if(lines.length===1)lines[0].parts=singers.map((_,i)=>i);
  function alternate(){
    let i=0;
    for(const r of lines)if(!r.skip)r.parts=[i++%singers.length]
  }
  const header=node(p,'div','','castHeader');
  node(header,'small',t?'선택한 테이크의 원곡과 반주를 유지해요. 수정본은 같은 곡의 새 테이크로 남아요.':
    '원곡을 한 번 생성하고 가사에 맞춰 파트를 나눠요. 완성 후 교대 시점을 조정할 수 있어요.');
  let audio;
  if(t){
    $('player')?.pause();
    audio=player(header,'/audio/'+t.id+'/'+(result?'mix':'original'));
    audio.setAttribute('aria-label',result?'수정 전 믹스':'파트를 나눌 원곡');
    dialog.addEventListener('close',()=>audio.pause(),{once:true})
  }
  const body=node(p,'div','','castScroll'),cast=node(body,'div'),tools=row(body,'partTools'),sheet=node(body,'div');
  node(tools,'strong','파트 배정');
  button(tools,'한 줄씩 교대',()=>{alternate();drawLines()},'choice');
  const choruses=groups.filter(g=>/chorus|hook|후렴/i.test(g.name)&&!/(?:pre|post)[\s_-]*chorus|프리|포스트/i.test(g.name));
  if(choruses.length)button(tools,'후렴 함께',()=>{
    for(const g of choruses)for(const r of g.rows)if(!r.skip)r.parts=singers.map((_,i)=>i);
    drawLines()
  },'choice');
  const gainOptions=Object.fromEntries(Array.from({length:19},(_,i)=>[i-12,(i-12)+' dB']));
  const intervals={0:'같은 음',3:'+3 반음',4:'+4 반음',7:'+7 반음',12:'+1 옥타브',
    '-3':'−3 반음','-4':'−4 반음','-5':'−5 반음','-12':'−1 옥타브'};
  function drawCast(){
    cast.replaceChildren();
    const head=row(cast);
    node(head,'strong','참여 가수');
    if(singers.length<8&&available())button(head,'＋ 가수 추가',()=>{add();drawCast();drawLines()},'accent push');
    singers.forEach((s,i)=>{
      const group=node(cast,'div','','castPerson');
      const list=Object.fromEntries(choices.map((x,k)=>[k,x.name+' v'+x.version]));
      const singer=select(group,i?'참여 가수 '+i:'메인 가수',list,choices.findIndex(x=>same(s,x)));
      singer.disabled=!i&&!!fixed;
      for(const option of singer.options){
        const who=choices[option.value];
        option.disabled=singers.some((o,n)=>i!==n&&(o.voice===who.voice||o.artistId===who.artistId)&&
          ((fixed&&!n)||!same(o,who)))
      }
      singer.onchange=()=>{
        const {name,artistId,voice,version}=choices[singer.value];
        const other=singers.find(o=>o!==s&&o.artistId===artistId);
        if(other)Object.assign(other,{name:s.name,artistId:s.artistId,voice:s.voice,version:s.version});
        Object.assign(s,{name,artistId,voice,version});drawCast();drawLines()
      };
      const role=select(group,'역할',i?{피처링:'피처링',듀엣:'듀엣',랩:'랩',코러스:'코러스'}:{메인:'메인'},s.role);
      role.disabled=!i;role.onchange=()=>s.role=role.value;
      const gain=select(group,'음량',gainOptions,s.gain);gain.onchange=()=>s.gain=Number(gain.value);
      const shift=select(group,'함께 부를 때',intervals,s.shift);
      shift.disabled=!i;shift.onchange=()=>s.shift=Number(shift.value);
      if(i&&singers.length>2)button(group,'제외',()=>{
        singers.splice(i,1);
        for(const r of lines){
          r.parts=r.parts.filter(k=>k!==i).map(k=>k>i?k-1:k);
          if(!r.parts.length&&!r.skip)r.parts=[0]
        }
        drawCast();drawLines()
      },'accent')
    });
    node(cast,'small','목소리 버전은 테이크마다 고정돼요. 음정 차이는 함께 부르는 줄 전체에 동일하게 적용돼요.');
    if(t)node(cast,'small','빈 시간은 자동 정렬해요. 빠진 가사는 건너뛰고, 시간을 눌러 초 단위로 수정하세요.')
  }
  function drawLines(){
    sheet.replaceChildren();
    for(const g of groups){
      const header=row(sheet,'partSection');
      node(header,'strong',g.name);
      const pick=select(header,'구간 전체',{'':'한 번에 배정',...Object.fromEntries(singers.map((s,i)=>['p'+i,s.name])),all:'다 함께'},'');
      pick.onchange=()=>{
        if(!pick.value)return;
        for(const r of g.rows)if(!r.skip)r.parts=pick.value==='all'?singers.map((_,i)=>i):[Number(pick.value.slice(1))];
        drawLines()
      };
      for(const r of g.rows){
        const line=node(sheet,'div','','partLine');
        const text=node(line,'div','','partWords');
        node(text,'small',r.number+'행'+(r.method?' · '+r.method:'')+(r.quiet?' · 보컬 확인':''));
        node(text,'span',r.text);
        const bar=row(line,'partChoices');
        function set(){
          bar.replaceChildren();
          singers.forEach((s,i)=>{
            const b=button(bar,s.name,()=>{
              r.skip=false;
              r.parts=r.parts.includes(i)?r.parts.filter(n=>n!==i):[...r.parts,i];
              if(!r.parts.length)r.parts=[0];
              set()
            });
            b.setAttribute('aria-pressed',String(!r.skip&&r.parts.includes(i)));
            b.ariaLabel=r.number+'행 '+s.name
          });
          if(t){
            const skip=button(bar,r.skip?'배정 복구':'건너뛰기',()=>{
              r.skip=!r.skip;
              if(!r.parts.length)r.parts=[0];
              drawLines()
            },'partSkip');
            skip.setAttribute('aria-pressed',String(r.skip))
          }
        }
        set();
        if(t&&!r.skip){
          const time=row(line,'partTime'),at=node(time,'input');
          at.type='number';at.min=0;at.max=t.output.original.seconds;at.step=.01;at.placeholder='자동';at.value=r.start;
          at.ariaLabel=r.number+'행 시작 초';
          at.oninput=()=>{r.start=at.value;r.method=r.start?'직접':'';text.firstChild.textContent=r.number+'행 · '+(r.method||'자동')};
          const here=button(time,'현재',()=>{at.value=audio.currentTime.toFixed(2);at.oninput()});
          here.title='지금 듣는 위치로 설정';
          const jump=button(time,'▶',()=>{
            if(r.start==='')return toast('시작 시점을 넣거나 완성 후에 확인해 주세요.');
            audio.currentTime=Math.max(0,Number(r.start)-1);audio.play().catch(()=>toast('재생 버튼을 눌러주세요.'))
          });
          jump.ariaLabel=r.number+'행 교대 듣기'
        }
      }
    }
  }
  drawCast();drawLines();
  const footer=row(p,'castFooter');
  node(footer,'small','여러 명을 선택하면 함께 불러요. 빈 배정은 메인이 맡아요.');
  ok(footer,t?'새 테이크 만들기':'원곡과 파트 만들기',async()=>{
    const ensemble={
      singers:singers.map(({artistId,voice,role,gain,shift})=>({artistId,voice,role,gain,shift})),
      lines:lines.map(({line,parts,start,skip})=>({line,parts,skip,start:start===''?null:Number(start)}))
    };
    if(t)await generate({parent:t.id+'/original',ensemble});
    else await submit({ensemble})
  })
}
