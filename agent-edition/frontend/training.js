const get = id => document.getElementById(id);
const tiles = [...document.querySelectorAll("[data-zone]")];
const stage = document.querySelector(".training-stage");
const letters = ["A", "B", "C", "D"];
const names = ["左前", "右前", "左後", "右後"];
const fruits = ["蘋果", "香蕉", "葡萄", "橘子"];
const games = cognitiveGames;
const params = new URLSearchParams(location.search);
const game = Object.hasOwn(games, params.get("game")) ? params.get("game") : "fruit";
let dailyDeck;
const settings = JSON.parse(localStorage.getItem("mat-settings") || "{}");
const held = new Set();
let phase = "idle", connected = false, lastSample = -1;
let tester = null;
let availableZones = ["A"], hardwareDown = new Set(), connectionType = "USB", bootId;
let session, pending = [], sent = 0, saveBusy, startSaved, finishPayload;
let deadline = 0, elapsed = 0, activeSince = null, shown = 0, target, step = 0;
let sequence = [], display = 0;
let score = 0, combo = 0, correct = 0, wrong = 0, timeouts = 0, reactions = [];
let audio;
let musicIndex=0, nextMusic=0, musicVoice=null;
let bank = [], question, bankReady = false, trainingFormat, assisted, stroopNext, dailyFollowUp=false;
let memoryRetry = false, replayCount = 0, memoryCredit = 0, answerAt, decision, lastRule, pace=1;

get("game-title").textContent = games[game][0];
get("game-description").textContent = games[game][1];
get("stroop-settings").hidden = game !== "color";
if (game === "color") stage.classList.add("stroop-stage");
function scene() {
  get("scene").innerHTML = cognitiveScene(game)+'<div id="stimulus" class="stimulus"></div>';
}
scene();
if (game === "daily") {
  stage.classList.add("daily-stage");
  get("daily-question-note").hidden = false;
}
loadCognitiveBank(game).then(data=>{bank=data;bankReady=true;render();})
  .catch(()=>note("題庫載入失敗，請重新整理頁面。"));
get("volume").value = settings.volume ?? 35;
get("muted").checked = settings.muted ?? false;
const initialDifficulty = params.get("difficulty");
get("difficulty").value = ["easy","normal","hard"].includes(initialDifficulty) ? initialDifficulty : settings.difficulty || "easy";
if ([...get("duration").options].some(option => option.value === params.get("duration"))) get("duration").value = params.get("duration");
if ([...get("pace").options].some(option => option.value === params.get("pace"))) get("pace").value = params.get("pace");
if (["timed","practice","10","20","30"].includes(params.get("format"))) get("format").value=params.get("format");
get("assist").checked=params.get("assist")==="1";
document.documentElement.classList.toggle("reduced", Boolean(settings.reduced));
async function loadUsers() {
  try {
    const response = await fetch("/api/login/current");
    if (!response.ok) return;
    tester = (await response.json()).user;
    get("tester-status").textContent = tester ? `目前測試者 ${tester.name}` : "請先登入，這場訓練才會記到你的帳號。";
    get("tester-login").hidden = Boolean(tester);
    get("tester-logout").hidden = !tester;
    if (tester) await applyPlan();
    render();
  } catch { get("tester-status").textContent = "目前無法確認登入狀態。"; }
}
get("tester-login").href = "/login.html?next=" + encodeURIComponent(location.pathname + location.search);
get("tester-logout").onclick = async () => {
  const response = await fetch("/api/logout", {method:"POST"});
  if (response.ok) location.assign(get("tester-login").href);
};
const explicitSettings = ["difficulty","format","pace"].some(name => params.has(name));
async function applyPlan() {
  const note = get("plan-note");
  note.hidden = true;
  const selected = tester.id;
  let plan = null;
  try {
    const response = await fetch(`/api/users/${selected}/plan`);
    if (response.ok) plan = (await response.json()).plan;
  } catch {}
  if (!plan || phase !== "idle" || selected !== tester?.id) return;
  const title = games[plan.game]?.[0] ?? plan.game;
  if (plan.game !== game) {
    note.innerHTML = `訓練計畫建議玩 <a href="/training.html?game=${plan.game}">${title}</a>`;
    note.hidden = false;
    return;
  }
  if (!explicitSettings) {
    get("difficulty").value = plan.difficulty;
    get("shuffle-options").checked = level() === 2;
    get("pace").value = String(plan.pace);
    get("format").value = plan.format;
    syncChallenge();
    render();
  }
  note.textContent = `依訓練計畫：${{easy:"簡單",normal:"普通",hard:"困難"}[plan.difficulty]} · 作答速度 ×${plan.pace} · 每週 ${plan.weekly_sessions} 次${explicitSettings ? "（本次使用連結指定的設定）" : ""}`;
  note.hidden = false;
}
function optionLabels(options,icons) {
  tiles.forEach((tile,i)=>{
    tile.querySelector("span").textContent=options[i];
    tile.querySelector("i").innerHTML=game==="daily"?dailyOptionIcon(options[i]):cognitiveIcon(game,icons?.[i]??i);
  });
}
const defaultOptions={fruit:fruitNames,animal:animalOptions,daily:["雨傘","牙刷","水杯","枕頭"],color:colorNames,forest:flowerNames};
optionLabels(defaultOptions[game]);

