const assert=require('node:assert/strict')
const fs=require('fs')
const {JSDOM}=require(require.resolve('jsdom',{paths:[require('path').join(__dirname,'../outputs/ui-test')]}))
const dir='outputs/training/music-tools-v2/'
const dom=new JSDOM(fs.readFileSync(dir+'review.html','utf8'),{runScripts:'dangerously',url:'http://localhost/'})
const w=dom.window, el=id=>w.document.getElementById(id)
const set=(id,v)=>{el(id).value=v;el(id).oninput()}
const count=()=>el('list').children.length
assert.equal(count(),288)
set('split','test')
assert.equal(count(),32)
set('route','both')
assert.equal(count(),8)
el('card').querySelector('button').click()
assert.equal(el('save').disabled,true)
set('split','train')
assert.equal(count(),56)
set('q','이 손은 누구 거예요')
assert.equal(count(),1)
el('card').querySelector('button').click()
assert.equal(el('save').disabled,false)
let text
w.URL.createObjectURL=blob=>{text=blob.raw;return 'blob:local'}
w.Blob=class{constructor(parts){this.raw=parts.join('')}}
w.HTMLAnchorElement.prototype.click=function(){}
el('save').click()
assert.equal(text.trim().split('\n').length,1)
assert.ok(fs.readFileSync(dir+'train.jsonl','utf8').split(/\r?\n/).map(s=>s&&JSON.stringify(JSON.parse(s))).includes(text.trim()))
set('q','');set('split','');set('route','');set('check','miss')
assert.ok(count()>0)
set('check','lookup')
assert.ok(count()>0)
dom.window.close()
console.log('PASS review, mismatch filters, train-only export')
