"""The way to a site (service/online.py), tried on this PC alone: a small server with a certificate that is made here, new for every run. What Windows says about it is only tried on
Windows; elsewhere a stand-in answers for crypt32.dll."""
import contextlib, ctypes, hashlib, io, os, pathlib, secrets, socket, ssl, sys, tempfile, threading, time, unittest, unittest.mock, urllib.error, urllib.request

sys.path[:0] = [str(pathlib.Path(__file__).resolve().parent.parent / 'service')]
import hub, online


# ---- a certificate that nobody has signed

def der(kind, *parts): body = b''.join(parts); n = len(body); size = bytes([n]) if n < 128 else (l := n.to_bytes((n.bit_length() + 7) // 8, 'big'), bytes([128 | len(l)]) + l)[1]; return bytes([kind]) + size + body
def number(n): return der(2, n.to_bytes(n.bit_length() // 8 + 1, 'big'))


def prime(bits):
    while True:
        n = secrets.randbits(bits) | 3 << bits - 2 | 1
        if all(n % p for p in (3, 5, 7, 11, 13, 17, 19, 23, 29, 31, 37)) and all(proves(n, secrets.randbelow(n - 3) + 2) for _ in range(12)) and n % 65537 != 1: return n


def proves(n, a):   # Miller and Rabin
    d, r = n - 1, 0
    while not d & 1: d, r = d >> 1, r + 1
    x = pow(a, d, n)
    if x in (1, n - 1): return True
    return any((x := x * x % n) == n - 1 for _ in range(r - 1))


def pem(what, raw): return ssl.DER_cert_to_PEM_cert(raw).replace('CERTIFICATE', what)


def made(name):
    """(the certificate, a PEM text with it and its key)"""
    p, q = prime(1024), prime(1024); n, e = p * q, 65537; d = pow(e, -1, (p - 1) * (q - 1))
    rsa = lambda oid: der(0x30, der(6, bytes.fromhex(oid)), der(5))
    who = der(0x30, der(0x31, der(0x30, der(6, b'\x55\x04\x03'), der(12, name.encode()))))
    day = lambda t: der(0x17, time.strftime('%y%m%d%H%M%SZ', time.gmtime(time.time() + t)).encode())
    names = der(0x30, der(0x30, der(6, b'\x55\x1d\x11'), der(4, der(0x30, der(0x82, name.encode())))))
    signed = rsa('2a864886f70d01010b')   # SHA-256 with RSA
    body = der(0x30, der(0xa0, number(2)), number(secrets.randbits(64) | 1), signed, who, der(0x30, day(-86400), day(86400)), who,
               der(0x30, rsa('2a864886f70d010101'), der(3, b'\0', der(0x30, number(n), number(e)))), der(0xa3, names))
    print_ = bytes.fromhex('3031300d060960864801650304020105000420') + hashlib.sha256(body).digest()
    block = int.from_bytes(b'\0\1' + b'\xff' * (253 - len(print_)) + b'\0' + print_, 'big')
    raw = der(0x30, body, signed, der(3, b'\0', pow(block, d, n).to_bytes(256, 'big')))
    key = der(0x30, *map(number, (0, n, e, d, p, q, d % (p - 1), d % (q - 1), pow(q, -1, p))))
    return raw, pem('CERTIFICATE', raw) + pem('RSA PRIVATE KEY', key)


class NoOther(urllib.request.HTTPRedirectHandler): pass


class Online(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw, text = made('localhost')
        with tempfile.TemporaryDirectory() as folder:
            (file := pathlib.Path(folder) / 'made up.pem').write_text(text)
            cls.server = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER); cls.server.load_cert_chain(file)

    def setUp(self):
        self.said, self.asked, self.ready = [], [], self.serve(self.site)
        self.patch(urllib.request, getproxies=dict); self.patch(online, context=online.Checked)

    def patch(self, where, **what):
        for k, v in what.items(): p = unittest.mock.patch.object(where, k, v); p.start(); self.addCleanup(p.stop)

    def serve(self, talk):
        s = socket.create_server(('127.0.0.1', 0)); self.addCleanup(s.close)
        def run():
            with contextlib.suppress(OSError):
                while True:
                    c = s.accept()[0]; c.settimeout(10)
                    with c, contextlib.suppress(OSError): talk(c)
        threading.Thread(target=run, daemon=True).start()
        return s.getsockname()[1]

    def site(self, c):
        with self.server.wrap_socket(c, server_side=True) as line:
            self.said.append(line.recv(4096))
            line.sendall(b'HTTP/1.1 200 OK\r\nContent-Length: 5\r\nConnection: close\r\n\r\nhello')

    def get(self, says=0):
        """`says`: what Windows is to say about the certificate."""
        def windows(chain, name):
            self.asked.append((chain, name))
            if isinstance(says, Exception): raise says
            return says
        with unittest.mock.patch.object(online, 'windows', windows), online.Opener(NoOther).open(urllib.request.Request(f'https://localhost:{self.ready}/x', headers={'Secret': 'word'}), 10) as r: return r.read()

    def test_a_site_that_windows_accepts(self):
        self.assertEqual(self.get(), b'hello'); self.assertEqual(self.asked, [([self.raw], 'localhost')]); self.assertIn(b'Secret: word', self.said[0])

    def test_nothing_is_said_to_a_site_that_windows_does_not_accept(self):
        for says, words in ((0x800B0109, '0x800b0109'), (-2146762487, '0x800b0109'), (RuntimeError('private words'), 'not checked, RuntimeError'), (None, 'not checked, None')):   # -2146762487: the same number with a sign
            with self.subTest(words), unittest.mock.patch.object(sys, 'stderr', io.StringIO()) as log:
                with self.assertRaises(online.Refused) as e: self.get(says)
                self.assertEqual(str(e.exception), online.UNSURE); self.assertIn('date and the time', online.UNSURE); self.assertIn(words, log.getvalue()); self.assertIn('localhost', log.getvalue()); self.assertNotIn('private', log.getvalue())
        for _ in range(50):
            if len(self.said) == 4: break
            time.sleep(.02)
        self.assertFalse(b''.join(self.said))   # the connection was made, and closed without a word
        with self.assertRaises(NotImplementedError): online.Checked().wrap_bio(None, None)

    def test_python_alone_does_not_know_this_certificate_either(self):
        self.patch(online, context=ssl.create_default_context)
        with unittest.mock.patch.object(sys, 'stderr', io.StringIO()) as log, self.assertRaises(online.Refused): self.get()
        self.assertIn('certificate:', log.getvalue()); self.assertEqual(self.asked, [])

    def test_a_proxy_that_comes_and_goes(self):
        came = []
        def proxy(c):
            came.append(c.recv(4096).split(b'\r\n')[0]); c.sendall(answer)
        way, answer = dict(https=f'http://127.0.0.1:{self.serve(proxy)}'), b'HTTP/1.1 407 private words\r\n\r\n'
        self.assertEqual(self.get(), b'hello')
        with unittest.mock.patch.object(urllib.request, 'getproxies', lambda: way), unittest.mock.patch.object(sys, 'stderr', io.StringIO()) as log:   # switched on while the app is open
            with self.assertRaises(online.Refused) as e: self.get()
            self.assertEqual(str(e.exception), online.PROXY); self.assertIn('407', log.getvalue()); self.assertNotIn('private', log.getvalue()); self.assertEqual([c.split(b' ')[:2] for c in came], [[b'CONNECT', b'localhost:%d' % self.ready]])
            answer = b'HTTP/1.1 502 x\r\n\r\n'
            with self.assertRaises(urllib.error.URLError): self.get()   # the way is only gone for now: tried again
        self.assertEqual(self.get(), b'hello')   # and off

    def test_no_connection_stays_no_connection(self):
        with socket.create_server(('127.0.0.1', 0)) as s: self.ready = s.getsockname()[1]
        with self.assertRaises(urllib.error.URLError): self.get()

    def test_the_catalogue_says_it(self):
        self.patch(hub, barred=lambda: False); self.patch(hub.opener, open=unittest.mock.Mock(side_effect=online.Refused(online.UNSURE)))
        with self.assertRaises(hub.HubError) as e: hub.search('a certificate')
        self.assertEqual(str(e.exception), online.UNSURE)

    def test_the_forms_of_windows(self):
        if ctypes.sizeof(ctypes.c_void_p) == 8: self.assertEqual([ctypes.sizeof(c) for c in (online.Wanted, online.Site, online.Policy, online.Verdict)], [32, 24, 16, 24])

    @unittest.skipUnless(sys.platform == 'win32', 'asks Windows')
    def test_what_windows_says(self):
        UNKNOWN = 0x800B0109   # CERT_E_UNTRUSTEDROOT
        self.assertEqual(online.windows([self.raw], 'localhost'), UNKNOWN)
        self.assertEqual(online.windows([self.raw, self.raw], 'localhost'), UNKNOWN)   # sent along is not trusted
        known = [c for c, kind, use in ssl.enum_certificates('ROOT') if kind == 'x509_asn' and use is True]
        said = {online.windows([c], 'localhost') for c in known[:20]}
        self.assertNotIn(0, said); self.assertTrue(said - {UNKNOWN}, said)   # a root of this PC is known, but it is not this site
        with self.assertRaises(OSError): online.windows([b'no certificate'], 'localhost')
        with unittest.mock.patch.object(sys, 'stderr', io.StringIO()) as log, self.assertRaises(online.Refused): online.Opener(NoOther).open(urllib.request.Request(f'https://localhost:{self.ready}/'), 10)
        self.assertIn('0x800b0109', log.getvalue())


if __name__ == '__main__': unittest.main()
