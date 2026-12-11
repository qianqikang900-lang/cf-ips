#!/usr/bin/env python3
"""把 data/valid/all.txt 上传到 cf-ips 仓库 proxyip.txt（Contents API）。"""
import base64, json, os, sys, urllib.request
from pathlib import Path

base = Path(__file__).parent
env = {}
for line in (base / "github.env").read_text().splitlines():
    if "=" in line and not line.startswith("#"):
        k, v = line.split("=", 1)
        env[k.strip()] = v.strip()
token = env.get("GITHUB_TOKEN", "")
if not token:
    sys.exit("github.env 里没有 GITHUB_TOKEN")
content = (base / "data/valid/all.txt").read_bytes()
api = "https://api.github.com/repos/qianqikang900-lang/cf-ips/contents/proxyip.txt"
headers = {"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json",
           "User-Agent": "proxyip-uploader"}
sha = None
try:
    with urllib.request.urlopen(urllib.request.Request(api, headers=headers), timeout=30) as r:
        sha = json.load(r).get("sha")
except Exception:
    pass
payload = {"message": "update proxyip", "branch": "main",
           "content": base64.b64encode(content).decode()}
if sha:
    payload["sha"] = sha
req = urllib.request.Request(api, data=json.dumps(payload).encode(),
                             headers=headers, method="PUT")
with urllib.request.urlopen(req, timeout=30) as r:
    print("uploaded", r.status, len(content), "bytes")
