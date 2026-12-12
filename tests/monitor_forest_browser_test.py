"""Browser regression for four-zone charts, memory stimuli and fullscreen bounds."""
import base64
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from threading import Thread

from websockets.sync.client import connect
from browser_smoke import Browser, CHROME, wait, load_json

ROOT=Path(__file__).resolve().parents[1]
OUTPUT=ROOT/'outputs_analysis'


class Handler(SimpleHTTPRequestHandler):
    def log_message(self,*args):pass

    def json(self,value):
        body=json.dumps(value).encode()
        self.send_response(200);self.send_header('Content-Type','application/json');self.send_header('Content-Length',str(len(body)));self.end_headers();self.wfile.write(body)

    def do_GET(self):
        path=self.path.split('?')[0]
        if path=='/api/login/current':return self.json({'user':{'id':1,'name':'Browser test'}})
        if path=='/api/users/1/plan':return self.json({'plan':None})
        if path=='/api/devices/status':return self.json({'connected':True})
        return super().do_GET()

    def do_POST(self):
        self.rfile.read(int(self.headers.get('Content-Length',0)))
        return self.json({'accepted':True})


SCRIPT="""
window.pageErrors=[];window.addEventListener('error',e=>pageErrors.push(e.message));
window.plotStrokes=[];
const originalStroke=CanvasRenderingContext2D.prototype.stroke;
CanvasRenderingContext2D.prototype.stroke=function(...args){plotStrokes.push(this.strokeStyle);return originalStroke.apply(this,args)};
(() => {
  let serial=0,socket;
  const zoneSamples={};
  for(const [i,zone] of [...'ABCD'].entries()){
    zoneSamples[zone]=Array.from({length:100},(_,n)=>[100000*i+75*n, n>30&&n<60?(i+1)*12000:0,false,'-',++serial]);
  }
  const packet={source:'wifi',connected:true,name:'Test ESP32',detail:'Test sensors',boot_id:'four-zone-test',
    samples:zoneSamples.A,zone_samples:zoneSamples,filtered:{A:0,B:0,C:0,D:0},updated:new Date().toISOString(),events:[],press_count:0};
  window.testSnapshot=packet;
  function send(){socket?.onmessage?.({data:JSON.stringify(packet)})}
  window.WebSocket=class{constructor(){socket=this;setInterval(send,100)}};
  window.testMat=(zone,down)=>{
    const values=zoneSamples[zone],last=values.at(-1)[0];
    values.push([last+75,down?30000:0,down,down?'PRESS':'RELEASE',++serial]);
    send();
  };
})();
"""


def advance(browser,old):
    browser.value('deadline=0')
    wait(lambda:browser.value('phase')!=old)


def observe(browser):
    if browser.value('phase')=='memory-intro':advance(browser,'memory-intro')
    count=browser.value('sequence.length')
    for n in range(1,count+1):
        wait(lambda:browser.value("phase==='preview'"))
        state=browser.value("""(() => {
          const node=get('stimulus'),rect=node.getBoundingClientRect();
          const index=letters.indexOf(sequence[display-1]);
          const expected=document.createElement('div');
          expected.innerHTML=cognitiveIcon('forest',typeof forestIcons==='undefined'?index:forestIcons[index]);
          return {display,opacity:Number(getComputedStyle(node).opacity),svg:!!node.querySelector('svg'),
            correct:node.innerHTML===expected.innerHTML,
            width:rect.width,height:rect.height};
        })()""")
        assert state['display']==n and state['svg'] and state['correct'],state
        assert state['opacity']>.99 and state['width']>0 and state['height']>0,state
        advance(browser,'preview')
        assert browser.value('phase')=='preview-gap'
        assert browser.value("get('stimulus').childElementCount")==0
        advance(browser,'preview-gap')
    assert browser.value('phase')=='cue'
    return count


def next_round(browser):
    advance(browser,'feedback')
    assert browser.value('phase')=='ready-next'
    advance(browser,'ready-next')
    assert browser.value('phase')=='memory-intro'


def screen(browser,name):
    OUTPUT.mkdir(exist_ok=True)
    shot=browser.call('Page.captureScreenshot',format='png',captureBeyondViewport=False)
    (OUTPUT/name).write_bytes(base64.b64decode(shot['data']))