function syncChallenge() {
  const format = get("format").value;
  const type = format === "timed" ? "time" : format === "practice" ? "practice" : "questions";
  get("challenge-type").value = type;
  if (type === "questions") get("question-count").value = format;
  get("duration").hidden = get("duration-label").hidden = type !== "time";
  get("question-count").hidden = get("question-count-label").hidden = type !== "questions";
  get("remaining-label").textContent = type === "time" ? "剩餘時間" : "訓練進度";
}
get("challenge-type").onchange = () => {
  const type = get("challenge-type").value;
  get("format").value = type === "time" ? "timed" : type === "practice" ? "practice" : get("question-count").value;
  syncChallenge();
};
get("question-count").onchange = () => { get("format").value = get("question-count").value; };
syncChallenge();

let forestIcons = [0,1,2,3];
function shuffledIcons() {
  const eligible = availableZones;
  const indexes = eligible.map(zone => letters.indexOf(zone));
  const order = shuffle(indexes);
  return letters.map((zone,i) => eligible.includes(zone) ? order[indexes.indexOf(i)] : i);
}
function shuffleAnswers(task) {
  const order = shuffledIcons();
  const original = letters.indexOf(task.target);
  return {...task, target:letters[order.indexOf(original)], optionOrder:order.map(i=>letters[i]).join(""),
    options:order.map(i=>task.options[i]), icons:order.map(i=>task.icons?.[i] ?? i)};
}

