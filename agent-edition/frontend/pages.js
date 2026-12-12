const byId = id => document.getElementById(id);
async function refreshAccount() {
  const nav = document.querySelector("header nav");
  if (!nav) return;
  const account = byId("account-link") || document.createElement("a");
  account.id = "account-link";
  account.href = "/login.html";
  account.textContent = "登入";
  if (!account.isConnected) nav.append(account);
  const start = byId("start-link");
  const help = byId("entry-help") || document.querySelector(".hero .tagline");
  const {user} = await read("login/current").catch(() => ({user:null}));
  if (start) {
    start.href = user ? "/games.html" : "/login.html";
    start.textContent = user ? "選擇遊戲 →" : "登入並開始訓練 →";
    help.textContent = user ? "目前登入帳號：" + user.name : "第一次使用？請在登入頁選「建立新帳號」。";
  }
  if (byId("game-account")) byId("game-account").textContent = user ? "目前登入帳號：" + user.name : "請先登入，選好遊戲後就能開始訓練。";
  for (const link of document.querySelectorAll("#game-list a")) {
    link.dataset.training ||= link.getAttribute("href");
    link.href = user ? link.dataset.training : "/login.html?next=" + encodeURIComponent(link.dataset.training);
  }
  if (user) {
    account.textContent = "切換帳號";
    account.title = "目前登入：" + user.name;
  }
}
window.addEventListener("pageshow", refreshAccount);
const titles = {...Object.fromEntries(Object.entries(cognitiveGames).map(([key,[title]])=>[key,title])),garden:"花園舞步（舊版）"};
const descriptions = Object.fromEntries(Object.entries(cognitiveGames).map(([key,[,description]])=>[key,description]));
const levels = {easy:"簡單",normal:"普通",hard:"困難"};
const sources = {hardware:"實體地墊",simulation:"模擬測試"};
const statuses = {active:"進行中",completed:"已完成",stopped:"提前結束",interrupted:"中斷"};
const stats = (label,value) => `<div><span>${label}</span><strong>${value}</strong></div>`;
const average = values => values.length ? Math.round(values.reduce((a,b)=>a+b,0)/values.length) : null;
const pct = value => value == null ? "—" : value+"%";
const ms = value => value == null ? "—" : value+" 毫秒";
const date = value => new Date(value).toLocaleString("zh-TW", {timeZone:"Asia/Taipei"});
const today = value => new Intl.DateTimeFormat("sv-SE",{timeZone:"Asia/Taipei"}).format(new Date(value));
async function read(path) {
  const response = await fetch("/api/"+path);
  if (!response.ok) throw new Error(String(response.status));
  return response.json();
}
function bar(title,value,max) {
  return `<div class="bar"><span>${title}</span><meter min="0" max="${Math.max(max,1)}" value="${value}"></meter><strong>${value}</strong></div>`;
}
function zoneBars(zones) {
  return Object.entries(zones).map(([key,value])=>bar(key+" 區",value,Math.max(...Object.values(zones)))).join("");
}
if (byId("device-state")) {
  const refresh = async () => {
    const badge = byId("device-state");
    const online = await read("devices/status").then(x=>x.connected).catch(()=>false);
    badge.textContent = online ? "ESP32 已連線" : "ESP32 未連線";
    badge.classList.toggle("online",online);
  };
  refresh();
  setInterval(refresh,2500);
}
if (byId("game-list")) {
  byId("game-list").innerHTML = Object.entries(cognitiveGames).map(([key,[title]]) =>
    `<article><div class="game-illustration">${cognitiveScene(key)}</div><h3>${title}</h3><p>${descriptions[key]}</p><a class="link-button" href="/training.html?game=${key}">玩${title}</a></article>`).join("");
}
if (byId("hero-art")) byId("hero-art").innerHTML = landscape("fruit");
if (byId("home-stats")) {
  read("training/history?input_mode=hardware").then(rows => {
    const real = rows.filter(x=>x.status==="completed" || x.status==="stopped");
    byId("home-stats").innerHTML = stats("今日實體訓練",real.filter(x=>today(x.started_at)===today(Date.now())).length+" 次")+
      stats("最近一次成果",real.length ? titles[real[0].game_mode]+" · "+real[0].score+" 分" : "尚無實體紀錄")+
      stats("平均正確率",pct(average(real.flatMap(x=>x.accuracy??[]))))+
      stats("平均反應時間",ms(average(real.flatMap(x=>x.average_reaction_time??[]))));
  }).catch(()=>byId("home-stats").textContent="目前無法取得訓練紀錄。");
}
if (byId("result-content")) {
  const key = new URLSearchParams(location.search).get("id");
  if (byId("analysis-result")) byId("analysis-result").href = "/analysis.html?id=" + encodeURIComponent(key);
  read("training/session/"+encodeURIComponent(key)).then(row=>{
    byId("result-meta").textContent = [row.user_code,titles[row.game_mode],levels[row.difficulty],sources[row.input_mode],row.ruleset==="legacy"?"舊版規則":row.format==="practice"?"練習":row.format==="timed"?"計時挑戰":row.format+" 題挑戰",row.assisted?"使用輔助":null,date(row.started_at),statuses[row.status]].filter(Boolean).join(" · ");
    byId("replay").href = "/training.html?"+new URLSearchParams({game:row.game_mode,input:row.input_mode,user:row.user_id,
      difficulty:row.difficulty,duration:row.time_limit,pace:row.pace,format:row.format,assist:row.assisted?"1":"0"});
    const cards = [
      ["總得分",row.score],["訓練時間",Math.round(row.duration)+" 秒"],["完成任務",row.total_tasks],
      ["正確率",pct(row.accuracy)],["平均反應",ms(row.average_reaction_time)],
      ["最快反應",ms(row.fastest_reaction_time)],["最長連續答對",row.max_combo],
    ];
    if(row.game_mode==="forest")cards.push(["完成序列",row.sequence_count],["最長成功記憶",row.longest_sequence+" 步"]);
    if(row.ruleset==="cognitive")cards.push(["首次作答正確率",pct(row.first_accuracy)],["已結算題目完成率",pct(row.accuracy)],["使用提示題數",row.hint_count]);
    const flowers = row.game_mode === "garden"
      ? landscape("garden").replace('<g id="blooms"></g>', '<g id="blooms">'+Array.from({length:Math.min(row.correct_count,30)},
          (_,i)=>`<g transform="translate(${25+i*113%720} ${202+i*19%63}) scale(.63)">${FLOWER(PALETTE["ABCD"[i%4]])}</g>`).join("")+"</g>") : "";
    byId("result-content").innerHTML = `<div class="strip">${cards.map(x=>stats(...x)).join("")}</div>
      ${flowers ? '<div class="scene">' + flowers + '</div>' : ""}
      <div class="layout"><section class="panel"><h2>作答表現</h2>
      ${bar("正確",row.correct_count,row.total_tasks)}${bar("錯誤",row.incorrect_count,row.total_tasks)}${bar("逾時",row.timeout_count,row.total_tasks)}</section>
      <section class="panel"><h2>四區踩踏分布</h2>${zoneBars(row.zones)}</section></div>
      ${Object.keys(row.categories??{}).length?'<section class="panel"><h2>題型表現</h2><ul>'+Object.entries(row.categories).map(([name,g])=>`<li>${escapeHtml(name)}：${g.correct}／${g.total}</li>`).join("")+"</ul></section>":""}
      <p>完成的每一步都值得肯定。實體模式的反應時間包含裝置與通訊延遲。</p>
      <a class="link-button" href="/api/training/session/${row.id}/events.csv">匯出逐題 CSV</a>
      <details><summary>查看逐題明細</summary>
        <ol>${row.events.map(event=>`<li>第 ${event.task_id} 題 · 目標 ${event.target_zone} 區 ·
          ${event.rule ? `${event.stimulusWord ? (event.rule==="color"?"按字體顏色":"按文字意思") : (event.rule==="color"?"按顏色":"按圖形")} · ${event.stimulusWord ? `字色 ${event.stimulusColor}／文字「${event.stimulusWord}」` : event.stimulusColor+event.stimulusShape} · ${event.isIncongruent?"干擾":"一致"} · ` : ""}
          ${event.actual_zone ? "踩 " + event.actual_zone + " 區" : "逾時"} · ${ms(event.reaction_time == null ? null : Math.round(event.reaction_time))}</li>`).join("")}</ol>
      </details>`;
  }).catch(()=>byId("result-content").textContent="找不到這份訓練成果。");
}
function trends(rows) {
  const groups = new Map();
  for (const row of [...rows].reverse()) {
    const label = [titles[row.game_mode],levels[row.difficulty],sources[row.input_mode],
      row.ruleset==="legacy"?"舊版":row.format==="timed"?"計時":row.format==="practice"?"練習":row.format+" 題",row.assisted?"輔助":""].filter(Boolean).join(" · ");
    if (!groups.has(label)) groups.set(label,[]);
    groups.get(label).push(row);
  }
  return [...groups].map(([label,values])=>{
    const recent=values.slice(-12);
    function plot(field,rescale) {
      const points=recent.map((r,i)=>r[field]==null ? null : `${12+i*22},${69-r[field]*rescale}`);
      const segments=points.map(p=>p||"|").join(" ").split("|");
      return `<svg role="img" aria-label="${field==="accuracy"?"正確率":"反應時間"}趨勢" viewBox="0 0 270 82">
      <path d="M10 10v60h254" fill="none" stroke="#b8c4b8"/>${segments.map(s=>`<polyline points="${s}" fill="none" stroke="#356b52" stroke-width="2"/>`).join("")}
      ${points.filter(Boolean).map(p=>{const [x,y]=p.split(",");return `<circle cx="${x}" cy="${y}" r="3" fill="#356b52"/>`;}).join("")}</svg>`;
    }
    const ceiling=Math.max(1,...recent.map(r=>r.average_reaction_time||0));
    return `<section class="panel"><h3>${label}</h3><div class="trend-pair"><div>正確率趨勢${plot("accuracy",.60)}</div><div>平均反應時間趨勢${plot("average_reaction_time",60/ceiling)}</div></div>
    <p>最近 ${recent.length} 筆 · 最近正確率 ${pct(recent.at(-1).accuracy)} · 最近反應 ${ms(recent.at(-1).average_reaction_time)}</p></section>`;
  }).join("");
}
function escapeHtml(text){const span=document.createElement("span");span.textContent=text;return span.innerHTML;}
if (byId("history-data")) {
  const gamesFilter=byId("game-filter");
  gamesFilter.replaceChildren(new Option("全部",""),...Object.entries(titles).map(([key,title])=>new Option(title,key)));
  read("users").then(users=>{
    byId("user-filter").append(...users.map(u=>new Option(u.display_name ?? u.code,u.id)));
  }).catch(()=>{});
  let refreshVersion = 0;
  const refresh = async () => {
    const version = ++refreshVersion;
    const query=new URLSearchParams();
    for (const [name,id] of [["user_id","user-filter"],["date","date-filter"],["game_mode","game-filter"],["input_mode","input-filter"],["difficulty","difficulty-filter"]]) {
      if(byId(id).value)query.set(name,byId(id).value);
    }
    byId("csv").href="/api/training/export?"+query;
    try {
      const rows=await read("training/history?"+query);
      if (version !== refreshVersion) return;
      if(!rows.length){byId("history-data").textContent="目前沒有符合條件的訓練紀錄。";return;}
      const zones=Object.fromEntries([..."ABCD"].map(z=>[z,rows.reduce((n,r)=>n+r.zones[z],0)]));
      const time=rows.reduce((n,r)=>n+r.duration,0);
      const freq=Object.entries(titles).map(([g,label])=>bar(label,rows.filter(r=>r.game_mode===g).length,rows.length)).join("");
      byId("history-data").innerHTML=`<div class="strip">${stats("訓練次數",rows.length)}${stats("累計時間",Math.round(time)+" 秒")}
      ${query.has("game_mode") && query.has("difficulty") && query.has("input_mode") ? stats("平均正確率",pct(average(rows.flatMap(r=>r.accuracy??[]))))+stats("平均反應",ms(average(rows.flatMap(r=>r.average_reaction_time??[])))) : ""}</div>
      <div class="layout"><section class="panel"><h2>遊戲次數</h2>${freq}</section><section class="panel"><h2>四區踩踏分布</h2>${zoneBars(zones)}</section></div>
      <div class="trend-groups">${trends(rows)}</div><div class="history-list">${rows.map(r=>`<a class="history-row" href="/result.html?id=${r.id}"><strong>${titles[r.game_mode]}</strong><span>${date(r.started_at)}</span><span>${sources[r.input_mode]} · ${levels[r.difficulty]} · ${statuses[r.status]}</span><span>${pct(r.accuracy)}</span></a>`).join("")}</div>`;
    } catch {if (version===refreshVersion) byId("history-data").textContent="目前無法取得歷史紀錄。";}
  };
  document.querySelectorAll(".filters input,.filters select").forEach(el=>el.addEventListener("change",refresh));
  refresh();
}
if (byId("settings-form")) {
  const form=byId("settings-form");
  const settings=JSON.parse(localStorage.getItem("mat-settings")||"{}");
  form.elements.difficulty.value=settings.difficulty||"easy";
  form.elements.volume.value=settings.volume??35;
  form.elements.muted.checked=Boolean(settings.muted);
  form.elements.reduced.checked=Boolean(settings.reduced);
  form.onsubmit=e=>{
    e.preventDefault();
    const data=new FormData(form);
    localStorage.setItem("mat-settings",JSON.stringify({
      difficulty:data.get("difficulty"),volume:Number(data.get("volume")),
      muted:data.has("muted"),reduced:data.has("reduced"),
    }));
    byId("saved").textContent="已儲存。";
  };
}
