"""A page that sends on to another address (pages.py with the real DENBOX Browser, without a window that shows): where it goes is asked about before that address hears of it. Made-up pages on 127.0.0.1.
build/runtime/bin/python3 -I tests/test_sendson.py"""
import http.server, pathlib, runpy, sys, tempfile, threading, types, unittest
HERE = pathlib.Path(__file__).resolve().parents[1]; B, P = (runpy.run_path(str(HERE / n)) for n in ('browse.py', 'pages.py')); http.server.socket.getfqdn = str
WORDS = '<title>%s</title><p>These are the words of the page called %s, long enough to be read.</p>'


class Site(http.server.BaseHTTPRequestHandler):
    SENDS = {'/old': '/new', '/one': '/two', '/two': '/new', '/round': '/round2', '/round2': '/round', '/bad': '/no', '/one-bad': '/old-bad', '/old-bad': '/no', '/same': '/same?again=1'}
    def do_GET(self):
        self.server.got.append(self.path); to = self.SENDS.get(self.path)
        text = {'/script': '<script>location.replace("/no")</script>', '/later': WORDS % (('Later',) * 2) + '<script>setTimeout(() => { location.href = "/no" }, 300)</script>', '/fine': '<script>location.replace("/new")</script>', '/part': WORDS % (('Part',) * 2) + '<script>location.hash = "x"</script>'}.get(self.path) or WORDS % ((self.path[1:],) * 2)
        self.send_response(302 if to else 200); to and self.send_header('Location', to); self.send_header('Content-Type', 'text/html'); self.send_header('Content-Length', str(len(text))); self.end_headers(); self.wfile.write(text.encode())
    def log_message(self, *a): pass


class SendsOn(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.site = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Site); cls.site.daemon_threads = True; cls.site.got = []; threading.Thread(target=cls.site.serve_forever, daemon=True).start(); cls.at = 'http://127.0.0.1:%d' % cls.site.server_port
        cls.room = tempfile.TemporaryDirectory(prefix='so'); web = types.SimpleNamespace(clean=str, public=str, services=[]); cls.pages = P['Pages'](web, lambda: B['Window'](lambda e: None, test=cls.room.name, quiet=True), B, threading.Event(), local=True)
    @classmethod
    def tearDownClass(cls): cls.pages.close(); cls.site.shutdown(); cls.room.cleanup()
    def read(self, path):
        self.site.got.clear(); self.asked = []
        def may(to):
            if '#' not in to: self.asked.append(to[len(self.at):])   # another place in the same page is no other address
            if to.endswith('/no'): raise P['Refused']('You said no to that address.')
        return self.pages.read(self.at + path, may=may)
    def got(self): return [p for p in self.site.got if p != '/favicon.ico']
    def test_where_it_was_declined_nothing_is_opened(self):
        for path in ('/bad', '/one-bad', '/script', '/later'):
            with self.subTest(path=path):
                with self.assertRaises(P['Refused']) as e: self.read(path)
                self.assertIn('said no', str(e.exception)); self.assertNotIn('/no', self.got()); self.assertEqual(self.asked[-1], '/no')
    def test_the_rest_goes_on(self):
        for path, asked in (('/old', ['/new']), ('/one', ['/two', '/new']), ('/fine', ['/new']), ('/new', []), ('/part', []), ('/same', ['/same?again=1'])):
            with self.subTest(path=path): v = self.read(path); self.assertIn('words of the page', v['text']); self.assertEqual([a for n, a in enumerate(self.asked) if a not in self.asked[:n]], asked); self.assertEqual(len(self.got()), len(asked) + 1, self.got())
    def test_no_end(self):
        with self.assertRaises(P['Refused']) as e: self.read('/round')
        self.assertIn('again and again', str(e.exception)); self.assertLess(len(self.got()), 12)


if __name__ == '__main__': unittest.main()
