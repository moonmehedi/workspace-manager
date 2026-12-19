"""Minimal Chrome DevTools Protocol client (standard library only).

Edge/Chromium can list its tabs over HTTP at http://127.0.0.1:<port>/json/list.
To know which tabs belong to which *window* we also need one WebSocket call
(Browser.getWindowForTarget), so a tiny WebSocket client lives here.
"""
import base64
import json
import os
import socket
import struct
import urllib.request
from urllib.parse import urlparse


def http_json(port, path, timeout=3):
    with urllib.request.urlopen(f"http://127.0.0.1:{port}{path}", timeout=timeout) as r:
        return json.load(r)


class _WS:
    def __init__(self, url, timeout=3):
        u = urlparse(url)
        self.s = socket.create_connection((u.hostname, u.port), timeout=timeout)
        key = base64.b64encode(os.urandom(16)).decode()
        self.s.sendall((f"GET {u.path} HTTP/1.1\r\nHost: {u.hostname}:{u.port}\r\nUpgrade: websocket\r\n"
                        f"Connection: Upgrade\r\nSec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n").encode())
        buf = b""
        while b"\r\n\r\n" not in buf:
            chunk = self.s.recv(4096)
            if not chunk:
                raise OSError("websocket handshake failed")
            buf += chunk
        if b" 101 " not in buf.split(b"\r\n")[0]:
            raise OSError("websocket upgrade refused")

    def send(self, text):
        data = text.encode()
        mask = os.urandom(4)
        n = len(data)
        head = b"\x81" + (bytes([0x80 | n]) if n < 126 else b"\xfe" + struct.pack(">H", n) if n < 65536
                          else b"\xff" + struct.pack(">Q", n))
        self.s.sendall(head + mask + bytes(b ^ mask[i % 4] for i, b in enumerate(data)))

    def _read(self, n):
        buf = b""
        while len(buf) < n:
            chunk = self.s.recv(n - len(buf))
            if not chunk:
                raise OSError("connection closed")
            buf += chunk
        return buf

    def recv(self):
        data = b""
        while True:
            b1, b2 = self._read(2)
            n = b2 & 0x7F
            if n == 126:
                n = struct.unpack(">H", self._read(2))[0]
            elif n == 127:
                n = struct.unpack(">Q", self._read(8))[0]
            payload = self._read(n)
            if b1 & 0x0F in (1, 0):
                data += payload
                if b1 & 0x80:
                    return data.decode()

    def close(self):
        self.s.close()


def tabs_by_window(port):
    """Return a list of windows: [{'windowId': int, 'tabs': [{'url','title','id'}]}]."""
    pages = [t for t in http_json(port, "/json/list")
             if t.get("type") == "page" and not t["url"].startswith(("devtools://", "chrome-extension://"))]
    ws = _WS(http_json(port, "/json/version")["webSocketDebuggerUrl"])
    groups = {}
    try:
        for i, t in enumerate(pages, 1):
            ws.send(json.dumps({"id": i, "method": "Browser.getWindowForTarget", "params": {"targetId": t["id"]}}))
            while True:
                msg = json.loads(ws.recv())
                if msg.get("id") == i:
                    break
            wid = msg.get("result", {}).get("windowId", 0)
            groups.setdefault(wid, []).append({"url": t["url"], "title": t.get("title", ""), "id": t["id"]})
    finally:
        ws.close()
    return [{"windowId": k, "tabs": v} for k, v in groups.items()]
