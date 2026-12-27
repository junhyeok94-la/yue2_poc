const {JSDOM}=require(require.resolve('jsdom',{paths:[process.env.MUSIC_STUDIO_TEST_DEPS||require('path').join(__dirname,'../outputs/ui-test')]}))
const assert=require('node:assert/strict'),fs=require('fs')
const html=fs.readFileSync('chorus/blind/index.html','utf8'),app=fs.readFileSync('chorus/blind/app.js','utf8')
const session={id:'fixture',lyrics:'[Verse]\n비 오는 창가',style:'재즈',target:-17}
const labels=[...'ABCDEF']
const answers=Object.fromEntries(labels.map((l,i)=>[l,{family:i%2?'minimax':'yue2',wall:13,seed:i}]))
let posts=0,storage
async function open(){
 const dom=new JSDOM(html,{url:'http://localhost',runScripts:'outside-only'})
 const w=dom.window,d=w.document,e=id=>d.getElementById(id)
 w.HTMLDialogElement.prototype.showModal=function(){this.open=true}
 w.HTMLDialogElement.prototype.close=function(){this.open=false}
 w.HTMLElement.prototype.scrollIntoView=()=>{}
 w.HTMLMediaElement.prototype.play=()=>Promise.resolve()
 w.URL.createObjectURL=()=>'/mock'
 w.fetch=async(path,opts)=>{
   if(path==='/session')return {json:async()=>session}
   assert.equal(path,'/reveal');posts++
   const {votes}=JSON.parse(opts.body)
   assert.equal(Object.values(votes).flat().filter(Boolean).length,24)
   return {ok:true,json:async()=>answers}
 }
 if(storage)w.localStorage.setItem('rain-blind-fixture',storage)
 w.eval(app)
 await new Promise(r=>setImmediate(r))
 return {dom,w,d,e}
}
;(async()=>{
 const {dom,w,d,e}=await open()
 assert.equal(e('tracks').children.length,6)
 assert(!d.body.textContent.includes('YuE2'))
 assert.equal(e('reveal').disabled,true)
 for(let i=0;i<6;i++){
    assert(e('audio').src.endsWith('/'+labels[i]+'.wav'))
    if(i===1)e('favorite').click()
    for(const row of d.querySelectorAll('.rate'))row.querySelectorAll('button')[i%5].click()
    if(i!==5)e('next').click()
 }
 assert.equal(posts,0)
 assert.equal(e('reveal').disabled,false)
 e('reveal').click();e('cancel').click()
 assert.equal(posts,0)
 e('reveal').click();e('open').click()
 await new Promise(r=>setImmediate(r))
 assert.equal(posts,1)
 assert(e('results').textContent.includes('MiniMax'))
 assert(e('results').textContent.includes('YuE2'))
 assert(e('winner').textContent.includes('B'))
 assert(e('memo').readOnly)
 storage=w.localStorage.getItem('rain-blind-fixture');dom.window.close()
 const second=await open()
 assert(!second.e('results').hidden)
 assert.equal(posts,1);second.dom.window.close()
 console.log('PASS six tracks, 24 ratings, reveal confirmation, playback selection and restore with fixture answers')
})().catch(e=>{console.error(e);process.exitCode=1})
