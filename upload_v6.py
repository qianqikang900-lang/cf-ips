#!/usr/bin/env python3
"""result-v6.csv -> cloudflare_ips_v6.txt 上传 cf-ips。"""
import base64, csv, json, re, urllib.request
from pathlib import Path

rows = []
with open("/opt/yx/data/result-v6.csv", encoding="utf-8-sig") as f:
    for r in csv.DictReader(f):
        ip = r.get("IP 地址") or r.get("IP") or list(r.values())[0]
        lat = r.get("平均延迟", "")
        spd = r.get("下载速度(MB/s)", "")
        colo = r.get("地区码", "")
        city = {"LAX": "美国洛杉矶", "NRT": "日本东京", "HKG": "中国香港", "SIN": "新加坡"}.get(colo, colo)
        lat_n = re.sub(r"[^0-9.]", "", str(lat))
        rows.append(f"[{ip}]:443#{city}-{round(float(lat_n)) if lat_n else 0}ms-{spd}MB/s")
content = "\n".join(rows) + "\n"
env = {}
for line in Path("/opt/proxyip/github.env").read_text().splitlines():
    m = re.search(r"github_pat_[A-Za-z0-9_]+", line)
    if m:
        env["token"] = m.group(0)
H = {"Authorization": f"Bearer {env['token']}", "Accept": "application/vnd.github+json"}
API = "https://api.github.com/repos/qianqikang900-lang/cf-ips/contents/cloudflare_ips_v6.txt"
sha = None
try:
    req = urllib.request.Request(API, headers=H)
    with urllib.request.urlopen(req, timeout=30) as r:
        sha = json.load(r)["sha"]
except Exception:
    pass
body = {"message": "update cloudflare_ips_v6.txt",
        "content": base64.b64encode(content.encode()).decode()}
if sha:
    body["sha"] = sha
req = urllib.request.Request(API, method="PUT", headers=H, data=json.dumps(body).encode())
with urllib.request.urlopen(req, timeout=30) as r:
    print("uploaded v6", r.status, len(rows), "rows")
