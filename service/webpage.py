"""Reads one web page the owner typed and approved. The model cannot start this, and its text is untrusted reference material.

Only https on the normal port. The address is resolved once, refused if any result is a private or local
address, and pinned for the request. No cookies, no account, no proxy or curl settings file. A redirect is
followed only within the same site.
"""
import ipaddress, json, re, runpy, socket, subprocess, tempfile, time, urllib.parse
from html.parser import HTMLParser
from pathlib import Path

FLIGHT = runpy.run_path(str(Path(__file__).with_name('flight.py')))['shared']()
ONLINE = __import__('runpy').run_path(str(__import__('pathlib').Path(__file__).with_name('online.py')))   # what to say when there is no internet
LIMIT = 16000


class Refused(Exception):
    pass


def address(url):
    """Returns (url, host) for an address that may be requested."""
    url = str(url).strip()
    if not re.match(r'[a-z]+://', url, re.I):
        url = 'https://' + url
    try:
        p = urllib.parse.urlsplit(url)
        host, port = (p.hostname or '').rstrip('.'), p.port
        host = host.encode('idna').decode().lower()
    except (ValueError, UnicodeError):
        raise Refused('That is not a web address.')
    if p.scheme.lower() != 'https':
        raise Refused('Only https addresses can be read.')
    if p.username is not None or p.password is not None or port not in (None, 443):
        raise Refused('Addresses with a login or an unusual port are not read.')
    if not re.fullmatch(r'[a-z0-9-]+(\.[a-z0-9-]+)*\.[a-z][a-z0-9-]+', host) or re.search(r'\.(local|localhost|internal|lan|home|arpa|test|onion)$', host):
        raise Refused('That is not a public web address.')
    if len(url) > 2000 or re.search(r'[\x00-\x20\x7f"<>\\]', url):
        raise Refused('That address has characters that cannot be used.')
    quote = lambda s: urllib.parse.quote(s, safe="/%:@!$&'()*+,;=?~-._")
    return urllib.parse.urlunsplit(('https', host, quote(p.path) or '/', quote(p.query), '')), host


def public(host, resolve=socket.getaddrinfo):
    if FLIGHT.refused('D5'): raise Refused(str(FLIGHT.Grounded('D5')))   # a question to the DNS server says the name of the site too
    try:
        found = {r[4][0].split('%')[0] for r in resolve(host, 443, type=socket.SOCK_STREAM)}
    except OSError:
        raise Refused(ONLINE['why']('That site could not be found. Check the address.'))
    ips = [ipaddress.ip_address(a) for a in found]
    if not ips or not all(i.is_global and not i.is_multicast and not getattr(i, 'ipv4_mapped', None) and not getattr(i, 'sixtofour', None) for i in ips):
        raise Refused('That address leads to a private network, so it was not opened.')
    return str(sorted(ips, key=lambda i: (i.version, i))[0])


def same_site(a, b):
    a, b = a.removeprefix('www.'), b.removeprefix('www.')
    return a == b or a.endswith('.' + b) or b.endswith('.' + a)


