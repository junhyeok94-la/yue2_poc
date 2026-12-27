'use strict';
const icons = {
  play:'M7 4.5v15L19 12Z',
  pause:'M6 5h3v14H6zM15 5h3v14h-3z',
  volume:'M11 4 5 9H2v6h3l6 5zM15 8a6 6 0 0 1 0 8M18 5a10 10 0 0 1 0 14',
  muted:'M11 4 5 9H2v6h3l6 5zM16 9l6 6m0-6-6 6',
  rewind:'M8 3 4 7l4 4M4 7h9a7 7 0 1 1-6 11',
  forward:'M16 3l4 4-4 4m4-4h-9a7 7 0 1 0 6 11',
  bookmark:'M6 4q0-1 1-1h10q1 0 1 1v17l-6-4-6 4z',
  compare:'M3 8h18l-4-4m4 12H3l4 4',
  check:'m5 12 4 4L19 6',
  archive:'M3 4h18v4H3zM5 8v12h14V8M10 12h4',
  trash:'M3 6h18M9 6V3h6v3M5 6l1 14a1 1 0 0 0 1 1h10a1 1 0 0 0 1-1l1-14M10 10v7m4-7v7',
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

// Move the four faces of the ribbon together, keeping the two ends still.
const syncRibbon=(()=>{
  const svg=$('ribbon'),toggle=$('motion'),text=$('text');
  const reduced=matchMedia('(prefers-reduced-motion: reduce)');
  const curves=all('#ribbon path').map(path=>{
    const points=[];
    const parts=path.getAttribute('d').split(/\d+ \d+/g);
    for(const [,x,y] of path.getAttribute('d').matchAll(/(\d+) (\d+)/g)){
      const u=x/240;
      points.push({x:+x,y:+y,edge:Math.sin(u*Math.PI)**.7,offset:u*2*Math.PI*1.06})
    }
    return {path,points,parts}
  });
  let frame=0,previous=0,elapsed=0,paused=false;
  function step(now){
    frame=requestAnimationFrame(step);
    if(previous&&now-previous<1000/30)return;
    if(previous)elapsed=(elapsed+now-previous)%6000;
    previous=now;
    for(const {path,points,parts} of curves){
      let d=parts[0];
      points.forEach(({x,y,edge,offset},i)=>{
        const phase=elapsed*Math.PI/3000-offset;
        d+=(x+edge*6.2*Math.cos(phase)).toFixed(2)+' '+(y+edge*10*Math.sin(phase)).toFixed(2)+parts[i+1]
      });
      path.setAttribute('d',d)
    }
  }
  function sync(){
    const idle=!paused&&!reduced.matches&&!document.hidden&&!text.value&&document.activeElement!==text&&
      !$('editor').open&&$('record').hidden&&$('studio').hidden===false&&$('write').classList.contains('empty')&&
      !document.body.classList.contains('menuOpen')&&$('notebook').hidden&&$('toolsMenu').hidden;
    if(idle&&!frame)frame=requestAnimationFrame(step);
    if(!idle&&frame){cancelAnimationFrame(frame);frame=previous=0}
    toggle.disabled=reduced.matches||!!text.value||!$('record').hidden;
    toggle.setAttribute('aria-label',toggle.disabled?'정지된 파형':paused?'파형 움직임 재개':'파형 움직임 멈추기');
    toggle.classList.toggle('paused',paused)
  }
  toggle.onclick=()=>{paused=!paused;sync()};
  reduced.addEventListener?.('change',sync);
  document.addEventListener('visibilitychange',sync);
  for(const event of ['focus','blur','input'])text.addEventListener(event,sync);
  $('editor').addEventListener('close',sync);
  return sync
})();
