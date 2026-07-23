#!/usr/bin/env python3
"""
微信公众号 API 中继服务器（长期解决 IP 白名单问题）

部署在一台固定 IP 的云服务器上，将该 IP 加入微信公众号 IP 白名单。
本地脚本通过 relay_url 配置，所有 API 请求经此中继转发到微信服务器。

部署方式：
  1. 在云服务器上安装依赖：pip install flask requests gunicorn
  2. 设置环境变量：export RELAY_SECRET=你的密钥
  3. 启动：gunicorn -b 0.0.0.0:5000 relay_server:app
  4. 在项目 config.json 中添加："relay_url": "http://你的服务器地址:8080", "relay_key": "你的密钥"
  5. 在微信公众号后台 IP 白名单中添加云服务器的 IP

安全：
  - 通过 RELAY_SECRET 环境变量设置共享密钥，请求头需携带 X-Relay-Key
  - 仅转发到 api.weixin.qq.com，不会被滥用为开放代理
  - 建议配合 HTTPS（Nginx 反向代理 + Let's Encrypt）使用
"""

import os
import requests
from flask import Flask, request, Response

app = Flask(__name__)

WX_API_BASE = "https://api.weixin.qq.com"
RELAY_SECRET = os.environ.get("RELAY_SECRET", "")


@app.route("/", defaults={"path": ""}, methods=["GET", "POST"])
@app.route("/<path:path>", methods=["GET", "POST"])
def relay(path):
    # 简单鉴权
    if RELAY_SECRET:
        key = request.headers.get("X-Relay-Key", "")
        if key != RELAY_SECRET:
            return Response('{"errcode": 403, "errmsg": "forbidden"}',
                            status=403, content_type="application/json")

    target_url = f"{WX_API_BASE}/{path}"
    if request.query_string:
        target_url += f"?{request.query_string.decode()}"

    # 转发请求
    # 注意：multipart 上传时不能转发原始 Content-Type（含 boundary），
    # 否则 requests 库会用新 boundary 生成 body 导致不一致，微信 API 解析失败。
    headers = {k: v for k, v in request.headers
               if k.lower() not in ("host", "x-relay-key", "content-type", "content-length")}
    files = None
    data = None
    json_body = None

    if request.files:
        # multipart 文件上传（图片/音频素材）
        files = []
        for field_name in request.files:
            file_storage = request.files[field_name]
            files.append((field_name, (file_storage.filename, file_storage.stream.read(), file_storage.content_type)))
    elif request.is_json:
        # 直接转发原始 JSON 字节，不要用 get_json() + json= 重新序列化，
        # 因为 requests 库默认 ensure_ascii=True，会把中文转成 \uXXXX 转义。
        data = request.get_data()
        headers["Content-Type"] = "application/json; charset=utf-8"
    elif request.data:
        data = request.data
        headers["Content-Type"] = request.content_type or "application/json"

    try:
        resp = requests.request(
            method=request.method,
            url=target_url,
            headers=headers,
            data=data,
            json=json_body,
            files=files,
            timeout=60,
        )
        return Response(
            resp.content,
            status=resp.status_code,
            content_type=resp.headers.get("Content-Type", "application/json"),
        )
    except requests.RequestException as e:
        return Response(
            f'{{"errcode": -1, "errmsg": "relay error: {str(e)}"}}',
            status=502,
            content_type="application/json",
        )


@app.route("/health")
def health():
    return Response('{"status": "ok"}', content_type="application/json")


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port)
