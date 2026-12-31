"""The rules of a site for programs (robots.py) by RFC 9309, against made-up ones. No web."""
import pathlib, runpy, sys, unittest
HERE = pathlib.Path(__file__).resolve().parents[1]; sys.dont_write_bytecode = True
R = runpy.run_path(str(HERE / 'robots.py')); OUT = lambda *a, **k: [(2, 1, 6, '', ('8.8.8.8', 443))]
says = lambda text, path, agent='DENBOX-AI': R['allowed'](R['groups'](text), 'https://a.example' + path, agent)


class Rules(unittest.TestCase):
    def table(self, text, yes=(), no=()):
        for p in yes: self.assertTrue(says(text, p), (text, p))
        for p in no: self.assertFalse(says(text, p), (text, p))

    def test_groups(self):
        t = 'User-agent: *\nDisallow: /all/\n\nUser-Agent: Denbox-AI/2.0 (x)\nDisallow: /own/\n\nuser-agent: other\nuser-agent: DENBOX-AI\nDisallow: /both/ # why\n'
        self.table(t, ['/all/x', '/x'], ['/own/x', '/both/x'])   # the own groups count together, and then not the one for all
        self.assertFalse(says(t, '/all/x', 'Someone')); self.assertTrue(says(t, '/own/x', 'other')); self.assertFalse(says(t, '/both/', 'OTHER'))
        self.table('User-agent: DENBOX\nDisallow: /\n', ['/x']); self.table('User-agent: DENBOX-AI-images\nDisallow: /', ['/x']); self.table('Disallow: /\nUser-agent: *\nAllow: /a', ['/x'])   # rules before the first group belong to nobody
        self.table('User-agent: a\nUser-agent: *\nCrawl-delay: 5\nSitemap: https://a.example/s.xml\nDisallow: /x', ['/'], ['/x']); self.table('User-agent: *\nDisallow:\n\nUser-agent: b\nDisallow: /', ['/x'])
        self.table('\ufeffUser-agent: *\r\nDisallow: /x\r\n', ['/'], ['/x']); self.table('User-agent: *\rDisallow: /x\r', ['/'], ['/x']); self.table('User-agent : *\n  disallow : x', ['/'], ['/x'])

    def test_longest_rule(self):
        self.table('User-agent: *\nAllow: /shop/open/\nDisallow: /shop/\n', ['/shop', '/shop/open/1', '/SHOP/1'], ['/shop/', '/shop/open'])
        self.table('User-agent: *\nDisallow: /page\nAllow: /page', ['/page']); self.table('User-agent: *\nDisallow: /\nAllow: /$', ['/'], ['/x', '/?a']); self.table('User-agent: *\nAllow: /p\nDisallow: /*.php', [], ['/p.php'])

    def test_signs(self):
        self.table('User-agent: *\nDisallow: /*.pdf$', ['/a.pdf?x', '/a.pdfs', '/pdf'], ['/a.pdf', '/b/c.pdf']); self.table('User-agent: *\nDisallow: /search?*q=', ['/search', '/search?a=1'], ['/search?q=1', '/search?a=1&q=1'])
        self.table('User-agent: *\nDisallow: /a*b*c', ['/ab', '/acb', '/xabc'], ['/abc', '/a1b2c3']); self.table('User-agent: *\nDisallow: /x$y', ['/x'], ['/x$y']); self.table('User-agent: *\nDisallow: /ab*b$', ['/ab'], ['/abb'])
        self.table('User-agent: *\nDisallow: *', [], ['/', '/x']); self.table('User-agent: *\nDisallow: /', ['/robots.txt'], ['/', '/robots.txt?x', ''])

    def test_letters(self):
        self.table('User-agent: *\nDisallow: /caf\u00e9', ['/cafe'], ['/caf%C3%A9', '/caf%c3%a9/x', '/caf\u00e9']); self.table('User-agent: *\nDisallow: /%7Ejoe', [], ['/~joe', '/%7ejoe']); self.table('User-agent: *\nDisallow: /a%2Fb', ['/a/b'], ['/a%2fb'])

    def test_slow_rules(self):
        import time
        t = time.monotonic(); says('User-agent: *\nDisallow: /' + 'a*' * 3000 + 'b$', '/' + 'a' * 2000); self.assertLess(time.monotonic() - t, 1)
        for junk in ('', '<html><body>Not found</body></html>', '\x00\xff', ':' * 5000, 'User-agent:\nDisallow: /'): self.table(junk, ['/x'])


