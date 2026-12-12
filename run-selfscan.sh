#!/bin/sh
exec >> /opt/selfscan/selfscan.log 2>&1
echo "=== $(date) selfscan start ==="
python3 /opt/selfscan/selfscan.py
cp /opt/selfscan/out/selfscan_jp.txt /opt/selfscan/jp_self.txt 2>/dev/null
echo "=== $(date) selfscan done ==="
