"""service/hub.py: finding GGUF models, with made-up answers in the form of huggingface.co. No test goes online."""
import io, json, pathlib, sys, threading, time, unittest, unittest.mock, urllib.error, urllib.parse

import test_backends
import backends, denbox_service, hardware, health, hub

ROOT, GB = pathlib.Path(__file__).resolve().parent.parent, 1 << 30
REV = 'ab' * 20
sha = lambda n: f'{n:064x}'
file = lambda name, size=GB, n=1: dict(rfilename=name, size=size, blobId='x', lfs=dict(sha256=sha(n), size=size))
MANY = dict(id='Some-One/Big-7B-GGUF', sha=REV, gated=False, tags=['gguf', 'license:apache-2.0'], cardData=dict(license='apache-2.0', base_model='Some-One/Big-7B'), gguf=dict(architecture='llama', context_length=131072, total=7 * 10 ** 9),
            siblings=[file('README.md', 9), file('Big-7B-Q8_0.gguf', 7 * GB, 1), file('Big-7B-Q4_K_M.gguf', 4 * GB, 2), file('Big-7B-UD-Q4_K_M.gguf', 4 * GB + 5, 3), file('Big-7B.imatrix.gguf', 5), file('mmproj-F16.gguf', 5),
                      file('BF16/Big-7B-BF16-00002-of-00002.gguf', 6 * GB, 5), file('BF16/Big-7B-BF16-00001-of-00002.gguf', 8 * GB, 4), file('half/Big-7B-F32-00001-of-00003.gguf', GB, 6), file('../evil-Q2_K.gguf'), file('.hidden-Q2_K.gguf')])
LISTED = dict(id=MANY['id'], sha=REV, pipeline_tag='text-generation', downloads=5, likes=2, gated=False, tags=['license:apache-2.0'], lastModified='2026-12-01T10:00:00.000Z', gguf=MANY['gguf'], siblings=[dict(rfilename=f['rfilename']) for f in MANY['siblings']])


class Reply(io.BytesIO):
    def __init__(self, v, link=''): super().__init__(v if isinstance(v, bytes) else json.dumps(v).encode()); self.headers = dict(Link=link)


