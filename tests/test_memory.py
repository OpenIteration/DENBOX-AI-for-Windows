"""service/memory.py: the estimate against what was measured on Windows, and what it suggests on PCs with little memory."""
import json, pathlib, struct, unittest, unittest.mock

import test_backends
import backends, denbox_service, hardware, memory

ROOT = pathlib.Path(__file__).resolve().parent.parent
MB, GB = 1 << 20, 1 << 30
EACH = 4 * 28 * 8 * 128
SMALL = dict(weights=639446688, each=EACH, most=40960)   # Qwen3-0.6B-Q8_0
FOUR = dict(weights=2497280256, each=4 * 36 * 8 * 128, most=40960)   # Qwen3-4B-Q4_K_M
LARGE = dict(weights=4_600 * MB, each=131072, most=131072)   # as a model with 8 billion numbers, in 4 bits
text = lambda x: struct.pack('<Q', len(x)) + x.encode()


def head(**numbers):
    """The head of a GGUF file without any weights."""
    meta = {'general.architecture': 'qwen3'} | {'qwen3.' + k.replace('__', '.'): v for k, v in numbers.items()}
    return b'GGUF' + struct.pack('<IQQ', 3, 0, len(meta)) + b''.join(text(k) + (struct.pack('<I', 8) + text(v) if isinstance(v, str) else struct.pack('<II', 4, v)) for k, v in meta.items()) + b'\0' * 64


SAYS = head(block_count=28, embedding_length=1024, attention__head_count=16, attention__head_count_kv=8, attention__key_length=128, context_length=40960)


