// 使用者／照護者、訓練計畫、照護者週報、週報排程設定。共用 pages.js 的 byId、read、titles、levels、date、escapeHtml。
async function send(path, method, body) {
  const response = await fetch("/api/" + path, {method, headers:{"Content-Type":"application/json"}, body: body === undefined ? undefined : JSON.stringify(body)});
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    const detail = Array.isArray(data.detail) ? data.detail.map(d => d.msg).join("；") : data.detail;
    throw new Error(detail || `錯誤 ${response.status}`);
  }
  return data;
}
const paceText = {1:"標準速度", 1.5:"多 50% 思考時間", 2:"加倍思考時間"};
const formatText = {timed:"計時", practice:"不限時練習", "10":"10 題", "20":"20 題", "30":"30 題"};
const decisionText = {up:"升一級", down:"降一級", keep:"維持"};
const planStatus = {proposed:["待核准","warn"], approved:["已核准","good"], rejected:["已退回",""]};
const sourceText = source => source.startsWith("gemini") ? "Gemini 撰寫" : source.startsWith("template") ? "範本文字" : "規則產生";
function planText(plan) {
  return `${titles[plan.game]}${plan.variant==="gonogo" ? "（單踏板）" : ""} · ${levels[plan.difficulty]} · ${paceText[plan.pace]} · ${formatText[plan.format]} · 每週 ${plan.weekly_sessions} 次`;
}

// ───────── 使用者頁 ─────────
const userLabel = u => u.id === 1 ? "LOCAL（本機使用者）" : u.display_name || u.code;
if (byId("user-list")) {
  let selected = Number(new URLSearchParams(location.search).get("user")) || null;
  const users = async () => {
    const rows = await read("users");
    byId("user-list").replaceChildren(...rows.map(u => {
      const row = document.createElement("button");
      row.className = "row";
      if (u.id === selected) row.setAttribute("aria-current", "true");
      row.innerHTML = `<strong>${escapeHtml(userLabel(u))}</strong>
        <small>${u.session_count} 場 · 照護者 ${u.caregiver_count} 位 · ${u.last_session ? "最近 " + date(u.last_session) : "尚無紀錄"}</small>
        ${u.active ? "" : '<span class="badge">已停用</span>'}`;
      row.onclick = () => { selected = u.id; history.replaceState(null, "", "?user=" + u.id); users(); detail(u); };
      return row;
    }));
    const current = rows.find(u => u.id === selected);
    if (current && byId("detail-body").hidden) detail(current);
  };
  async function caregivers(user) {
    const rows = await read(`users/${user.id}/caregivers`);
    if (selected !== user.id) return;
    byId("caregiver-list").replaceChildren(...rows.map(c => {
      const row = document.createElement("div");
      row.className = "row";
      row.innerHTML = `<span><strong>${escapeHtml(c.name)}</strong> <small>${escapeHtml(c.email)}</small></span>
        <span><label><input type="checkbox" ${c.receive_reports ? "checked" : ""}> 接收週報</label> <button class="link-button">刪除</button></span>`;
      row.querySelector("input").onchange = e => send(`caregivers/${c.id}`, "PATCH", {receive_reports: e.target.checked});
      row.querySelector("button").onclick = async () => {
        if (!confirm(`刪除照護者「${c.name}」？`)) return;
        await send(`caregivers/${c.id}`, "DELETE"); caregivers(user); users();
      };
      return row;
    }));
    if (!rows.length) byId("caregiver-list").textContent = "尚未設定照護者，週報無法寄出。";
  }
  async function plans(user) {
    const [current, rows] = await Promise.all([read(`users/${user.id}/plan`), read(`users/${user.id}/plans`)]);
    if (selected !== user.id) return;
    byId("current-plan").innerHTML = current.plan
      ? `<strong>目前計畫：</strong>${escapeHtml(planText(current.plan))}<br><small class="fine">核准於 ${date(current.approved_at)}，遊戲頁選這位使用者時會自動帶入</small>`
      : "尚無核准的計畫，遊戲頁使用一般預設值。";
    byId("plan-list").replaceChildren(...rows.slice(0, 6).map(p => {
      const card = document.createElement("div");
      card.className = "plan-card";
      const [label, tone] = planStatus[p.status] ?? [p.status, ""];
      const tools = p.evidence.tool_calls?.length ? ` · AI 查詢 ${p.evidence.tool_calls.length} 次` : "";
      card.innerHTML = `<h4>${escapeHtml(planText(p.plan))} <span class="badge ${tone}">${label}</span></h4>
        <p>${escapeHtml(p.reason)}</p>
        <p class="fine">規則判定：${decisionText[p.plan.decision] ?? "—"} · ${sourceText(p.source)}${tools} · ${date(p.created_at)}${p.check_note ? "<br>" + escapeHtml(p.check_note) : ""}</p>
        ${p.status === "proposed" ? '<div class="actions"><button class="primary" data-act="approve">核准並帶入遊戲</button><button data-act="reject">退回</button></div>' : ""}`;
      card.querySelectorAll("button[data-act]").forEach(button => button.onclick = async () => {
        try { await send(`plans/${p.id}/${button.dataset.act}`, "POST"); plans(user); }
        catch (error) { byId("plan-tip").textContent = error.message; }
      });
      return card;
    }));
  }
  async function detail(user) {
    const label = userLabel(user);
    byId("detail-title").textContent = "正在管理 · " + label;
    byId("open-reports").href = "/reports.html?user=" + user.id;
    for (const form of byId("detail-body").querySelectorAll("form")) form.reset();
    for (const block of byId("detail-body").querySelectorAll("details")) block.open = false;
    for (const id of ["tester-password-tip","plan-tip","caregiver-tip","plan-list","current-plan","caregiver-list"]) byId(id).replaceChildren();
    byId("tester-password").onsubmit = async e => {
      e.preventDefault();
      const form = e.target;
      if (!confirm("確定要更新「" + label + "」的密碼？此帳號將會登出。")) return;
      try {
        await send("users/" + user.id + "/password", "PUT", {code:user.code,password:form.elements.password.value});
        if (selected !== user.id) return;
        form.reset();
        byId("tester-password-tip").textContent = "密碼已更新，請到登入頁使用新密碼登入。";
        refreshAccount();
      } catch (error) {
        if (selected === user.id) byId("tester-password-tip").textContent = error.message;
      }
    };
    byId("detail-body").hidden = false;
    byId("caregiver-form").onsubmit = async e => {
      e.preventDefault();
      const form = e.target;
      try {
        await send(`users/${user.id}/caregivers`, "POST", {name: form.elements.name.value, email: form.email.value, receive_reports: form.receive.checked});
        if (selected !== user.id) { users(); return; }
        form.reset(); form.receive.checked = true; byId("caregiver-tip").textContent = "已加入。";
        caregivers(user); users();
      } catch (error) { byId("caregiver-tip").textContent = error.message; }
    };
    byId("plan-form").onsubmit = async e => {
      e.preventDefault();
      byId("plan-tip").textContent = "產生中…";
      try {
        await send(`users/${user.id}/plans/propose`, "POST", {note: e.target.note.value || null, include_simulation: e.target.sim?.checked ?? false});
        byId("plan-tip").textContent = "已產生建議，請確認後核准或退回。";
        plans(user);
      } catch (error) { byId("plan-tip").textContent = error.message; }
    };
    await Promise.all([caregivers(user), plans(user)]);
  }
  byId("user-form").onsubmit = async e => {
    e.preventDefault();
    try {
      const user = await send("users", "POST", {code: e.target.code.value.trim()});
      e.target.reset(); selected = user.id; byId("user-tip").textContent = `已新增 ${user.code}。`;
      history.replaceState(null, "", "?user=" + user.id);
      byId("new-user").open = false;
      detail(user);
      byId("password-settings").open = true;
      byId("tester-password").elements.password.focus();
      await users();
    } catch (error) { byId("user-tip").textContent = error.message; }
  };
  users();
}

