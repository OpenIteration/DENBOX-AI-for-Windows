"""service/pick.py: which model for which PC. The larger models are made up here; what the app may choose is only backends.MODELS."""
import json, pathlib, sys, unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'service'))
import backends, download, memory, pick

GB = 1 << 30
MODELS = [dict(say=n, size=int(size * GB), each=each) for n, size, each in (('large', 4.7, 147456), ('tiny', .6, 114688), ('middle', 2.3, 147456), ('small', 1.7, 114688))]


def pc(total=16, free=None, cores=8, avx2=True, disk=100, graphics=()):
    return dict(total=total and int(total * GB), free=None if total is None and free is None else int((total * .6 if free is None else free) * GB), cores=cores, avx2=avx2, disk=None if disk is None else int(disk * GB), graphics=list(graphics))


class Pick(unittest.TestCase):
    def test_table(self):
        for name, one, wanted, doubt in (
                ('4 GB', pc(3.9), 'tiny', ''), ('8 GB', pc(7.8), 'small', ''), ('16 GB', pc(15.8), 'middle', ''), ('32 GB', pc(31.8), 'large', ''),
                ('32 GB, full of other programs', pc(31.8, 3), 'small', ''), ('8 GB, hardly any free', pc(7.8, .5), 'tiny', 'close other programs'), ('1 GB', pc(1, 1), 'tiny', 'more memory than this PC has'),
                ('32 GB, 9 GB of disk', pc(31.8, disk=9), 'middle', ''), ('32 GB, 3 GB of disk', pc(31.8, disk=3), 'tiny', ''), ('32 GB, no disk free for the 6 GB that stay', pc(31.8, disk=6.5), 'tiny', ''), ('32 GB, 1 GB of disk', pc(31.8, disk=1), 'tiny', 'does not fit on the disk'),
                ('32 GB, no AVX2', pc(31.8, avx2=False), 'tiny', ''), ('32 GB, 4 cores', pc(31.8, cores=4), 'middle', ''), ('32 GB, 2 cores', pc(31.8, cores=2), 'tiny', ''),
                ('unknown memory', pc(None), 'tiny', ''), ('unknown processor', pc(31.8, cores=None), 'tiny', ''), ('unknown AVX2', pc(31.8, avx2=None), 'tiny', ''), ('unknown disk', pc(31.8, disk=None), 'tiny', '')):
            with self.subTest(name):
                m, said = pick.best(MODELS, one); self.assertEqual(m['say'], wanted); self.assertIn(doubt, said); self.assertEqual(bool(said), bool(doubt))
                self.assertEqual(pick.best(MODELS, one | dict(graphics=[('A card', 24 * GB)])), (m, said))   # a graphics card changes nothing

    def test_the_models_of_this_version(self):
        """What PCs get, with the memory that Windows usually shows for them. A model takes a third of the memory at most, and only what is free now."""
        small, middle, large = backends.MODELS
        for total, free, wanted in ((3.9, 1.5, small), (7.8, 4, middle), (7.8, 2.5, middle), (7.8, 2.4, small), (7.4, 4, small), (9.7, 6, middle), (11.8, 7, large), (11.8, 3.2, middle), (15.8, 9, large), (15.8, 3.2, middle), (31.8, 20, large), (31.8, 3.2, middle)):
            with self.subTest(total=total, free=free): self.assertIs(pick.best(backends.MODELS, pc(total, free))[0], wanted)
        self.assertEqual([round(pick.need(m) / GB, 1) for m in backends.MODELS], [1.3, 2.5, 3.3])

    def test_what_is_here_counts(self):
        one = pc(3.9, disk=2.3); self.assertIn('0.3 GB more', pick.best(MODELS, one)[1]); self.assertEqual(pick.best(MODELS, one, int(.4 * GB))[1], '')

    def test_readings(self):
        seen = dict(processor=dict(cores=8, features=['AVX', 'AVX2']), memory=dict(total=16 * GB, free=9 * GB, commit_free=7 * GB), disk=dict(total=9, free=50 * GB), graphics=[dict(name='A card', dedicated=8 * GB)])
        v = pick.readings(seen); self.assertEqual((v['total'], v['free'], v['cores'], v['avx2'], v['disk'], v['graphics']), (16 * GB, 7 * GB, 8, True, 50 * GB, [('A card', 8 * GB)]))
        self.assertEqual(pick.told(v), '16 GB of memory, 7.0 GB free now, 8 processor cores, A card with 8.0 GB (not used by this version)')
        nothing = pick.readings(dict(processor=dict(cores=None, features=None), memory=None, disk=None, graphics=None)); self.assertEqual({v for k, v in nothing.items() if k != 'graphics'}, {None})
        self.assertEqual(pick.because(v), 'chosen for 16 GB of memory, 8 processor cores and 50 GB of free storage'); self.assertIn('could not be read', pick.because(nothing))
        self.assertEqual(pick.told(nothing), 'memory unknown, processor unknown'); self.assertEqual(pick.best(MODELS, nothing), (MODELS[1], ''))

    def test_only_what_has_passed(self):
        """A model gets into the list of the app only by hand, after its run on Windows, and as the very file that was tried there."""
        self.assertEqual([m['name'] for m in backends.MODELS], ['Qwen3-0.6B-Q8_0', 'Qwen3-1.7B-Q8_0', 'Qwen3-4B-Q4_K_M'])
        words = (ROOT / 'words.json').read_text('utf-8')
        for m in backends.MODELS: self.assertIn(f"{m['say']} ({m['name']}.gguf)", words)
        plan = json.loads((ROOT / 'engines/engines.json').read_text('utf-8')); tried = {d['name']: d for d in plan['downloads'] + plan['candidates']}
        for m in backends.MODELS:
            d = tried[m['name']]; self.assertEqual((d['version'], d['size'], d['sha256'], d['licence']), (m['commit'], m['size'], m['sha256'], m['licence'].replace(' ', '-')))
            self.assertEqual(d['url'], f"https://huggingface.co/{m['repo']}/resolve/{m['commit']}/{m['name']}.gguf")


if __name__ == '__main__': unittest.main()
