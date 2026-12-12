#!/usr/bin/env python3
"""Self-scan for relay-style CF front IPs around bestcf seed /24s.
Phase A: TCP connect :443 (mirrors yx-tools latency gate, 1s timeout).
Phase B: HTTPS GET /cdn-cgi/trace via the IP with SNI speed.cloudflare.com,
         record colo (mirrors what yx's download stage sees).
Then: group qualified IPs by country, write selfscan_<cc>.txt files
(lines: IP:443#<country+city label>) and upload them to the cf-ips
GitHub repo via the Contents API (token read from /opt/proxyip/github.env).
Usage: python3 selfscan.py [seed-list-url]
Stdlib only.
"""
import asyncio, base64, ipaddress, json, os, re, ssl, struct, socket, sys, time
import urllib.request, urllib.error

SEED_URL = sys.argv[1] if len(sys.argv) > 1 else 'https://bestcf.pages.dev/random-region/JP/all.txt'
TCP_TIMEOUT = 1.0
TCP_CONC = 250
TLS_TIMEOUT = 6.0
TLS_CONC = 60
OUTDIR = '/opt/selfscan/out'
REPO = 'qianqikang900-lang/cf-ips'

# colo -> (country code, label) label = country+city in Chinese, yx-style
COLO_MAP = {
    # Japan
    'NRT': ('jp', '日本东京成田'), 'HND': ('jp', '日本东京羽田'), 'KIX': ('jp', '日本大阪'),
    'NGO': ('jp', '日本名古屋'), 'FUK': ('jp', '日本福冈'), 'OKA': ('jp', '日本那霸'),
    'CTS': ('jp', '日本札幌'), 'ISG': ('jp', '日本石垣'), 'SDJ': ('jp', '日本仙台'),
    'KMQ': ('jp', '日本小松'), 'UKB': ('jp', '日本神户'), 'TOY': ('jp', '日本富山'),
    'OIT': ('jp', '日本大分'), 'KMJ': ('jp', '日本熊本'), 'TAK': ('jp', '日本高松'),
    'MYJ': ('jp', '日本松山'), 'KOJ': ('jp', '日本鹿儿岛'), 'HSG': ('jp', '日本佐贺'),
    'FSZ': ('jp', '日本静冈'), 'KCZ': ('jp', '日本高知'), 'NGS': ('jp', '日本长崎'),
    'AKJ': ('jp', '日本旭川'), 'AOJ': ('jp', '日本青森'), 'IZO': ('jp', '日本出云'),
    'KUH': ('jp', '日本钏路'), 'KMI': ('jp', '日本宫崎'), 'SHM': ('jp', '日本白滨'),
    # Asia-Pacific
    'HKG': ('hk', '香港'), 'SIN': ('sg', '新加坡'), 'TPE': ('tw', '台湾台北'),
    'KHH': ('tw', '台湾高雄'), 'ICN': ('kr', '韩国首尔'), 'GMP': ('kr', '韩国首尔'),
    'PUS': ('kr', '韩国釜山'), 'SYD': ('au', '澳大利亚悉尼'), 'MEL': ('au', '澳大利亚墨尔本'),
    'BOM': ('in', '印度孟买'), 'DEL': ('in', '印度德里'), 'MAA': ('in', '印度金奈'),
    # North America
    'LAX': ('us', '美国洛杉矶'), 'SJC': ('us', '美国圣何塞'), 'SFO': ('us', '美国旧金山'),
    'ORD': ('us', '美国芝加哥'), 'DFW': ('us', '美国达拉斯'), 'ATL': ('us', '美国亚特兰大'),
    'EWR': ('us', '美国纽瓦克'), 'IAD': ('us', '美国阿什本'), 'SEA': ('us', '美国西雅图'),
    'DEN': ('us', '美国丹佛'), 'MIA': ('us', '美国迈阿密'), 'PHX': ('us', '美国凤凰城'),
    'LAS': ('us', '美国拉斯维加斯'), 'PDX': ('us', '美国波特兰'), 'SLC': ('us', '美国盐湖城'),
    'MSP': ('us', '美国明尼阿波利斯'), 'DTW': ('us', '美国底特律'), 'BOS': ('us', '美国波士顿'),
    'CLT': ('us', '美国夏洛特'), 'IAH': ('us', '美国休斯顿'), 'PHL': ('us', '美国费城'),
    'YYZ': ('ca', '加拿大多伦多'), 'YVR': ('ca', '加拿大温哥华'),
    # Europe
    'FRA': ('de', '德国法兰克福'), 'MUC': ('de', '德国慕尼黑'), 'BER': ('de', '德国柏林'),
    'LHR': ('gb', '英国伦敦'), 'MAN': ('gb', '英国曼彻斯特'), 'CDG': ('fr', '法国巴黎'),
    'MRS': ('fr', '法国马赛'), 'AMS': ('nl', '荷兰阿姆斯特丹'), 'MAD': ('es', '西班牙马德里'),
    'BCN': ('es', '西班牙巴塞罗那'), 'MXP': ('it', '意大利米兰'), 'FCO': ('it', '意大利罗马'),
    'ZRH': ('ch', '瑞士苏黎世'), 'VIE': ('at', '奥地利维也纳'), 'WAW': ('pl', '波兰华沙'),
    'ARN': ('se', '瑞典斯德哥尔摩'), 'OSL': ('no', '挪威奥斯陆'), 'CPH': ('dk', '丹麦哥本哈根'),
    'HEL': ('fi', '芬兰赫尔辛基'), 'DUB': ('ie', '爱尔兰都柏林'), 'LIS': ('pt', '葡萄牙里斯本'),
    'ATH': ('gr', '希腊雅典'), 'IST': ('tr', '土耳其伊斯坦布尔'), 'PRG': ('cz', '捷克布拉格'),
    'BUD': ('hu', '匈牙利布达佩斯'), 'OTP': ('ro', '罗马尼亚布加勒斯特'),
}