// ───────── 報告頁 ─────────
if (byId("report-list")) {
  let openId = null;
  const form = byId("report-form");
  form.end.value = new Intl.DateTimeFormat("sv-SE", {timeZone:"Asia/Taipei"}).format(new Date());
  const weekdays = ["星期一","星期二","星期三","星期四","星期五","星期六","星期日"];
  Promise.all([read("agent/status"), read("agent/settings")]).then(([s, cfg]) => {
    byId("agent-status").textContent = `文字：${s.gemini ? `Gemini（${s.model}）` : "未設定 Gemini 金鑰，使用固定範本"} · 寄信：${s.smtp ? `SMTP ${s.smtp_host}` : "未設定 SMTP，無法寄出"}`;
    byId("schedule-note").innerHTML = `排程：每週${weekdays[cfg.report_weekday]} ${cfg.report_time}（台北）自動產生草稿${cfg.auto_send ? "並自動寄出" : "，需人工確認後寄出"}。伺服器沒開就不會產生。<a href="/settings.html">修改排程</a>`;
  }).catch(() => {});
  read("users?active_only=true").then(rows => {
    byId("report-user").replaceChildren(...rows.map(u => new Option(userLabel(u), u.id)));
    const target = new URLSearchParams(location.search).get("user");
    if (target) byId("report-user").value = target;
    byId("report-user").required = true;
  });
  const statusBadge = {draft:["草稿","warn"], sent:["已寄出","good"], failed:["寄送失敗","bad"]};
  async function list() {
    const rows = await read("reports");
    byId("report-list").replaceChildren(...rows.map(r => {
      const row = document.createElement("button");
      row.className = "row";
      if (r.id === openId) row.setAttribute("aria-current", "true");
      const [label, tone] = statusBadge[r.status] ?? [r.status, ""];
      row.innerHTML = `<strong>${escapeHtml(r.user_code)}</strong><small>${r.period_start}～${r.period_end} · ${sourceText(r.source)}${r.trigger==="schedule" ? " · 排程" : ""}</small><span class="badge ${tone}">${label}</span>`;
      row.onclick = () => open(r.id);
      return row;
    }));
    if (!rows.length) byId("report-list").textContent = "還沒有報告。";
  }
  async function open(id) {
    openId = id;
    const r = await read("reports/" + id);
    const caregivers = await read(`users/${r.user_id}/caregivers`);
    const receivers = caregivers.filter(c => c.receive_reports);
    byId("report-title").textContent = `${r.user_code} 週報 · ${r.period_start}～${r.period_end}`;
    byId("report-body").hidden = false;
    byId("report-meta").textContent = `${sourceText(r.source)}${r.source.includes("edited") ? "（已人工修改）" : ""} · ${r.stats.data_source} · 建立於 ${date(r.created_at)}${r.check_note ? " · " + r.check_note : ""}`
      + (r.status === "sent" ? ` · 已於 ${date(r.sent_at)} 寄給 ${r.recipients}` : r.status === "failed" ? ` · 寄送失敗：${r.error}` : "");
    byId("report-alerts").replaceChildren(...r.stats.alerts.map(a => Object.assign(document.createElement("li"), {textContent: "規則提醒：" + a.message})));
    byId("report-text").value = r.body;
    const preview = byId("report-preview");
    const showPreview = () => { preview.src = `/api/reports/${id}/preview?t=${Date.now()}`; };
    preview.onload = () => { preview.style.height = preview.contentDocument.documentElement.scrollHeight + "px"; };
    showPreview();
    byId("report-text").readOnly = r.status === "sent";
    byId("report-warn").textContent = "";
    byId("report-recipients").textContent = receivers.length ? `收件人：${receivers.map(c => `${c.name}（${c.email}）`).join("、")}` : "這位使用者沒有接收週報的照護者，請先到「使用者」頁設定。";
    byId("report-stats").textContent = JSON.stringify(r.stats, null, 2);
    byId("save-report").disabled = r.status === "sent";
    byId("send-report").disabled = r.status === "sent" || !receivers.length;
    byId("save-report").onclick = async () => {
      try {
        const saved = await send("reports/" + id, "PUT", {body: byId("report-text").value});
        r.body = saved.body;
        showPreview();
        byId("report-warn").textContent = saved.warnings.length ? "已儲存，但請再確認：" + saved.warnings.join("；") : "已儲存。";
        list();
      } catch (error) { byId("report-warn").textContent = error.message; }
    };
    byId("send-report").onclick = async () => {
      if (byId("report-text").value !== r.body) { byId("report-warn").textContent = "內文有修改，請先按「儲存修改」。"; return; }
      if (!confirm(`確定寄出給 ${receivers.map(c => c.email).join("、")}？`)) return;
      byId("send-report").disabled = true;
      byId("report-warn").textContent = "寄送中…";
      try { await send(`reports/${id}/send`, "POST"); }
      catch (error) { byId("report-warn").textContent = error.message; }
      await open(id); list();
    };
    list();
  }
  form.onsubmit = async e => {
    e.preventDefault();
    byId("report-tip").textContent = "產生中…";
    try {
      const r = await send("reports/generate", "POST", {user_id: Number(form.user.value), end_date: form.end.value || null,
        include_simulation: form.sim.checked, note: form.note.value || null});
      byId("report-tip").textContent = "草稿已產生。";
      await open(r.id);
    } catch (error) { byId("report-tip").textContent = error.message; }
  };
  list();
}

// ───────── 設定頁：週報排程 ─────────
if (byId("agent-settings")) {
  const form = byId("agent-settings");
  read("agent/settings").then(s => {
    form.weekday.value = String(s.report_weekday); form.time.value = s.report_time; form.auto.checked = s.auto_send;
  });
  read("agent/status").then(s => {
    byId("agent-keys").textContent = `Gemini：${s.gemini ? "已設定（" + s.model + "）" : "未設定，週報用範本、計畫用規則"} · SMTP：${s.smtp ? "已設定" : "未設定"}。金鑰放在專案資料夾的 .env，修改後要重開伺服器。`;
  });
  form.onsubmit = async e => {
    e.preventDefault();
    try {
      await send("agent/settings", "POST", {report_weekday: Number(form.weekday.value), report_time: form.time.value, auto_send: form.auto.checked});
      byId("agent-saved").textContent = "已儲存。";
    } catch (error) { byId("agent-saved").textContent = error.message; }
  };
}
