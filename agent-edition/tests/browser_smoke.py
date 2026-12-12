"""用 Chrome 驗證三款遊戲、SQLite 成果、紀錄與 CSV。測試資料存於暫存資料庫。"""

import json
import os
from pathlib import Path
import socket
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import monotonic, sleep
from urllib.request import urlopen

from websockets.sync.client import connect
from agent_helpers import login_tester

ROOT = Path(__file__).resolve().parents[1]
CHROME = Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe")


def wait(check, timeout=15):
    deadline = monotonic() + timeout
    while monotonic() < deadline:
        if result := check():
            return result
        sleep(0.12)
    raise AssertionError("Timed out waiting for page or service")


def load_json(url):
    with urlopen(url, timeout=3) as response:
        return json.load(response)


def available(url):
    try:
        return load_json(url) is not None
    except OSError:
        return False


class Browser:
    def __init__(self, ws):
        self.ws = ws
        self.sequence = 0

    def call(self, method, **params):
        self.sequence += 1
        self.ws.send(json.dumps({"id": self.sequence, "method": method, "params": params}))
        while True:
            response = json.loads(self.ws.recv(timeout=5))
            if response.get("id") == self.sequence:
                return response["result"]

    def value(self, expression):
        result = self.call("Runtime.evaluate", expression=expression, returnByValue=True, userGesture=True)
        if "exceptionDetails" in result:
            raise AssertionError(result["exceptionDetails"])
        return result["result"].get("value")

    def attach_test_mat(self):
        self.call("Page.enable")
        self.call("Page.addScriptToEvaluateOnNewDocument", source="""
          (() => {
            let sampleId = 0;
            let socket;
            const zoneSamples = {};
            for (const zone of "ABCD") zoneSamples[zone] = [[0,0,false,"-",++sampleId]];
            function send() {
              socket.onmessage?.({data:JSON.stringify({connected:true,source:"wifi",
                boot_id:"browser-test",samples:zoneSamples.A,zone_samples:zoneSamples})});
            }
            window.WebSocket = class { constructor() { socket = this; setInterval(send, 100); } };
            window.testMat = (zone, down) => {
              zoneSamples[zone] = [[sampleId,down?25000:0,down,down?"PRESS":"RELEASE",++sampleId]];
              send();
            };
          })();
        """)

    def play(self, base, game):
        self.call("Page.navigate", url=f"{base}/training.html?game={game}")
        try:
            wait(lambda: self.value(f"typeof phase !== 'undefined' && phase === 'idle' && game === '{game}' && bankReady && connected && tester"))
        except AssertionError:
            print(self.value("({url:location.href, phase:typeof phase, connected:typeof connected !== 'undefined' && connected, testMat:typeof testMat})"))
            raise
        assert self.value("getComputedStyle(document.querySelector('.training-stage')).display === 'none'")
        assert self.value("getComputedStyle(document.querySelector('.training-controls')).display !== 'none'")
        self.value('document.querySelector("#start").click()')
        assert self.value("getComputedStyle(document.querySelector('.training-controls')).display === 'none'")
        assert self.value("getComputedStyle(document.querySelector('.training-stage')).display !== 'none'")
        for index in range(2):
            wait(lambda: self.value("phase === 'cue'"))
            self.value("testMat(target,true); testMat(target,true); testMat(target,false)")
            wait(lambda: self.value(f"correct === {index + 1}"))
        wait(lambda: self.value("correct === 2"))
        self.value('document.querySelector("#stop").click()')
        wait(lambda: self.value('location.pathname === "/result.html" && !!document.querySelector("#result-content .strip")'))
        print(f"{game}: two inputs, result saved", flush=True)


def main():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    base = f"http://127.0.0.1:{port}"
    with TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        env = {**os.environ, "STEP_MAT_DATABASE": str(Path(tmp) / "test.sqlite3")}
        processes = []
        try:
            processes.append(subprocess.Popen([sys.executable, str(ROOT / "tools/dashboard.py"),
                                                "--port", "COM255", "--http-port", str(port)],
                                               env=env, stdout=subprocess.DEVNULL,
                                               stderr=subprocess.DEVNULL))
            wait(lambda: available(base + "/api/training/history"))
            profile = Path(tmp) / "browser"
            processes.append(subprocess.Popen([str(CHROME), "--headless=new", "--disable-gpu",
                                                "--remote-debugging-port=0", f"--user-data-dir={profile}",
                                                "about:blank"], stdout=subprocess.DEVNULL,
                                               stderr=subprocess.DEVNULL))
            marker = profile / "DevToolsActivePort"
            wait(marker.exists)
            cdp = marker.read_text().splitlines()[0]
            tab = load_json(f"http://127.0.0.1:{cdp}/json/list")[0]
            with connect(tab["webSocketDebuggerUrl"]) as ws:
                browser = Browser(ws)
                browser.attach_test_mat()
                name, value = login_tester(base, 1, "LOCAL").split("=", 1)
                browser.call("Network.setCookie", name=name, value=value, url=base)
                for game in ("fruit", "animal", "daily", "color", "forest"):
                    browser.play(base, game)
                browser.call("Page.navigate", url=base + "/history.html")
                wait(lambda: browser.value("document.querySelectorAll('.history-row').length === 5"))
            rows = load_json(base + "/api/training/history?input_mode=hardware")
            assert len(rows) == 5 and all(r["correct_count"] == 2 and r["score"] >= 20 for r in rows)
            with urlopen(base + "/api/training/export?input_mode=hardware") as response:
                assert len(response.read().splitlines()) == 6
            assert load_json(base + "/api/training/history?input_mode=simulation") == []
            print("Hardware event input, SQLite history and CSV passed")
        finally:
            for process in reversed(processes):
                process.terminate()
                process.wait(timeout=8)


if __name__ == "__main__":
    main()
