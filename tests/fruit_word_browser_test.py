"""Normal fruit mode uses a Chinese word with picture-only answer choices."""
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


def run(browser,folder):
    server=ThreadingHTTPServer(('127.0.0.1',0),partial(Handler,directory=str(folder/'frontend')))
    Thread(target=server.serve_forever,daemon=True).start()
    base=f'http://127.0.0.1:{server.server_port}'
    try:
        for shuffled in [False,True]:
            browser.call('Page.navigate',url=base+'/training.html?game=fruit&difficulty=normal&format=practice&input=hardware')
            wait(lambda:browser.value("typeof bankReady!=='undefined'&&bankReady&&connected&&!get('start').disabled"))
            browser.value(f"if(get('shuffle-options'))get('shuffle-options').checked={str(shuffled).lower()};get('start').click();nextRound();cue()")
            result=browser.value("""(() => {
              const problems=[],words=new Set();
              for(let n=0;n<30;n++){
                if(n){Math.random=()=>((n%4)+.2)/4;nextRound();cue();}
                const word=get('stimulus').textContent;
                words.add(word);
                if(word!==question.category||word!==question.options[letters.indexOf(target)])problems.push('word/target mismatch');
                if(get('stimulus').querySelector('svg,img,i'))problems.push('central image');
                for(const [i,tile] of tiles.entries()){
                  if([...tile.querySelectorAll('strong,span,small')].some(el=>getComputedStyle(el).display!=='none'))problems.push('visible answer text');
                  const expected=document.createElement('div');
                  expected.innerHTML=cognitiveIcon('fruit',fruitNames.indexOf(question.options[i]));
                  if(tile.querySelector('i').innerHTML!==expected.innerHTML)problems.push('wrong fruit icon');
                  if(!tile.getAttribute('aria-label')?.includes(question.options[i]))problems.push('missing accessible label');
                }
                record(target);
              }
              return {problems,words:[...words],correct};
            })()""")
            assert result['problems']==[],result
            assert len(result['words'])==4,result
            assert result['correct']==30,result
            browser.value('nextRound();cue();setPhase("cue",Infinity);stage.classList.add("stage-expanded");updateFullscreenButton()')
            wait(lambda:browser.value("document.querySelectorAll('.scene .flying,.scene .reward-star').length===0"))
            output=ROOT/'outputs_analysis';output.mkdir(exist_ok=True)
            for width,height in [(1366,768),(390,844)]:
                browser.call('Emulation.setDeviceMetricsOverride',width=width,height=height,deviceScaleFactor=1,mobile=width<500)
                assert browser.value("tiles.every(t=>t.querySelector('i svg').getBoundingClientRect().width>=42)")
                assert browser.value("document.querySelector('.training-zones').getBoundingClientRect().bottom<=innerHeight+1")
                assert browser.value('document.documentElement.scrollWidth<=innerWidth+1')
                if not shuffled:
                    shot=browser.call('Page.captureScreenshot',format='png',captureBeyondViewport=False)
                    (output/(folder.name+f'-fruit-word-{width}.png')).write_bytes(base64.b64decode(shot['data']))
            browser.value('void leaveStageFullscreen()')
            browser.call('Emulation.setDeviceMetricsOverride',width=1366,height=768,deviceScaleFactor=1,mobile=False)
        # Both other fruit difficulties keep their original labels and central tasks.
        for difficulty in ['easy','hard']:
            browser.call('Page.navigate',url=base+f'/training.html?game=fruit&difficulty={difficulty}&format=practice&input=hardware')
            wait(lambda:browser.value("typeof bankReady!=='undefined'&&bankReady&&connected&&!get('start').disabled"))
            browser.value("get('start').click();nextRound();cue()")
            assert not browser.value("stage.classList.contains('fruit-word-stage')")
            assert browser.value("tiles.every(t=>getComputedStyle(t.querySelector('span')).display!=='none')")
            assert not browser.value("!!get('stimulus').querySelector('.fruit-word')")
        for game in ['animal','daily','color','forest']:
            browser.call('Page.navigate',url=base+f'/training.html?game={game}&difficulty=normal&format=practice&input=hardware')
            wait(lambda:browser.value("typeof bankReady!=='undefined'&&bankReady&&connected&&!get('start').disabled"))
            browser.value("get('start').click();nextRound()")
            assert not browser.value("stage.classList.contains('fruit-word-stage')")
            assert browser.value("tiles.every(t=>getComputedStyle(t.querySelector('span')).display!=='none')")
            assert browser.value('pageErrors')==[],browser.value('pageErrors')
        print(folder.name+': normal Chinese prompts, image-only choices, answer mapping and responsive layout passed; other modes retain labels',flush=True)
    finally:
        server.shutdown();server.server_close()


def main():
    with TemporaryDirectory(ignore_cleanup_errors=True) as temp:
        profile=Path(temp)/'browser'
        chrome=subprocess.Popen([str(CHROME),'--headless=new','--disable-gpu','--mute-audio','--remote-debugging-port=0',f'--user-data-dir={profile}','about:blank'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        try:
            wait((profile/'DevToolsActivePort').exists)
            debug=(profile/'DevToolsActivePort').read_text().splitlines()[0]
            tab=load_json(f'http://127.0.0.1:{debug}/json/list')[0]
            with connect(tab['webSocketDebuggerUrl']) as ws:
                browser=Browser(ws);browser.call('Page.enable');browser.call('Page.addScriptToEvaluateOnNewDocument',source=SCRIPT)
                browser.call('Emulation.setDeviceMetricsOverride',width=1366,height=768,deviceScaleFactor=1,mobile=False)
                for folder in [ROOT,ROOT/'agent-edition']:run(browser,folder)
        finally:
            chrome.terminate();chrome.wait(timeout=8)


if __name__=='__main__':main()
