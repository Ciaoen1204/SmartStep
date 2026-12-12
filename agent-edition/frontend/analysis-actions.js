/* AI drafts and QR links are generated on the server from selected stored records. */
(() => {
  'use strict';
  const root=document.getElementById('analysis-root');if(!root)return;
  const $=id=>document.getElementById(id);
  const escape=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const day=s=>new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Taipei'}).format(new Date(s));
  const names={summary:'整體表現統計',distribution:'正確作答反應時間分布',speed_accuracy:'速度與正確率',gonogo:'Go/No-Go 與提示使用',comparison:'遊戲與難度統計',trends:'個人歷次趨勢與設定比較',session:'單場逐題分析',table:'各場分析數據'};
  let rows=[],revision=0,generated=null,share=null,shareRequest=0;
  const section=document.createElement('section');section.className='panel analysis-agent';section.id='analysis-agent';
  section.innerHTML=`<h2>AI 訓練成果助理</h2><p>依已儲存紀錄整理單場摘要、最近七天週報與下次訓練建議。數值由程式計算，Gemini 選擇重點，建議保留為草稿。</p>
    <div class="analysis-agent-controls"><label>週報結束日期<input type="date" id="analysis-week-end"></label><label>生成方式<select id="analysis-ai-mode"><option value="ai">Gemini（未完成時使用規則摘要）</option><option value="rules">規則摘要</option></select></label></div>
    <div class="actions"><button type="button" class="link-button primary" data-analysis-ai="ai_session" disabled>生成單場摘要</button><button type="button" class="link-button" data-analysis-ai="ai_weekly" disabled>生成個人週報</button><button type="button" class="link-button" data-analysis-ai="ai_plan" disabled>生成下次訓練建議</button></div>
    <p class="fine">單場摘要使用下方「選擇場次」的紀錄。週報範圍為結束日往前七天，且只納入目前篩選的紀錄。多人資料請先選定一位使用者。</p>
    <div id="analysis-ai-output" aria-live="polite"></div>`;
  root.before(section);
  const dialog=document.createElement('dialog');dialog.id='analysis-share-dialog';
  dialog.innerHTML=`<form method="dialog" class="analysis-dialog-head"><h2 id="analysis-share-title">匯出 QR Code</h2><button class="link-button" aria-label="關閉分享視窗">關閉</button></form>
    <p>分享內容是此刻的固定快照。持有 QR Code 的人可查看，伺服器需保持開啟。</p>
    <label for="analysis-share-base">手機可連線的網站根網址</label><input id="analysis-share-base" list="analysis-share-bases" type="url" placeholder="http://192.168.1.10:8000"><datalist id="analysis-share-bases"></datalist>
    <p class="fine">同一 Wi-Fi 下請使用電腦的區域網路 IP。伺服器需監聽 0.0.0.0，並允許連入該連接埠。基本版可使用 start.bat lan。已部署的網站可填入 HTTPS 網址。</p>
    <button type="button" class="link-button" id="analysis-share-update">產生 QR Code</button><p id="analysis-share-message" role="status"></p>
    <div id="analysis-share-result" hidden><img id="analysis-share-image" alt="分析快照 QR Code" width="280" height="280"><label for="analysis-share-url">掃碼開啟的連結</label><input id="analysis-share-url" readonly><div class="actions"><a id="analysis-share-download" class="link-button primary" download>下載 QR Code PNG</a><button type="button" class="link-button" id="analysis-share-copy">複製連結</button><a id="analysis-share-open" class="link-button" target="_blank" rel="noopener noreferrer">本機預覽</a></div></div>`;
  document.body.append(dialog);
  async function post(path,payload){
    const r=await fetch('/api/analysis/'+path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)});
    const data=await r.json().catch(()=>({}));
    if(!r.ok)throw new Error(typeof data.detail==='string'?data.detail:Array.isArray(data.detail)?data.detail.map(d=>d.msg).join('，'):`操作未完成（${r.status}），請確認已重新啟動最新版伺服器。`);
    return data;
  }
  const focus=()=>$('analysis-session')?.value||rows.at(-1)?.id;
  function payload(kind){
    let focusId=focus();
    if(kind==='trends'){
      const key=$('analysis-condition')?.value;
      const condition=r=>JSON.stringify([r.user_id,r.game_mode,r.difficulty,r.input_mode,r.ruleset,r.format,Boolean(r.assisted),r.pace??1,r.time_limit]);
      focusId=rows.find(r=>condition(r)===key)?.id;
    }
    return {session_ids:rows.map(r=>r.id),focus_id:focusId,kind};
  }
  function enabled(busy=false){
    document.querySelectorAll('[data-analysis-ai]').forEach(b=>b.disabled=busy||!rows.length);
  }
  async function makeAI(kind){
    const at=revision,selected=payload(kind);
    if(new Set(rows.map(r=>r.user_id)).size!==1){$('analysis-ai-output').textContent='請先用上方使用者篩選選定一位使用者。';return;}
    if(kind==='ai_weekly'&&!$('analysis-week-end').value){$('analysis-ai-output').textContent='請先選擇週報結束日期。';return;}
    enabled(true);$('analysis-ai-output').textContent='正在整理已驗證數據與摘要重點…';generated=null;
    try{
      const data=await post('generate',{...selected,end_date:$('analysis-week-end').value||null,use_ai:$('analysis-ai-mode').value==='ai'});
      if(at!==revision)return;
      generated=data;
      $('analysis-ai-output').innerHTML=`<article class="analysis-draft"><div class="analysis-panel-head"><h3>${escape(data.title)}</h3><span class="badge">${data.source==='gemini'?'Gemini 整理重點':'規則摘要'}</span></div><p class="fine">${escape(data.note)}</p>${data.period?`<p>週報期間 ${escape(data.period.start)} 至 ${escape(data.period.end)}</p>`:''}<h4>${escape(data.focus)}</h4>${data.paragraphs.map(p=>`<p>${escape(p)}</p>`).join('')}${data.suggestions.length?'<h4>下次訓練建議</h4><ul>'+data.suggestions.map(p=>`<li>${escape(p)}</li>`).join('')+'</ul>':''}<p class="fine">內容僅描述遊戲表現，請由陪同者或工作人員確認建議。</p><div class="actions"><button id="analysis-ai-qr" class="link-button primary" type="button">匯出這份摘要 QR Code</button><a href="${escape(data.path)}" class="link-button" target="_blank" rel="noopener noreferrer">預覽／列印摘要</a></div></article>`;
      $('analysis-ai-qr').onclick=()=>openShare(data);
    }catch(e){if(at===revision)$('analysis-ai-output').textContent=e.message;}
    finally{if(at===revision)enabled(false);}
  }
  section.querySelectorAll('[data-analysis-ai]').forEach(b=>b.onclick=()=>makeAI(b.dataset.analysisAi));
  root.addEventListener('change',event=>{
    if(event.target.id==='analysis-session'){
      ++revision;generated=null;$('analysis-ai-output').textContent='';enabled(false);
    }
  });
  async function openShare(data){
    share=data;$('analysis-share-title').textContent=data.title+' · QR Code';$('analysis-share-result').hidden=true;
    $('analysis-share-message').textContent='';if(!dialog.open)dialog.showModal();
    if(!$('analysis-share-base').value){
      try{
        const r=await fetch('/api/analysis/status');if(!r.ok)throw new Error();const status=await r.json();
        $('analysis-share-bases').replaceChildren(...status.share_bases.map(base=>new Option(base,base)));
        $('analysis-share-base').value=status.share_bases[0]||'';
      }catch{}
    }
    if($('analysis-share-base').value)await updateQR();
    else $('analysis-share-message').textContent='請填入手機可連線的網址，再產生 QR Code。';
  }
  async function updateQR(){
    if(!share)return;
    const version=++shareRequest;
    const base=$('analysis-share-base').value.trim().replace(/\/$/,'');
    $('analysis-share-result').hidden=true;$('analysis-share-message').textContent='正在產生 QR Code…';
    const endpoint=`/api/analysis/share/${encodeURIComponent(share.token)}/qr.png?base=${encodeURIComponent(base)}`;
    try{
      const response=await fetch(endpoint);
      if(!response.ok){const error=await response.json();throw new Error(typeof error.detail==='string'?error.detail:'請檢查分享網址');}
      const blob=await response.blob();if(version!==shareRequest)return;
      if($('analysis-share-image').dataset.objectUrl)URL.revokeObjectURL($('analysis-share-image').dataset.objectUrl);
      const url=URL.createObjectURL(blob);$('analysis-share-image').src=url;$('analysis-share-image').dataset.objectUrl=url;
      $('analysis-share-download').href=endpoint;
      $('analysis-share-url').value=base+share.path;
      $('analysis-share-open').href=share.path;
      $('analysis-share-result').hidden=false;$('analysis-share-message').textContent='QR Code 已產生，請確認手機能連線到下方網址。';
    }catch(e){if(version===shareRequest)$('analysis-share-message').textContent=e.message;}
  }
  $('analysis-share-update').onclick=updateQR;
  $('analysis-share-copy').onclick=async()=>{
    try{await navigator.clipboard.writeText($('analysis-share-url').value);$('analysis-share-message').textContent='已複製分享連結';}
    catch{$('analysis-share-url').select();$('analysis-share-message').textContent='請複製已選取的連結';}
  };
  dialog.addEventListener('close',()=>{++shareRequest;});
  window.addEventListener('analysis:loading',()=>{
    ++revision;rows=[];generated=null;enabled();
    $('analysis-ai-output').textContent='';
  });
  window.addEventListener('analysis:ready',event=>{
    ++revision;rows=event.detail.rows;generated=null;enabled();
    if(!$('analysis-week-end').value&&rows.length)$('analysis-week-end').value=day(rows.at(-1).started_at);
    const header=document.createElement('div');header.className='analysis-panel-head';header.innerHTML='<h2>整體表現統計</h2>';
    root.prepend(header);
    const panels=[['summary',header],...Array.from(root.querySelectorAll('section.panel')).flatMap(panel=>{
      const h=panel.querySelector('h2');const kind=Object.keys(names).find(k=>names[k]===h?.textContent);
      if(!kind)return [];
      const head=document.createElement('div');head.className='analysis-panel-head';h.before(head);head.append(h);return [[kind,head]];
    })];
    panels.forEach(([kind,head])=>{
      const button=document.createElement('button');button.type='button';button.className='link-button analysis-qr-button';button.textContent='匯出 QR Code';button.dataset.analysisShare=kind;
      button.onclick=async()=>{
        const at=revision;button.disabled=true;
        try{const data=await post('share',payload(kind));if(at===revision)await openShare(data);}
        catch(e){const p=document.createElement('p');p.className='analysis-action-error';p.setAttribute('role','alert');p.textContent=e.message;head.querySelector('.analysis-action-error')?.remove();head.append(p);}
        finally{button.disabled=false;}
      };head.append(button);
    });
  });
})();