def request(url, host, ip):
    """One request without following redirects. Returns (code, headers, body)."""
    with tempfile.TemporaryDirectory() as t:
        head, body = Path(t, 'h'), Path(t, 'b')
        pin = f'{host}:443:' + (f'[{ip}]' if ':' in ip else ip)
        go = FLIGHT.out('D5', to=url); p = None
        try: p = subprocess.Popen(['/usr/bin/curl', '-q', '-sS', '--noproxy', '*', '--proto', '=https', '--resolve', pin, '--compressed', '--max-filesize', '4000000',
                              '--max-time', '25', '-A', 'Mozilla/5.0 (compatible; personal reader)', '-D', head, '-o', body, '-w', '%{http_code}', '--', url], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, pass_fds=(go.fd,)); go.ends(p.kill)
        finally:
            if not p: go.close()
        # --max-filesize counts what is sent. A compressed page grows when it is unpacked, so what is written is watched as well
        big = lambda: body.exists() and body.stat().st_size > 8000000
        while p.poll() is None:
            if big():
                p.kill()
                break
            time.sleep(.02)
        status = p.communicate()[0]; cut = go.cut; go.close()
        if cut: raise Refused(str(FLIGHT.Grounded('D5')))
        if big():
            raise Refused('That page is too large to read.')
        if p.returncode:
            raise Refused({63: 'That page is too large to read.', 60: 'The site has no valid security certificate, so it was not opened.', 28: 'The site took too long to answer.'}.get(p.returncode) or ONLINE['why']('The site could not be reached.'))
        raw = body.read_bytes() if body.exists() else b''
        headers = {}
        for line in head.read_text('latin-1').splitlines():
            k, _, v = line.partition(':')
            headers[k.strip().lower()] = v.strip()
        return int(status), headers, raw


class Text(HTMLParser):
    SKIP = {'script', 'style', 'noscript', 'template', 'svg', 'nav', 'footer', 'iframe', 'button', 'select', 'textarea', 'title'}   # not <head> and not <form>: many pages never close the one, or sit wholly inside the other
    BLOCK = {'p', 'div', 'section', 'article', 'li', 'tr', 'br', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'pre', 'blockquote', 'td', 'th', 'dt', 'dd', 'figcaption', 'header', 'main', 'table', 'ul', 'ol'}
    VOID = {'br', 'img', 'input', 'meta', 'link', 'hr', 'source', 'wbr', 'area', 'col', 'embed', 'track', 'base'}
    # Elements whose closing tag may be left out: what ends each one (the next tags), what holds more of the same inside it, and whose end closes it too.
    OPTIONAL = {'p': ({'address', 'article', 'aside', 'blockquote', 'details', 'div', 'dl', 'fieldset', 'figcaption', 'figure', 'footer', 'form', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'header', 'hr', 'main', 'menu', 'nav', 'ol', 'p', 'pre', 'section', 'table', 'ul'}, set(),
                      {'address', 'article', 'aside', 'blockquote', 'body', 'div', 'figure', 'footer', 'form', 'header', 'html', 'li', 'main', 'nav', 'ol', 'section', 'table', 'td', 'ul'}),
                'li': ({'li'}, {'ul', 'ol', 'menu'}, {'ul', 'ol', 'menu', 'body', 'html'}),
                'dt': ({'dt', 'dd'}, {'dl'}, {'dl', 'body', 'html'}), 'dd': ({'dt', 'dd'}, {'dl'}, {'dl', 'body', 'html'}),
                'tr': ({'tr', 'tbody', 'tfoot'}, {'table'}, {'table', 'thead', 'tbody', 'tfoot', 'body', 'html'}),
                'td': ({'td', 'th', 'tr', 'tbody', 'tfoot'}, {'table'}, {'tr', 'table', 'thead', 'tbody', 'tfoot', 'body', 'html'}),
                'th': ({'td', 'th', 'tr', 'tbody', 'tfoot'}, {'table'}, {'tr', 'table', 'thead', 'tbody', 'tfoot', 'body', 'html'})}

    def __init__(self):
        super().__init__()
        self.out, self.title, self.skip, self.inside, self.in_title = [], '', None, {}, False

    def handle_starttag(self, tag, attrs):
        if self.skip:
            closers, holders, _ = self.OPTIONAL.get(self.skip, ((), (), ()))
            if tag in closers and not any(self.inside.get(h) for h in holders):
                self.skip = None   # the hidden element ended here without saying so
            else:
                if tag not in self.VOID:
                    self.inside[tag] = self.inside.get(tag, 0) + 1
                return
        if tag == 'title' and not self.title:
            self.in_title = True
        a = {k: v or '' for k, v in attrs}
        hidden = 'hidden' in a or a.get('aria-hidden') == 'true' or re.search(r'display\s*:\s*none|visibility\s*:\s*hidden', a.get('style', ''), re.I)
        if tag not in self.VOID and tag != 'body' and (tag in self.SKIP or hidden):
            self.skip, self.inside = tag, {}
        elif tag in self.BLOCK:
            self.out.append('\n- ' if tag == 'li' else '\n')

    def handle_endtag(self, tag):
        if tag == 'title':
            self.in_title = False
        if self.skip:
            if self.inside.get(tag):
                self.inside[tag] -= 1
            elif tag == self.skip or tag in self.OPTIONAL.get(self.skip, ((), (), ()))[2]:
                self.skip = None
        elif tag in self.BLOCK:
            self.out.append('\n')

    def handle_data(self, data):
        if self.in_title:
            self.title += data
        elif not self.skip:
            self.out.append(re.sub(r'\s+', ' ', data))


