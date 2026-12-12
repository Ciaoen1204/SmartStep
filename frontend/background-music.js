/* The provided MP3 loops during play. Game cue sounds keep their existing audio path. */
class GameBackgroundMusic {
  constructor() {
    this.media=document.getElementById('background-music');
    this.enabled=document.getElementById('music');
    this.volume=document.getElementById('music-volume');
    this.master=document.getElementById('volume');
    this.muted=document.getElementById('muted');
    this.toggle=document.getElementById('music-toggle');
    this.status=document.getElementById('music-status');
    this.active=false;this.pending=null;this.blocked=false;
    try {
      const saved=JSON.parse(localStorage.getItem('step-mat-music')||'null');
      if(typeof saved?.enabled==='boolean')this.enabled.checked=saved.enabled;
      if(Number.isFinite(saved?.volume))this.volume.value=Math.min(100,Math.max(0,saved.volume));
    }catch{}
    this.media.loop=true;
    const update=()=>{this.blocked=false;this.save();this.sync();};
    this.enabled.addEventListener('change',update);
    this.volume.addEventListener('input',update);
    this.master.addEventListener('input',update);
    this.muted.addEventListener('change',update);
    this.toggle.addEventListener('click',()=>{
      if(!this.blocked||!this.enabled.checked)this.enabled.checked=!this.enabled.checked;
      update();
    });
    this.media.addEventListener('error',()=>{
      this.blocked=true;
      this.status.textContent='背景音樂載入失敗，請確認音樂檔案後重新整理。';
      this.updateButton();
    });
    window.addEventListener('pagehide',()=>this.pause());
    document.addEventListener('visibilitychange',()=>{if(document.hidden)this.pause();});
    this.sync();
  }
  save(){
    try{localStorage.setItem('step-mat-music',JSON.stringify({enabled:this.enabled.checked,volume:Number(this.volume.value)}));}catch{}
  }
  updateButton(){
    const label=this.blocked&&this.enabled.checked?'播放音樂':this.enabled.checked?'音樂開啟':'音樂關閉';
    if(this.toggle.textContent!==label)this.toggle.textContent=label;
    const pressed=String(this.enabled.checked);
    if(this.toggle.getAttribute('aria-pressed')!==pressed)this.toggle.setAttribute('aria-pressed',pressed);
  }
  sync(){
    const level=Math.min(1,Math.max(0,Number(this.master.value)*Number(this.volume.value)/10000));
    if(this.media.volume!==level)this.media.volume=level;
    if(this.media.muted!==this.muted.checked)this.media.muted=this.muted.checked;
    this.updateButton();
    const audible=this.active&&this.enabled.checked&&!this.muted.checked&&level>0&&!document.hidden;
    if(!audible){this.media.pause();return;}
    if(!this.media.paused||this.pending||this.blocked)return;
    this.status.textContent='正在載入遊玩音樂…';
    const attempt=this.media.play();
    this.pending=attempt;
    attempt.then(()=>{
      if(this.active&&this.enabled.checked&&!this.muted.checked)this.status.textContent='遊玩背景音樂 · 循環播放';
    }).catch(error=>{
      if(error.name==='AbortError')return;
      this.blocked=true;
      this.status.textContent=error.name==='NotAllowedError'?'請點遊戲區的「播放音樂」按鈕開始播放。':'背景音樂暫時無法播放，請再點音樂按鈕重試。';
      this.updateButton();
    }).finally(()=>{if(this.pending===attempt)this.pending=null;});
  }
  start(){this.active=true;this.blocked=false;this.sync();}
  pause(){this.active=false;this.media.pause();}
  reset(){this.pause();this.media.currentTime=0;this.blocked=false;this.updateButton();}
}