class Hub(unittest.TestCase):
    setUp0, like_windows, patch, folder = (getattr(test_backends.Backends, n) for n in ('setUp', 'like_windows', 'patch', 'folder'))

    def setUp(self):
        self.setUp0()
        hub.kept.clear(); hub.cursors.clear()
        self.asked, self.reply = [], lambda url: Reply([])
        def opened(request, timeout):
            self.assertEqual({k.lower() for k, _ in request.header_items()}, {'user-agent'}); self.assertTrue(timeout)
            self.asked.append(urllib.parse.urlsplit(request.full_url))
            r = self.reply(self.asked[-1])
            if isinstance(r, Exception): raise r
            return r
        self.patch(hub.opener, open=opened); self.patch(hub, barred=lambda: False)
        self.pc(64 * GB)

    def pc(self, free, total=64 * GB): self.patch(hardware, memory=lambda: dict(total=total, free=free, commit_free=free))
    def query(self, n=-1): return urllib.parse.parse_qs(self.asked[n].query)

    def test_each_variant_is_a_choice_of_its_own(self):
        self.reply = lambda url: Reply(MANY)
        d = hub.details(MANY['id'], free=100 * GB)
        self.assertEqual((self.asked[0].scheme, self.asked[0].netloc, self.asked[0].path), ('https', 'huggingface.co', '/api/models/Some-One/Big-7B-GGUF/revision/main'))
        self.assertEqual((d['commit'], d['publisher'], d['license'], d['made_from'], d['context']), (REV, 'Some-One', 'apache-2.0', ['Some-One/Big-7B'], 131072))
        got = {v['id']: v for v in d['variants']}
        self.assertEqual([(v['label'], v['parts'], v['size']) for v in d['variants']], [('Q4_K_M', 1, 4 * GB), ('UD-Q4_K_M', 1, 4 * GB + 5), ('Q8_0', 1, 7 * GB), ('BF16', 2, 14 * GB), ('F32', 3, None)])
        self.assertEqual(len(got), 5); self.assertIn('2 of them are not in the repository', got['half/Big-7B-F32-00001-of-00003.gguf']['reasons'][0])
        self.assertEqual({v['status'] for v in d['variants']}, {'unknown', 'incompatible'}); self.assertIn('cannot open it. It can open only', got['Big-7B-Q8_0.gguf']['reasons'][0])   # the rule of the one model
        with self.assertRaisesRegex(hub.HubError, 'can open only'): hub.pick(d, 'Big-7B-Q8_0.gguf')
        for v in d['variants']: v['status'] = 'supported'   # as without that rule
        self.assertEqual(hub.pick(d, 'Big-7B-Q4_K_M.gguf'), [dict(name='Big-7B-Q4_K_M.gguf', size=4 * GB, sha256=sha(2))])
        self.assertEqual([f['name'][-19:] for f in hub.pick(d, 'BF16/Big-7B-BF16-00001-of-00002.gguf')], ['-00001-of-00002.gguf'[-19:], '-00002-of-00002.gguf'[-19:]])
        with self.assertRaisesRegex(hub.HubError, 'not in this revision'): hub.pick(d, 'Q4_K_M')

    def test_the_switch_of_the_checks(self):
        self.patch(hub, barred=lambda: True)
        with self.assertRaisesRegex(hub.HubError, 'switched off'): hub.search('x')
        self.assertEqual(self.asked, [])

    def test_the_checked_model_is_known_by_its_hash(self):
        self.patch(backends, MODELS=[backends.MODELS[0] | dict(sha256=sha(1))])
        self.reply = lambda url: Reply(MANY | dict(siblings=[file('a-Q8_0.gguf', GB, 1), file('b-Q8_0.gguf', GB, 2), file('c.gguf', GB) | dict(lfs=None), file('d.gguf') | dict(size=None)]))
        got = {v['label']: v for v in hub.details(MANY['id'])['variants']}
        self.assertEqual({k: v['status'] for k, v in got.items()}, {'a-Q8_0': 'supported', 'b-Q8_0': 'unknown', 'c': 'unknown', 'd': 'unknown'})
        self.assertIn('No checksum', got['c']['reasons'][0]); self.assertIn('size is not published', got['d']['reasons'][0])

    def test_what_cannot_run(self):
        self.pc(3 * GB, total=6 * GB)
        self.reply = lambda url: Reply(MANY); got = hub.details(MANY['id'], free=5 * GB)['variants']
        self.assertEqual([v['fits'] for v in got], ['unknown', 'unknown', 'over', 'over', 'unknown']); self.assertIn('more memory than this PC has', ' '.join(got[2]['reasons']))
        self.assertEqual(got[0]['storage'], dict(required=6 * GB, shortfall=GB))
        for change, words in ((dict(gated='auto'), 'access approval'), (dict(gguf=dict(architecture='nothing-known')), 'does not support this kind'), (dict(gguf=dict(architecture='bert')), 'does not answer messages'), (dict(gguf=None), 'does not say what kind')):
            hub.kept.clear(); self.reply = lambda url: Reply(MANY | change)
            for v in hub.details(MANY['id'])['variants']: self.assertNotEqual(v['status'], 'supported'); self.assertIn(words, ' '.join(v['reasons']))
        hub.kept.clear(); self.reply = lambda url: Reply(MANY | dict(siblings=[file('model.safetensors')])); d = hub.details(MANY['id'])
        self.assertEqual(d['variants'], []); self.assertIn('no GGUF model', d['reasons'][0])

    def test_one_exact_revision(self):
        self.reply = lambda url: Reply(MANY)
        self.assertEqual(hub.details(MANY['id'], revision=REV)['commit'], REV); self.assertTrue(self.asked[-1].path.endswith('/revision/' + REV))
        with self.assertRaisesRegex(hub.HubError, 'another revision'): hub.details(MANY['id'], revision='cd' * 20)
        n = len(self.asked)
        for repo in ('../x', 'a/b/c', 'a', '', None, 5, 'a/b?x=1', 'https://example.com/x', 'a/b\n'):
            with self.subTest(repo), self.assertRaisesRegex(hub.HubError, 'not the name'): hub.details(repo)
        self.assertEqual(len(self.asked), n)

    def test_the_search(self):
        other = [LISTED | dict(id='x/speech', pipeline_tag='text-to-speech'), LISTED | dict(id='x/find', gguf=dict(architecture='bert')), LISTED | dict(id='../../x'), None, 5, LISTED | dict(id='x/odd', gguf=7, siblings='a', tags=None, sha=8, downloads='many')]
        self.reply = lambda url: Reply([LISTED] + other); r = hub.search('  big   model ', 'text-generation', 'likes')
        q = self.query(); self.assertEqual((q['search'], q['filter'], q['sort'], q['pipeline_tag']), (['big model'], ['gguf'], ['likes'], ['text-generation']))
        self.assertEqual([x['repo'] for x in r['rows']], [MANY['id'], 'x/odd'])
        one, odd = r['rows']
        self.assertEqual((one['license'], one['commit'], one['fits'], one['blocked'], one['gated']), ('apache-2.0', REV, 'within', '', False))
        self.assertTrue(4 * GB > one['weightBytes'] > 3.5 * GB)   # Q4_K_M, the smallest whose compression is known
        self.assertEqual((odd['license'], odd['commit'], odd['downloads'], odd['weightBytes'], odd['fits']), (None, None, None, None, 'unknown'))
        hub.search('big model', 'text-generation', 'likes'); self.assertEqual(len(self.asked), 1)   # used again for some minutes
        hub.search('x', ['odd'], dict(a=1), 'x'); self.assertNotIn('pipeline_tag', self.query()); self.assertEqual(self.query()['sort'], ['downloads'])

    def test_pages(self):
        def reply(url):
            n = int(urllib.parse.parse_qs(url.query).get('cursor', ['0'])[0])
            return Reply([LISTED | dict(id=f'x/m{n}-{i}') for i in range(10)], f'<https://elsewhere.example/api/models?cursor={n + 1}&token=x>; rel="next"' if n < 3 else '')
        self.reply = reply
        a, b = hub.search('m'), hub.search('m', page=1)
        self.assertEqual((len(a['rows']), a['more'], len(b['rows']), b['more']), (20, True, 20, False)); self.assertFalse({r['repo'] for r in a['rows']} & {r['repo'] for r in b['rows']})
        self.assertEqual({u.netloc for u in self.asked}, {'huggingface.co'})   # only the mark is taken from their address
        with self.assertRaisesRegex(hub.HubError, 'Search once more'): hub.search('never', page=3)

    def test_what_goes_wrong(self):
        error = lambda code: urllib.error.HTTPError('x', code, 'x', {}, None)
        for r, words in ((error(429), 'limiting requests'), (error(404), 'not found'), (error(503), 'answered 503'), (urllib.error.URLError('x'), 'No connection'), (TimeoutError(), 'No connection'), (Reply(b'<html>sign in'), 'could not be read'),
                         (Reply(b'[' * 200000), 'could not be read'), (Reply(dict(a=1)), 'could not be read'), (Reply(b'\xff\xfe'), 'could not be read')):
            with self.subTest(words), self.assertRaisesRegex(hub.HubError, words): self.reply = lambda url: r; hub.search('x')
        with unittest.mock.patch.object(hub, 'MOST', 10), self.assertRaisesRegex(hub.HubError, 'could not be read'): self.reply = lambda url: Reply([LISTED]); hub.search('x')
        with self.assertRaisesRegex(hub.HubError, 'another address'): hub.Straight().redirect_request(None, None, 302, '', {}, 'https://huggingface.co/other')

    def test_from_the_page(self):
        """Nothing is asked before the catalogue is used, a chat does not wait for an answer, and an error is a sentence."""
        s = denbox_service.Service(ROOT / 'upstream/store.py'); self.addCleanup(s.close)
        came, more = [], threading.Condition()
        def later(what):
            with more: came.append(what()[0]['dev']); more.notify()
        s.later = later
        ask = lambda **x: s.act(dict(action='models', id=len(came) + 1) | x)
        def answered(n):
            with more: self.assertTrue(more.wait_for(lambda: len(came) >= n, 10))
            return came[-1]
        ask(op='list'); rec = ask(op='recommend')[0]['dev']['ok']['recommended']
        self.assertEqual((len(rec), rec[0]['status'], self.asked), (1, 'supported', []))
        self.assertIn('huggingface.co/a/b', ask(op='source', repo='a/b')[0]['dev']['error']); self.assertNotIn('evil', ask(op='source', repo='evil')[0]['dev']['error'])
        go = threading.Event()
        def slow(url): go.wait(10); return Reply([LISTED])
        self.reply = slow
        for n in range(4): self.assertEqual(ask(op='search', text=f'x{n}'), [])
        self.assertIn('has not answered yet', ask(op='search', text='one more')[0]['dev']['error'])
        self.assertTrue(s.act(dict(action='load'))); go.set(); self.assertEqual(len(answered(4)['ok']['rows']), 1)
        self.patch(backends, MODELS=[backends.MODELS[0] | dict(sha256=sha(1))]); self.reply = lambda url: Reply(MANY); ask(op='details', repo=MANY['id'])
        self.assertEqual([v['label'] for v in answered(5)['ok']['variants'] if v['status'] == 'supported'], ['Q8_0'])
        self.reply = lambda url: urllib.error.URLError('x'); ask(op='search', text='offline'); self.assertEqual(answered(6)['error'], hub.OFFLINE)
        with unittest.mock.patch.object(hub, 'search', side_effect=KeyError('x')), unittest.mock.patch.object(sys, 'stderr', io.StringIO()) as log: ask(op='search'); self.assertEqual(answered(7)['error'], hub.UNREAD)
        self.assertTrue(health.KNOWN.fullmatch('service: ' + log.getvalue().strip()))


if __name__ == '__main__': unittest.main()
