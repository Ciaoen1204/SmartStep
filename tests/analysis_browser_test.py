"""Exercise analysis with database copies and isolated HTTP servers."""
import json
import os
from pathlib import Path
import socket
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
from urllib.request import urlopen
from uuid import uuid4

from websockets.sync.client import connect
from browser_smoke import Browser, wait, load_json, CHROME

ROOT = Path(__file__).resolve().parents[1]


def port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def fixtures(folder, target):
    with sqlite3.connect((folder / "data/training.sqlite3").resolve().as_uri() + "?mode=ro", uri=True) as source:
        with sqlite3.connect(target) as db:
            source.backup(db)
    keys = []
    with sqlite3.connect(target) as db:
        for i in range(4):
            key = str(uuid4())
            keys.append(key)
            db.execute("""INSERT INTO training_sessions
                (id,user_id,game_mode,difficulty,input_mode,started_at,ended_at,duration,time_limit,status,ruleset,format,assisted)
                VALUES (?,1,'fruit','easy',?,?,?,20,30,?,'cognitive','timed',?)""",
                       (key, 'simulation' if i == 3 else 'hardware', f'2099-01-01T0{i}:00:00+00:00',
                        f'2099-01-01T0{i}:00:20+00:00', 'stopped' if i == 3 else 'completed', int(i == 3)))
            if i == 2:
                continue  # A completed session with no task data.
            for task, rt, ok, zone in [(1, 100, 1, 'A'), (2, 200, 1, 'A'), (3, 900, 0, 'B'), (4, None, 0, None)]:
                db.execute("""INSERT INTO training_events
                    (session_id,task_id,target_zone,actual_zone,event_type,is_correct,reaction_time,event_time)
                    VALUES (?,?,'A',?,'answer',?,?,?)""", (key, task, zone, ok, rt, '2099-01-01T00:00:01+00:00'))
    return keys