function openTime() { return elapsed + (activeSince === null ? 0 : performance.now() - activeSince); }
function level() { return ["easy", "normal", "hard"].indexOf(get("difficulty").value); }
const advancedHint = {
  fruit:"數一數每種水果，找出符合指定數量的一種。",
  animal:"同時判斷兩個特徵，選出符合的動物。",
  daily:"閱讀生活情境，選出合適物品。部分任務分兩步。",
  color:"混合規則每題切換字體顏色與文字意思。",
  forest:"記住 5～7 朵花，再倒序作答。",
};
get("shuffle-options").checked = level() === 2;
get("difficulty").onchange = () => {
  get("shuffle-options").checked = level() === 2;
  render();
};
let shuffleOptions = false;
function randomZone() {
  const zones = availableZones;
  return zones[Math.floor(Math.random() * zones.length)];
}
function zoneLabel(zone) {
  return game === "fruit" ? fruits[letters.indexOf(zone)] : names[letters.indexOf(zone)];
}
function show(message) { get("cue").textContent = message; }
function note(message) { get("feedback").textContent = message; }
function setPhase(next, ms = Infinity) {
  phase = next;
  deadline = performance.now() + ms;
  render();
}
function render() {
  const busy = !["idle", "ended", "save-error"].includes(phase);
  get("difficulty").disabled = get("duration").disabled = busy;
  get("reposition").disabled = busy;
  get("shuffle-options").disabled = busy;
  get("difficulty-help").textContent = level() === 2 ? advancedHint[game] : "";
  get("challenge-type").disabled = get("question-count").disabled = busy;
  get("format").disabled = get("assist").disabled = get("stroop-mode").disabled = get("stroop-ratio").disabled = get("pace").disabled = busy;
  get("start").disabled = busy || !bankReady || !connected || !tester || (game === "color" && availableZones.length !== 4);
  get("pause").disabled = !busy || phase === "saving" || phase === "paused" && !connected;
  get("pause").textContent = phase === "paused" ? "繼續" : "暫停";
  get("stop").disabled = !busy || phase === "saving";
  get("mode-help").textContent = game === "color" && availableZones.length !== 4
    ? "色彩迷宮須連接 A、B、C、D 四區。" : `實體模式 · 可用 ${availableZones.join("、")} 區，放開再踩才能作答`;
  get("connection").textContent = connected ? connectionType+" 已連線" : "等待 ESP32";
  get("connection").classList.toggle("online", connected);
  for (const tile of tiles) {
    const active = assisted && phase === "cue" && tile.dataset.zone === target;
    tile.disabled = true;
    tile.toggleAttribute("data-target", active);
    tile.toggleAttribute("data-held", held.has(tile.dataset.zone));
  }
  get("score").textContent = score;
  get("progress").textContent = correct + wrong + timeouts;
  get("correct").textContent = correct;
  get("wrong").textContent = wrong;
  get("timeouts").textContent = timeouts;
  get("average").textContent = reactions.length ? Math.round(reactions.reduce((a,b)=>a+b,0)/reactions.length)+" 毫秒" : "—";
  const lastReaction = pending.at(-1)?.reaction_time;
  get("last-reaction").textContent = lastReaction == null ? "—" : Math.round(lastReaction)+" 毫秒";
  get("repeat").hidden = !(game==="forest" && trainingFormat==="practice" && phase==="cue");
}
async function post(path, body) {
  const response = await fetch("/api/training/" + path, {
    method: "POST", headers: {"Content-Type":"application/json"}, body: JSON.stringify(body),
  });
  if (!response.ok) throw new Error(await response.text());
  return response.json();
}
function flush() {
  if (saveBusy) return saveBusy;
  saveBusy = (async () => {
    if (!startSaved) {
      await post("start", session);
      startSaved = true;
    }
    while (sent < pending.length) {
      await post("session/" + session.id + "/event", pending[sent]);
      sent++;
    }
  })().finally(() => { saveBusy = null; });
  return saveBusy;
}
function bell(success, frequency) {
  if (!audio || audio.state !== "running" || get("muted").checked || !Number(get("volume").value)) return;
  const osc = audio.createOscillator();
  const gain = audio.createGain();
  const t = audio.currentTime;
  osc.type = "sine";
  osc.frequency.value = frequency ?? (success ? 660 : 392);
  gain.gain.setValueAtTime(Math.max(.001,Number(get("volume").value)*Number(get("effects-volume").value)/65000), t);
  gain.gain.exponentialRampToValueAtTime(0.001,t+0.18);
  osc.connect(gain).connect(audio.destination);
  osc.start(t); osc.stop(t+0.2);
}
function playMusic(now) {
  if(activeSince===null || !audio || audio.state!=="running" || !get("music").checked || get("muted").checked)return;
  if(now<nextMusic)return;
  nextMusic=now+2200;
  const osc=audio.createOscillator(), gain=audio.createGain(), t=audio.currentTime;
  const strength=Number(get("volume").value)*Number(get("music-volume").value)/260000;
  if(!strength)return;
  osc.frequency.value=[261.63,329.63,392,293.66,349.23,329.63][musicIndex++%6];
  gain.gain.setValueAtTime(0,t);
  gain.gain.linearRampToValueAtTime(strength,t+.45);
  gain.gain.linearRampToValueAtTime(0,t+1.85);
  osc.connect(gain).connect(audio.destination);
  osc.start(t);osc.stop(t+1.85);
  musicVoice=osc;
  osc.onended=()=>{if(musicVoice===osc)musicVoice=null;};
}
function stopMusic(){if(musicVoice){musicVoice.stop();musicVoice=null;}}
function visuals(zone) {
  const scene = get("scene");
  const star=document.createElement("span");
  star.className="reward-star";
  star.setAttribute("aria-hidden","true");
  star.innerHTML=artSvg(shapePaths[3],"#e5b951");
  scene.append(star);
  setTimeout(()=>star.remove(),650);
  if (game === "fruit") {
    const icon = document.createElement("i");
    icon.className = "flying";
    const index = letters.indexOf(zone);
    icon.innerHTML = cognitiveIcon(game,question?.icons?.[index] ?? index);
    scene.append(icon);
    setTimeout(() => icon.remove(), 550);
  } else if (game === "forest") {
    get("traveler").style.translate = `${Math.min(step + 1, 7)*5}px ${-Math.min(step + 1, 7)*9}px`;
  } else if(game==="garden") {
    const blooms = get("blooms");
    if (blooms.childElementCount >= 30) return;
    const flower = document.createElementNS("http://www.w3.org/2000/svg", "g");
    flower.setAttribute("transform", `translate(${28 + (correct * 113) % 720} ${202 + (correct * 19) % 63}) scale(.63)`);
    flower.innerHTML = FLOWER(PALETTE[zone]);
    flower.classList.add("bloom");
    blooms.append(flower);
  } else {
    scene.dataset.successZone=zone;
    get("stimulus").classList.add("resolved");
    if(game==="daily")get("stimulus").textContent=question.success;
    if(game==="color")get("stimulus").textContent="門已打開";
  }
}
function countdown() {
  show("3");
  setPhase("countdown", 1000);
  display = 3;
}
let repositionMs = 2000;

