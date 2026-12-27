// Run from the project root with Edge and playwright-core. All responses are local fixtures.
const assert=require('node:assert/strict')
const path=require('node:path')
const {chromium}=require(require.resolve('playwright-core',{paths:[process.env.MUSIC_STUDIO_TEST_DEPS||path.join(__dirname,'../outputs/ux-check-v1')]}))
const root=path.join(__dirname,'../studio/ui')

// A quiet and a loud half in opposite orders, so a stale or decorative waveform fails.
function wav(seconds,reverse){
 const length=8000*seconds,buf=Buffer.alloc(44+2*length)
 buf.write('RIFF');buf.writeUInt32LE(buf.length-8,4);buf.write('WAVEfmt ',8)
 buf.writeUInt32LE(16,16);buf.writeUInt16LE(1,20);buf.writeUInt16LE(1,22)
 buf.writeUInt32LE(8000,24);buf.writeUInt32LE(16000,28);buf.writeUInt16LE(2,32)
 buf.writeUInt16LE(16,34);buf.write('data',36);buf.writeUInt32LE(2*length,40)
 for(let i=0;i<length;i++){
   const amplitude=(i<length/2)===reverse?24000:3000
   buf.writeInt16LE(Math.round(amplitude*Math.sin(i*2*Math.PI*220/8000)),44+i*2)
 }
 return buf
}

