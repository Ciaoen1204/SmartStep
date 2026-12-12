const assert = require('node:assert/strict');
const {metrics,quantile,condition,halves,csv} = require('../frontend/analysis.js');
const event=(task_id,reaction_time,is_correct=1,actual_zone='A',extra={})=>({task_id,reaction_time,is_correct,actual_zone,...extra});
const close=(actual,expected)=>assert.ok(Math.abs(actual-expected)<1e-8,`${actual} != ${expected}`);
const trials=[event(1,100),event(2,200),event(3,300),event(4,400),event(5,900,0),event(6,null,0,null),event(7,null,1,null,{trial_type:'nogo'})];
const m=metrics(trials);
assert.equal(m.n,7);assert.equal(m.rtN,4);assert.equal(m.correct,5);
assert.equal(m.mean,250);assert.equal(m.median,250);assert.equal(m.iqr,150);assert.equal(m.p90,370);
close(m.sd,Math.sqrt(50000/3));close(m.accuracy,500/7);
assert.equal(m.fastest,100);assert.equal(m.slowest,400);
assert.equal(metrics([]).median,null);assert.equal(metrics([]).accuracy,null);
assert.equal(metrics([event(1,0)]).mean,0);assert.equal(metrics([event(1,0)]).cv,null);
assert.equal(metrics([event(1,100)]).sd,null);
assert.equal(metrics([event(1,NaN),event(2,Infinity),event(3,-1),event(4,'200')]).rtN,0);
const go=metrics([event(1,100,1,'A',{trial_type:'go'}),event(2,null,0,null,{trial_type:'go'}),event(3,200,0,'B',{trial_type:'go'}),event(4,null,1,null,{trial_type:'nogo'}),event(5,100,0,'A',{trial_type:'nogo'})]);
close(go.goHit,100/3);close(go.omission,100/3);assert.equal(go.commission,50);assert.equal(go.rejection,50);assert.equal(go.rtN,1);
assert.equal(halves([event(1,200)]),null);
const split=halves([event(3,300),event(1,100),event(2,200)]);
assert.equal(split[0].n,1);assert.equal(split[0].median,100);assert.equal(split[1].n,2);assert.equal(split[1].median,250);
assert.notEqual(condition({user_id:1}),condition({user_id:2}));
for(const key of ['game_mode','difficulty','input_mode','ruleset','format','assisted','pace','time_limit']){
 assert.notEqual(condition({user_id:1}),condition({user_id:1,[key]:key==='assisted'?true:'different'}));
}
const output=csv([{id:'safe',events:trials}]);
assert.equal(output.charCodeAt(0),0xfeff);assert.equal(output.split('\r\n').length,2);
assert.ok(csv([{id:'=formula',events:[]}]).includes("'=formula"));
assert.equal(quantile([400,100,300,200],.5),250);
assert.deepEqual(require('../agent-edition/frontend/analysis.js').metrics(trials),m);
console.log('Analysis metrics passed: missing values, Go/No-Go, sample deviation, percentiles, grouping, halves and CSV.');
