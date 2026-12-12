import json
import socket
from http.cookiejar import CookieJar
from urllib.request import HTTPCookieProcessor, Request, build_opener, urlopen

def free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]

def post(url, body, cookie=None):
    headers = {"Content-Type": "application/json"}
    if cookie:
        headers["Cookie"] = cookie
    request = Request(url, json.dumps(body).encode(), headers)
    with urlopen(request, timeout=3) as response:
        return json.load(response)


def login_tester(base, user_id, code):
    jar = CookieJar()
    opener = build_opener(HTTPCookieProcessor(jar))
    body = json.dumps({"code": code, "password": "test-only-password"}).encode()
    headers = {"Content-Type": "application/json"}
    with opener.open(Request(f"{base}/api/users/{user_id}/password", body, headers, method="PUT")):
        pass
    with opener.open(Request(f"{base}/api/login", body, headers)):
        pass
    cookie = next(iter(jar))
    return f"{cookie.name}={cookie.value}"
