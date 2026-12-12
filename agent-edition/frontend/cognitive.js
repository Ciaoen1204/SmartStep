const cognitiveGames = {
  fruit:["歡樂水果園","辨識水果圖案，依照對照表採集水果。"],
  animal:["動物回家","觀察動物，選擇牠活動的代表環境。"],
  daily:["生活小幫手","先看生活情境，再選一件能解決問題的物品。"],
  color:["色彩迷宮","依照本題規則，判斷字體顏色或文字意思。"],
  forest:["森林記憶之旅","記住花朵出現的順序，再依序作答。"],
};
const animalOptions=["陸地","水中","天空","濕地"];
const colorNames=["紅色","藍色","綠色","黃色"];
const stroopZones = ["A","B","C","D"];
const colors=["#9c3f37","#315fa2","#326746","#816214"];
const flowerNames=["向日葵","藍鈴花","紅梅花","紫鳶尾"];
const fruitNames=["橘子","蘋果","香蕉","葡萄"];
const pick=items=>items[Math.floor(Math.random()*items.length)];
const shuffle=items=>items.map(value=>[Math.random(),value]).sort((a,b)=>a[0]-b[0]).map(([,value])=>value);
const animalPaths=[
  '<ellipse cx="31" cy="43" rx="21" ry="14"/><ellipse cx="42" cy="24" rx="11" ry="12"/><ellipse cx="37" cy="11" rx="4" ry="12"/><ellipse cx="48" cy="10" rx="4" ry="12"/><circle cx="47" cy="24" r="2" fill="#35443a"/>',
  '<ellipse cx="35" cy="32" rx="20" ry="14"/><path d="M18 32 4 18v28z"/><circle cx="44" cy="28" r="2" fill="#35443a"/>',
  '<path d="M4 19q21 1 28 14Q43 7 61 9 55 27 38 40l5 13-12-7-14 4 8-12Q10 32 4 19Z"/><circle cx="43" cy="27" r="2" fill="#35443a"/>',
  '<ellipse cx="32" cy="39" rx="24" ry="15"/><circle cx="19" cy="25" r="9"/><circle cx="45" cy="25" r="9"/><circle cx="19" cy="24" r="2" fill="#35443a"/><circle cx="45" cy="24" r="2" fill="#35443a"/><path d="M22 41q10 7 20 0" fill="none"/>'
];
const shapePaths=['<circle cx="32" cy="32" r="22"/>','<path d="m32 8 25 46H7Z"/>','<rect x="11" y="11" width="42" height="42"/>','<path d="m32 5 8 17 19 3-14 13 4 20-17-10-17 10 4-20L5 25l19-3Z"/>'];
function stroopQuestions({mode="mixed", incongruentRatio=.8, maxRun=3, random=Math.random}={}) {
  let previous = null;
  let consecutive = 0;
  return () => {
    const rule = mode === "color_only" ? "color" : mode === "word_only" ? "word"
      : consecutive >= maxRun ? (previous.rule === "color" ? "word" : "color")
      : random() < .5 ? "color" : "word";
    const isIncongruent = random() < incongruentRatio;
    const candidates = [];
    for (let color=0; color<4; color++) for (let word=0; word<4; word++) {
      if ((color !== word) !== isIncongruent) continue;
      if (previous?.rule === rule && previous.color === color && previous.word === word) continue;
      candidates.push({color,word});
    }
    const {color,word} = candidates[Math.floor(random()*candidates.length)];
    consecutive = previous?.rule === rule ? consecutive+1 : 1;
    previous = {rule,color,word};
    const correctOption = stroopZones[rule === "color" ? color : word];
    const label = rule === "color" ? "按字體顏色" : "按文字意思";
    return {
      rule, stimulusColor:colorNames[color], stimulusWord:colorNames[word],
      isIncongruent, correctOption, target:correctOption, label,
      category:`${label}・${isIncongruent ? "干擾" : "一致"}`,
      options:colorNames,
      html:`<strong class="stroop-word" style="color:${colors[color]}">${colorNames[word]}</strong>`,
    };
  };
}
function artSvg(shape,fill){return `<svg viewBox="0 0 64 64" aria-hidden="true" fill="${fill}" stroke="#3b5442" stroke-width="2">${shape}</svg>`;}
function cognitiveIcon(game,index){
  if(game==="fruit")return gameIcon("fruit",["D","A","B","C"][index]);
  if(game==="animal")return artSvg(animalPaths[index],["#d4b7a0","#e0a76b","#aec6db","#9bb67d"][index]);
  if(game==="color")return artSvg(shapePaths[0],colors[index]);
  if(game==="forest")return artSvg(FLOWER(["#dfb851","#8eb7ce","#bd665a","#a085bd"][index])
    .replace(/r="11"/g,["r=\"12\"","r=\"8\"","r=\"10\"","r=\"6\""][index]),"#acba85");
  return artSvg('<path d="M10 28 32 9l22 19v25H10z"/><path d="M26 53V35h12v18" fill="#f5e9d7"/>',"#c6a17c");
}
function itemIcon(label){
  const forms=[
    [/雨傘/,'<path d="M6 32Q32-5 58 32H6Z"/><path d="M32 32v18q0 12 9 6" fill="none"/>'],
    [/牙刷/,'<path d="m12 51 28-29 6 5-29 29z"/><path d="m36 18 11-11 12 11-11 11z"/>'],
    [/水|杯/,'<path d="M13 19h39l-7 36H20Z"/><path d="M17 32q9-5 16 0t15 0" fill="none"/>'],
    [/枕/,'<rect x="7" y="18" width="50" height="31" rx="10"/><path d="m13 23 8 6m29 13-6-5" fill="none"/>'],
    [/時鐘|鬧鐘/,'<circle cx="32" cy="32" r="24"/><path d="M32 15v17l13 6" fill="none"/>'],
    [/外套|泳衣/,'<path d="m21 8 11 10L43 8l15 13-8 14-7-4v24H21V31l-7 4-8-14Z"/><path d="M32 18v37" fill="none"/>'],
    [/掃把/,'<path d="m33 36 15-30 5 3-15 30z"/><path d="M28 33 42 41l-7 18-21-10z"/>'],
    [/燈/,'<path d="M17 10h30l9 32H8z"/><path d="M32 43v13m-12 0h24" fill="none"/>'],
    [/剪刀/,'<circle cx="18" cy="46" r="9"/><circle cx="46" cy="46" r="9"/><path d="m18 38 30-29m-2 29L16 9" fill="none"/>'],
    [/旗|尺|筆|掃|匙|筷|夾|梳/,'<path d="M13 49 44 11l10 8-31 38z"/><path d="m37 21 6 4m-13 5 6 5" fill="none"/>'],
    [/封|書|紙|曆/,'<rect x="9" y="13" width="46" height="38" rx="4"/><path d="M11 18 32 35l21-17" fill="none"/>'],
  ];
  const shape=forms.find(([pattern])=>pattern.test(label))?.[1];
  return shape?artSvg(shape,"#b4c4a2"):"";
}
function cognitiveScene(game){
  if(game==="fruit"||game==="forest"||game==="garden")return landscape(game);
  const scenes={
    animal:'<path d="M0 221Q200 107 440 213T800 178v142H0Z" fill="#a5b981"/><ellipse cx="570" cy="237" rx="201" ry="57" fill="#9ac2cb"/><ellipse class="ripple" cx="570" cy="237" rx="84" ry="20" fill="none" stroke="#e5f2ec" stroke-width="3"/><path d="M97 223V90" stroke="#886744" stroke-width="15"/><circle cx="97" cy="89" r="54" fill="#88a476"/><ellipse cx="705" cy="242" rx="36" ry="12" fill="#72956c"/>',
    daily:'<path d="M90 295V100l310-58 310 58v195Z" fill="#dfcbad"/><path d="M0 293h800v27H0Z" fill="#af956e"/><rect x="120" y="124" width="179" height="107" rx="8" fill="#aac5ca"/><path d="M209 124v107m-89-53h179" stroke="#f4efe2" stroke-width="9"/><path d="M555 291V132h105v159Z" fill="#ae8765"/><g class="ripple" transform="translate(416 183)"><circle cy="-28" r="31" fill="#debfa0"/><path d="M-30-36q23-42 60 0" fill="#5f5142"/><path d="M-39 68q0-74 39-66 39-8 39 66" fill="#8ca78a"/><circle cx="-10" cy="-26" r="3"/><circle cx="10" cy="-26" r="3"/></g>',
    color:[0,1,2,3].map((i)=>`<g transform="translate(${72+i*175} 99)"><path d="M0 170V40Q50-30 100 40v130Z" fill="${colors[i]}"/><path d="M12 170V48Q50-9 88 48v122Z" fill="#ebdfc4"/><path d="M50 170v45" stroke="${colors[i]}" stroke-width="10"/></g>`).join(""),
  };
  return `<svg class="landscape" viewBox="0 0 800 320" aria-hidden="true"><path d="M0 0h800v320H0Z" fill="#f0ead5"/><g class="drifting" fill="#faf7ea"><ellipse cx="146" cy="60" rx="66" ry="17"/><ellipse cx="620" cy="54" rx="72" ry="18"/></g>${scenes[game]}</svg>`;
}
async function loadCognitiveBank(game){
  if(!["animal","daily"].includes(game))return [];
  const response=await fetch(`/data/${game}-questions.json`);
  if(!response.ok)throw Error("無法載入題庫");
  return response.json();
}
function cognitiveQuestion(game,level,zones,bank,followUp=false){
  const letters=[..."ABCD"];
  let i=letters.indexOf(pick(zones));
  if(game==="fruit"){
    if(level===1)return {target:letters[i],options:fruitNames,category:fruitNames[i],
      label:"看中文，踩出對應的水果",html:`<strong class="fruit-word">${fruitNames[i]}</strong>`};
    if(level===2 && zones.length===4){
      const counts = shuffle([1,2,3,4]);
      const count = counts[i];
      const order = shuffle([0,1,2,3].flatMap(index=>Array(counts[index]).fill(index)));
      return {target:letters[i], options:fruitNames, category:"水果數量辨識",
        label:`哪一種水果剛好有 ${count} 個？`,
        html:`<div class="fruit-count-grid">${order.map(index=>cognitiveIcon(game,index)).join("")}</div>`};
    }
    const order=level===0?[i]:shuffle([0,1,2,3]);
    return {target:letters[i],options:fruitNames,category:fruitNames[i],
      label:level===2?["選出橙色、帶葉的柑橘","選出帶葉、外形像心形的水果","選出彎彎的黃色水果","選出一整串的小果實"][i]:"辨識畫面中的水果",
      html:order.map(n=>`<i class="${level===1&&n===i?"object-focus":""}">${cognitiveIcon(game,n)}</i>`).join("")};
  }
  if(game==="animal"){
    const animal=pick(bank.filter(q=>q.correct_zone===letters[i]&&(level!==0||q.base)));
    if(level===2&&zones.length===4){
      const candidates=shuffle(letters.map(zone=>pick(bank.filter(q=>q.correct_zone===zone&&q.base))));
      return {target:letters[candidates.findIndex(q=>q.correct_zone===animal.correct_zone)], options:candidates.map(q=>q.stimulus),
        category:"動物雙線索",label:["哪隻動物有長耳朵，而且在陸地活動？","哪隻動物用鰭游泳，而且用鰓呼吸？","哪隻動物有羽毛，而且會飛行？","哪隻動物會在荷葉旁跳躍，而且幼體是蝌蚪？"][i],
        html:candidates.map(q=>`<i>${cognitiveIcon(game,letters.indexOf(q.correct_zone))}</i>`).join(""), icons:candidates.map(q=>letters.indexOf(q.correct_zone))};
    }
    return {target:letters[i],options:animalOptions,label:level===1?"找出畫面中動物的代表環境":"牠適合在哪裡活動？",category:animalOptions[i],
      html:`<i>${cognitiveIcon(game,i)}</i><b>${animal.stimulus}</b>`};
  }
  if(game==="daily"){
    const rainStep = {id:"daily-rain-1",question:"第一步：出門前，拿什麼遮雨？",stimulus:"約好的時間快到了，窗外正在下雨。",answer:"雨傘",options:["雨傘","掛鐘","餐盤","浴巾"],category:"雨天出門・準備",success_animation:"拿好雨傘，再準備鞋子。",hint:"想想哪件物品能遮雨。"};
    const shoesStep = {id:"daily-rain-2",question:"第二步：有些路面潮濕，穿什麼比較合適？",stimulus:"雨傘已經拿好，門外有積水。",answer:"防滑雨鞋",options:["防滑雨鞋","室內拖鞋","毛襪","紙鞋套"],category:"雨天出門・完成",success_animation:"換好防滑雨鞋，準備出門。",hint:"選適合戶外濕地的鞋。"};
    const q=followUp?shoesStep:level===2&&Math.random()<.4?rainStep:pick(bank.filter(q=>q.difficulty===["easy","normal","hard"][level]));
    const others=shuffle(q.options.filter(v=>v!==q.answer));
    const options=letters.map((_,n)=>n===i?q.answer:others.shift());
    return {id:q.id,target:letters[i],options,label:q.question,present:q.stimulus,category:q.category,
      html:"",success:q.success_animation,hint:q.hint,followUp:q.id==="daily-rain-1"};
  }
}
