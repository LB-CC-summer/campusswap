# -*- coding: utf-8 -*-
"""本地假后端：只为验证 smoke_test.py 的逻辑分支，不是真接口实现。

它按须满足的契约返回假数据，用来提前确认：
  - 10 条用例的通过/失败判定是否正确
  - multipart 上传的报文格式是否被正确构造
  - 失败时的提示信息是否指向真问题

用法：python fake_server.py 8765
"""
import json
import sys
from http.server import BaseHTTPRequestHandler, HTTPServer

STATE = {"uploaded": False}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, code, obj):
        body = json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _ok(self, data, msg="success"):
        self._send(200, {"code": 200, "msg": msg, "data": data, "bizCode": None, "traceId": "fake"})

    def _err(self, code, msg, biz):
        self._send(code, {"code": code, "msg": msg, "data": None, "bizCode": biz, "traceId": "fake"})

    def do_GET(self):
        p = self.path.split("?")[0]
        if p == "/health":
            self._ok({"status": "ok", "db": "ok"})
        elif p == "/api/campuses":
            self._ok([{"id": i, "name": f"校区{i}"} for i in range(1, 6)])
        elif p == "/api/categories":
            self._ok([{"id": i, "name": f"类目{i}"} for i in range(1, 10)])
        elif p == "/api/users/me":
            auth = self.headers.get("Authorization", "")
            if not auth.startswith("Bearer "):
                self._err(401, "未登录或登录已过期", "UNAUTHORIZED")
            else:
                self._ok({"userId": 7, "nickname": "冒烟测试", "campusId": 1})
        elif p == "/api/products":
            self._ok({"items": [{"id": 1, "title": "x", "price": "1.00"}], "list": [], "total": 1})
        elif p.startswith("/api/products/"):
            self._ok({"id": 99, "title": "冒烟测试商品", "price": "88.00"})
        else:
            self._err(404, "not found", None)

    def do_POST(self):
        p = self.path.split("?")[0]
        n = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(n) if n else b""

        if p == "/api/auth/register":
            self._ok({"userId": 7, "nickname": "冒烟测试", "campusId": 1, "role": "user"})
        elif p == "/api/auth/login":
            self._ok({"token": "faketoken", "user": {"userId": 7}})
        elif p == "/api/upload":
            ct = self.headers.get("Content-Type", "")
            # 关键验证点：报文必须是合法 multipart，且含 file 字段与 PNG 头
            if not ct.startswith("multipart/form-data; boundary="):
                self._err(400, "不是 multipart", "INVALID_PARAM")
                return
            if b'name="file"' not in raw or b"\x89PNG" not in raw:
                self._err(400, "缺 file 字段或不是 PNG", "INVALID_PARAM")
                return
            STATE["uploaded"] = True
            self._ok({"url": "http://fake/uploads/abc.png", "path": "/uploads/abc.png"})
        elif p == "/api/products":
            try:
                body = json.loads(raw.decode())
            except Exception:
                self._err(400, "bad json", "INVALID_PARAM")
                return
            # 复刻后端硬规则：上架必须有图片
            if body.get("status") == "on_sale" and not body.get("images"):
                self._err(400, "发布需要至少 1 张图片", "INVALID_PARAM")
                return
            if not STATE["uploaded"]:
                self._err(400, "没先上传", "INVALID_PARAM")
                return
            self._ok({"id": 99, "productId": 99, "status": "on_sale"})
        else:
            self._err(404, "not found", None)


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8765
    print(f"fake server on :{port}")
    HTTPServer(("127.0.0.1", port), Handler).serve_forever()
