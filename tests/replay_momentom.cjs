// Run the real UI handlers, HTTP server, database and model. Only the DOM is simulated.
const {JSDOM}=require(require.resolve('jsdom',{paths:[process.env.MUSIC_STUDIO_TEST_DEPS||require('path').join(__dirname,'../outputs/ui-test')]}))
const assert=require('node:assert/strict'),fs=require('fs'),path=require('path')
const [origin,out]=process.argv.slice(2)
const turns=JSON.parse(fs.readFileSync(0,'utf8'))
async function waitFor(test,limit=15000){
  const deadline=Date.now()+limit
  while(!test()){
    if(Date.now()>deadline)throw Error('timed out')
    await new Promise(resolve=>setTimeout(resolve,60))
  }
}
;(async()=>{
 const dom=await JSDOM.fromURL(origin,{runScripts:'dangerously',resources:'usable',pretendToBeVisual:true,beforeParse(w){
   w.structuredClone=structuredClone
   w.matchMedia=q=>({matches:q.includes('min-width')})
   w.fetch=(url,options)=>fetch(new URL(url,origin),options)
   w.HTMLDialogElement.prototype.showModal=function(){this.open=true}
   w.HTMLDialogElement.prototype.close=function(){this.open=false}
 }})
 const d=dom.window.document,el=id=>d.getElementById(id)
 async function record(){
   const res=await fetch(origin+'/state')
   return (await res.json()).docs.find(x=>x.kind==='song').body
 }
 await waitFor(()=>d.querySelector('#drafts button'))
 d.querySelector('#drafts button').click()
 await waitFor(()=>el('title').textContent.includes('창가'))
 const answer=[]
 for(const [i,text] of turns.entries()){
   const start=Date.now()
   el('text').value=text
   el('text').dispatchEvent(new dom.window.Event('input'))
   el('send').click()
   await waitFor(()=>!el('send').disabled||d.querySelectorAll('.entry.assistant').length>i||d.querySelector('.entry.system button')||!el('notice').hidden,380000)
   const s=await record()
   const last=s.messages.at(-1)
   console.log(i+1,last.mode,last.text,last.lyrics,last.plan||'',last.attempts)
   assert.equal(last.role,'assistant')
   assert.notEqual(last.mode,'blocked')
   answer.push({ms:Date.now()-start,response:last})
   if(last.production){
     const ref=d.querySelectorAll('.entry.assistant')[i].querySelector('.reference')
     assert.ok(ref.textContent.includes(last.production.source.page+'쪽'))
     assert.equal(ref.querySelector('blockquote').textContent,last.production.source.excerpt)
   }
   fs.writeFileSync(path.join(out,'responses.json'),JSON.stringify(answer,null,2))
   if(i===0)assert.notEqual(last.lyrics,s.lyrics)
   if(i===1||i===3){
     const btn=d.querySelector(i===1?'.reviewBar .accent':'.reviewBar .primary')
     assert.ok(btn&&!btn.disabled)
     btn.click()
     await waitFor(()=>el('saved').textContent==='저장됨'&&!d.querySelector('.reviewBar'))
     const saved=await record()
     if(i===1)assert.equal(saved.lyrics,s.lyrics+'\n\n'+last.lyrics)
     else{
       assert.equal(last.mode,'insert')
       const change=last.changes[0]
       assert.equal(change.start,change.end)
       const lines=saved.lyrics.split('\n')
       lines.splice(change.start,change.after.split('\n').length)
       assert.equal(lines.join('\n'),s.lyrics)
       assert.equal(last.changes[0].part,answer[2].response.plan.part)
     }
   }
 }
 dom.window.close()
})().catch(e=>{console.error(e);process.exit(1)})
