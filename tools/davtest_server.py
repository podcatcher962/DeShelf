# -*- coding: utf-8 -*-
"""最小 WebDAV 服务器，只用来给卷帙的 WebDAV 客户端做端到端自测。

支持 PROPFIND(depth 0/1) / GET / PUT / HEAD，带可选 Basic 认证。
不是给人用的——没有锁、没有 MOVE/COPY、不做权限继承，只保证
「列目录 → 下载 → 上传」这三件事的行为和真网盘一致。

    python tools/davtest_server.py --root <目录> --port 8765 [--user u --pwd p]
"""

import argparse
import base64
import os
import sys
import threading
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

DAV_NS = "DAV:"
PROPFIND_BODY = (
    '<?xml version="1.0" encoding="utf-8"?>'
    '<d:multistatus xmlns:d="DAV:">{items}</d:multistatus>'
)


def _xml_esc(s):
    return (s.replace("&", "&amp;").replace("<", "&lt;")
            .replace(">", "&gt;").replace('"', "&quot;"))


def _iso(ts):
    import time
    return time.strftime("%a, %d %b %Y %H:%M:%S GMT", time.gmtime(ts))


class Handler(BaseHTTPRequestHandler):
    server_version = "DavTest/1.0"
    root = "."
    user = ""
    pwd = ""

    # ------------------------------------------------------------ 工具
    def _auth_ok(self):
        if not (self.user or self.pwd):
            return True
        hdr = self.headers.get("Authorization", "")
        if not hdr.startswith("Basic "):
            return False
        try:
            raw = base64.b64decode(hdr[6:]).decode("utf-8")
        except Exception:
            return False
        u, _, p = raw.partition(":")
        return u == self.user and p == self.pwd

    def _need_auth(self):
        if self._auth_ok():
            return False
        self.send_response(401)
        self.send_header("WWW-Authenticate", 'Basic realm="davtest"')
        self.send_header("Content-Length", "0")
        self.end_headers()
        return True

    def _fs(self, path):
        """URL 路径 → 本机路径，挡掉 ../ 越界。"""
        p = urllib.parse.unquote(path)
        p = p.strip("/")
        full = os.path.normpath(os.path.join(self.root, p))
        if not (full == os.path.normpath(self.root)
                or full.startswith(os.path.normpath(self.root) + os.sep)):
            return None
        return full

    def _href(self, url_path, is_dir):
        # url_path 进来时已经是 URL 形式（请求路径本身、或已编码的子项名），
        # 这里不能再 quote 一次——那会把 %E6 变成 %25E6，客户端就 404 了。
        h = url_path
        return h + ("/" if is_dir and not h.endswith("/") else "")

    def _entry(self, url_path, full, is_dir):
        st = os.stat(full)
        rt = "<d:collection/>" if is_dir else ""
        return (
            "<d:response>"
            "<d:href>%s</d:href>"
            "<d:propstat><d:prop>"
            "<d:resourcetype>%s</d:resourcetype>"
            "<d:getcontentlength>%d</d:getcontentlength>"
            "<d:getlastmodified>%s</d:getlastmodified>"
            "</d:prop><d:status>HTTP/1.1 200 OK</d:status></d:propstat>"
            "</d:response>"
        ) % (_xml_esc(self._href(url_path, is_dir)), rt,
             0 if is_dir else st.st_size, _iso(st.st_mtime))

    # ------------------------------------------------------------ 方法
    def do_PROPFIND(self):
        if self._need_auth():
            return
        length = int(self.headers.get("Content-Length") or 0)
        if length:
            self.rfile.read(length)
        path = urllib.parse.urlsplit(self.path).path
        full = self._fs(path)
        if full is None or not os.path.exists(full):
            self.send_error(404)
            return
        depth = (self.headers.get("Depth") or "1").strip()
        items = [self._entry(path, full, os.path.isdir(full))]
        if depth != "0" and os.path.isdir(full):
            base = path.rstrip("/")            # 保持请求路径原有的编码
            for name in sorted(os.listdir(full)):
                sub = os.path.join(full, name)
                items.append(self._entry(base + "/" + urllib.parse.quote(name),
                                         sub, os.path.isdir(sub)))
        body = (PROPFIND_BODY.format(items="".join(items))).encode("utf-8")
        self.send_response(207)
        self.send_header("Content-Type", 'application/xml; charset="utf-8"')
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self._need_auth():
            return
        path = urllib.parse.urlsplit(self.path).path
        full = self._fs(path)
        if full is None or not os.path.isfile(full):
            self.send_error(404)
            return
        data = open(full, "rb").read()
        self.send_response(200)
        self.send_header("Content-Type", "application/octet-stream")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_HEAD(self):
        if self._need_auth():
            return
        path = urllib.parse.urlsplit(self.path).path
        full = self._fs(path)
        if full is None or not os.path.exists(full):
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_PUT(self):
        if self._need_auth():
            return
        path = urllib.parse.urlsplit(self.path).path
        full = self._fs(path)
        if full is None:
            self.send_error(403)
            return
        n = int(self.headers.get("Content-Length") or 0)
        data = self.rfile.read(n)
        os.makedirs(os.path.dirname(full) or ".", exist_ok=True)
        existed = os.path.exists(full)
        with open(full, "wb") as f:
            f.write(data)
        self.send_response(204 if existed else 201)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def log_message(self, fmt, *args):
        if os.environ.get("DAVTEST_VERBOSE"):
            sys.stderr.write("[dav] " + fmt % args + "\n")


def serve(root, port=0, user="", pwd=""):
    """起一个后台线程服务器，返回 (httpd, base_url)。port=0 自动挑空闲端口。"""
    H = type("BoundHandler", (Handler,), {"root": root, "user": user, "pwd": pwd})
    httpd = ThreadingHTTPServer(("127.0.0.1", port), H)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    host, real_port = httpd.server_address[:2]
    return httpd, "http://%s:%d/" % (host, real_port)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", required=True)
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--user", default="")
    ap.add_argument("--pwd", default="")
    a = ap.parse_args()
    httpd, url = serve(os.path.abspath(a.root), a.port, a.user, a.pwd)
    print("serving %s at %s (Ctrl+C to stop)" % (a.root, url))
    try:
        threading.Event().wait()
    except KeyboardInterrupt:
        httpd.shutdown()


if __name__ == "__main__":
    main()
