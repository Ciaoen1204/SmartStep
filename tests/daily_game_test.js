const assert=require('node:assert/strict');
const fs=require('node:fs');
const {createDailyQuestionDeck,dailyOptionIcon,rain,shoes}=require('../frontend/daily-game.js');
const bank=JSON.parse(fs.readFileSync('frontend/data/daily-questions.json','utf8'));
const signature=q=>q.question.normalize('NFKC').replace(/[\s！？?！。，、]/g,'');
assert.equal(bank.length,96);
assert.equal(new Set(bank.map(q=>q.id)).size,96);
assert.equal(new Set(bank.map(signature)).size,96);
for(const q of [...bank,rain,shoes]){
  assert.equal(q.options.length,4,q.id);
  assert.equal(new Set(q.options).size,4,q.id);
  assert.ok(q.options.includes(q.answer),q.id);
  const icons=q.options.map(label=>dailyOptionIcon(label));
  assert.ok(icons.every(svg=>svg.includes('<svg')&&!svg.includes('unmapped')),q.id);
  assert.equal(new Set(icons.map(svg=>svg.match(/data-daily-icon="([^"]+)/)[1])).size,4,q.id);
}
for(let level=0;level<3;level++){
  const deck=createDailyQuestionDeck(bank,level,{random:()=>.2}),ids=[],prompts=[];
  let q,followUp=false;
  while(q=deck.next(['A','B','C','D'],followUp)){
    ids.push(q.id);prompts.push(q.label);followUp=q.followUp;
    const source=[...bank,rain,shoes].find(b=>b.id===q.id);
    assert.equal(q.options['ABCD'.indexOf(q.target)],source.answer);
    assert.ok(q.present.length>0);
  }
  assert.ok(ids.length>=32);assert.equal(new Set(ids).size,ids.length);assert.equal(new Set(prompts).size,prompts.length);
  assert.equal(deck.next(['A']),null);
  const fresh=createDailyQuestionDeck(bank,level);
  assert.ok(fresh.next(['A']).id);
}
const modified=[bank[0],{...bank[0],id:'duplicate-id',question:bank[0].question+'  '}];
const duplicateDeck=createDailyQuestionDeck(modified,0);
assert.ok(duplicateDeck.next(['A']));assert.equal(duplicateDeck.next(['A']),null);
assert.ok(dailyOptionIcon('<script>').includes('&lt;script&gt;'));
assert.deepEqual(require('../agent-edition/frontend/daily-game.js').aliases,require('../frontend/daily-game.js').aliases);
console.log('Daily game passed: 96 unique prompts, complete/distinct option icons, correct answer mapping, no-repeat decks, exhaustion and session reset.');