def run(folder, browser, tmp):
    db = tmp / (folder.name + '.sqlite3')
    keys = fixtures(folder, db)
    http_port = port()
    base = f'http://127.0.0.1:{http_port}'
    code = """
import sys
from pathlib import Path
sys.path.insert(0,sys.argv[1]+'/tools')
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from training_store import prepare,register_training
from analysis_service import register_analysis
import uvicorn
prepare()
app=FastAPI()
register_training(app)
register_analysis(app)
@app.get('/api/devices/status')
def status():return {'connected':False}
@app.get('/api/login/current')
def account():return {'user':None}
app.mount('/',StaticFiles(directory=sys.argv[1]+'/frontend',html=True))
uvicorn.run(app,host='127.0.0.1',port=int(sys.argv[2]),log_level='error')
"""
    env = {**os.environ, 'STEP_MAT_DATABASE': str(db), 'AGENT_POSTGRES': '0', 'STEP_MAT_ENV':'off', 'GEMINI_API_KEY':''}
    with (tmp / (folder.name+'.log')).open('w') as log:
        process = subprocess.Popen([sys.executable, '-c', code, str(folder), str(http_port)], env=env, stdout=log, stderr=log)
        try:
            def ready():
                try:
                    return load_json(base+'/api/training/history') is not None
                except OSError:
                    return False
            wait(ready)
            browser.call('Page.navigate', url=base+'/analysis.html')
            wait(lambda: browser.value("!!document.querySelector('#analysis-session')"))
            assert browser.value("document.querySelector('nav a[href=\"/analysis.html\"]').textContent")
            browser.value("document.querySelector('#analysis-from').value='2099-01-01';document.querySelector('#analysis-from').dispatchEvent(new Event('change'))")
            wait(lambda: browser.value("document.querySelectorAll('#analysis-session option').length===3"))
            assert browser.value("document.querySelector('#analysis-root .strip strong').textContent") == '3'
            assert browser.value("document.querySelectorAll('#analysis-condition option').length") == 1
            assert browser.value("document.querySelector('#analysis-export').disabled") is False
            browser.value(f"document.querySelector('#analysis-session').value='{keys[0]}';document.querySelector('#analysis-session').dispatchEvent(new Event('change'))")
            assert browser.value("document.querySelectorAll('.analysis-chart').length") >= 4
            assert browser.value("document.querySelector('#analysis-detail').textContent.includes('150')")
            assert browser.value("document.querySelectorAll('[data-analysis-share]').length") == 8
            for kind in ['summary','distribution','speed_accuracy','gonogo','comparison','trends','session','table']:
                browser.value(f"document.querySelector('[data-analysis-share=\"{kind}\"]').click()")
                wait(lambda: browser.value("document.querySelector('#analysis-share-dialog').open"))
                browser.value("document.querySelector('#analysis-share-base').value='http://192.168.1.22:8000';document.querySelector('#analysis-share-update').click()")
                wait(lambda: browser.value("!document.querySelector('#analysis-share-result').hidden && document.querySelector('#analysis-share-image').naturalWidth>0"))
                preview=browser.value("document.querySelector('#analysis-share-open').getAttribute('href')")
                with urlopen(base+preview) as response:
                    assert response.status==200
                    assert '<svg' in response.read().decode() or kind in ['summary','distribution','gonogo','comparison','table']
                assert browser.value("document.querySelector('#analysis-share-url').value.startsWith('http://192.168.1.22:8000/analysis-share/')")
                browser.value("document.querySelector('#analysis-share-dialog').close()")
            browser.value("document.querySelector('#analysis-ai-mode').value='rules';document.querySelector('#analysis-week-end').value='2099-01-01'")
            for kind in ['ai_session','ai_weekly','ai_plan']:
                browser.value(f"document.querySelector('[data-analysis-ai=\"{kind}\"]').click()")
                wait(lambda: browser.value("!!document.querySelector('#analysis-ai-qr')"))
                assert browser.value("document.querySelector('#analysis-ai-output').textContent.includes('規則摘要')")
                assert browser.value("document.querySelector('#analysis-ai-output').textContent.includes('150')")
                browser.value("document.querySelector('#analysis-ai-qr').click()")
                wait(lambda: browser.value("document.querySelector('#analysis-share-dialog').open && !document.querySelector('#analysis-share-result').hidden"))
                if kind=='ai_plan':
                    browser.call('Emulation.setDeviceMetricsOverride', width=390, height=844, deviceScaleFactor=1, mobile=True)
                    assert browser.value("document.querySelector('#analysis-share-dialog').scrollWidth <= document.querySelector('#analysis-share-dialog').clientWidth+1")
                    import base64
                    qr_output=ROOT/'outputs_analysis'
                    qr_output.mkdir(exist_ok=True)
                    shot=browser.call('Page.captureScreenshot',format='png',captureBeyondViewport=True)
                    (qr_output/(folder.name+'-qr-mobile.png')).write_bytes(base64.b64decode(shot['data']))
                    browser.call('Emulation.setDeviceMetricsOverride', width=1440, height=1050, deviceScaleFactor=1, mobile=False)
                browser.value("document.querySelector('#analysis-share-dialog').close()")
            browser.value("window.capturedCSV=null;window.originalCreate=URL.createObjectURL;URL.createObjectURL=b=>{b.text().then(t=>window.capturedCSV=t);return window.originalCreate(b)};document.querySelector('#analysis-export').click()")
            wait(lambda: browser.value('window.capturedCSV!==null'))
            csv = browser.value('window.capturedCSV')
            assert len(csv.splitlines()) == 4
            assert '"150"' in csv
            browser.call('Emulation.setDeviceMetricsOverride', width=1440, height=1050, deviceScaleFactor=1, mobile=False)
            browser.call('Page.captureScreenshot', format='png')  # Ensure desktop SVG/layout renders.
            output = ROOT / 'outputs_analysis'
            output.mkdir(exist_ok=True)
            import base64
            shot=browser.call('Page.captureScreenshot',format='png',captureBeyondViewport=True)
            (output/(folder.name+'-desktop.png')).write_bytes(base64.b64decode(shot['data']))
            browser.call('Emulation.setDeviceMetricsOverride', width=390, height=844, deviceScaleFactor=1, mobile=True)
            assert browser.value('document.documentElement.scrollWidth <= innerWidth + 1'), 'Mobile page overflow'
            shot=browser.call('Page.captureScreenshot',format='png',captureBeyondViewport=True)
            (output/(folder.name+'-mobile.png')).write_bytes(base64.b64decode(shot['data']))
            browser.value("document.querySelector('#analysis-from').value='2100-01-01';document.querySelector('#analysis-from').dispatchEvent(new Event('change'))")
            wait(lambda: browser.value("document.querySelector('#analysis-root').textContent.includes('目前沒有符合條件')"))
            assert browser.value("document.querySelector('#analysis-export').disabled") is True
            browser.value("document.querySelector('#analysis-to').value='2098-01-01';document.querySelector('#analysis-to').dispatchEvent(new Event('change'))")
            assert browser.value("document.querySelector('#analysis-root').textContent.includes('開始日期')")
            browser.call('Page.navigate', url=base+'/analysis.html?id='+keys[3])
            wait(lambda: browser.value("!!document.querySelector('#analysis-session')"))
            assert browser.value("document.querySelector('#analysis-session').value") == keys[3]
            assert browser.value("document.querySelector('#analysis-input').value") == 'simulation'
            assert browser.value("document.querySelector('#analysis-status').value") == 'stopped'
            assert browser.value("document.querySelector('#analysis-assist').value") == 'yes'
            browser.call('Emulation.setDeviceMetricsOverride', width=1440, height=1050, deviceScaleFactor=1, mobile=False)
            browser.call('Page.navigate', url=base+'/history.html')
            wait(lambda: browser.value("!!document.querySelector('a[href=\"/analysis.html\"]')"))
            with urlopen(base+'/analysis.js') as response:
                assert response.status == 200
            print(folder.name+': filters, charts, CSV, 8 QR exports, 3 AI drafts, deep link and mobile layout passed', flush=True)
        finally:
            process.terminate()
            process.wait(timeout=8)


def main():
    with TemporaryDirectory(ignore_cleanup_errors=True) as temp:
        tmp=Path(temp)
        profile=tmp/'chrome'
        chrome=subprocess.Popen([str(CHROME),'--headless=new','--disable-gpu','--remote-debugging-port=0',f'--user-data-dir={profile}','about:blank'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        try:
            wait((profile/'DevToolsActivePort').exists)
            debug=(profile/'DevToolsActivePort').read_text().splitlines()[0]
            tab=load_json(f'http://127.0.0.1:{debug}/json/list')[0]
            with connect(tab['webSocketDebuggerUrl']) as ws:
                browser=Browser(ws)
                for folder in [ROOT,ROOT/'agent-edition']:
                    run(folder,browser,tmp)
        finally:
            chrome.terminate()
            chrome.wait(timeout=8)


if __name__=='__main__':
    main()
