/* Descriptive training statistics. Time values are milliseconds. */
(() => {
  "use strict";
  const finite = v => typeof v === "number" && Number.isFinite(v) && v >= 0;
  const mean = a => a.length ? a.reduce((s, v) => s + v, 0) / a.length : null;
  const quantile = (a, p) => {
    if (!a.length) return null;
    const s = [...a].sort((x, y) => x - y), at = (s.length - 1) * p;
    return s[Math.floor(at)] + (s[Math.ceil(at)] - s[Math.floor(at)]) * (at % 1);
  };
  const rate = (n, d) => d ? n / d * 100 : null;
  const correct = e => e.is_correct === true || e.is_correct === 1;
  const valid = e => correct(e) && finite(e.reaction_time) && Boolean(e.actual_zone) && e.trial_type !== "nogo";
  function metrics(events) {
    const rt = events.filter(valid).map(e => e.reaction_time), avg = mean(rt);
    const sd = rt.length > 1 ? Math.sqrt(rt.reduce((s, x) => s + (x - avg) ** 2, 0) / (rt.length - 1)) : null;
    const go = events.filter(e => e.trial_type === "go"), nogo = events.filter(e => e.trial_type === "nogo");
    return {n: events.length, correct: events.filter(correct).length, rtN: rt.length,
      accuracy: rate(events.filter(correct).length, events.length), mean: avg,
      median: quantile(rt, .5), p90: quantile(rt, .9), sd,
      iqr: rt.length > 1 ? quantile(rt, .75) - quantile(rt, .25) : null,
      cv: sd !== null && avg > 0 ? sd / avg * 100 : null,
      fastest: rt.length ? Math.min(...rt) : null, slowest: rt.length ? Math.max(...rt) : null,
      hintRate: rate(events.filter(e => e.hint_used).length, events.length),
      goN: go.length, nogoN: nogo.length,
      goHit: rate(go.filter(correct).length, go.length),
      omission: rate(go.filter(e => !e.actual_zone).length, go.length),
      commission: rate(nogo.filter(e => Boolean(e.actual_zone)).length, nogo.length),
      rejection: rate(nogo.filter(correct).length, nogo.length)};
  }
  const condition = r => JSON.stringify([r.user_id, r.game_mode, r.difficulty, r.input_mode,
    r.ruleset, r.format, Boolean(r.assisted), r.pace ?? 1, r.time_limit]);
  function halves(events) {
    const ordered = [...events].sort((a,b) => a.task_id - b.task_id), mid = Math.floor(ordered.length / 2);
    return ordered.length >= 2 ? [metrics(ordered.slice(0,mid)), metrics(ordered.slice(mid))] : null;
  }
  const csvCell = v => '"' + String(v ?? "").replace(/^[=+@\-]/, "'$&").replaceAll('"','""') + '"';
  function csv(rows) {
    const fields = ["id","user_id","started_at","game_mode","difficulty","input_mode","ruleset","format","assisted","pace","time_limit","status",
      "n","correct","rtN","accuracy","mean","median","sd","iqr","cv","p90","fastest","slowest","goN","nogoN","goHit","omission","commission","rejection","hintRate"];
    return "\uFEFF" + [fields, ...rows.map(r => {const m = metrics(r.events); return fields.map(k => k in m ? m[k] : r[k]);})]
      .map(row => row.map(csvCell).join(",")).join("\r\n");
  }
  if (typeof module !== "undefined") module.exports = {metrics, quantile, condition, halves, csv};
  if (typeof document === "undefined" || !document.getElementById("analysis-root")) return;
  const $ = id => document.getElementById(id), esc = v => String(v ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
  const games = {...Object.fromEntries(Object.entries(cognitiveGames).map(([k,v]) => [k,v[0]])), garden:"花園舞步（舊版）"};
  const levels = {easy:"簡單", normal:"普通", hard:"困難"};
  const fmt = v => v == null ? "—" : Number(v).toLocaleString("zh-TW", {maximumFractionDigits:1});
  const ms = v => v == null ? "—" : fmt(v) + " ms", pct = v => v == null ? "—" : fmt(v) + "%";
  const localDate = s => new Date(s).toLocaleString("zh-TW", {timeZone:"Asia/Taipei", hour12:false});
  const day = s => new Intl.DateTimeFormat("sv-SE", {timeZone:"Asia/Taipei"}).format(new Date(s));
  const userLabel = r => r.user_code || "使用者 " + r.user_id;
  const label = r => [userLabel(r), games[r.game_mode] || r.game_mode, levels[r.difficulty],
    r.input_mode === "hardware" ? "實體模式" : "模擬", r.ruleset === "gonogo" ? "Go/No-Go" : r.ruleset === "cognitive" ? "認知規則" : "舊版規則",
    r.format === "timed" ? `計時 ${r.time_limit} 秒` : r.format === "practice" ? "練習" : `${r.format} 題`,
    r.assisted ? "有輔助" : "無輔助", `${r.pace ?? 1} 倍速度`].join(" · ");
  const card = (name,value,detail="") => `<div><span>${esc(name)}</span><strong>${esc(value)}</strong><small>${esc(detail)}</small></div>`;
  const table = (headers,rows) => `<div class="analysis-table"><table><thead><tr>${headers.map(h=>`<th scope="col">${esc(h)}</th>`).join("")}</tr></thead><tbody>${rows.map(r=>`<tr>${r.map(c=>`<td>${esc(c)}</td>`).join("")}</tr>`).join("")}</tbody></table></div>`;
  const empty = text => `<p class="analysis-empty">${esc(text)}</p>`;
  function chart(points, title, xTitle, yTitle, {line=false, xMax, yMax, xMin=0}={}) {
    const good = points.filter(p => finite(p.x) && finite(p.y));
    if (!good.length) return empty("沒有可用資料");
    const maxX = Math.max(xMax ?? 0, ...points.filter(p=>finite(p.x)).map(p=>p.x), xMin + 1), maxY = Math.max(yMax ?? 0, ...good.map(p=>p.y), 1);
    const px = v => 68 + (v-xMin)/(maxX-xMin)*470, py = v => 228-v/maxY*190;
    let marks = "";
    if (line) {
      let segment=[];
      const draw = () => {if(segment.length) marks += `<polyline fill="none" stroke="#246c53" stroke-width="2.5" points="${segment.join(" ")}"/>`; segment=[];};
      for(const p of points){if(finite(p.x)&&finite(p.y))segment.push(`${px(p.x)},${py(p.y)}`);else draw();}draw();
    }
    marks += good.map(p=>`<circle cx="${px(p.x)}" cy="${py(p.y)}" r="4" fill="${p.bad?"#ad5638":"#246c53"}"><title>${esc(p.text)}</title></circle>`).join("");
    return `<svg class="analysis-chart" viewBox="0 0 580 290" role="img" aria-label="${esc(title)}"><title>${esc(title)}</title>
      ${[0,.5,1].map(t=>`<path d="M68 ${py(t*maxY)}H538" stroke="#dce2da"/><text x="60" y="${py(t*maxY)+4}" text-anchor="end">${fmt(t*maxY)}</text>`).join("")}
      <path d="M68 30V228H538" stroke="#788a7e" fill="none"/>
      ${[0,.5,1].map(t=>`<text x="${px(xMin+t*(maxX-xMin))}" y="248" text-anchor="middle">${fmt(xMin+t*(maxX-xMin))}</text>`).join("")}
      ${marks}<text x="300" y="278" text-anchor="middle">${esc(xTitle)}</text><text x="68" y="18">${esc(yTitle)}</text></svg>`;
  }
  function histogram(events) {
    const rt=events.filter(valid).map(e=>e.reaction_time);
    if(!rt.length)return empty("尚無正確作答的反應時間");
    const lo=Math.min(...rt), hi=Math.max(...rt), bins=hi===lo?1:6, width=(hi-lo)/bins || 1;
    const counts=Array(bins).fill(0);rt.forEach(v=>counts[Math.min(bins-1,Math.floor((v-lo)/width))]++);
    return `<div class="distribution">${counts.map((n,i)=>`<div><span>${fmt(lo+i*width)}–${fmt(bins===1?hi:lo+(i+1)*width)} ms</span><meter min="0" max="${Math.max(...counts,1)}" value="${n}">${n}</meter><strong>${n} 題</strong></div>`).join("")}</div><p class="fine">各區間含左端點，最後一區也含右端點。</p>`;
  }
  async function read(path) {
    const r = await fetch("/api/"+path);
    if(!r.ok)throw new Error(`讀取失敗（${r.status}）`);
    return r.json();
  }
  let sessions=[], visible=[], generation=0, initial=true;
  const cache=new Map();
  function filtered() {
    return sessions.filter(r => (!$('analysis-user').value || String(r.user_id)===$('analysis-user').value)
      && (!$('analysis-game').value || r.game_mode===$('analysis-game').value)
      && (!$('analysis-level').value || r.difficulty===$('analysis-level').value)
      && (!$('analysis-input').value || r.input_mode===$('analysis-input').value)
      && (!$('analysis-status').value || r.status===$('analysis-status').value)
      && (!$('analysis-from').value || day(r.started_at)>=$('analysis-from').value)
      && (!$('analysis-to').value || day(r.started_at)<=$('analysis-to').value)
      && (!$('analysis-assist').value || Boolean(r.assisted)===($('analysis-assist').value==="yes")));
  }
  async function refresh() {
    const version=++generation;
    window.dispatchEvent(new CustomEvent('analysis:loading'));
    $('analysis-export').disabled=true;
    if($('analysis-from').value && $('analysis-to').value && $('analysis-from').value>$('analysis-to').value){
      $('analysis-root').innerHTML=empty("開始日期須早於或等於結束日期");return;
    }
    $('analysis-root').innerHTML=empty("正在讀取逐題紀錄…");
    const selected=filtered();
    try {
      // Reuse existing read-only endpoints with at most four requests in flight.
      const queue=[...selected];
      await Promise.all(Array.from({length:Math.min(4,queue.length)},async()=>{
        while(queue.length){
          if(version!==generation)return;
          const r=queue.shift();
          if(!cache.has(r.id))cache.set(r.id,{...r,...await read("training/session/"+encodeURIComponent(r.id))});
        }
      }));
      if(version!==generation)return;
      visible=selected.map(r=>cache.get(r.id)).sort((a,b)=>new Date(a.started_at)-new Date(b.started_at));
      render();
      $('analysis-export').disabled=!visible.length;
    } catch(e) {if(version===generation)$('analysis-root').innerHTML=empty(e.message+"，請按重新載入重試。");}
  }
  function render() {
    if(!visible.length){$('analysis-root').innerHTML=empty("目前沒有符合條件的場次。可調整日期、作答方式或完成狀態。");return;}
    const events=visible.flatMap(r=>r.events), m=metrics(events), groups=new Map();
    for(const r of visible){const k=condition(r);if(!groups.has(k))groups.set(k,[]);groups.get(k).push(r);}
    $('analysis-root').innerHTML=`<div class="strip analysis-stats">${card("納入場次",visible.length,"符合目前篩選條件")}${card("作答題數",m.n,`有效反應時間 ${m.rtN} 題`)}${card("正確率",pct(m.accuracy),`${m.correct}／${m.n} 題`)}${card("反應中位數",ms(m.median))}${card("平均反應時間",ms(m.mean))}${card("反應標準差",ms(m.sd),"樣本標準差，至少需要 2 題")}${card("四分位距",ms(m.iqr))}${card("第 90 百分位",ms(m.p90))}${card("變異係數",pct(m.cv),"標準差 ÷ 平均值")}${card("最快／最慢",`${ms(m.fastest)}／${ms(m.slowest)}`)}</div>
      <p class="analysis-note">目前包含 ${groups.size} 組使用者與遊戲設定。上方為所選資料的描述統計，跨組彙整會受到遊戲難度、速度及使用者差異影響。個人趨勢依相同設定分組。</p>
      <div class="layout"><section class="panel"><h2>正確作答反應時間分布</h2>${histogram(events)}</section><section class="panel"><h2>速度與正確率</h2>${chart(visible.map(r=>{const s=metrics(r.events);return {x:s.mean,y:s.accuracy,text:`${localDate(r.started_at)} · ${label(r)} · ${ms(s.mean)} · ${pct(s.accuracy)}`};}),"各場平均反應時間與正確率","正確作答平均反應時間（ms）","正確率（%）",{yMax:100})}<p class="fine">每點代表一場。左側較快，上方正確率較高。將速度和正確率一起閱讀。</p></section></div>
      <section class="panel"><h2>Go/No-Go 與提示使用</h2><div class="strip analysis-stats">${card("Go 命中率",pct(m.goHit),`Go 共 ${m.goN} 題`)}${card("Go 漏答率",pct(m.omission),"Go 題沒有踩踏作答")}${card("No-Go 誤踩率",pct(m.commission),`No-Go 共 ${m.nogoN} 題`)}${card("No-Go 正確抑制率",pct(m.rejection))}${card("提示使用率",pct(m.hintRate))}</div><p class="fine">無對應題型時顯示 —。正確抑制的 No-Go 題沒有踩踏反應，不納入反應速度統計。</p></section>
      <section class="panel analysis-comparison"><h2>遊戲與難度統計</h2><p class="fine">每列為同一使用者與完整設定，從逐題紀錄彙整。比較難度時，請維持其他條件相同。</p>${table(["比較組別","場次","有效反應題數","正確率","平均 ms","中位數 ms","標準差 ms"],[...groups.values()].map(rows=>{const s=metrics(rows.flatMap(r=>r.events));return [label(rows[0]),rows.length,s.rtN,pct(s.accuracy),fmt(s.mean),fmt(s.median),fmt(s.sd)];}))}</section>
      <section class="panel"><h2>個人歷次趨勢與設定比較</h2><label for="analysis-condition">比較組別</label> <select id="analysis-condition">${[...groups].map(([key,rows])=>`<option value="${esc(key)}">${esc(label(rows[0]))}（${rows.length} 場）</option>`).join("")}</select><div id="analysis-trends"></div></section>
      <section class="panel"><h2>單場逐題分析</h2><label for="analysis-session">選擇場次</label> <select id="analysis-session">${visible.map(r=>`<option value="${esc(r.id)}">${esc(localDate(r.started_at)+" · "+label(r))}</option>`).join("")}</select><div id="analysis-detail"></div></section>
      <section class="panel"><h2>各場分析數據</h2>${table(["使用者","日期","遊戲／難度","方式／狀態","題數","有效反應題數","正確率","平均 ms","中位數 ms","標準差 ms"],visible.map(r=>{const s=metrics(r.events);return [userLabel(r),localDate(r.started_at),`${games[r.game_mode]}／${levels[r.difficulty]}`,`${r.input_mode=== "hardware"?"實體":"模擬"}／${r.status}`,s.n,s.rtN,pct(s.accuracy),fmt(s.mean),fmt(s.median),fmt(s.sd)];}))}</section>`;
    $('analysis-condition').onchange=()=>renderTrends(groups.get($('analysis-condition').value));
    renderTrends(groups.values().next().value);
    $('analysis-session').value=visible.some(r=>r.id===new URLSearchParams(location.search).get('id')) ? new URLSearchParams(location.search).get('id') : visible.at(-1).id;
    $('analysis-session').onchange=renderDetail;
    renderDetail();
    window.dispatchEvent(new CustomEvent('analysis:ready',{detail:{rows:visible}}));
  }
  function renderTrends(rows) {
    const points=rows.map((r,i)=>{const m=metrics(r.events);return {x:i+1,y:m.median,text:`第 ${i+1} 場 · ${localDate(r.started_at)} · ${ms(m.median)}`};});
    $('analysis-trends').innerHTML=`${rows.length<2?empty("這組目前只有一場紀錄，需要至少兩場才能比較歷次變化。"):""}<div class="layout"><div><h3>反應時間中位數</h3>${chart(points,"同一使用者與設定的反應時間趨勢","場次（依時間先後）","反應時間（ms）",{line:true,xMin:1})}</div><div><h3>正確率</h3>${chart(rows.map((r,i)=>({x:i+1,y:metrics(r.events).accuracy,text:`${localDate(r.started_at)} · ${pct(metrics(r.events).accuracy)}`})),"同一使用者與設定的正確率趨勢","場次（依時間先後）","正確率（%）",{line:true,yMax:100,xMin:1})}</div></div>${table(["次序","日期","有效反應題數","反應中位數 ms","標準差 ms","正確率"],rows.map((r,i)=>{const m=metrics(r.events);return [i+1,localDate(r.started_at),m.rtN,fmt(m.median),fmt(m.sd),pct(m.accuracy)];}))}`;
  }
  function renderDetail() {
    const r=visible.find(r=>r.id===$('analysis-session').value);if(!r)return;
    const events=[...r.events].sort((a,b)=>a.task_id-b.task_id), split=halves(events);
    $('analysis-detail').innerHTML=`<p>${esc(label(r))}</p>${chart(events.map(e=>({x:e.task_id,y:finite(e.reaction_time)&&Boolean(e.actual_zone)?e.reaction_time:null,bad:!correct(e),text:`第 ${e.task_id} 題 · ${correct(e)?"正確":"錯誤"} · ${ms(e.reaction_time)}`})),"逐題反應時間","題目編號","反應時間（ms）",{line:true})}<p class="fine">綠點為正確，橘點為錯誤。沒有踩踏反應的題目保留空缺。圖中包含錯誤作答，統計卡片僅納入正確作答。</p>
      <h3>前半段與後半段</h3>${split?table(["區段","題數","有效反應題數","正確率","中位數 ms","標準差 ms"],split.map((m,i)=>[i?"後半段":"前半段",m.n,m.rtN,pct(m.accuracy),fmt(m.median),fmt(m.sd)])):empty("至少需要兩題才能分段")}
      <p class="fine">依題目順序等分，奇數時後半段多一題。變化也可能與題型、換規則或提示有關。</p>
      <a class="link-button" href="/result.html?id=${encodeURIComponent(r.id)}">查看此場完整成果</a>
      <details><summary>逐題數值與無反應題目</summary>${table(["題號","題型","作答結果","反應時間 ms","目標區","作答區"],events.map(e=>[e.task_id,e.trial_type||e.category||"—",correct(e)?"正確":"錯誤",fmt(e.reaction_time),e.target_zone,e.actual_zone||"無作答"]))}</details>`;
  }
  $('analysis-export').onclick=()=>{
    const url=URL.createObjectURL(new Blob([csv(visible)],{type:"text/csv;charset=utf-8"}));
    const a=document.createElement('a');a.href=url;a.download="smart-step-analysis.csv";a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
  };
  document.querySelectorAll('#analysis-filters select,#analysis-filters input').forEach(el=>el.addEventListener('change',refresh));
  async function load() {
    $('analysis-reload').disabled=true;
    $('analysis-export').disabled=true;
    $('analysis-root').textContent="正在讀取訓練紀錄…";
    try {
      ++generation;
      sessions=await read("training/history");cache.clear();
      const current=$('analysis-user').value;
      $('analysis-user').replaceChildren(new Option("全部使用者",""),...Array.from(new Map(sessions.map(r=>[r.user_id,userLabel(r)])),([id,name])=>new Option(name,id)));
      if([...$('analysis-user').options].some(o=>o.value===current))$('analysis-user').value=current;
      if(initial){
        const selected=sessions.find(r=>r.id===new URLSearchParams(location.search).get('id'));
        if(selected){
          $('analysis-user').value=String(selected.user_id);
          $('analysis-game').value=selected.game_mode;
          $('analysis-level').value=selected.difficulty;
          $('analysis-input').value=selected.input_mode;
          $('analysis-status').value=selected.status;
          $('analysis-assist').value=selected.assisted?"yes":"no";
        }
        initial=false;
      }
      await refresh();
    }catch(e){$('analysis-root').innerHTML=empty(e.message+"，請按重新載入重試。");}
    finally{$('analysis-reload').disabled=false;}
  }
  $('analysis-game').append(...Object.entries(games).map(([id,name])=>new Option(name,id)));
  $('analysis-reload').onclick=load;
  load();
})();