function prepareNext() {
  if (held.size) {
    show("請先把腳移開");
    note("四區都放開後，才會顯示下一題。");
    setPhase("release-before-next");
    return;
  }
  show(`回到起始位置 · ${repositionMs / 1000} 秒`);
  note("請在地墊外站穩，等下一題出現。");
  setPhase("ready-next", repositionMs);
}

function nextRound() {
  if(/^\d+$/.test(trainingFormat) && pending.length>=Number(trainingFormat)){
    finish("completed");
    return;
  }
  if (game === "forest") {
    step = 0;
    display = 0;
    const [min,max] = [[2,2],[3,4],[5,7]][level()];
    if(!memoryRetry){
      forestIcons = shuffleOptions ? shuffledIcons() : [0,1,2,3];
      optionLabels(forestIcons.map(i=>flowerNames[i]),forestIcons);
      sequence = Array.from({length:min + Math.floor(Math.random()*(max-min+1))}, randomZone);
      memoryCredit=0;
    }
    show(level()===2?"先觀察，稍後請倒過來踩":"先觀察花朵，稍後依序踩");
    get("stimulus").className = "stimulus";
    get("stimulus").replaceChildren();
    setPhase("memory-intro",1000);
  } else {
    question = game === "daily" ? dailyDeck.next(availableZones,dailyFollowUp) : game === "color" ? stroopNext() : cognitiveQuestion(game,level(),availableZones,bank,dailyFollowUp);
    if (game === "daily" && !question) {
      show("本難度題庫已完成");
      note("本場已完成所有不重複題目。");
      finish("completed");
      return;
    }
    if (shuffleOptions) question = shuffleAnswers(question);
    dailyFollowUp=false;
    get("scene").removeAttribute("data-success-zone");
    get("stimulus").className = "stimulus";
    show(game==="daily"?"先看生活情境":question.label);
    const ruleChanged=game==="color"&&lastRule!==question.label;
    get("stimulus").innerHTML = ruleChanged?"":question.html;
    optionLabels(question.options,question.icons);
    if(question.present)get("stimulus").textContent = question.present;
    lastRule=question.label;
    setPhase(ruleChanged?"rule-change":"presenting",question.present?(level()===2?1350:2500):ruleChanged?(level()===2?700:1500):550);
  }
}
function previewStep() {
  get("stimulus").className = "stimulus";
  note(level() === 2 ? "記住每朵花，全部顯示完後倒序作答。" : "記住每朵花，全部顯示完後依序作答。");
  const flower=sequence[display++];
  show(`觀察花朵 ${display}／${sequence.length}`);
  get("stimulus").innerHTML=cognitiveIcon("forest",forestIcons[letters.indexOf(flower)]);
  bell(true,[440,494,554,622][letters.indexOf(flower)]);
  setPhase("preview", [1800,1150,780][level()]);
}
function cue() {
  if (held.size) {
    show("請先放開，再等提示");
    setPhase("waiting");
    return;
  }
  target = game === "forest" ? sequence[level()===2?sequence.length-1-step:step] : question.target;
  show(game === "forest" ? `現在輪到你了 · 已完成 ${step}／${sequence.length}` : question.label);
  if(game==="daily"){
    optionLabels(question.options,question.icons);
    get("stimulus").textContent=question.present;
  }
  if(game==="forest")get("stimulus").replaceChildren();
  note("");
  shown = performance.now();
  bell(true,494);
  const windowMs = trainingFormat==="practice" ? Infinity : pace*(game==="daily"?[11000,8500,6500][level()]:[8500,5500,3800][level()]);
  setPhase("cue", windowMs);
}
function record(zone) {
  const reaction = zone ? Math.max(0, (answerAt ?? performance.now())-shown) : null;
  answerAt=null;
  const good = zone === target;
  dailyFollowUp=Boolean(good&&question?.followUp);
  const sequenceComplete = good && game === "forest" && step+1 === sequence.length ? sequence.length : 0;
  const awarded=good && (game!=="forest" || step>=memoryCredit);
  pending.push({task_id: pending.length+1, target_zone:target, actual_zone:zone, reaction_time:reaction, sequence_complete:sequenceComplete,
    category:game==="forest"?(level()===2?"反向記憶":"順向記憶"):question.category, question_id:question?.id??null, hint_used:assisted||replayCount>0, awarded,
    ...(game === "color" ? {rule:question.rule,stimulusColor:question.stimulusColor,
      stimulusWord:question.stimulusWord,isIncongruent:question.isIncongruent,optionOrder:question.optionOrder} : {})});
  if (good) {
    correct++; combo++;
    score += (awarded?10:0) + (game==="fruit"&&combo%5===0?10:0)+(sequenceComplete?20:0);
    if(game==="forest")memoryCredit=Math.max(memoryCredit,step+1);
    reactions.push(reaction);
    visuals(zone);
  } else {
    combo = 0;
    if (zone) wrong++; else timeouts++;
    get("stimulus").classList.add(zone?"gentle-shake":"depart");
  }
  bell(good);
  show(good ? sequenceComplete ? "路徑完成！" : game==="garden" ? "花開了！" : "做得好！" : zone ? "再試下一步" : "可以再試一次");
  note(good && game==="fruit" && combo%5===0 ? "連續答對加 10 分" : zone ? (!good&&game==="animal"?"想想牠通常在哪裡活動":"") : "這題時間到了");
  if (game === "forest") {
    memoryRetry=!good;
    step = good ? step+1 : sequence.length;
  }
  setPhase("feedback", game === "garden" ? [450,325,225][level()] : 600);
  flush().catch(() => note("紀錄暫未同步，結束時會重試。"));
  if(/^\d+$/.test(trainingFormat) && pending.length>=Number(trainingFormat)) setPhase("final-feedback",650);
}
function edge(zone, down) {
  if (down) {
    if (held.has(zone)) return;
    held.add(zone);
    if (phase === "ready-next") prepareNext();
    if (phase === "cue") {
      if(decision){decision.ambiguous=true;}
      else if(held.size===1){
        const current={zone,shown,arrival:performance.now(),ambiguous:false};
        decision=current;
        setTimeout(()=>{
          if(decision!==current)return;
          decision=null;
          if(phase!=="cue"||current.shown!==shown)return;
          if(current.ambiguous){note("收到兩區同時按下，請放開後再選。");return;}
          answerAt=current.arrival;
          record(current.zone);
        },85);
      }
    }
  } else {
    held.delete(zone);
    if (phase === "release-before-next" && !held.size) prepareNext();
    if (phase === "waiting" && !held.size && deadline === Infinity) setPhase("waiting", 300);
  }
}
function pause(message) {
  if (game === "forest" && ["memory-intro","preview","preview-gap"].includes(phase)) {
    memoryRetry = true;
    step = sequence.length;
  }
  stopMusic();
  elapsed = openTime();
  activeSince = null;
  show("訓練暫停");
  note(message);
  setPhase("paused");
}
async function saveFinish() {
  setPhase("saving");
  try {
    await flush();
    await post("session/" + session.id + "/finish", finishPayload);
    location.assign("/result.html?id=" + session.id);
  } catch {
    await leaveStageFullscreen();
    show("目前無法儲存");
    note("確認本機服務正常後，按「重試儲存」。");
    setPhase("save-error");
    get("retry-save").hidden = false;
  }
}
function finish(status) {
  stopMusic();
  finishPayload = {duration: trainingFormat==="timed" ? Math.min(session.limit,openTime()/1000) : openTime()/1000, status};
  activeSince = null;
  void saveFinish();
}
function prepareSession() {
  shuffleOptions = get("shuffle-options").checked;
  repositionMs = Number(get("reposition").value);
  trainingFormat=get("format").value;
  assisted=trainingFormat==="practice"&&get("assist").checked;
  if (game === "color") {
    const percent = get("stroop-ratio").valueAsNumber;
    stroopNext = stroopQuestions({mode:get("stroop-mode").value,maxRun:[3,2,1][level()],
      incongruentRatio:Number.isFinite(percent) ? Math.min(100,Math.max(0,percent))/100 : .8});
  }
  pace=Number(get("pace").value);
  session = {id:crypto.randomUUID?.() || "xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx".replace(/[xy]/g,c=>(c==="x"?Math.random()*16|0:8+Math.random()*4|0).toString(16)),
    game_mode:game, difficulty:get("difficulty").value, input_mode:"hardware", limit:Number(get("duration").value),
    ruleset:"cognitive", format:trainingFormat, assisted, pace};
  pending = []; sent = 0; startSaved = false;
  elapsed = 0; activeSince = null; score = combo = correct = wrong = timeouts = 0;
  reactions = [];
  memoryRetry=false;replayCount=0;decision=null;lastRule=null;question=null;dailyFollowUp=false;
  if (game === "daily") dailyDeck = createDailyQuestionDeck(bank,level());
  musicIndex=0;nextMusic=0;
  scene();
  for (const zone of hardwareDown) held.add(zone);
}
get("start").onclick = () => {
  const error = get("start-error");
  error.hidden = true;
  try {
    prepareSession();
  } catch (cause) {
    console.error("Game initialization failed", cause);
    error.textContent = "遊戲載入失敗，請重新整理頁面後再試。";
    error.hidden = false;
    return;
  }
  document.body.classList.add("playing");
  document.querySelector(".training-controls").hidden = true;
  stage.hidden = false;
  window.scrollTo(0, 0);
  if (!stageIsFullscreen()) void enterStageFullscreen();
  note("準備開始");
  countdown();
  if ("AudioContext" in window) {
    try {
      audio ??= new AudioContext();
      audio.resume().catch(() => {});
    } catch (cause) { console.warn("Game audio unavailable", cause); }
  }
  flush().catch(() => note("伺服器暫未回應，結束時會重試。"));
};
get("pause").onclick = () => phase === "paused" ? countdown() : pause("選擇繼續後會重新倒數。");
get("stop").onclick = () => finish("stopped");
get("retry-save").onclick = () => {
  get("retry-save").hidden = true;
  void saveFinish();
};
get("repeat").onclick = () => {replayCount++;memoryRetry=true;nextRound();};
async function enterStageFullscreen() {
  try { await stage.requestFullscreen(); }
  catch { stage.classList.add("stage-expanded"); }
  stage.scrollTop = 0;
  updateFullscreenButton();
}
function stageIsFullscreen() {
  return document.fullscreenElement === stage || stage.classList.contains("stage-expanded");
}
function updateFullscreenButton() {
  get("fullscreen").textContent = stageIsFullscreen() ? "退出全螢幕" : "全螢幕";
  document.documentElement.classList.toggle("stage-fullscreen-active",stageIsFullscreen());
}
async function leaveStageFullscreen() {
  stage.classList.remove("stage-expanded");
  if (document.fullscreenElement === stage) await document.exitFullscreen().catch(()=>{});
  updateFullscreenButton();
}
get("fullscreen").onclick = () => stageIsFullscreen() ? leaveStageFullscreen() : enterStageFullscreen();
document.addEventListener("fullscreenchange", updateFullscreenButton);
document.addEventListener("keydown", event => {
  if (event.key === "Escape" && stage.classList.contains("stage-expanded")) void leaveStageFullscreen();
});
get("contrast").onchange = () => document.documentElement.classList.toggle("contrast", get("contrast").checked);
get("muted").onchange=()=>{if(get("muted").checked)stopMusic();};
get("music").onchange=()=>{if(!get("music").checked)stopMusic();};
document.addEventListener("visibilitychange", () => {
  if (document.hidden && !["idle","paused","saving","save-error"].includes(phase)) pause("切回遊戲後可繼續。");
});
function connect() {
  const protocol = location.protocol === "https:" ? "wss:" : "ws:";
  const socket = new WebSocket(`${protocol}//${location.host}/ws`);
  function offline() {
    const wasOnline = connected;
    connected = false; lastSample = -1; hardwareDown.clear();
    held.clear();
    if (wasOnline && ["countdown","preview","waiting","cue","feedback","preview-gap","presenting","rule-change","memory-intro","final-feedback","release-before-next","ready-next"].includes(phase)) pause("地墊已斷線。重新連線後可繼續。");
    if (wasOnline) render();
  }
  socket.onmessage = ({data}) => {
    const packet = JSON.parse(data);
    const wifi = packet.source === "wifi";
    const zones = packet.zone_samples ?? {A:packet.samples};
    const stream = Object.entries(zones).flatMap(([zone,samples])=>
      samples.map(([ms,,down,event,sequence])=>({zone, order:wifi?sequence:ms, down, event})))
      .sort((a,b)=>a.order-b.order);
    if (!packet.connected || !stream.length) { offline(); return; }
    if (wifi && bootId !== undefined && bootId !== packet.boot_id) offline();
    if (!wifi && stream.at(-1).order < lastSample) offline();
    bootId = packet.boot_id;
    connectionType = wifi ? "Wi-Fi" : "USB";
    availableZones = Object.keys(zones);
    hardwareDown = new Set(availableZones.filter(zone=>zones[zone].at(-1)?.[2]));
    const wasOnline = connected;
    connected = true;
    if (!wasOnline) for (const zone of hardwareDown) held.add(zone);
    if (lastSample >= 0) for (const {zone,order,down,event} of stream) {
      if (order > lastSample && event !== "-") edge(zone,down);
    }
    lastSample = stream.at(-1).order;
    if (!wasOnline) render();
  };
  socket.onclose = () => { offline(); setTimeout(connect,1500); };
}
function frame(now) {
  if (phase === "ready-next" && now < deadline) {
    const seconds = Math.ceil((deadline - now) / 1000);
    const message = `回到起始位置 · ${seconds} 秒`;
    if (get("cue").textContent !== message) show(message);
  }
  playMusic(now);
  const remaining = Math.max(0, Number(get("duration").value)-Math.floor(openTime()/1000));
  get("remaining").textContent = trainingFormat==="practice"?"不限時間":/^\d+$/.test(trainingFormat??"")?`${pending.length}／${trainingFormat} 題`:remaining+" 秒";
  if (activeSince !== null && trainingFormat==="timed" && openTime() >= session.limit * 1000) finish("completed");
  else if (now >= deadline) {
    if (phase === "countdown") {
      display--;
      if (display > 0) { show(String(display)); bell(true,392+display*40);setPhase("countdown",1000); }
      else { activeSince = performance.now(); prepareNext(); }
    } else if (phase === "memory-intro") previewStep();
    else if (phase === "rule-change") {
      get("stimulus").innerHTML=question.html;
      setPhase("presenting",550);
    }
    else if (phase === "presenting") cue();
    else if (phase === "final-feedback") finish("completed");
    else if (phase === "preview") {
      get("stimulus").replaceChildren();
      show("記住剛才的方向");
      setPhase("preview-gap",250);
    } else if (phase === "preview-gap") {
      if (display < sequence.length) previewStep();
      else cue();
    } else if (phase === "waiting") cue();
    else if (phase === "cue") record(null);
    else if (phase === "feedback") prepareNext();
    else if (phase === "ready-next") {
      if (game === "forest" && step < sequence.length) cue();
      else nextRound();
    }
  }
  requestAnimationFrame(frame);
}
render();
connect();
requestAnimationFrame(frame);

loadUsers();
