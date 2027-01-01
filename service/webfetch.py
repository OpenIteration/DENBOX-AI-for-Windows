"""One request for a public page, as webpage.py of the Mac app makes it with curl: only https, straight to the address that was looked up and found to be public, without cookies, sign-in or proxy settings,
no redirect followed, and with ends for size and time. The certificate is checked by Windows (online.py). Also the two public reference services, which answer in JSON."""
import http.client, json, socket, ssl, time, urllib.parse, zlib

import flight, offline, online

FLIGHT = flight.shared()
SENT, OPEN, SECONDS = 4_000_000, 8_000_000, 25   # bytes as they are sent, and unpacked: a packed page grows; how long all of it may take
LARGE, SLOW, UNSURE, GONE, ODD = 'That page is too large to read.', 'The site took too long to answer.', 'The site has no valid security certificate, so it was not opened.', 'The site could not be reached.', 'The site answered in a way that cannot be read.'
AGENT = 'Mozilla/5.0 (compatible; personal reader)'


class Refused(Exception): pass


class Pinned(http.client.HTTPSConnection):
    """Connects to the number that was looked at, and still asks for, and checks, the name."""
    def __init__(self, host, ip, timeout): super().__init__(host, 443, timeout=timeout, context=online.context()); self.ip = ip
    def connect(self): self.sock = self._context.wrap_socket(socket.create_connection((self.ip, 443), self.timeout), server_hostname=self.host)


def unpacked(how, raw):
    """The body as it was before it was packed, or Refused. Nothing larger than OPEN is ever held."""
    for one in reversed([h.strip().lower() for h in how.split(',') if h.strip() and h.strip().lower() != 'identity']):
        if one not in ('gzip', 'x-gzip', 'deflate'): raise Refused(ODD)
        for bits in (47,) if 'gzip' in one else (15, -15):   # some send the second kind of deflate, without its frame
            z = zlib.decompressobj(bits)
            try: raw_, over = z.decompress(raw, OPEN + 1), z.unconsumed_tail
            except zlib.error: continue
            if len(raw_) > OPEN or over: raise Refused(LARGE)
            raw = raw_; break
        else: raise Refused(ODD)
    return raw


def request(url, host, ip, way='D5', agent=AGENT, connection=Pinned, clock=time.monotonic):
    """One request without following redirects. Returns (code, headers, body)."""
    end, u = clock() + SECONDS, urllib.parse.urlsplit(url)
    try: go = FLIGHT.out(way, to=url)
    except FLIGHT.Grounded as e: raise Refused(str(e)) from None
    c = connection(host, ip, SECONDS)
    def cut():
        if s := getattr(c, 'sock', None): socket.socket.shutdown(s, socket.SHUT_RDWR)
    go.ends(cut)
    try:
        path = u.path + ('?' + u.query if u.query else '')
        c.request('GET', path, headers={'User-Agent': agent, 'Accept': '*/*', 'Accept-Encoding': 'gzip, deflate', 'Connection': 'close'})
        FLIGHT.count(up=len(path) + 160)
        r = c.getresponse(); parts, size = [], 0
        FLIGHT.count(down=sum(len(k) + len(v) + 4 for k, v in r.getheaders()))
        while True:
            if (left := end - clock()) <= 0: raise Refused(SLOW)
            if c.sock: c.sock.settimeout(left)
            part = r.read1(65536)
            if not part: break
            FLIGHT.count(down=len(part)); size += len(part); parts.append(part)
            if size > SENT: raise Refused(LARGE)
        headers = {k.lower(): v.strip() for k, v in r.getheaders()}
        if go.cut: raise Refused(str(FLIGHT.Grounded(way)))
        return r.status, headers, unpacked(headers.get('content-encoding', ''), b''.join(parts))
    except Refused: raise
    except Exception as e:
        if go.cut: raise Refused(str(FLIGHT.Grounded(way))) from None
        if isinstance(e, ssl.SSLCertVerificationError): raise Refused(UNSURE) from None
        if isinstance(e, TimeoutError): raise Refused(SLOW) from None
        if isinstance(e, (OSError, http.client.HTTPException, ValueError)): raise Refused(offline.why(GONE, e)) from None
        raise
    finally:
        try: c.close()
        finally: go.close()


def asked(page):
    """What research.py uses in place of its own get(): the JSON of one of the two reference services. `page`: the names of webpage.py."""
    def get(url):
        _, host = page['address'](url)
        code, _, raw = request(url, host, page['public'](host), way='D4', agent='HarborLocal/1.0 (interactive reference search)')
        if code != 200: raise ValueError('It answered with code %d.' % code)
        return json.loads(raw)
    return get
