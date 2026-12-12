"""Decode the provided MP3 and verify actual playback through the game controls."""
from functools import partial
from http.server import ThreadingHTTPServer
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from threading import Thread
from time import sleep
from urllib.request import urlopen

from websockets.sync.client import connect
from browser_smoke import Browser, CHROME, wait, load_json
from monitor_forest_browser_test import Handler, SCRIPT

ROOT=Path(__file__).resolve().parents[1]


def run(browser,folder):
    server=ThreadingHTTPServer(('127.0.0.1',0),partial(Handler,directory=str(folder/'frontend')))
    Thread(target=server.serve_forever,daemon=True).start()
    base=f'http://127.0.0.1:{server.server_port}'
    try:
        with urlopen(base+'/audio/sub_clair-game-music-628077.mp3') as response:
            assert response.headers['Content-Type']=='audio/mpeg'
            assert response.read()==(folder/'frontend/audio/sub_clair-game-music-628077.mp3').read_bytes()
        browser.call('Page.navigate',url=base+'/training.html?game=fruit&format=practice&input=hardware')
        wait(lambda:browser.value("typeof backgroundMusic!=='undefined'&&bankReady&&connected&&!get('start').disabled"))
        assert browser.value("get('music').checked")
        assert browser.value('backgroundMusic.media.paused')
        browser.value("get('start').click()")
        wait(lambda:browser.value('!backgroundMusic.media.paused&&backgroundMusic.media.currentTime>.15'))
        assert browser.value('backgroundMusic.media.loop')
        assert browser.value('Number.isFinite(backgroundMusic.media.duration)&&backgroundMusic.media.duration>30')
        browser.value("get('volume').value=80;get('volume').dispatchEvent(new Event('input'));get('music-volume').value=30;get('music-volume').dispatchEvent(new Event('input'))")
        assert abs(browser.value('backgroundMusic.media.volume')-.24)<1e-8
        browser.value("get('pause').click()")
        assert browser.value('backgroundMusic.media.paused')
        paused=browser.value('backgroundMusic.media.currentTime');sleep(.25)
        assert abs(browser.value('backgroundMusic.media.currentTime')-paused)<.03
        browser.value("get('pause').click()")
        wait(lambda:browser.value('!backgroundMusic.media.paused&&backgroundMusic.media.currentTime')>paused+.05)
        browser.value("get('music-toggle').click()")
        assert browser.value('backgroundMusic.media.paused&&!backgroundMusic.enabled.checked')
        browser.value("get('music-toggle').click()")
        wait(lambda:browser.value('!backgroundMusic.media.paused'))
        browser.call('Emulation.setDeviceMetricsOverride',width=390,height=844,deviceScaleFactor=1,mobile=True)
        browser.value("stage.classList.add('stage-expanded');updateFullscreenButton()")
        assert browser.value("get('music-toggle').getBoundingClientRect().top>=0&&get('music-toggle').getBoundingClientRect().bottom<=innerHeight")
        assert browser.value('document.documentElement.scrollWidth<=innerWidth+1')
        browser.value('void leaveStageFullscreen()')
        browser.call('Emulation.setDeviceMetricsOverride',width=1366,height=900,deviceScaleFactor=1,mobile=False)
        browser.value("get('muted').checked=true;get('muted').dispatchEvent(new Event('change'))")
        assert browser.value('backgroundMusic.media.paused&&backgroundMusic.media.muted')
        browser.value("get('muted').checked=false;get('muted').dispatchEvent(new Event('change'))")
        wait(lambda:browser.value('!backgroundMusic.media.paused&&!backgroundMusic.media.muted'))
        browser.value("get('music-volume').value=0;get('music-volume').dispatchEvent(new Event('input'))")
        assert browser.value('backgroundMusic.media.paused')
        browser.value("get('music-volume').value=30;get('music-volume').dispatchEvent(new Event('input'))")
        wait(lambda:browser.value('!backgroundMusic.media.paused'))
        browser.value('backgroundMusic.media.currentTime=backgroundMusic.media.duration-.15')
        wait(lambda:browser.value('backgroundMusic.media.currentTime<2&&!backgroundMusic.media.paused'))
        browser.value("Object.defineProperty(document,'hidden',{configurable:true,get:()=>true});document.dispatchEvent(new Event('visibilitychange'))")
        assert browser.value('backgroundMusic.media.paused&&phase==="paused"')
        browser.value("Object.defineProperty(document,'hidden',{configurable:true,get:()=>false});document.dispatchEvent(new Event('visibilitychange'))")
        assert browser.value('backgroundMusic.media.paused')
        browser.value("get('pause').click()")
        wait(lambda:browser.value('!backgroundMusic.media.paused'))
        browser.value("saveFinish=async()=>{};get('stop').click()")
        assert browser.value('backgroundMusic.media.paused&&!backgroundMusic.active')
        # Every original game uses the same track without changing its question logic.
        for game in ['animal','daily','color','forest']:
            browser.call('Page.navigate',url=base+f'/training.html?game={game}&format=practice&input=hardware')
            wait(lambda:browser.value("typeof backgroundMusic!=='undefined'&&bankReady&&connected&&!get('start').disabled"))
            browser.value("get('start').click()")
            wait(lambda:browser.value('!backgroundMusic.media.paused&&backgroundMusic.media.currentTime>.05'))
            browser.value('backgroundMusic.pause()')
            assert browser.value('backgroundMusic.media.paused')
        browser.value("get('music').checked=false;get('music').dispatchEvent(new Event('change'))")
        browser.call('Page.navigate',url=base+'/training.html?game=fruit&format=practice&input=hardware')
        wait(lambda:browser.value("typeof backgroundMusic!=='undefined'&&bankReady&&connected&&!get('start').disabled"))
        assert not browser.value("get('music').checked")
        browser.value("get('start').click()")
        assert browser.value('backgroundMusic.media.paused')
        browser.value("get('music-toggle').click()")
        wait(lambda:browser.value('!backgroundMusic.media.paused'))
        assert browser.value('pageErrors')==[],browser.value('pageErrors')
        print(folder.name+': MP3 decoded, five games play it; loop, pause/resume, volume, mute, fullscreen toggle, stop and saved preference passed',flush=True)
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
                for folder in [ROOT,ROOT/'agent-edition']:run(browser,folder)
        finally:
            chrome.terminate();chrome.wait(timeout=8)


if __name__=='__main__':main()
