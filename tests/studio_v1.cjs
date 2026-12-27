const {JSDOM}=require(require.resolve('jsdom',{paths:[process.env.MUSIC_STUDIO_TEST_DEPS||require('path').join(__dirname,'../outputs/ui-test')]}))
const assert=require('node:assert/strict'),fs=require('fs'),url=require('url')
const state={docs:[],takes:[],defaultStyle:'Korean, jazz',clips:{}}
state.voiceModels={'seoyun-1':{name:'서윤',preview:true},'guest-1':{name:'게스트',preview:true}}
state.books=[{id:'making',title:'Making Music',pages:277,total:293,passages:392}]
let current=null,chatCount=0,renderCount=0,failSave=false
const jobId='1'.repeat(32)
let jobs=[],models={}
async function setup(){
 const dom=await JSDOM.fromFile('studio/ui/index.html',{runScripts:'dangerously',resources:'usable',pretendToBeVisual:true,beforeParse(w){
   w.structuredClone=structuredClone
   w.matchMedia=()=>({matches:true})
   w.HTMLDialogElement.prototype.showModal=function(){this.open=true}
   w.HTMLDialogElement.prototype.close=function(){this.open=false}
   w.HTMLMediaElement.prototype.play=()=>Promise.resolve()
   w.HTMLCanvasElement.prototype.getContext=()=>new Proxy({createLinearGradient:()=>({addColorStop(){}})},{get:(t,k)=>t[k]||(()=>{})})
   Object.defineProperty(w,'localStorage',{value:{getItem:()=>current,setItem:(_,v)=>current=v,removeItem:()=>current=null}})
   w.confirm=()=>true
   w.fetch=async(path,opt)=>{
     const d=opt.body&&JSON.parse(opt.body)
     let result
     if(path==='/state')result=state
     if(path==='/previous')result={}
     if(path==='/voice-jobs')result={jobs,models}
     if(path==='/train-voice'){
       const entry=state.docs.find(x=>x.id===d.artist)
       assert.equal(entry.rev,d.rev)
       assert.deepEqual(d.assets,[entry.body.materials[1].asset])
       assert.deepEqual(d.separate,d.assets)
       jobs=[{id:jobId,artist:d.artist,status:'training',version:1,progress:{phase:'train',step:5,total:320},inputs:{names:['둘.wav'],seconds:20}}]
       result={id:jobId}
     }
     if(path==='/save'){
       if(failSave)throw Error('offline')
       assert.equal(state.docs.find(x=>x.id===d.id)?.rev||0,d.rev)
       d.rev++;state.docs=[d,...state.docs.filter(x=>x.id!==d.id)]
       result={rev:d.rev}
     }
     if(path==='/chat'){chatCount++;result={reply:'후렴은 어때요?',lyrics:'첫 줄\n둘째 줄',style:'',
       production:{source:{title:'Book',page:16,excerpt:'<b>Text</b>'},principle:'대비',idea:'쉼'}}
       const last=state.docs.find(s=>s.id===d.id).body.messages.at(-1)
       if(last.task==='vocal'){
         assert.equal(last.focus,1)
         result={reply:'숨을 섞어요',mode:'vocal',noteEdits:[{number:1,part:'가사',start:0,field:'vocal',before:'작게',after:'숨을 섞기'}]}
       }
       if(last.task==='summary')result={reply:'요약',mode:'summary',noteEdits:[
         {field:'brief',before:'',after:'겨울 창가'},{field:'style',before:'',after:'Korean jazz'}]}
     }
     if(path==='/generate'){
       renderCount++
       result={id:'take'+renderCount}
       state.takes.push({...result,song:d.song,input:structuredClone(state.docs.find(x=>x.id===d.song).body),status:'done',output:{original:{seconds:42,rate:48000,score:{headers:{M:'4/4',K:'Bb',Q:'1/4=93'}}}}})
     }
     if(path==='/takes')result={takes:state.takes}
     if(path==='/song-purge'){
       const deleted=Object.keys(d.songs)
       for(const id of deleted){
         const song=state.docs.find(x=>x.id===id)
         assert.ok(song.body.hidden)
         assert.equal(d.songs[id],song.rev)
       }
       state.docs=state.docs.filter(x=>!deleted.includes(x.id))
       result={deleted,pending:0}
     }
     if(path==='/song-trash'){
       const song=state.docs.find(x=>x.id===d.id)
       assert.equal(song.rev,d.rev)
       song.body.hidden=!d.restore
       song.body.trashedAt=1
       result={rev:++song.rev,body:song.body,albums:[],takes:d.restore?state.takes:[]}
     }
     assert.ok(result,path)
     return {ok:true,json:()=>structuredClone(result)}
   }
 }})
 const w=dom.window
 await new Promise(resolve=>w.addEventListener('load',resolve))
 await tick()
 const el=id=>w.document.getElementById(id)
 const by=(text,parent=w.document)=>{const b=[...parent.querySelectorAll('button')].find(x=>x.textContent.trim()===text);assert.ok(b,text);b.click()}
 const enter=value=>{el('text').value=value;el('text').oninput()}
 return {dom,w,el,by,enter}
}
const tick=()=>new Promise(r=>setTimeout(r,35))
;(async()=>{
 let {dom,w,el,by,enter}=await setup()
 el('plus').click();el('books').click()
 assert.match(el('editor').textContent,/Making Music/)
 el('editor').querySelector('.bookEntry button').click()
 assert.match(el('text').value,/강세/)
 assert.equal(chatCount,0)
 el('plus').click();el('dialogueModel').click()
 assert.equal(el('editor').querySelector('select').value,'gemma4:12b')
 el('editor').querySelector('select').value='qwen3:8b'
 by('선택하기',el('editor'));await tick()
 assert.equal(el('modelName').textContent,'Qwen3 8B')
 enter('비가 오는 날 후렴을 써줘')
 el('text').dispatchEvent(new w.KeyboardEvent('keydown',{key:'Enter',isComposing:true}))
 assert.equal(chatCount,0)
 el('send').click();await tick()
 assert.equal(chatCount,1)
 assert.equal(state.docs[0].body.messages.at(-1).chatModel,'qwen3:8b')
 assert.equal(el('chat').querySelector('.reference blockquote').textContent,'<b>Text</b>')
 assert.match(el('chat').querySelector('.reference summary').textContent,/Book.*PDF 16쪽/)
 by('피드백')
 const mark=el('editor').querySelector('input[type=checkbox]')
 assert.equal(mark.checked,false)
 mark.click()
 by('기록 저장',el('editor'));await tick()
 assert.ok(el('editor').open)
 el('editor').querySelectorAll('textarea')[1].value='첫 마디만 작게'
 by('기록 저장',el('editor'));await tick()
 assert.equal(state.docs[0].body.messages.at(-1).feedback.candidate,true)
 by('가사 검토');by('가사로 담기',el('editor'));await tick()
 assert.equal(state.docs[0].body.lyrics,'첫 줄\n둘째 줄')
 el('words').querySelector('.scoreLine').click();by('줄 잠금',el('editor'));await tick()
 assert.deepEqual(state.docs[0].body.locks,[0])
 el('words').querySelectorAll('.scoreLine')[1].click();by('디렉 남기기',el('editor'))
 enter('작게');el('send').click();await tick()
 assert.equal(state.docs[0].body.directions[0].text,'작게')
 by('＋ 디렉',el('pages'));el('editor').querySelector('.cueInput').value='작게'
 by('디렉 저장',el('editor'));await tick()
 by('AI와 디렉',el('pages'))
 el('editor').querySelectorAll('.taskChoice')[1].click()
 enter('더 작게');el('send').click();await tick()
 el('chat').querySelector('.proposalLink').click()
 assert.equal(state.docs[0].body.cues[0].vocal,'작게')
 el('pages').querySelector('.noteProposal').value='숨을 조금만 섞기'
 by('선택한 1개 반영',el('pages'));await tick()
 assert.equal(state.docs[0].body.cues[0].vocal,'숨을 조금만 섞기')
 by('직전 디렉 반영 취소',el('pages'));await tick()
 assert.equal(state.docs[0].body.cues[0].vocal,'작게')
 by('대화에서 정리',el('pages'));await tick()
 el('chat').querySelectorAll('.proposalLink')[1].click()
 el('pages').querySelectorAll('.editLabel input')[1].click()
 by('선택한 1개 반영',el('pages'));await tick()
 assert.equal(state.docs[0].body.brief,'겨울 창가')
 assert.equal(state.docs[0].body.style,'')
 assert.equal(state.docs[0].body.lyrics,'첫 줄\n둘째 줄')
 assert.deepEqual(state.docs[0].body.locks,[0])
 el('preview').click()
 const engine=el('editor').querySelector('select')
 const sectionOption=el('editor').querySelector('input[type=checkbox]')
 assert.match(sectionOption.parentElement.textContent,/구간 디렉 1개 반영/)
 assert.ok(sectionOption.checked&&!sectionOption.parentElement.hidden)
 assert.match(el('editor').textContent,/ABC 자동 작곡/)
 engine.value='minimax';engine.onchange()
 assert.ok(sectionOption.parentElement.hidden)
 assert.doesNotMatch(el('editor').textContent,/ABC 자동 작곡/)
 engine.value='yue2';engine.onchange()
 assert.ok(!sectionOption.parentElement.hidden)
 by('원곡 만들기',el('editor'));await tick()
 assert.equal(renderCount,1)
 assert.ok(el('player'))
 assert.ok(el('sheet').querySelector('a').href.endsWith('/score/take1'))
 assert.match(el('sheet').textContent,/93 BPM/)
 by('목소리 입히기')
 assert.match(el('editor').textContent,/⑤ 발음 보정/)
 assert.match(el('editor').textContent,/사용할 수 있는 목소리가 없어요/)
 el('editor').close()
 by('1번 원곡 채택');await tick()
 by('1번 입력으로 재생성');by('새 테이크 만들기',el('editor'));await tick()
 el('tracks').querySelectorAll('.star')[1].click();await tick()
 assert.deepEqual(state.docs[0].body.stars,['take2/original'])
 assert.equal(state.docs[0].body.chosen,'take1/original')
 dom.window.close()
 const restored=await setup()
 assert.equal(restored.el('modelName').textContent,'Gemma 4 12B')
 assert.ok(restored.el('adopt').querySelector('a').href.endsWith('/audio/take1/original'))
 const trash=()=>restored.el('drafts').querySelector('.discard').click()
 trash();restored.by('취소',restored.el('editor'));assert.equal(restored.el('drafts').children.length,1)
 trash();restored.by('곡 삭제',restored.el('editor'));await tick()
 assert.equal(restored.el('drafts').children.length,0)
 assert.equal(restored.el('trash').hidden,false)
 assert.equal(current,null)
 restored.el('trash').click();restored.by('복구',restored.el('editor'));restored.by('복구',restored.el('editor'));await tick()
 restored.el('drafts').querySelector('button').click();await tick()
 restored.el('showTakes').click();await tick()
 assert.ok(restored.el('adopt').querySelector('a').href.endsWith('/audio/take1/original'))
 restored.by('음반에 담기');restored.by('＋ 새 음반')
 restored.el('editor').querySelector('input').value='저녁'
 restored.by('저장',restored.el('editor'));await tick()
 assert.deepEqual(state.docs[0].body.tracks,['take1/original'])
 restored.el('artistTab').click();restored.by('＋ 가수 등록')
 restored.el('editor').querySelector('input').value='봄'
 restored.by('저장',restored.el('editor'));await tick()
 assert.equal(state.docs[0].body.title,'봄')
 assert.equal(state.docs[0].body.voice,'')
 const spring=state.docs[0].id
 const editor=restored.el('editor')
 const chooseVoice=key=>{
   const voice=editor.querySelectorAll('select')[1]
   assert.equal(voice.options.length,3)
   voice.value=key
   voice.onchange()
   assert.equal(editor.querySelector('audio').getAttribute('src'),'/voice-sample/'+key)
 }
 restored.by('모델 연결',restored.el('other'))
 chooseVoice('guest-1')
 restored.by('저장',editor);await tick()
 assert.equal(state.docs[0].id,spring)
 assert.equal(state.docs[0].body.voice,'guest-1')
 restored.el('artistTab').click();restored.by('＋ 가수 등록')
 editor.querySelector('input').value='가을'
 chooseVoice('seoyun-1');chooseVoice('guest-1')
 restored.by('저장',editor);await tick()
 assert.equal(state.docs[0].body.voice,'guest-1')
 restored.by('새 곡 쓰기',restored.el('other'));await tick()
 assert.equal(restored.el('artistName').textContent,'가을')
 restored.w.setMode('lyrics')
 restored.enter('새벽에 남겨 둔 한 소절\n두 번째 줄')
 await restored.w.flush()
 restored.el('singer').click()
 const choices=[...editor.querySelectorAll('.list')]
 assert.equal(choices.filter(b=>b.textContent.includes('✓')).length,1)
 await choices.find(b=>b.textContent.includes('봄')).onclick()
 assert.equal(restored.el('artistName').textContent,'봄')
 assert.equal(restored.el('send').ariaLabel,'가사로 담기')
 assert.ok(restored.el('notebook').hidden)
 const priorChats=chatCount
 restored.el('text').dispatchEvent(new restored.w.KeyboardEvent('keydown',{key:'Enter',ctrlKey:true}))
 await tick()
 assert.equal(chatCount,priorChats)
 assert.equal(state.docs[0].body.lyrics,'새벽에 남겨 둔 한 소절\n두 번째 줄')
 restored.el('rename').click()
 editor.querySelector('input').value='그날'
 restored.by('저장',editor);await tick()
 assert.equal(state.docs[0].body.artistId,spring)
 assert.equal(state.docs[0].body.voice,'guest-1')
 restored.el('preview').click()
 assert.match(editor.textContent,/⑤ 발음 보정/)
 assert.match(editor.textContent,/코러스와 화음을 자동/)
 assert.equal(editor.querySelector('input[type=checkbox]'),null)
 editor.close()
 restored.w.toggleNotes(false)
 restored.enter('저장 실패 중에도 남아 있는 글')
 failSave=true
 await assert.rejects(restored.w.flush(),/서버에 연결/)
 assert.equal(restored.el('saveWarning').hidden,false)
 assert.equal(restored.el('text').value,'저장 실패 중에도 남아 있는 글')
 failSave=false
 await restored.el('retrySave').onclick()
 assert.equal(restored.el('saveWarning').hidden,true)
 assert.equal(restored.el('saved').textContent,'저장됨')
 assert.equal(state.docs[0].body.input,restored.el('text').value)
 const originalDoc=structuredClone(state.docs[0])
 await restored.w.openSong(originalDoc)
 await restored.el('drafts').querySelectorAll('.songEntry>button:first-child')[1].onclick()
 failSave=true
 await assert.rejects(restored.w.save(originalDoc),/서버에 연결/)
 failSave=false
 await restored.w.save()
 assert.ok(restored.el('saveWarning').hidden)
 await restored.w.openSong(originalDoc)
 assert.equal(restored.el('saved').textContent,'저장 실패')
 assert.equal(restored.el('saveWarning').hidden,false)
 await restored.el('retrySave').onclick()
 assert.ok(restored.el('saveWarning').hidden)
 restored.dom.window.close()
 const owner=state.docs.find(x=>x.id===spring)
 owner.body.voice=''
 owner.body.materials=['하나.wav','둘.wav'].map((name,i)=>({name,asset:String(i).repeat(32)+'.wav'}))
 const training=await setup()
 training.el('artistTab').click()
 training.by('목소리 학습',training.el('other'))
 const checkboxes=training.el('other').querySelectorAll('.vocalFile label:first-child input')
 assert.equal(checkboxes.length,2)
 checkboxes[0].click()
 training.el('other').querySelectorAll('.vocalSplit input')[1].click()
 training.by('목소리 학습 시작',training.el('other'))
 training.by('학습 시작',training.el('editor'));await tick()
 assert.equal(training.el('other').querySelector('progress').value,5)
 assert.equal(training.el('other').querySelector('progress').max,320)
 assert.match(training.el('other').querySelector('.jobDetail').textContent,/5 \/ 320/)
 const progress=training.el('other').querySelector('progress')
 jobs[0].progress.step=192
 await training.w.reloadVoices()
 assert.equal(progress.value,192)
 assert.match(training.el('other').querySelector('.jobDetail').textContent,/60%/)
 jobs[0].progress={phase:'preview',step:320,total:320}
 await training.w.reloadVoices()
 assert.equal(training.el('other').querySelector('.vocalJob progress'),null)
 assert.equal(training.el('other').querySelectorAll('.vocalJob .pulse i').length,5)
 jobs[0].status='done'
 models['rvc-'+jobId]={version:1,name:'봄 v1',artistId:spring,preview:true}
 await training.w.reloadVoices()
 assert.equal(training.el('other').querySelector('.vocalJob audio').getAttribute('src'),'/voice-sample/rvc-'+jobId)
 training.by('이 목소리 적용',training.el('other'));await tick()
 assert.equal(state.docs[0].body.voice,'rvc-'+jobId)
 training.by('새 곡 쓰기',training.el('other'));await tick()
 assert.equal(training.el('artistName').textContent,'봄')
 training.dom.window.close()
 state.docs=[1,2].map(i=>({id:String(i).repeat(32),rev:3,kind:'song',body:{title:'삭제 '+i,hidden:true,trashedAt:Date.now()/1000}}))
 state.takes=[]
 const bin=await setup()
 const dialog=bin.el('editor')
 bin.el('trash').click()
 assert.match(dialog.textContent,/30일/)
 assert.equal(dialog.querySelectorAll('.trashItem').length,2)
 bin.by('휴지통 비우기',dialog);bin.by('취소',dialog)
 assert.equal(state.docs.length,2)
 bin.by('영구 삭제',dialog);bin.by('영구 삭제',dialog);await tick()
 assert.equal(state.docs.length,1)
 bin.by('휴지통 비우기',dialog);bin.by('영구 삭제',dialog);await tick()
 assert.equal(state.docs.length,0)
 assert.equal(bin.el('trash').hidden,true)
 bin.dom.window.close()
 console.log('PASS chat, IME, review, lock, direction, generation, adoption, favorite, reopen, album, artist')
})().catch(e=>{console.error(e);process.exit(1)})