class Memory(unittest.TestCase):
    setUp, like_windows, patch, folder = (getattr(test_backends.Backends, n) for n in ('setUp', 'like_windows', 'patch', 'folder'))   # a folder with a stand-in for Windows
    known = SMALL | dict(name='Qwen3-0.6B-Q8_0', size=SMALL['weights'])

    def pc(self, free, total=8 * GB, commit=None):
        p = unittest.mock.patch.object(hardware, 'memory', lambda: dict(total=total, free=free, commit_free=free if commit is None else commit)); p.start(); self.addCleanup(p.stop)

    def test_against_the_measurements(self):
        """Most memory in use in the runs 51443359568, 51457460510 and 51459485107, with a context of 4096."""
        f = memory.fit(SMALL, 4096, 8 * GB)
        for measured in (1137, 1138, 1162, 1163): self.assertTrue(f['low'] <= measured * MB <= f['high'], (measured, f))
        self.assertLess(f['high'], 1.25 * 1163 * MB)   # careful, but not far off
        self.assertLessEqual(memory.need(SMALL, 4096), f['high'] + 1); self.assertGreaterEqual(memory.need(SMALL, 4096), f['high'] - 1)

        middle = dict(weights=1834426016, each=EACH, most=40960)   # Qwen3 1.7B in run 51505977920, with 4096 and 2048 tokens
        four = 3465 - 304.29 - 46.76   # Qwen3 4B in run 51510571123, read and not mapped, less what only the part for AMX adds (docs/ENGINES.md)
        for m, context, measured in ((middle, 4096, 2327), (middle, 2048, 2102), (FOUR, 4096, four)):
            f = memory.fit(m, context, 8 * GB); self.assertTrue(f['low'] <= measured * MB <= f['high'], (measured, f)); self.assertLess(f['high'], 1.25 * measured * MB)
            self.assertAlmostEqual(memory.need(m, context), f['high'], delta=1)

    def test_what_the_part_for_amx_adds(self):
        """Why the app has no part for processors with AMX: the engine's own figures of run 51510571123 for Qwen3 4B, to the hundredth. The table of the words, 2560 x 151936 in Q6_K, is there a
        second time as the last matrix, and every matrix in Q4_K gets 4 bytes more for 144 (get_row_size in ggml-cpu/amx/mmq.cpp)."""
        words, four_bits, file = 2560 * 151936 // 256 * 210, 1765048320, 2375.91
        self.assertAlmostEqual(2421.92 + 305.03, file + (words + four_bits / 144 * 4) / MB, delta=.02)

    def test_the_head_of_the_file_says_it(self):
        d = self.folder('Models 模型', m__gguf=SAYS)
        self.assertEqual(memory.look(str(d / 'm.gguf')), dict(weights=len(SAYS), each=EACH, most=40960))
        d = self.folder('parts')
        for n in (1, 2, 3): (d / f'big-0000{n}-of-00003.gguf').write_bytes(SAYS if n == 1 else b'x' * 100)
        self.assertEqual(memory.look(str(d / 'big-00001-of-00003.gguf')), dict(weights=len(SAYS) + 200, each=EACH, most=40960))
        for raw in (head(block_count=28), b'GGUF', b'', b'GGUF' + b'\xff' * 40):
            (d / 'odd.gguf').write_bytes(raw); self.assertEqual(memory.look(str(d / 'odd.gguf'))['each'], None)

    def test_what_a_small_pc_is_told(self):
        for free, context in ((8 * GB, 4096), (1400 * MB, 4096), (1300 * MB, 3584), (1200 * MB, 2560), (1130 * MB, 2048), (1100 * MB, 0), (0, 0)):
            with self.subTest(free=free // MB):
                self.pc(free); got, said = memory.plan(SMALL)
                self.assertEqual((got, bool(said)), (context, context < 4096)); self.assertTrue(not got or memory.need(SMALL, got) <= free)
        self.pc(1200 * MB); self.assertIn('about 1,700 words instead of 2,700', memory.plan(SMALL)[1]); self.assertIn('stays complete', memory.plan(SMALL)[1])
        self.pc(500 * MB)
        with unittest.mock.patch.object(backends, 'MODELS', [self.known]): self.assertIn('Close other programs', memory.plan(SMALL)[1]); self.assertNotIn('smaller model', memory.plan(SMALL)[1])   # it is the smallest there is

    def test_a_smaller_model_is_suggested_only_if_it_fits(self):
        with unittest.mock.patch.object(backends, 'MODELS', [self.known]):
            self.pc(3 * GB); got, said = memory.plan(LARGE); self.assertEqual(got, 0); self.assertIn('Close other programs and try again. Or choose a smaller model: Qwen3-0.6B-Q8_0 needs about 1.1 GB.', said)
            self.pc(3 * GB, total=4 * GB); self.assertIn('this PC has 4.0 GB in all', memory.plan(LARGE)[1])
            self.pc(500 * MB); self.assertNotIn('smaller', memory.plan(LARGE)[1])

    def test_what_windows_or_the_file_does_not_say(self):
        with unittest.mock.patch.object(hardware, 'memory', side_effect=OSError): self.assertEqual(memory.plan(LARGE), (4096, ''))
        self.pc(8 * GB, commit=GB); self.assertEqual(memory.free()[0], GB); self.assertEqual(memory.plan(LARGE)[0], 0)   # no page file: free, but not to be had
        self.pc(8 * GB); self.assertEqual(memory.plan(dict(weights=GB, each=None, most=2048)), (2048, ''))
        f = memory.fit(dict(weights=GB, each=None, most=None), 8192, 8 * GB); self.assertEqual((f['high'], f['verdict'], f['parts'][2]['source'], f['context']), (None, 'unknown', 'unknown', 4096))
        self.assertEqual([memory.fit(SMALL, 4096, r)['verdict'] for r in (None, 8 * GB, 1200 * MB, GB)], ['unknown', 'fits', 'tight', 'over'])

    def test_what_the_page_gets(self):
        d = self.folder('m', a__gguf=test_backends.GGUF)
        service = denbox_service.Service(ROOT / 'upstream/store.py'); self.addCleanup(service.close)
        ask = lambda: service.models(dict(action='models', op='fit', context=8192, id=4))[0]['dev']['ok']
        self.pc(3 * GB)
        self.assertEqual((ask()['fits'], ask()['room']), ({}, 3 * GB))
        with unittest.mock.patch.object(hardware, 'memory', side_effect=OSError): self.assertIn('does not say', service.models(dict(action='models', op='fit', id=4))[0]['dev']['error'])
        backends.choose(str(d)); v = ask()
        self.assertEqual(list(v['fits']), [backends.listing()['active']['key']]); self.assertEqual({p['name'] for f in v['fits'].values() for p in f['parts']}, {'model', 'work', 'talk'})
        self.assertNotIn(str(self.home), json.dumps(v, ensure_ascii=False)); self.assertEqual(service.act(dict(action='models', op='fit', id=5))[0]['dev']['id'], 5)


if __name__ == '__main__': unittest.main()
