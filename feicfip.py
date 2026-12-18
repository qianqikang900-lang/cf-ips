#!/usr/bin/env python3
# Non-CF IP speed test: direct-connect candidate IP, TLS SNI=speed.cloudflare.com,
# GET /__down to measure download speed through the candidate (ProxyIP-style forward).
# Sources: the two asn_probe lists in cf-ips. Output: top20 -> feicfip.txt in cf-ips.
import concurrent.futures, os, re, socket, ssl, subprocess, sys, time, urllib.request

SOURCES = [
    "https://raw.githubusercontent.com/qianqikang900-lang/cf-ips/main/RIPEstat%20Announced%20Prefixes%20API.txt",
    "https://raw.githubusercontent.com/qianqikang900-lang/cf-ips/main/as-ip-blocks.txt",
]
SNI = "speed.cloudflare.com"
PORTS = [443, 8443, 2053, 2083, 2087, 2096]
TOP_N = 20
SPEED_CANDIDATES = 600   # latency-best N go to download test
DL_BYTES = 25_000_000
DL_TIMEOUT = 6

def log(*a): print(time.strftime("%H:%M:%S"), *a, flush=True)

def fetch_candidates():
    ips = set()
    for url in SOURCES:
        text = None
        for attempt_url in (url, url.replace("raw.githubusercontent.com/qianqikang900-lang/cf-ips/main/", "cdn.jsdelivr.net/gh/qianqikang900-lang/cf-ips@main/")):
            try:
                with urllib.request.urlopen(attempt_url, timeout=30) as r:
                    text = r.read().decode("utf-8", "ignore")
                break
            except Exception as e:
                log("source retry", attempt_url.rsplit("/",1)[-1], e)
        try:
            if text is None: raise IOError("all mirrors failed")
            found = re.findall(r"\b((?:\d{1,3}\.){3}\d{1,3})(?::(\d{2,5}))?\b", text)
            log("source", url.rsplit("/",1)[-1], len(found))
            for ip, port in found:
                ips.add((ip, int(port) if port else 0))
        except Exception as e:
            log("source FAILED", url, e)
    return sorted(ips)

def probe(item):
    """TCP+TLS handshake with SNI, then /cdn-cgi/trace to get colo/country."""
    ip, known_port = item
    for port in ([known_port] if known_port else PORTS):
        t0 = time.time()
        try:
            raw = socket.create_connection((ip, port), timeout=3)
            ctx = ssl._create_unverified_context()
            tls = ctx.wrap_socket(raw, server_hostname=SNI)
            latency = (time.time() - t0) * 1000
            tls.sendall(f"GET /cdn-cgi/trace HTTP/1.1\r\nHost: {SNI}\r\nUser-Agent: Mozilla/5.0\r\nConnection: close\r\n\r\n".encode())
            data = b""
            tls.settimeout(5)
            while len(data) < 4096:
                chunk = tls.recv(4096)
                if not chunk: break
                data += chunk
                if b"\r\n\r\n" in data and len(data) > 500: break
            tls.close()
            text = data.decode("utf-8", "ignore")
            colo = re.search(r"colo=([A-Z]{3})", text)
            loc = re.search(r"loc=([A-Z]{2})", text)
            # TLS ok is enough to enter speed pool; download test filters real forwarders
            return {"ip": ip, "port": port, "latency": latency,
                    "colo": colo.group(1) if colo else "UNK",
                    "loc": loc.group(1) if loc else "??"}
        except Exception:
            continue
    return None

