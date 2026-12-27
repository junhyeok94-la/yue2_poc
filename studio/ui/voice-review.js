'use strict';
const clip=document.getElementById('clip'),full=document.getElementById('full');
const buttons=document.querySelectorAll('nav button');
clip.onplay=()=>full.pause();
full.onplay=()=>clip.pause();
document.getElementById('loop').onchange=e=>{clip.loop=e.target.checked};
for(const button of buttons)button.onclick=async()=>{
  if(button.getAttribute('aria-pressed')==='true')return;
  const position=clip.currentTime,playing=!clip.paused;
  clip.pause();
  for(const other of buttons)other.setAttribute('aria-pressed',String(other===button));
  clip.src=button.dataset.name+'.wav';
  clip.currentTime=position;
  if(playing)try{await clip.play()}catch(e){if(e.name!=='AbortError')throw e}
};
fetch('/takes').then(r=>r.json()).then(data=>{
  const item=data.takes.find(t=>t.id===location.pathname.split('/')[2]);
  if(item)document.getElementById('title').textContent=(item.input.title||'제목 없는 곡')+' · 보컬 비교'
});
