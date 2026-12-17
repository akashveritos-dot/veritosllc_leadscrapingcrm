"""Website research: reads a company's own public website. Guarded against server-side request forgery:
only http(s) on ports 80/443, every address must be a public one (checked on each redirect), connection pinned to the
checked address, size and time limits. Personal LinkedIn profiles are never collected."""
import ipaddress, json, re, socket
from html import unescape
from urllib.parse import urljoin, urlparse
import httpx

MAX_BYTES, TIMEOUT, MAX_PAGES = 600_000, 8, 4
SOCIAL = (('linkedin', r'linkedin\.com/company/[\w\-%.]+'), ('facebook', r'facebook\.com/(?!sharer|share|tr\b|plugins)[\w\-.]{3,}'),
          ('instagram', r'instagram\.com/[\w\-.]{3,}'), ('x', r'(?:twitter|x)\.com/(?!intent|share)[\w]{2,}'), ('youtube', r'youtube\.com/(?:c|channel|user|@)[\w\-/@.]+'))
TITLES = r'(CEO|Chief Executive Officer|Owner|Co-Owner|President|Vice President|Founder|Co-Founder|Managing Partner|Partner|General Manager|Director of [A-Z][a-z]+|COO|CFO|CTO)'
PERSON = re.compile(r"\b([A-Z][a-z]{1,15}(?: [A-Z]\.)? [A-Z][a-zA-Z'\-]{1,20})\s*[,\-–|]\s*" + TITLES + r"\b")
EMAIL = re.compile(r'[A-Za-z0-9._%+\-]+@[A-Za-z0-9\-]+(?:\.[A-Za-z0-9\-]+)*\.[A-Za-z]{2,}')
PHONE = re.compile(r'(?<!\d)\(?\d{3}\)?[ .\-]\d{3}[ .\-]\d{4}(?!\d)')


class Blocked(Exception):
    pass


def check_url(url: str) -> tuple[str, str, int, str]:
    """-> (scheme, host, port, pinned ip). Raises Blocked for anything that is not a public web address."""
    u = urlparse(url)
    if u.scheme not in ('http', 'https') or not u.hostname or u.username or u.password:
        raise Blocked('only plain http(s) addresses are allowed')
    port = u.port or (443 if u.scheme == 'https' else 80)
    if port not in (80, 443):
        raise Blocked('only ports 80 and 443 are allowed')
    try:
        infos = socket.getaddrinfo(u.hostname, port, type=socket.SOCK_STREAM)
    except socket.gaierror:
        raise Blocked('the address does not resolve') from None
    ips = {i[4][0] for i in infos}
    if not ips or not all(ipaddress.ip_address(ip.split('%')[0]).is_global for ip in ips):
        raise Blocked('the address is not a public web address')
    return u.scheme, u.hostname, port, sorted(ips)[0]


def fetch(url: str, hops: int = 3) -> tuple[str, str]:
    """-> (final url, html). Follows at most `hops` redirects, re-checking each one."""
    for _ in range(hops + 1):
        scheme, host, port, ip = check_url(url)
        u = urlparse(url)
        netloc = f'[{ip}]' if ':' in ip else ip
        target = f'{scheme}://{netloc}:{port}{u.path or "/"}' + (f'?{u.query}' if u.query else '')
        with httpx.Client(timeout=TIMEOUT, follow_redirects=False, verify=True) as c:
            with c.stream('GET', target, headers={'Host': host, 'User-Agent': 'VeritosCRM-research/1.0', 'Accept': 'text/html'},
                          extensions={'sni_hostname': host}) as r:
                if r.status_code in (301, 302, 303, 307, 308) and r.headers.get('location'):
                    url = urljoin(url, r.headers['location'])
                    continue
                r.raise_for_status()
                if 'html' not in r.headers.get('content-type', 'html'):
                    raise Blocked('not a web page')
                body = b''
                for chunk in r.iter_bytes():
                    body += chunk
                    if len(body) > MAX_BYTES:
                        break
                return url, body[:MAX_BYTES].decode(r.encoding or 'utf-8', errors='replace')
    raise Blocked('too many redirects')


def text_of(html: str) -> str:
    html = re.sub(r'(?is)<(script|style|noscript)[^>]*>.*?</\1>', ' ', html)
    return re.sub(r'\s+', ' ', unescape(re.sub(r'(?s)<[^>]+>', ' ', html))).strip()


def extract(html: str, base: str) -> dict:
    title = re.search(r'(?is)<title[^>]*>(.*?)</title>', html)
    desc = re.search(r'(?is)<meta[^>]+name=["\']description["\'][^>]*content=["\'](.*?)["\']', html)
    emails = {e.lower() for e in EMAIL.findall(html) if not re.search(r'\.(png|jpe?g|gif|svg|webp)$', e, re.I)
              and not re.search(r'(sentry|wixpress|example\.com|domain\.com|yourname)', e, re.I)}
    social = []
    for net, pat in SOCIAL:
        for m in re.finditer(r'https?://(?:www\.)?' + pat, html, re.I):
            link = m.group(0).rstrip('/.')
            if link not in [s['url'] for s in social]:
                social.append({'network': net, 'url': link})
    txt = text_of(html)
    people = []
    for m in PERSON.finditer(txt):
        p = {'name': m.group(1), 'title': m.group(2)}
        if p not in people and len(people) < 8:
            people.append(p)
    for blob in re.findall(r'(?is)<script[^>]+application/ld\+json[^>]*>(.*?)</script>', html):
        try:
            data = json.loads(blob)
        except ValueError:
            continue
        for node in (data if isinstance(data, list) else data.get('@graph', [data]) if isinstance(data, dict) else []):
            if isinstance(node, dict) and node.get('@type') == 'Person' and node.get('name') and len(people) < 8:
                p = {'name': str(node['name'])[:80], 'title': str(node.get('jobTitle') or '')[:80]}
                if p not in people:
                    people.append(p)
    return {'title': unescape(title.group(1)).strip()[:200] if title else None, 'description': unescape(desc.group(1)).strip()[:400] if desc else None,
            'emails': sorted(emails)[:10], 'phones': sorted(set(PHONE.findall(txt)))[:6], 'social': social[:8], 'people': people}


def research(url: str) -> dict:
    """Reads the home page and up to 3 about/contact/team pages on the same site."""
    final, html = fetch(url)
    host = urlparse(final).hostname
    pages = [final]
    merged = extract(html, final)
    for href in re.findall(r'(?i)href=["\']([^"\'#]+)["\']', html):
        if len(pages) >= MAX_PAGES:
            break
        link = urljoin(final, href)
        lp = urlparse(link)
        if lp.hostname == host and re.search(r'(contact|about|team|leadership|staff|our-story)', lp.path, re.I) and link not in pages:
            try:
                f2, h2 = fetch(link)
            except (Blocked, httpx.HTTPError):
                continue
            pages.append(f2)
            more = extract(h2, f2)
            for k in ('emails', 'phones', 'social', 'people'):
                for item in more[k]:
                    if item not in merged[k]:
                        merged[k].append(item)
            merged['description'] = merged['description'] or more['description']
    merged['pages'] = pages
    return merged