def speed_test(c):
    ip, port = c["ip"], c["port"]
    try:
        raw = socket.create_connection((ip, port), timeout=5)
        ctx = ssl._create_unverified_context()
        tls = ctx.wrap_socket(raw, server_hostname=SNI)
        tls.sendall(f"GET /__down?bytes={DL_BYTES} HTTP/1.1\r\nHost: {SNI}\r\nUser-Agent: Mozilla/5.0\r\nConnection: close\r\n\r\n".encode())
        tls.settimeout(DL_TIMEOUT)
        buf = b""
        while b"\r\n\r\n" not in buf:
            chunk = tls.recv(65536)
            if not chunk: raise IOError("no headers")
            buf += chunk
        head, _, rest = buf.partition(b"\r\n\r\n")
        if b" 200" not in head.split(b"\r\n")[0]:
            raise IOError(head.split(b"\r\n")[0][:60])
        ray = re.search(rb"cf-ray:\s*\S+-([A-Z]{3})", head, re.I)
        if not ray:
            raise IOError("no cf-ray")
        c["colo"] = ray.group(1).decode().upper()
        c["loc"] = {"NRT":"JP","HND":"JP","KIX":"JP","LAX":"US","SJC":"US","SEA":"US","ORD":"US","IAD":"US","AMS":"NL","FRA":"DE","LHR":"GB","CDG":"FR","SIN":"SG","HKG":"HK","ICN":"KR","SYD":"AU"}.get(c["colo"], c["loc"])
        n = len(rest); t0 = time.time()
        while time.time() - t0 < DL_TIMEOUT:
            chunk = tls.recv(262144)
            if not chunk: break
            n += len(chunk)
            if n >= DL_BYTES: break
        elapsed = time.time() - t0
        tls.close()
        # require real payload: tiny instant responses are not forwarding __down
        c["speed"] = n / elapsed / 1e6 if (elapsed > 0 and n >= 1_000_000) else 0
        return c
    except Exception as e:
        c["speed"] = 0; c["err"] = str(e)[:60]
        return c

def main():
    ips = fetch_candidates()
    log("candidates", len(ips))
    if not ips:
        log("no candidates, abort"); return 1
    alive = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=160) as ex:
        for r in ex.map(probe, ips):
            if r: alive.append(r)
    alive.sort(key=lambda c: c["latency"])
    log("tls ok", len(alive))
    pool = alive[:SPEED_CANDIDATES]
    with concurrent.futures.ThreadPoolExecutor(max_workers=16) as ex:
        results = list(ex.map(speed_test, pool))
    results = [r for r in results if r["speed"] > 0]
    results.sort(key=lambda c: -c["speed"])
    top = results[:TOP_N]
    for r in top:
        log(r["ip"], r["port"], r["colo"], r["loc"], f'{r["latency"]:.0f}ms', f'{r["speed"]:.2f}MB/s')
    if not top:
        log("no qualified, keep old feicfip.txt"); return 1
    lines = [f'{r["ip"]}:{r["port"]}#{r["loc"]}-{r["colo"]}-非CF-{r["speed"]:.2f}MB/s-{r["latency"]:.0f}ms' for r in top]
    out = "/opt/yx/data/feicfip.txt"
    with open(out, "w") as f: f.write("\n".join(lines) + "\n")
    # upload to cf-ips via existing upload helper env
    env = {}
    for path in ("/opt/proxyip/github.env", "/root/proxyip/github.env"):
        if os.path.exists(path):
            for line in open(path):
                if "=" in line:
                    k, v = line.strip().split("=", 1); env[k] = v.strip('"\'')
            break
    token = env.get("GITHUB_TOKEN", "")
    if not token:
        log("no token, local file only"); return 0
    import base64, json
    api = "https://api.github.com/repos/qianqikang900-lang/cf-ips/contents/feicfip.txt"
    def req(method, data=None):
        r = urllib.request.Request(api, method=method,
            data=json.dumps(data).encode() if data else None,
            headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"})
        try:
            with urllib.request.urlopen(r, timeout=30) as resp:
                return resp.status, json.load(resp)
        except urllib.error.HTTPError as e:
            return e.code, {}
        except Exception as e:
            return 0, {"err": str(e)[:80]}
    for attempt in range(3):
        status, cur = req("GET")
        if status: break
        log("upload GET retry", attempt+1, cur.get("err","")); time.sleep(5)
    payload = {"message": "update feicfip.txt",
               "content": base64.b64encode(("\n".join(lines) + "\n").encode()).decode()}
    if status == 200: payload["sha"] = cur["sha"]
    for attempt in range(3):
        status, _ = req("PUT", payload)
        if status in (200, 201): break
        log("upload PUT retry", attempt+1, status); time.sleep(5)
    log("upload feicfip.txt", status, len(top), "entries")
    return 0 if status in (200, 201) else 1

if __name__ == "__main__":
    sys.exit(main())
