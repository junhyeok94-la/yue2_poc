const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const {JSDOM,VirtualConsole} = require(require.resolve('jsdom',{paths:[path.resolve('outputs/ui-test')]}));
const home = path.resolve('outputs/training/gemma-answers-v2');
const err=[];
const vc=new VirtualConsole().on('jsdomError',e=>err.push(e.message));
const {window}=new JSDOM(fs.readFileSync(path.join(home,'comparison.html'),'utf8'),{runScripts:'dangerously',virtualConsole:vc});
const d=window.document;
const $=id=>d.getElementById(id);
const choose=(id,value)=>{$(id).value=value;$(id).onchange()};
const {rows,totals}=JSON.parse(fs.readFileSync(path.join(home,'results.json'),'utf8'));
assert.equal(rows.length,32);
assert.equal($('picker').options.length,32);
for(const r of rows){
  assert.ok($('prompt').textContent.includes(r.question));
  assert.equal($('pair').children.length,2);
  for(const [i,k] of ['before','after'].entries()){
    const card=$('pair').children[i];
    assert.ok(card.textContent.includes(r[k].answer.reply));
    assert.ok(card.textContent.includes(r[k].answer.lyrics||''));
    assert.equal(r.scores[k].length,r.target==='none'?0:3);
  }
  $('next').click()
}
for(const k of ['before','after']){
  assert.equal(totals[k].routes,rows.filter(r=>r[k].route===r.target).length);
  assert.equal(totals[k].metrics.reduce((a,b)=>a+b),rows.flatMap(r=>r.scores[k]).reduce((a,b)=>a+b))
}
$('blind').click();
assert.equal($('take').hidden,true);
assert.equal($('pair').firstChild.firstChild.textContent,'A');
$('vote').firstChild.click();
assert.equal($('take').hidden,false);
$('next').click();
assert.equal($('take').hidden,true);
$('prev').click();
assert.equal($('take').hidden,false);
$('control').click();
assert.equal($('picker').options.length,6);
assert.ok($('pair').firstChild.textContent.includes(rows[9].control.answer.reply));
$('plain').click();
choose('category','none');
assert.equal($('picker').options.length,8);
choose('category','');
choose('change','down');
assert.equal($('picker').options.length,totals.worse);
choose('change','route');
assert.equal($('picker').options.length,32-totals.sameRoute);
$('search').value='___noresults___';
$('search').oninput();
assert.equal($('pair').children.length,0);
assert.deepEqual(err,[]);
console.log('OK: 32 paired cards, scoring, votes, filters, 6 retrieval controls');
window.close();
