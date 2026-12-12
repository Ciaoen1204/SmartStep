/* Each ESP32 may use its own boot clock. Draw each zone against its latest sample. */
class ZoneCharts {
  constructor() {
    this.data={};
    this.select=document.getElementById('chart-zone');
    this.grid=document.getElementById('zone-charts');
    this.panels=[...this.grid.querySelectorAll('[data-chart-zone]')];
    this.colors={A:'#246c53',B:'#315fa2',C:'#aa622c',D:'#80549b'};
    this.select.addEventListener('change',()=>this.render());
    this.observer=new ResizeObserver(()=>this.render());
    this.panels.forEach(p=>this.observer.observe(p.querySelector('canvas')));
    this.render();
  }
  setData(data) {this.data=data||{};this.render();}
  render() {
    const selected=this.select.value;
    this.grid.classList.toggle('single-chart',selected!=='all');
    for(const panel of this.panels){
      const zone=panel.dataset.chartZone;
      panel.hidden=selected!=='all'&&selected!==zone;
      if(panel.hidden)continue;
      const values=(this.data[zone]||[]).filter(s=>Number.isFinite(s[0])&&Number.isFinite(s[1]));
      panel.querySelector('[data-chart-reading]').textContent=values.length?'ADC '+values.at(-1)[1].toLocaleString():'等待資料';
      const canvas=panel.querySelector('canvas'),ctx=canvas.getContext('2d');
      const {width,height}=canvas.getBoundingClientRect();
      if(!width||!height)continue;
      const ratio=window.devicePixelRatio||1;
      canvas.width=Math.round(width*ratio);canvas.height=Math.round(height*ratio);
      ctx.setTransform(ratio,0,0,ratio,0,0);
      const left=48,right=width-12,top=12,bottom=height-27;
      ctx.font='11px system-ui';ctx.fillStyle='#56645e';ctx.strokeStyle='#dedfd4';ctx.lineWidth=1;
      for(let i=0;i<=2;i++){
        const y=bottom-(bottom-top)*i/2;
        ctx.fillText(Math.round(65535*i/2).toLocaleString(),0,y+4);
        ctx.beginPath();ctx.moveTo(left,y);ctx.lineTo(right,y);ctx.stroke();
      }
      ctx.fillText('20 秒前',left,height-6);ctx.fillText('最新',right-24,height-6);
      if(!values.length){ctx.fillText('尚無此區樣本',left+10,top+25);continue;}
      const last=values.at(-1)[0];let first=true,previous;
      ctx.beginPath();
      for(const [time,raw] of values){
        const age=(last-time)/20000;
        if(age<0||age>1)continue;
        const x=right-age*(right-left),y=bottom-Math.min(65535,Math.max(0,raw))/65535*(bottom-top);
        if(first||time<previous||time-previous>1500)ctx.moveTo(x,y);else ctx.lineTo(x,y);
        first=false;previous=time;
      }
      ctx.strokeStyle=this.colors[zone];ctx.lineWidth=2;ctx.stroke();
      if(values.length===1){ctx.beginPath();ctx.arc(right,bottom-Math.min(65535,Math.max(0,values[0][1]))/65535*(bottom-top),2.5,0,2*Math.PI);ctx.fillStyle=this.colors[zone];ctx.fill();}
    }
  }
}
