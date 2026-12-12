"""Daily choices stay visible, have matching pictures, and never repeat in one run."""
import base64
from functools import partial
from http.server import ThreadingHTTPServer
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from threading import Thread

from websockets.sync.client import connect
from browser_smoke import Browser, CHROME, wait, load_json
from monitor_forest_browser_test import Handler, SCRIPT

ROOT=Path(__file__).resolve().parents[1]

CHECK="""(() => {
 const q=question;
 const labels=[...document.querySelectorAll('[data-zone]')].map(tile=>({
   text:tile.querySelector('span').textContent,
   image:tile.querySelector('i svg')?.getAttribute('aria-label'),
   kind:tile.querySelector('i svg')?.dataset.dailyIcon,
   width:tile.querySelector('i svg')?.getBoundingClientRect().width
 }));
 return {id:q.id,label:q.label,context:q.present,shown:get('stimulus').textContent,
   labels,phase,memory:get('repeat').hidden===false};
})()
"""


def validate(state):
    assert state['shown']==state['context'],state
    assert not state['memory'],state
    assert len(state['labels'])==4
    assert all(o['image']==o['text'] and o['kind']!='unmapped' and o['width']>0 for o in state['labels']),state


def run(browser,folder):
    server=ThreadingHTTPServer(('127.0.0.1',0),partial(Handler,directory=str(folder/'frontend')))
    Thread(target=server.serve_forever,daemon=True).start()
    base=f'http://127.0.0.1:{server.server_port}'
    try:
        for difficulty in ['easy','normal','hard']:
            browser.call('Page.navigate',url=base+f'/training.html?game=daily&difficulty={difficulty}&format=practice&input=hardware')
            wait(lambda:browser.value("typeof bankReady!=='undefined'&&bankReady&&connected&&!get('start').disabled"))
            browser.value("get('start').click();window.finishedStatus=null;finish=status=>{finishedStatus=status;setPhase('ended')};nextRound()")
            validate(browser.value(CHECK))
            browser.value('cue()')
            validate(browser.value(CHECK))
            if difficulty=='hard':
                browser.value("stage.classList.add('stage-expanded');updateFullscreenButton()")
                output=ROOT/'outputs_analysis';output.mkdir(exist_ok=True)
                shot=browser.call('Page.captureScreenshot',format='png',captureBeyondViewport=False)
                (output/(folder.name+'-daily-choices.png')).write_bytes(base64.b64decode(shot['data']))
                browser.call('Emulation.setDeviceMetricsOverride',width=390,height=844,deviceScaleFactor=1,mobile=True)
                validate(browser.value(CHECK))
                assert browser.value('document.documentElement.scrollWidth<=innerWidth+1')
                assert browser.value("document.querySelector('.training-zones').getBoundingClientRect().bottom<=innerHeight+1")
                shot=browser.call('Page.captureScreenshot',format='png',captureBeyondViewport=False)
                (output/(folder.name+'-daily-mobile.png')).write_bytes(base64.b64decode(shot['data']))
                browser.call('Emulation.setDeviceMetricsOverride',width=1366,height=900,deviceScaleFactor=1,mobile=False)
                browser.value('void leaveStageFullscreen()')
            result=browser.value("""(() => {
              const seen=[],issues=[];
              for(let i=0;i<100&&!finishedStatus;i++){
                if(i)nextRound();
                if(finishedStatus)break;
                if(phase!=='presenting'&&phase!=='cue')issues.push('unexpected phase '+phase);
                cue();
                const source=bank.find(q=>q.id===question.id);
                const answer=source?.answer||(question.id==='daily-rain-1'?'雨傘':'防滑雨鞋');
                if(question.options[letters.indexOf(question.target)]!==answer)issues.push('wrong answer mapping');
                if(get('stimulus').textContent!==question.present)issues.push('hidden context');
                for(const tile of tiles){
                  const svg=tile.querySelector('i svg');
                  if(!svg||svg.getAttribute('aria-label')!==tile.querySelector('span').textContent)issues.push('wrong picture');
                }
                seen.push({id:question.id,label:question.label});
                record(target);
              }
              return {seen,issues,status:finishedStatus,pending:pending.length};
            })()""")
            assert result['issues']==[],result
            assert result['status']=='completed',result
            assert result['pending']>=32,result
            assert len({q['id'] for q in result['seen']})==len(result['seen'])
            assert len({q['label'] for q in result['seen']})==len(result['seen'])
            assert browser.value('pageErrors')==[],browser.value('pageErrors')
        # The supported 30-question challenge completes at 30, before the deck runs out.
        browser.call('Page.navigate',url=base+'/training.html?game=daily&difficulty=hard&format=30&input=hardware')
        wait(lambda:browser.value("typeof bankReady!=='undefined'&&bankReady&&connected&&!get('start').disabled"))
        result=browser.value("""(() => {
          get('start').click();window.finishedStatus=null;finish=s=>{finishedStatus=s;setPhase('ended')};
          const ids=[];
          for(let i=0;i<40&&!finishedStatus;i++){
            nextRound();if(finishedStatus)break;
            cue();ids.push(question.id);record(target);
          }
          return {ids,status:finishedStatus,count:pending.length};
        })()""")
        assert result['status']=='completed' and result['count']==30,result
        assert len(set(result['ids']))==30
        print(folder.name+': all three levels have pictures and persistent contexts; full decks and 30-question challenge have no repeats',flush=True)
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
                browser.call('Emulation.setDeviceMetricsOverride',width=1366,height=900,deviceScaleFactor=1,mobile=False)
                for folder in [ROOT,ROOT/'agent-edition']:run(browser,folder)
        finally:
            chrome.terminate();chrome.wait(timeout=8)


if __name__=='__main__':main()
