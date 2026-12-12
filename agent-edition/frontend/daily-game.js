/* Daily-life choices use object pictures and a fresh, non-repeating deck per session. */
(() => {
  const shapes={
    umbrella:'<path fill="#e4b754" d="M5 31a27 27 0 0 1 54 0H5Z"/><path d="M32 31v19q0 11 9 5" fill="none"/>',
    toothbrush:'<path fill="#8ab5c2" d="m11 52 27-28 6 6-27 28z"/><path fill="#faf6e7" d="m34 20 13-13 12 12-13 13z"/><path d="m41 14 12 12m-7-16 12 12"/>',
    water:'<path fill="#c4e2eb" d="M15 12h34l-5 44H20Z"/><path fill="#79b6d1" d="M18 30q8-5 14 0t14 0l-3 24H21Z"/>',
    cup:'<path fill="#e5b875" d="M12 17h32v36H12Z"/><path d="M44 22h6q15 12 0 23h-6" fill="none"/>',
    pillow:'<rect x="6" y="17" width="52" height="34" rx="10" fill="#c5b7da"/><path d="m11 21 9 6m32 20-8-6" fill="none"/>',
    coat:'<path fill="#bd8665" d="m22 7 10 9L42 7l16 14-9 16-6-5v25H21V32l-6 5L6 21Z"/><path d="M32 16v41M23 7l9 19L42 7" fill="none"/>',
    swimsuit:'<path fill="#c38da9" d="m20 8 8 10h8l8-10 8 9-10 16 4 24H18l4-24L12 17Z"/><path d="M22 36h20" fill="none"/>',
    lamp:'<path fill="#edcf7c" d="M19 8h26l11 31H8Z"/><path d="M32 40v16m-14 0h28" fill="none"/>',
    broom:'<path d="m34 34 17-28 5 3-17 29Z" fill="#bb9872"/><path fill="#d6c17e" d="m27 30 18 12-9 17-25-15Z"/><path d="m22 39 17 12m-21-7 17 12"/>',
    clock:'<circle cx="32" cy="32" r="25" fill="#e4d1a0"/><circle cx="32" cy="32" r="20" fill="#fffdf0"/><path d="M32 16v16l14 7" fill="none"/>',
    alarm:'<circle cx="32" cy="34" r="22" fill="#e0a583"/><path d="M32 20v14l12 6M14 55l-5 5m41-5 5 5" fill="none"/><path d="M5 14 17 4l8 9-13 10Zm34-1 8-9 12 10-7 9Z" fill="#8eb5bc"/>',
    timer:'<circle cx="32" cy="36" r="22" fill="#b7cca4"/><rect x="25" y="3" width="14" height="9" rx="2"/><path d="M32 17v19l12-8" fill="none"/>',
    scissors:'<circle cx="17" cy="47" r="10" fill="#d8997f"/><circle cx="47" cy="47" r="10" fill="#d8997f"/><path d="m17 38 31-31m-1 31L16 7" fill="none" stroke-width="4"/>',
    ruler:'<path fill="#e4c06d" d="m7 44 38-37 13 14-38 36Z"/><path d="m17 35 7 7m2-16 7 7m2-16 7 7"/>',
    tape:'<ellipse cx="31" cy="28" rx="24" ry="20" fill="#d8ba7a"/><ellipse cx="31" cy="28" rx="12" ry="10" fill="#fffdf5"/><path d="M54 29v24H35V42" fill="#e5d6aa"/>',
    glue:'<path fill="#dfb666" d="M18 23h28v34H18Z"/><path fill="#7dadaf" d="M23 15h18v9H23Zm4-11h10v11H27Z"/><path d="M23 38h18"/>',
    chopsticks:'<path d="m17 57 19-50m-8 51L47 9" stroke="#a4744a" stroke-width="5" fill="none"/>',
    spoon:'<ellipse cx="32" cy="18" rx="11" ry="14" fill="#b3c6ce"/><path d="M32 32v26" stroke-width="6"/>',
    ladle:'<path d="M37 6v31" stroke-width="6"/><path fill="#b3c6ce" d="M12 35h39q0 24-20 24T12 35Z"/>',
    fork:'<path d="M21 6v20q11 12 22 0V6M32 6v51" stroke-width="4" fill="none"/>',
    towel:'<path fill="#b6cfd0" d="M10 11h37v40H10Z"/><path fill="#d0e2e0" d="M18 19h36v39H18Z"/><path d="M23 47h26M23 51h26"/>',
    clothespin:'<path fill="#b78b67" d="m21 6 15 3-4 23 13 22-13 7-9-24-8-2Z"/><circle cx="29" cy="32" r="5" fill="#d5d5c8"/>',
    sunglasses:'<path fill="#414b50" d="M6 23h22v20H11ZM36 23h22l-5 20H36Z"/><path d="M28 27h8M6 23 2 15m56 8 4-8" fill="none"/>',
    goggles:'<rect x="6" y="21" width="23" height="22" rx="7" fill="#b7e0e9"/><rect x="35" y="21" width="23" height="22" rx="7" fill="#b7e0e9"/><path d="M29 29h6M6 24 2 13m56 11 4-11" fill="none"/>',
    earplugs:'<path d="M17 16q-13 4-8 18l7 11 12-6-8-12Z" fill="#edba73"/><path d="M46 16q13 4 8 18l-7 11-12-6 8-12Z" fill="#edba73"/><path d="M22 43q10 19 20 0" fill="none"/>',
    envelope:'<rect x="6" y="15" width="52" height="36" rx="3" fill="#e6d6ae"/><path d="m7 16 25 20 25-20M7 50l19-19m31 19L38 31" fill="none"/>',
    key:'<circle cx="20" cy="21" r="13" fill="#e4c266"/><circle cx="20" cy="21" r="5" fill="#fffdf5"/><path d="m29 30 24 24m-9-14-6 6m13-7-7 7" stroke-width="6" fill="none"/>',
    eraser:'<path fill="#d99591" d="m7 38 25-28 25 23-19 23H26Z"/><path fill="#d4dcd7" d="m18 26 25 23-6 7H26L7 38Z"/>',
    clip:'<path d="m22 39 17-19q10-10 15 0 3 5-3 12L28 57Q9 68 6 48L35 9q15-15 25 0" fill="none" stroke="#8298a1" stroke-width="4"/>',
    batteryOld:'<rect x="22" y="9" width="22" height="49" rx="3" fill="#aaa99a"/><path d="M28 5h10v4H28Z"/><path d="m25 30 15 15m0-15L25 45" stroke="#9b6657"/>',
    batteryPair:'<g fill="#9bb98b"><rect x="5" y="13" width="22" height="45" rx="3"/><rect x="37" y="13" width="22" height="45" rx="3"/></g><path d="M11 8h10v5H11Zm32 0h10v5H43Z"/><path d="M11 27h10m-5-5v10m27-5h10m-5-5v10"/>',
    batteryMixed:'<rect x="7" y="10" width="19" height="48" rx="3" fill="#c1b4a1"/><rect x="36" y="24" width="20" height="34" rx="3" fill="#e2ac6d"/><path d="M11 6h10v4H11Zm30 14h10v4H41Z"/>',
    fridge:'<rect x="13" y="5" width="39" height="55" rx="4" fill="#b4cdd1"/><path d="M13 25h39M21 14v6m0 13v13" stroke-width="3"/>',
    thermometer:'<path d="M27 11a6 6 0 0 1 12 0v28a12 12 0 1 1-12 0Z" fill="#d9e7df"/><path d="M33 21v26" stroke="#c56d63" stroke-width="5"/><circle cx="33" cy="49" r="7" fill="#c56d63"/><path d="M42 18h7m-7 9h5m-5 9h7"/>',
    waterThermometer:'<path fill="#a8ccd8" d="M10 46q8-8 16 0t16 0 15 0v13H10Z"/><path fill="#e5ede6" d="M29 9h10v32a9 9 0 1 1-10 0Z"/><path d="M34 18v29" stroke="#c56d63" stroke-width="4"/>',
    plate:'<ellipse cx="32" cy="33" rx="27" ry="20" fill="#d3dcbc"/><ellipse cx="32" cy="33" rx="19" ry="12" fill="#f8f0dc"/>',
    placemat:'<path fill="#cda77a" d="M5 15h54v39H5Z"/><path d="M9 20h46M9 27h46M9 34h46M9 41h46M9 48h46M14 15v39m12-39v39m12-39v39m12-39v39" stroke="#af875c"/>',
    coaster:'<ellipse cx="32" cy="40" rx="24" ry="11" fill="#b79a75"/><ellipse cx="32" cy="36" rx="24" ry="11" fill="#dfc8a0"/>',
    hat:'<path fill="#d7b773" d="M19 35V17q13-13 26 0v18Z"/><ellipse cx="32" cy="39" rx="28" ry="9" fill="#e6c98b"/><path d="M19 29h26" stroke="#9b7556" stroke-width="5"/>',
    swimcap:'<path fill="#94baca" d="M8 43q0-36 25-36t25 36L45 53l-9-10-10 8-10-8Z"/><path d="M16 34h34" fill="none"/>',
    book:'<path fill="#e3cca0" d="M5 11q14-5 27 3 13-8 27-3v44q-14-5-27 3-13-8-27-3Z"/><path d="M32 14v44M11 22h13m-13 9h13m16-9h13m-13 9h13" fill="none"/>',
    calendar:'<rect x="9" y="12" width="46" height="46" rx="3" fill="#f3e7c9"/><path d="M9 24h46M21 5v13M43 5v13" stroke="#a75e54" stroke-width="4"/><path d="M18 33h6m8 0h6m8 0h2M18 43h6m8 0h6"/>',
    backpack:'<rect x="15" y="13" width="36" height="45" rx="10" fill="#9bad85"/><path d="M25 13V6h16v7" fill="none"/><rect x="21" y="34" width="24" height="17" rx="4" fill="#d4c797"/><path d="M10 23 6 51m50-28 4 28"/>',
    pencilcase:'<rect x="5" y="22" width="54" height="27" rx="8" fill="#cfb1b3"/><path d="M9 30h46m-7-3v9"/>',
    folder:'<path fill="#d6b76c" d="M5 13h22l6 7h26v37H5Z"/><path d="M5 28h54" fill="none"/>',
    pencil:'<path fill="#dfbc5e" d="m12 43 30-34 12 11-30 33-16 6Z"/><path fill="#efd8b3" d="m12 43-4 16 16-6Z"/><path d="m38 14 12 11"/>',
    marker:'<path fill="#c17677" d="m9 46 29-33 14 12-29 33Z"/><path fill="#e7b8a1" d="m38 13 7-8 14 12-7 8Z"/><path d="m17 37 14 12"/>',
    highlighter:'<path fill="#ddce67" d="m10 45 28-31 17 15-27 29-18-5Z"/><path fill="#739979" d="m38 14 7-9 13 11-3 13Z"/>',
    sharpener:'<path fill="#aac3c6" d="m9 19 32-9 15 12v31l-32 8-15-12Z"/><ellipse cx="27" cy="27" rx="9" ry="6" fill="#576c69"/><path d="M24 38v23m0-23 32-16"/>',
    ink:'<rect x="16" y="20" width="34" height="37" rx="6" fill="#5d7c99"/><rect x="21" y="9" width="24" height="11" rx="2" fill="#777b72"/><path d="M24 31h18v14H24Z" fill="#e5dec5"/>',
    mirror:'<ellipse cx="31" cy="23" rx="19" ry="20" fill="#bdd8e0"/><path d="M26 43h10v17H26Z" fill="#d7a88d"/><path d="m21 25 17-14" stroke="#f4fcfa"/>',
    comb:'<path d="M10 17h44v9H10ZM13 26v25m7-25v25m7-25v25m7-25v25m7-25v25m7-25v25" fill="#bd9378" stroke-width="4"/>',
    slippers:'<path fill="#c2b0d4" d="M9 15q6-8 13 0l4 35q-8 14-16 0Z"/><path fill="#b0c6d4" d="M39 15q6-8 13 0l3 35q-8 14-16 0Z"/><path d="M9 29h15m15 0h15" stroke-width="5"/>',
    shoes:'<path fill="#b38c68" d="M6 22h18l5 14 29 9v13H6Z"/><path d="M7 51h49M26 31l-8 5m13 1-8 4" fill="none"/>',
    boots:'<path fill="#a5b780" d="M10 7h23v29l25 9v13H9Z"/><path d="M11 15h20M10 51h46" stroke-width="4"/>',
    socks:'<path fill="#dab9a2" d="M16 5h23v28l-4 19q-6 15-19 7-13-8-2-18l2-4Z"/><path d="M17 14h21" stroke="#9cad87" stroke-width="6"/>',
    paperShoes:'<path fill="#f3ead8" d="m5 30 14-11 15 17 23 8-4 14H8Z"/><path d="m15 26 3 26m10-18 2 18m10-11 1 11" fill="none"/>',
    hanger:'<path d="M27 14q-2-13 9-10 10 4-2 13v8L6 48h54L34 25" fill="none" stroke="#a48669" stroke-width="4"/>',
    table:'<path fill="#b99875" d="M5 19h54v12H5Z"/><path d="M13 31v28m38-28v28" stroke-width="6"/>',
    sofa:'<rect x="12" y="18" width="41" height="28" rx="8" fill="#aabd9a"/><rect x="6" y="31" width="53" height="21" rx="5" fill="#c0ccab"/><path d="M14 53v7m38-7v7M32 22v22"/>',
    shoeCabinet:'<rect x="9" y="9" width="46" height="49" rx="3" fill="#b99b7b"/><path d="M9 27h46M9 43h46"/><path d="m17 20 10 3m9-5 10 4m-29 14 10 3m9-5 10 4" stroke="#e9dcc0" stroke-width="4"/>',
    microwave:'<rect x="5" y="16" width="54" height="35" rx="4" fill="#c8cebd"/><rect x="10" y="22" width="32" height="23" fill="#94b7bd"/><circle cx="51" cy="28" r="3"/><circle cx="51" cy="40" r="3"/>',
    box:'<rect x="8" y="22" width="48" height="33" rx="6" fill="#bdd7cf"/><rect x="5" y="16" width="54" height="9" rx="3" fill="#94b6b4"/>',
    card:'<rect x="5" y="16" width="54" height="35" rx="5" fill="#a7c5ad"/><path d="M5 27h54" stroke="#719784" stroke-width="5"/><rect x="12" y="35" width="12" height="8" fill="#e6cd81"/>',
    coins:'<circle cx="23" cy="33" r="18" fill="#dcb957"/><circle cx="43" cy="39" r="17" fill="#e8cc79"/><path d="M23 24v18m20-11v17"/>',
    doorbell:'<rect x="20" y="5" width="26" height="55" rx="5" fill="#c0c8bc"/><circle cx="33" cy="35" r="9" fill="#e6d3a0"/><path d="M27 15h12"/>',
    elevator:'<rect x="10" y="6" width="44" height="53" rx="4" fill="#b7c8c9"/><path fill="#74957c" d="m32 14 11 14H21Z"/><path fill="#b37b69" d="m32 50 11-14H21Z"/>',
    scale:'<rect x="9" y="20" width="46" height="39" rx="9" fill="#b5c6ae"/><rect x="22" y="27" width="21" height="12" rx="3" fill="#e3e4ca"/><path d="M17 45h10m12 0h10"/>',
    kitchenScale:'<rect x="14" y="30" width="38" height="27" rx="5" fill="#adc9cb"/><ellipse cx="33" cy="25" rx="27" ry="9" fill="#d5d6c2"/><rect x="23" y="40" width="20" height="10" fill="#e6e7d0"/>',
    measureCup:'<path fill="#c5dce0" d="M12 10h33v47H12Z"/><path d="M45 19h10v25H45M15 21h13m-13 9h9m-9 9h13" fill="none"/>',
    tapeMeasure:'<rect x="6" y="14" width="35" height="38" rx="9" fill="#dfb967"/><path fill="#f2deb0" d="M39 37h19v12H39Z"/><circle cx="23" cy="31" r="9" fill="#8fa38c"/><path d="M45 37v7m7-7v7"/>',
    knife:'<path fill="#bac8c8" d="m11 36 27-29 12 12-25 30Z"/><path fill="#af8663" d="m11 36 14 13-11 12L2 48Z"/>',
    cutter:'<path fill="#e0b664" d="m8 43 28-29 15 13-28 31Z"/><path fill="#b8cacc" d="m36 14 8-9 13 11-6 11Z"/><path d="m23 36 12-13" stroke-width="4"/>',
    tongs:'<path d="M15 56 27 9q5-7 10 0l12 47M15 45l9 11m25-11-9 11" fill="none" stroke="#94a7a5" stroke-width="5"/>',
    flatDish:'<ellipse cx="32" cy="37" rx="28" ry="11" fill="#d6dcb6"/><path d="M6 37q26 19 52 0" fill="none"/>',
  };
  const aliases={
    雨傘:'umbrella',牙刷:'toothbrush',白開水:'water',水杯:'water',杯子:'cup',枕頭:'pillow',厚外套:'coat',泳衣:'swimsuit',電燈:'lamp',掃把:'broom',時鐘:'clock',掛鐘:'clock',鬧鐘:'alarm',計時器:'timer',剪刀:'scissors',尺:'ruler',膠帶:'tape',雙面膠:'tape',強力膠:'glue',筷子:'chopsticks',湯匙:'spoon',湯勺:'ladle',叉子:'fork',毛巾:'towel',乾毛巾:'towel',浴巾:'towel',曬衣夾:'clothespin',太陽眼鏡:'sunglasses',墨鏡:'sunglasses',透明護目鏡:'goggles',耳塞:'earplugs',信封:'envelope',門鎖鑰匙:'key',橡皮擦:'eraser',迴紋針:'clip',一顆舊電池:'batteryOld',兩顆同型新電池:'batteryPair',兩顆不同型電池:'batteryMixed',冰箱冷藏室:'fridge',溫度計:'thermometer',防水溫度計:'waterThermometer',盤子:'plate',餐盤:'plate',餐墊:'placemat',杯墊:'coaster',帽子:'hat',游泳帽:'swimcap',書本:'book',月曆:'calendar',書包:'backpack',鉛筆盒:'pencilcase',資料夾:'folder',彩色筆:'marker',螢光筆:'highlighter',削鉛筆機:'sharpener',墨水:'ink',手鏡:'mirror',梳子:'comb',拖鞋:'slippers',室內拖鞋:'slippers',鞋子:'shoes',防滑雨鞋:'boots',毛襪:'socks',紙鞋套:'paperShoes',衣架:'hanger',餐桌:'table',沙發:'sofa',鞋櫃:'shoeCabinet',微波爐:'microwave',保鮮盒:'box',悠遊卡:'card',兩枚硬幣:'coins',門鈴:'doorbell',電梯按鈕:'elevator',體重計:'scale',電子秤:'kitchenScale',量杯:'measureCup',捲尺:'tapeMeasure',菜刀:'knife',裁紙刀:'cutter',料理夾:'tongs',平盤:'flatDish',鉛筆:'pencil',
  };
  function dailyOptionIcon(label){
    const key=aliases[label],shape=shapes[key];
    const safe=String(label??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
    return `<svg viewBox="0 0 64 64" role="img" aria-label="${safe}" data-daily-icon="${key||'unmapped'}" fill="#b4c4a2" stroke="#3b5442" stroke-width="2" stroke-linejoin="round" stroke-linecap="round"><title>${safe}</title>${shape||'<rect x="8" y="12" width="48" height="43" rx="6"/><path d="M17 25h30M17 34h30M17 43h18"/>'}</svg>`;
  }
  const rain={id:'daily-rain-1',difficulty:'hard',question:'第一步：出門前，拿什麼遮雨？',stimulus:'約好的時間快到了，窗外正在下雨。',answer:'雨傘',options:['雨傘','掛鐘','餐盤','浴巾'],category:'雨天出門・準備',success_animation:'拿好雨傘，再準備鞋子。',hint:'想想哪件物品能遮雨。'};
  const shoes={id:'daily-rain-2',difficulty:'hard',question:'第二步：有些路面潮濕，穿什麼比較合適？',stimulus:'雨傘已經拿好，門外有積水。',answer:'防滑雨鞋',options:['防滑雨鞋','室內拖鞋','毛襪','紙鞋套'],category:'雨天出門・完成',success_animation:'換好防滑雨鞋，準備出門。',hint:'選適合戶外濕地的鞋。'};
  function createDailyQuestionDeck(bank,level,{random=Math.random}={}){
    const usedIds=new Set(),usedPrompts=new Set();
    const normalize=q=>q.question.normalize('NFKC').replace(/[\s！？?！。，、]/g,'');
    const eligible=q=>q.difficulty===['easy','normal','hard'][level]&&!usedIds.has(q.id)&&!usedPrompts.has(normalize(q));
    const pool=[...bank,...(level===2?[rain]:[])];
    const mix=a=>{a=[...a];for(let i=a.length-1;i>0;i--){const j=Math.floor(random()*(i+1));[a[i],a[j]]=[a[j],a[i]];}return a;};
    return {
      next(zones,followUp=false){
        const candidates=pool.filter(eligible);
        const q=followUp&&eligible(shoes)?shoes:candidates[Math.floor(random()*candidates.length)];
        if(!q)return null;
        usedIds.add(q.id);usedPrompts.add(normalize(q));
        const validZones=zones.filter(z=>'ABCD'.includes(z));
        const target=validZones[Math.floor(random()*validZones.length)];
        if(!target)throw new Error('生活小幫手需要至少一個可用踩踏區');
        const other=mix(q.options.filter(o=>o!==q.answer));
        const options=[...'ABCD'].map(z=>z===target?q.answer:other.shift());
        return {id:q.id,target,options,label:q.question,present:q.stimulus,category:q.category,html:'',
          success:q.success_animation,hint:q.hint,followUp:q.id===rain.id};
      },
      get remaining(){return pool.filter(eligible).length;},
    };
  }
  if(typeof module!=='undefined')module.exports={dailyOptionIcon,createDailyQuestionDeck,aliases,rain,shoes};
  if(typeof window!=='undefined')Object.assign(window,{dailyOptionIcon,createDailyQuestionDeck});
})();