class Asking(unittest.TestCase):
    def site(self, answers, resolve=OUT):
        self.asked, self.now = [], 0
        def fetch(url, host, ip):
            self.asked.append(url); a = answers(url) if callable(answers) else answers
            if isinstance(a, Exception): raise a
            code, headers, body = a; return code, headers, body.encode() if isinstance(body, str) else body
        return R['Robots'](fetch, resolve, lambda: self.now)

    def test_codes(self):
        for code, yes in ((404, True), (410, True), (400, True), (401, False), (403, False), (429, False), (500, False), (503, False), (304, False)): self.assertEqual(self.site((code, {}, 'User-agent: *\nDisallow: /')).may('https://a.example/x'), yes, code)
        self.assertFalse(self.site(R['PAGE']['Refused']('not reachable')).may('https://a.example/x'))

    def test_once_a_day(self):
        r = self.site((200, {}, 'User-agent: *\nDisallow: /no'))
        for _ in range(5): self.assertTrue(r.may('https://a.example/x')); self.assertFalse(r.may('https://a.example/no'))
        self.assertEqual(self.asked, ['https://a.example/robots.txt']); self.assertTrue(r.may('https://b.example/x')); self.assertEqual(len(self.asked), 2)   # each site has its own
        self.now = 86401; r.may('https://a.example/x'); self.assertEqual(len(self.asked), 3)

    def test_no_answer_is_asked_again_soon(self):
        a = [(500, {}, '')]; r = self.site(lambda u: a[0]); self.assertFalse(r.may('https://a.example/x')); a[0] = (404, {}, ''); self.assertFalse(r.may('https://a.example/x')); self.now = 601; self.assertTrue(r.may('https://a.example/x'))

    def test_a_connection_that_was_gone(self):
        gone = [R['PAGE']['Refused']('The site could not be reached.')]; r = self.site(lambda u: gone[0])
        for words in ('The site could not be reached.', 'The site took too long to answer.', 'There is no internet connection.', 'The address could not be found.'):   # not a word of the site: no rule, and not remembered
            gone[0] = R['PAGE']['Refused'](words)
            with self.assertRaises(R['PAGE']['Refused']) as e: r.may('https://a.example/x')
            self.assertEqual(str(e.exception), words)
        gone[0] = (404, {}, ''); self.now = 5; self.assertTrue(r.may('https://a.example/x'))
        gone[0] = R['PAGE']['Refused']('The site could not be reached.'); before = len(self.asked)
        with self.assertRaises(R['PAGE']['Refused']): r.welcome('https://b.example/x')
        self.assertEqual(len(self.asked), before + 1)

    def test_sent_on(self):
        go = {'https://a.example/robots.txt': (301, {'location': 'https://www.b.example/r'}, ''), 'https://www.b.example/r': (200, {}, 'User-agent: *\nDisallow: /no')}
        r = self.site(lambda u: go[u]); self.assertFalse(r.may('https://a.example/no')); self.assertTrue(r.may('https://a.example/x'))
        r = self.site((302, {'location': '/robots.txt'}, '')); self.assertTrue(r.may('https://a.example/x')); self.assertEqual(len(self.asked), 6)   # five times at most
        for bad in ('http://a.example/robots.txt', 'https://localhost/robots.txt', 'https://10.0.0.1/robots.txt', 'file:///etc/passwd', 'https://x:y@a.example/'): self.assertFalse(self.site(lambda u: (302, {'location': bad}, '')).may('https://a.example/x'), bad); self.assertEqual(len(self.asked), 1)

    def test_only_the_web(self):
        r = self.site((404, {}, ''))
        for a in ('http://a.example/', 'https://localhost/', 'https://192.168.1.1/', 'javascript:alert(1)', 'https://a.example:8443/', ''): self.assertFalse(r.may(a), a)
        self.assertEqual(self.asked, []); self.assertFalse(self.site((404, {}, ''), lambda *a, **k: [(2, 1, 6, '', ('192.168.1.9', 443))]).may('https://a.example/')); self.assertEqual(self.asked, [])

    def test_long_file(self):
        r = self.site((200, {}, b'#' * R['MOST'] + b'\nUser-agent: *\nDisallow: /')); self.assertTrue(r.may('https://a.example/x'))

    def test_welcome(self):
        r = self.site((200, {}, 'User-agent: Claude-User\nDisallow: /\n\nUser-agent: *\nAllow: /')); self.assertTrue(r.may('https://a.example/x')); self.assertFalse(r.welcome('https://a.example/x'))
        self.assertTrue(self.site((200, {}, 'User-agent: GPTBot\nDisallow: /\n')).welcome('https://a.example/x')); self.assertFalse(self.site((200, {}, 'User-agent: DENBOX-AI\nDisallow: /\n')).welcome('https://a.example/x'))


if __name__ == '__main__': unittest.main()