def decoded(raw, kind):
    name = re.search(r'charset=["\']?([\w-]+)', kind + ' ' + raw[:2000].decode('latin-1'), re.I)
    try:
        return raw.decode(name.group(1) if name else 'utf-8', 'replace')
    except LookupError:
        return raw.decode('utf-8', 'replace')


def extract(raw, kind, p=None):
    """(title, text). p: another reader than Text, for the agent, which also needs the links."""
    text = decoded(raw, kind)
    if 'html' not in kind:
        return '', text.strip()
    p = p or Text()
    p.feed(text)
    p.close()
    body = re.sub(r'\n\s*\n+', '\n\n', '\n'.join(l.strip() for l in ''.join(p.out).split('\n'))).replace('\n- \n', '\n').strip()
    return ' '.join(p.title.split())[:200], body


def bring(url, fetch=request, resolve=socket.getaddrinfo, may=lambda url: None):
    """One public page by the rules above: (address it was at in the end, host, kind, bytes). For read() and for the agent (publicweb.py). may: is asked about each
    address that the site sends on to, before it is opened, and raises an error if it must not be."""
    url, first = address(url)
    host = first
    for _ in range(6):
        code, headers, raw = fetch(url, host, public(host, resolve))
        if code in (301, 302, 303, 307, 308) and headers.get('location'):
            target = urllib.parse.urljoin(url, headers['location'])
            url, host = address(target)
            if not same_site(first, host):
                raise Refused(f'The page sends you on to a different site, {host}. It was not opened. Read that address yourself if you trust it.')
            may(url)
            continue
        break
    else:
        raise Refused('The page keeps redirecting.')
    if code in (401, 402, 403, 407, 429, 451):
        raise Refused(f'The site refused to show this page (code {code}). It may need a sign-in or not allow reading this way.')
    if code != 200:
        raise Refused(f'The site answered with an error (code {code}).')
    kind = headers.get('content-type', 'text/html').lower()
    if not re.match(r'(text/(html|plain|markdown|csv)|application/(xhtml\+xml|json))', kind):
        raise Refused('That address is a file, not a page. Download it yourself and attach it.')
    return url, host, kind, raw


def read(url, fetch=request, resolve=socket.getaddrinfo):
    url, host, kind, raw = bring(url, fetch, resolve)
    title, text = extract(raw, kind)
    if len(text) < 40:
        raise Refused('The page has almost no readable text. It may need a browser to show its content.')
    cut = len(text) > LIMIT
    return f'{title or host}\n\n{url}\n\nRead on {time.strftime("%d %B %Y")}.' + (' Only the first part is kept.' if cut else '') + '\n\n' + text[:LIMIT]


if __name__ == '__main__':
    print(json.dumps(dict(status='Reading the web page')), flush=True)
    try:
        answer = read(json.loads(input())[1])
    except Refused as e:
        answer = str(e)
    except Exception:
        answer = 'The page could not be read.'
    print(json.dumps(dict(answer=answer)), flush=True)
