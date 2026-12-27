const {JSDOM}=require(require.resolve('jsdom',{paths:[require('path').join(__dirname,'../outputs/ui-test')]}))
const assert=require('node:assert/strict'),fs=require('fs')
const v3=process.argv[2]==='v3'
const sessions=v3||process.argv[2]==='v2'
const dir=v3?'outputs/training/music-director-v3/':'outputs/training/seoyun-gemma4-'+(sessions?'v2':'v1')+'/'
let exported
const dom=new JSDOM(fs.readFileSync(dir+'review.html','utf8'),{runScripts:'dangerously',url:'http://127.0.0.1',beforeParse(w){
 w.URL.createObjectURL=file=>{exported=file;return 'blob:local'}
 w.URL.revokeObjectURL=()=>{}
 w.HTMLAnchorElement.prototype.click=()=>{}
 w.HTMLElement.prototype.scrollIntoView=()=>{}
}})
const d=dom.window.document,el=id=>d.getElementById(id)
const choose=(id,v)=>{el(id).value=v;el(id).oninput()}
const count=()=>el('list').children.length
const button=s=>[...d.querySelectorAll('footer button')].find(x=>x.textContent===s)
assert.equal(count(),v3?120:96)
if(v3){
 assert.doesNotMatch(d.documentElement.outerHTML,/서윤|seoyun/i)
 assert.equal(el('ref').options.length,6)
 choose('ref','태연 〈INVU〉')
 assert.ok(count()>0)
 assert.ok(el('reference').querySelector('a').href.startsWith('https://music.bugs.co.kr/'))
 choose('song','다행이다')
 assert.equal(count(),4)
 button('다음').click()
 button('다음').click()
 assert.equal(el('revision').textContent,'[Chorus]\n다행이다\n너는 웃는 게 그대로야\n다행이다\n나도 좀 가르쳐 줘')
 assert.equal(el('revision').querySelector('b').textContent,'나도 좀 가르쳐 줘')
 choose('song','')
 for(const part of ['train','validation','test']){
   const text=fs.readFileSync(dir+part+'.jsonl','utf8')
   assert.doesNotMatch(text,/서윤|seoyun|한로로|태연|INVU|혁오|TOMBOY|NewJeans|Ditto|https:\/\//i)
   for(const row of text.trim().split('\n')){
     const input=JSON.parse(row).messages[1].content
     assert.equal(JSON.parse(input.split('\n')[0]).가수,'')
   }
 }
}
if(sessions){
 assert.match(el('page').textContent,/데려다줬는데/)
 button('다음').click()
 assert.match(el('page').textContent,/리듬만/)
 assert.match(el('page').textContent,/앞선 대화 1개/)
 choose('song','한 바퀴만 더')
 assert.equal(count(),6)
 choose('song','')
}
assert.ok(el('export').disabled)
button('채택').click()
assert.equal(el('export').disabled,false)
el('export').click()
const first=fs.readFileSync(dir+'train.jsonl','utf8').split('\n')[0]
assert.equal(exported.size,Buffer.byteLength(first+'\n'))
choose('query','허밍');assert.ok(count()>0&&count()<96)
choose('query','')
choose('mode','insert');assert.equal(count(),v3?7:sessions?6:3)
if(!sessions)assert.ok(el('page').textContent.includes('직전 제안'))
choose('mode','')
for(const split of ['validation','test']){
 choose('split',split);assert.equal(count(),v3?15:12);assert.ok(!button('채택'))
 el('export').click();assert.equal(exported.size,Buffer.byteLength(first+'\n'))
}
choose('split','train');button('보류').click();assert.ok(el('export').disabled)
dom.window.close()
console.log('PASS selection, split isolation and JSONL export')