async function run(browser){
 const context=await browser.newContext({viewport:{width:390,height:844},locale:'ko-KR',reducedMotion:'no-preference',serviceWorkers:'block'})
 const page=await context.newPage()
 page.setDefaultTimeout(4500)
 const errors=[],takes=[]
 const samples={'/audio/first/original':wav(20,false),'/audio/first/mix':wav(20,true),'/audio/short/original':wav(7,false)}
 samples['/part/first/0']=samples['/audio/first/original']
 let offline=false,requests=0,saved,answerChat
 page.on('pageerror',e=>errors.push(e.message))
 await context.route('**/*',route=>{
   const u=new URL(route.request().url()),k=u.pathname
   if(u.origin!=='https://fixture.test')return route.abort()
   if(k==='/'||/^\/[\w.-]+\.(css|js)$/.test(k))return route.fulfill({path:path.join(root,k==='/'?'index.html':k.slice(1))})
   const json=value=>route.fulfill({json:value})
   if(k==='/state')return json({docs:[],takes,clips:{},defaultStyle:'pop',voiceModels:{demo:{name:'유리'}}})
   if(k==='/previous')return json({})
   if(samples[k]){
     const buf=samples[k],req=route.request()
     if(req.resourceType()==='fetch'&&k.includes('short'))return route.abort()
     const range=/bytes=(\d+)-(\d*)/.exec(req.headers().range||'')
     const a=range?+range[1]:0,z=range?.[2]?+range[2]+1:buf.length
     const headers={'accept-ranges':'bytes'}
     if(range)headers['content-range']='bytes '+a+'-'+(z-1)+'/'+buf.length
     return route.fulfill({status:range?206:200,headers,contentType:'audio/wav',body:buf.subarray(a,z)})
   }
   if(k==='/save'){
     saved=route.request().postDataJSON()
     return json({rev:saved.rev+1})
   }
   if(k==='/takes')return offline?route.abort():json({takes})
   if(k==='/chat')return new Promise(resolve=>{
     answerChat=()=>resolve(json({reply:'후렴부터 시작해 볼까요?'}))
   })
   if(k==='/generate'){
     requests++
     takes.push({song:saved.id,id:'first',input:{...saved.body,cot:'full'},status:'queued',output:{},updated:Date.now()/1000-10})
     return json({id:'first'})
   }
   errors.push(k)
   return route.abort()
 })
 await page.goto('https://fixture.test/')
 await page.waitForSelector('#writeTab.active',{state:'attached'})
 const ribbon=page.locator('#ribbon path').first()
 const moving=async expected=>{
   const d=await ribbon.getAttribute('d')
   await page.waitForTimeout(280)
   assert.equal((await ribbon.getAttribute('d'))!==d,expected,'ribbon movement')
 }
 await moving(true)
 await page.click('#motion')
 await moving(false)
 await page.click('#motion')
 await moving(true)
 await page.focus('#text')
 await moving(false)
 await page.fill('#text','한 소절')
 await page.focus('#plus')
 await moving(false)
 await page.fill('#text','')
 await page.focus('#plus')
 await moving(true)
 await page.emulateMedia({reducedMotion:'reduce'})
 await moving(false)
 console.log('PASS idle motion, pause, resume, focus, retained text, clear and reduced motion')

 const active=()=>page.evaluate(()=>document.activeElement.id)
 for(const [w,h] of [[390,844],[667,375],[320,568]]){
   await page.setViewportSize({width:w,height:h})
   for(const [open,panel,close] of [['openRail','rail','collapse'],['showNotes','notebook','closeNotes']]){
     await page.focus('#'+open)
     await page.keyboard.press('Enter')
     assert.equal(await active(),close)
     await page.focus(panel==='rail'?'#rename':'#text')
     assert.equal(await active(),close)
     for(const key of ['Shift+Tab','Tab',...Array(16).fill('Tab')]){
       await page.keyboard.press(key)
       assert.ok(await page.locator('#'+panel).evaluate(p=>p.contains(document.activeElement)),panel+' '+key)
     }
     await page.keyboard.press('Escape')
     assert.equal(await active(),open)
   }
   await page.click('#plus')
   const buttons=page.locator('#toolsMenu button')
   assert.equal(await buttons.count(),7)
   for(const b of await buttons.all())await b.click({trial:true})
   await page.keyboard.press('Escape')
   assert.equal(await active(),'plus')
   assert.equal(await page.getAttribute('#plus','aria-expanded'),'false')
 }
 await page.setViewportSize({width:900,height:720})
 await page.click('#showNotes')
 await page.focus('#text')
 assert.equal(await active(),'text')
 await page.click('#closeNotes')
 console.log('PASS panel focus, Escape and 7 menu actions at 320, 390 and 667, split view at 900')

 await page.setViewportSize({width:390,height:844})
 const waiting=page.waitForRequest('https://fixture.test/chat')
 await page.fill('#text','후렴을 같이 써 보자')
 await page.press('#text','Enter')
 await waiting
 await page.waitForSelector('.replyPending .elapsed')
 assert.equal(await page.locator('.replyPending .pulse i').count(),5)
 assert.equal(await page.locator('.replyPending .elapsed').getAttribute('aria-hidden'),'true')
 assert.equal(await page.locator('.replyPending progress').count(),0)
 answerChat()
 await page.waitForSelector('.replyPending',{state:'detached'})
 await page.waitForSelector('#chat .assistant')
 console.log('PASS chat loading, quiet elapsed clock and cleanup on reply')

 await page.evaluate(()=>{song().voice='demo';song().artist='유리';setMode('lyrics')})
 await page.fill('#text','[Verse]\n'+('달이 떠 있는 저녁 골목을 걸으며\n'.repeat(240)))
 await page.keyboard.press('Control+Enter')
 await page.click('#preview')
 await page.click('#editor summary')
 for(const [width,height] of [[1280,720],[390,844],[320,568],[667,375]]){
   await page.setViewportSize({width,height})
   const box=await page.locator('#editor .primary').boundingBox()
   assert.ok(box.y>=0&&box.y+box.height<=height&&box.x+box.width<=width)
   assert.ok(await page.locator('#editor .primary').evaluate(b=>{
     const r=b.getBoundingClientRect()
     return b.contains(document.elementFromPoint(r.x+r.width/2,r.y+r.height/2))
   }))
 }
 console.log('PASS confirmation with long lyrics, singer and advanced settings')
 await page.setViewportSize({width:390,height:844})
 offline=true
 await page.click('#editor .primary')
 await page.waitForSelector('#jobs .jobCard')
 assert.match(await page.innerText('#jobs'),/마지막 확인/)
 assert.equal(requests,1)
 const poll=async()=>{
   // Start the manual refresh in the same browser turn as the idle check.
   await page.waitForFunction(async()=>{
     if(polling)return false
     await poll()
     return true
   })
 }
 offline=false
 await poll()
 assert.match(await page.innerText('#jobs'),/대기/)
 const count=s=>page.locator(s).count()
 assert.equal(await count('#jobs .pulse'),0)
 const take=takes[0]
 assert.equal(await count('#jobs .jobSteps li'),7)
 take.input.voice='';await poll()
 assert.equal(await count('#jobs .jobSteps li'),4)
 assert.doesNotMatch(await page.innerText('#jobs'),/보컬 분리/)
 take.input.voice='demo'
 take.status='generating'
 take.updated=Date.now()/1000-84
 await poll()
 assert.equal(await count('#jobs .pulse i'),5)
 assert.equal(await count('#jobs progress'),0)
 assert.equal(await page.locator('#jobs i').first().evaluate(n=>getComputedStyle(n).animationName),'none')
 await page.emulateMedia({reducedMotion:'no-preference'})
 await page.waitForFunction(()=>document.querySelector('#jobs i').getAnimations().length)
 assert.match(await page.innerText('#jobs'),/01:2[4-9]/)
 const started=()=>page.getAttribute('#jobs .elapsed','data-started')
 const originalStart=await started()
 await page.focus('#jobs button')
 take.updated=Date.now()/1000
 await poll()
 assert.equal(await started(),originalStart)
 assert.ok(await page.locator('#jobs button').evaluate(b=>b===document.activeElement))
 offline=true
 await poll()
 assert.match(await page.innerText('#jobs'),/마지막 확인/)
 assert.equal(await count('#jobs .pulse'),0)
 assert.doesNotMatch(await page.innerText('#other'),/다시 시도/)
 offline=false
 await poll()
 assert.equal(await started(),originalStart)
 take.status='checking'
 await poll()
 assert.match(await page.innerText('#jobs [aria-current=step]'),/원곡 검사/)
 assert.notEqual(await started(),originalStart)
 for(const status of ['cancelled','failed']){
   take.status=status
   await poll()
   assert.equal(await count('#jobs .pulse'),0)
   assert.match(await page.innerText('#tracks'),/다시 시도/)
 }
 assert.equal(requests,1)
 assert.deepEqual(errors,[])
 console.log('PASS submission recovery, queued, active, stage time, reconnect, cancellation and failure')
 take.input.lyrics='[Verse]\n저녁 풍경'
 take.input.style='indie pop'
 take.output.original={seconds:20,rate:8000,score:{headers:{Q:'1/4=86',K:'F'}}}
 for(const [status,text] of [['separating','보컬 분리'],['converting','음색 변환'],['checking','최종 검사']]){
   take.status=status;await poll()
   assert.ok((await page.textContent('#jobs [aria-current=step]')).includes(text))
 }
 take.output.mix={seconds:20,rate:8000}
 take.status='done';await poll()
 const mediaReady=()=>page.waitForFunction(()=>document.getElementById('player')?.readyState>=2)
 const current=()=>page.locator('#player').evaluate(a=>a.currentTime)
 const paused=()=>page.locator('#player').evaluate(a=>a.paused)
 const shape=()=>page.locator('.soundWave.ready path').first().getAttribute('d')
 await mediaReady()
 await page.locator('#player').evaluate(a=>a.pause())
 assert.equal(await count('#jobs li'),0)
 const mixShape=await shape()
 await page.click('#waveSeek',{position:{x:82,y:32}})
 assert.ok(await current()>4&&await current()<6)
 const before=await current()
 await page.press('#waveSeek','ArrowRight')
 assert.ok(Math.abs(await current()-before-1)<.1)
 await page.click('[aria-label="5초 앞으로"]')
 assert.ok(Math.abs(await current()-before-6)<.1)
 await page.click('[aria-label="5초 뒤로"]')
 await page.click('#compareToggle')
 await page.click('#listenB')
 await mediaReady()
 assert.ok(await paused())
 assert.ok(Math.abs(await current()-before-1)<.12)
 assert.notEqual(await shape(),mixShape)
 assert.ok((await page.innerText('#listenTitle')).includes('원곡'))
 await page.locator('.playerVolume button').click()
 assert.equal(await page.locator('#player').evaluate(a=>a.muted),true)
 await page.click('#togglePlay')
 await page.waitForFunction(()=>!document.getElementById('player').paused)
 const playingAt=await current()
 await page.click('#listenA')
 await mediaReady()
 await page.waitForFunction(()=>!document.getElementById('player').paused)
 assert.ok(Math.abs(await current()-playingAt)<1)
 assert.equal(await shape(),mixShape)
 assert.equal(await page.locator('#player').evaluate(a=>a.muted),true)
 await page.click('#togglePlay')
 assert.ok(await paused())
 await page.click('.saveTake > .choice')
 await page.locator('#editor input').nth(0).fill('2')
 await page.locator('#editor input').nth(1).fill('4')
 await page.click('#editor .primary')
 await page.waitForSelector('.wavePins span')
 await page.click('#marks button.accent')
 await page.waitForSelector('.wavePins .repeating')
 await page.click('#togglePlay')
 await page.press('#waveSeek','End')
 assert.equal(await count('.wavePins .repeating'),0)
 console.log('PASS real WAV envelopes, seek, keyboard, A/B playback state and loop markers')
 takes.push({...take,id:'short',input:{...take.input,voice:'',style:'piano',lyrics:'새 가사'},output:{original:{seconds:7,rate:8000}}})
 await poll()
 await page.selectOption('#chooseB','short/original')
 await mediaReady()
 assert.ok(Math.abs(await current()-6)<.15)
 assert.match(await page.innerText('.waveMessage'),/파형을 읽지 못했어요/)
 assert.equal(await count('.diffTable tr.different')>0,true)
 assert.match(await page.innerText('#takeCompare'),/다름/)
 await page.press('#waveSeek','Home')
 assert.ok(await current()<.1)
 await page.click('#compareToggle')
 await page.locator('#tracks .star').last().click()
 await page.click('#starsOnly')
 assert.equal(await count('#tracks .takeRow'),1)
 await page.click('#starsOnly')
 await page.click('#adopt .primary')
 await page.waitForSelector('#adopt a')
 assert.equal(await page.getAttribute('#adopt a','href'),'/audio/short/original')
 for(const [width,height] of [[320,568],[390,844],[667,375],[791,680],[1000,720],[1280,720]]){
   await page.setViewportSize({width,height})
   assert.ok(await page.evaluate(()=>{const n=document.getElementById('other');return n.scrollWidth<=n.clientWidth+1}),String(width))
 }
 assert.deepEqual(errors,[])
 console.log('PASS short take, decode fallback, compare updates, favorite filter and adoption')
 take.input.ensemble={lines:[{line:1,text:'저녁 풍경',section:'Verse'}]}
 take.output.mix.ensemble={singers:[{name:'유리',role:'메인',version:1},{name:'봄',role:'듀엣',version:1}],
   lines:[{line:1,parts:[0],text:'저녁 풍경',start:6,end:11}]}
 await poll()
 await page.click('[data-track-focus="first/mix"]')
 await mediaReady()
 await page.locator('#player').evaluate(a=>{a.pause();a.currentTime=3})
 await page.locator('.partSolo button').nth(1).click()
 await mediaReady()
 await page.waitForFunction(()=>document.querySelector('.soundWave.ready path')?.getAttribute('d')!==null&&document.querySelector('#player').src.includes('/part/'))
 assert.ok(Math.abs(await current()-3)<.15)
 assert.ok(await paused())
 assert.notEqual(await shape(),mixShape)
 await page.click('.partSeek')
 await page.waitForFunction(()=>document.querySelector('#player').currentTime>=5&&!document.querySelector('#player').paused)
 await page.click('#back')
 assert.equal(await count('#player'),0)
 assert.deepEqual(errors,[])
 console.log('PASS ensemble solo audio source, lyric seek and teardown')
 await context.close()
}
;(async()=>{
 const b=await chromium.launch({channel:'msedge',headless:true,args:['--mute-audio']})
 try{await run(b)}finally{await b.close()}
})().catch(e=>{console.error(e);process.exitCode=1})

