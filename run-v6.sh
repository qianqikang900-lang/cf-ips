#!/bin/sh
# 每日 IPv6 优选 + 上传 cf-ips
docker exec yx-tools yx test -ipv6 -n 20 -sl 2 -o /data/result-v6.csv >> /opt/yx/run-v6.log 2>&1
python3 /opt/yx/upload_v6.py >> /opt/yx/run-v6.log 2>&1
