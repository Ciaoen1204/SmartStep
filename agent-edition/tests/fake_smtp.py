"""本機假 SMTP 伺服器：收下的信存成 .eml，不會真的寄出。

  .venv\\Scripts\\python.exe tests\\fake_smtp.py [埠號，預設 1025] [存放資料夾，預設 data/outbox]
  .env 設 SMTP_HOST=127.0.0.1、SMTP_PORT=1025（不需帳號密碼）即可測試寄送流程。
"""

from pathlib import Path
import socketserver
import sys
from threading import Thread
from time import sleep, time

ROOT = Path(__file__).resolve().parents[1]


def make_handler(outbox, received):
    class Handler(socketserver.StreamRequestHandler):
        def reply(self, line):
            self.wfile.write((line + "\r\n").encode())

        def handle(self):
            self.reply("220 fake-smtp ready")
            sender, recipients = None, []
            while line := self.rfile.readline():
                command = line.decode(errors="replace").strip()
                verb = command[:4].upper()
                if verb in ("EHLO", "HELO"):
                    self.reply("250 fake-smtp")
                elif verb == "MAIL":
                    sender, recipients = command.split(":", 1)[1].strip(), []
                    self.reply("250 OK")
                elif verb == "RCPT":
                    recipients.append(command.split(":", 1)[1].strip().strip("<>"))
                    self.reply("250 OK")
                elif verb == "DATA":
                    self.reply("354 end with <CRLF>.<CRLF>")
                    data = bytearray()
                    while (chunk := self.rfile.readline()) not in (b".\r\n", b".\n", b""):
                        data += chunk[1:] if chunk.startswith(b"..") else chunk
                    path = outbox / f"{time():.6f}.eml"
                    path.write_bytes(bytes(data))
                    received.append({"from": sender, "to": recipients, "path": path})
                    self.reply("250 queued")
                elif verb == "QUIT":
                    self.reply("221 bye")
                    return
                else:
                    self.reply("250 OK")
    return Handler


def start(port=0, outbox=None):
    """啟動於背景執行緒，回傳 (server, 實際埠號, 收件清單)。"""
    outbox = Path(outbox or ROOT / "data" / "outbox")
    outbox.mkdir(parents=True, exist_ok=True)
    received = []
    server = socketserver.ThreadingTCPServer(("127.0.0.1", port), make_handler(outbox, received))
    server.daemon_threads = True
    Thread(target=server.serve_forever, daemon=True).start()
    return server, server.server_address[1], received


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 1025
    server, port, received = start(port, sys.argv[2] if len(sys.argv) > 2 else None)
    print(f"假 SMTP 在 127.0.0.1:{port}，信件存到 {Path(sys.argv[2]) if len(sys.argv) > 2 else ROOT / 'data' / 'outbox'}，Ctrl+C 停止")
    try:
        while True:
            sleep(1)
    except KeyboardInterrupt:
        server.shutdown()
