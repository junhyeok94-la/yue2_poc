// Optional local integration test. Requires a running chorus server and Ollama.
const assert=require('node:assert/strict');
const path=require('node:path');
const {JSDOM}=require(require.resolve('jsdom',{paths:[process.env.MUSIC_STUDIO_TEST_DEPS||path.join(__dirname,'../outputs/ui-test')]}));
const url='http://127.0.0.1:7881/';
(async()=>{
 const dom=new JSDOM(await (await fetch(url)).text(),{url,runScripts:'dangerously'});
 const w=dom.window, el=id=>w.document.getElementById(id);
 w.HTMLElement.prototype.scrollIntoView=()=>{};
 w.fetch=(route,opts)=>fetch(new URL(route,url),opts);
 await el('demo').onclick();
 assert.equal(el('map').children.length,10,el('status').textContent);
 el('accept').click();
 await el('render').onclick();
 assert.ok(el('takes').querySelector('audio')?.src.length>500000,el('status').textContent);
 el('lines').firstChild.click();
 el('message').value='첫 줄을 같은 다섯 글자로 더 담담하게 바꿔줘';
 await el('send').onclick();
 assert.equal(el('chat').children.length,2,el('status').textContent);
 if(!el('proposal').hidden)el('accept').click();
 assert.equal(el('lines').querySelectorAll('button')[1].textContent,'이제 건널게');
 console.log('PASS · 10 notes, guide audio, local chat, preserved second line');
 dom.window.close();
})().catch(e=>{console.error(e);process.exitCode=1});