def run(browser,folder):
    server=ThreadingHTTPServer(('127.0.0.1',0),partial(Handler,directory=str(folder/'frontend')))
    thread=Thread(target=server.serve_forever,daemon=True);thread.start()
    base=f'http://127.0.0.1:{server.server_port}'
    try:
        browser.call('Emulation.setDeviceMetricsOverride',width=1440,height=1000,deviceScaleFactor=1,mobile=False)
        browser.call('Page.navigate',url=base+'/monitor.html')
        wait(lambda:browser.value("typeof chartView!=='undefined'&&document.querySelectorAll('[data-chart-reading]')[3].textContent.includes('ADC')"))
        assert browser.value("document.querySelector('#chart-zone').value")=='all'
        assert browser.value("[...document.querySelectorAll('[data-chart-zone]')].filter(p=>!p.hidden).length")==4
        assert browser.value("['#246c53','#315fa2','#aa622c','#80549b'].every(c=>plotStrokes.includes(c))")
        screen(browser,folder.name+'-monitor-four.png')
        browser.value("document.querySelector('#chart-zone').value='D';document.querySelector('#chart-zone').dispatchEvent(new Event('change'))")
        assert browser.value("[...document.querySelectorAll('[data-chart-zone]')].filter(p=>!p.hidden).map(p=>p.dataset.chartZone)")==['D']
        assert browser.value("document.querySelector('#chart-zone').value='all';document.querySelector('#chart-zone').dispatchEvent(new Event('change'));chartView.setData({A:testSnapshot.samples});document.querySelector('[data-chart-zone=B] [data-chart-reading]').textContent")=='等待資料'
        browser.call('Emulation.setDeviceMetricsOverride',width=390,height=844,deviceScaleFactor=1,mobile=True)
        assert browser.value('document.documentElement.scrollWidth<=innerWidth+1')
        browser.call('Emulation.setDeviceMetricsOverride',width=1440,height=900,deviceScaleFactor=1,mobile=False)
        browser.call('Page.navigate',url=base+'/training.html?game=forest&difficulty=hard&format=practice&input=hardware')
        wait(lambda:browser.value("typeof phase!=='undefined'&&bankReady&&connected&&!get('start').disabled"))
        browser.value("get('start').click();nextRound()")
        original=browser.value('[...sequence]')
        observe(browser)
        # Reproduce the timeout which used to leave the persistent opacity animation.
        browser.value('record(null)')
        wait(lambda:browser.value("Number(getComputedStyle(get('stimulus')).opacity)<.1"))
        if browser.value('phase')=='feedback':advance(browser,'feedback')
        assert browser.value('phase')=='ready-next'
        advance(browser,'ready-next')
        assert browser.value('[...sequence]')==original
        count=observe(browser)
        # A wrong step should also replay visible flowers rather than retain an animation.
        browser.value("record(letters.find(z=>z!==target))")
        next_round(browser)
        observe(browser)
        # Complete a full reverse-memory sequence through the hardware event path.
        for i in range(count):
            before=browser.value('pending.length')
            browser.value('testMat(target,true);testMat(target,false)')
            wait(lambda:browser.value('pending.length')==before+1)
            assert browser.value('correct')==i+1
            advance(browser,'feedback')
            advance(browser,'ready-next')
        assert browser.value('phase')=='memory-intro'
        advance(browser,'memory-intro')
        before_pause=browser.value('[...sequence]')
        browser.value("pause('test pause')")
        assert browser.value('step===sequence.length')
        browser.value('countdown();display=1;deadline=0')
        wait(lambda:browser.value("phase==='ready-next'"))
        advance(browser,'ready-next')
        assert browser.value('[...sequence]')==before_pause
        observe(browser)
        browser.value('display=0;previewStep();setPhase("preview",Infinity)')
        # Exercise the fallback used by browsers that reject the Fullscreen API.
        browser.value("window.originalFullscreen=stage.requestFullscreen;stage.requestFullscreen=()=>Promise.reject(new Error('test fallback'));window.scrollTo(0,document.body.scrollHeight);void enterStageFullscreen()")
        wait(lambda:browser.value("stage.classList.contains('stage-expanded')"))
        for width,height in [(1920,920),(1366,768),(1280,600),(390,844),(800,400)]:
            browser.call('Emulation.setDeviceMetricsOverride',width=width,height=height,deviceScaleFactor=1,mobile=width<500)
            state=browser.value("""(() => {
              stage.scrollTop=0;
              const r=s=>document.querySelector(s).getBoundingClientRect();
              return {stage:r('.training-stage').top,actions:r('.stage-actions').top,cue:r('#cue').top,
                scene:r('#scene').height,zones:r('.training-zones').bottom,h:innerHeight,overflow:document.documentElement.scrollWidth>innerWidth+1};
            })()""")
            assert state['stage']>=-1 and state['actions']>=0 and state['cue']>=0 and state['scene']>0,state
            assert not state['overflow'],state
            if height>=600:assert state['zones']<=height+1,state
            if (width,height)==(1366,768):screen(browser,folder.name+'-forest-fullscreen.png')
        browser.value('void leaveStageFullscreen()')
        wait(lambda:browser.value('!stageIsFullscreen()'))
        assert browser.value("!document.documentElement.classList.contains('stage-fullscreen-active')")
        browser.call('Emulation.setDeviceMetricsOverride',width=1366,height=768,deviceScaleFactor=1,mobile=False)
        browser.value('stage.requestFullscreen=window.originalFullscreen;void enterStageFullscreen()')
        wait(lambda:browser.value('stageIsFullscreen()'))
        assert browser.value("document.querySelector('#cue').getBoundingClientRect().top>=0")
        browser.value('void leaveStageFullscreen()')
        wait(lambda:browser.value('!stageIsFullscreen()'))
        assert browser.value('pageErrors')==[],browser.value('pageErrors')
        print(folder.name+': four-zone charts, timeout/wrong-answer replays, complete sequence, pause replay and fullscreen sizes passed',flush=True)
    finally:
        server.shutdown();server.server_close()


def main():
    with TemporaryDirectory(ignore_cleanup_errors=True) as temp:
        profile=Path(temp)/'browser'
        chrome=subprocess.Popen([str(CHROME),'--headless=new','--disable-gpu','--remote-debugging-port=0',f'--user-data-dir={profile}','about:blank'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        try:
            wait((profile/'DevToolsActivePort').exists)
            debug=(profile/'DevToolsActivePort').read_text().splitlines()[0]
            tab=load_json(f'http://127.0.0.1:{debug}/json/list')[0]
            with connect(tab['webSocketDebuggerUrl']) as ws:
                browser=Browser(ws);browser.call('Page.enable');browser.call('Page.addScriptToEvaluateOnNewDocument',source=SCRIPT)
                for folder in [ROOT,ROOT/'agent-edition']:run(browser,folder)
        finally:
            chrome.terminate();chrome.wait(timeout=8)


if __name__=='__main__':main()