def fetch_seeds():
    req = urllib.request.Request(SEED_URL, headers={'User-Agent': 'Mozilla/5.0'})
    body = urllib.request.urlopen(req, timeout=60).read().decode('utf-8', 'replace')
    ips = sorted(set(re.findall(r'(?m)^(\d+\.\d+\.\d+\.\d+)', body)))
    nets = sorted({str(ipaddress.ip_network(ip + '/24', strict=False)) for ip in ips})
    print(f'seeds: {len(ips)} IPs -> {len(nets)} /24 ranges', flush=True)
    return nets

async def tcp_probe(ip, sem, out):
    async with sem:
        try:
            r, w = await asyncio.wait_for(asyncio.open_connection(ip, 443), TCP_TIMEOUT)
            try:
                s = w.get_extra_info('socket')
                if s is not None:
                    s.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack('ii', 1, 0))
            except Exception:
                pass
            w.close()
            out.append(ip)
        except Exception:
            pass

async def tls_probe(ip, sem, ctx, results):
    async with sem:
        try:
            r, w = await asyncio.wait_for(
                asyncio.open_connection(ip, 443, ssl=ctx, server_hostname='speed.cloudflare.com'),
                TLS_TIMEOUT)
            w.write(b'GET /cdn-cgi/trace HTTP/1.1\r\nHost: speed.cloudflare.com\r\nConnection: close\r\nUser-Agent: selfscan\r\n\r\n')
            await w.drain()
            data = await asyncio.wait_for(r.read(4096), TLS_TIMEOUT)
            w.close()
            m = re.search(rb'colo=([A-Z]{3})', data)
            if m:
                results.append((ip, m.group(1).decode()))
        except Exception:
            pass

def load_token():
    tok = os.environ.get('GITHUB_TOKEN', '').strip()
    if tok:
        return tok
    try:
        text = open('/opt/proxyip/github.env').read()
    except Exception:
        return ''
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith('#'):
            continue
        val = line.split('=', 1)[1].strip().strip('"').strip("'") if '=' in line else line
        if val.startswith(('ghp_', 'github_pat_')):
            return val
    return ''

def gh_put(token, path, content_bytes, message):
    api = f'https://api.github.com/repos/{REPO}/contents/{path}'
    headers = {'Authorization': f'Bearer {token}', 'User-Agent': 'selfscan',
               'Accept': 'application/vnd.github+json'}
    sha = None
    try:
        req = urllib.request.Request(api, headers=headers)
        with urllib.request.urlopen(req, timeout=30) as resp:
            sha = json.loads(resp.read())['sha']
    except urllib.error.HTTPError as e:
        if e.code != 404:
            raise
    payload = {'message': message,
               'content': base64.b64encode(content_bytes).decode()}
    if sha:
        payload['sha'] = sha
    req = urllib.request.Request(api, data=json.dumps(payload).encode(),
                                 headers={**headers, 'Content-Type': 'application/json'},
                                 method='PUT')
    with urllib.request.urlopen(req, timeout=30) as resp:
        return resp.status

async def main():
    t0 = time.time()
    nets = fetch_seeds()
    addrs = []
    for n in nets:
        addrs.extend(str(a) for a in ipaddress.ip_network(n))
    print(f'phase A: TCP scan {len(addrs)} addrs, conc {TCP_CONC}', flush=True)
    sem = asyncio.Semaphore(TCP_CONC)
    open_ips = []
    await asyncio.gather(*(tcp_probe(ip, sem, open_ips) for ip in addrs))
    print(f'phase A done in {time.time()-t0:.0f}s: {len(open_ips)} open :443', flush=True)

    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    sem2 = asyncio.Semaphore(TLS_CONC)
    results = []
    await asyncio.gather(*(tls_probe(ip, sem2, ctx, results) for ip in open_ips))
    print(f'phase B done in {time.time()-t0:.0f}s: trace OK {len(results)}', flush=True)

    groups = {}  # cc -> list of (ip, label)
    for ip, colo in results:
        cc, label = COLO_MAP.get(colo, (colo.lower(), colo))
        groups.setdefault(cc, []).append((ip, label))
    os.makedirs(OUTDIR, exist_ok=True)
    token = load_token()
    for cc in sorted(groups):
        rows = sorted({ip: label for ip, label in groups[cc]}.items())
        text = ''.join(f'{ip}:443#{label}\n' for ip, label in rows)
        fname = f'selfscan_{cc}.txt'
        with open(os.path.join(OUTDIR, fname), 'w') as f:
            f.write(text)
        print(f'{fname}: {len(rows)} IPs', flush=True)
        if token:
            try:
                st = gh_put(token, fname, text.encode(), f'selfscan: update {fname}')
                print(f'  uploaded -> {REPO}/{fname} (HTTP {st})', flush=True)
            except Exception as e:
                print(f'  upload FAILED: {e}', flush=True)
        else:
            print('  no token found, upload skipped', flush=True)
    print(f'all done in {time.time()-t0:.0f}s', flush=True)

if __name__ == '__main__':
    asyncio.run(main())
