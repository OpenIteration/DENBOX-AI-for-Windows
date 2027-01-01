"""Whole conversations through the service, with made-up shops, scores and news and the real window for pages (tests/talks.py). On Windows what was said is kept in out/evidence, and docs/examples/ has it from there."""
import json, os, pathlib, shutil, sys, unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'tests'))
import test_mac, test_mac_pages


class Talks(test_mac.Home):
    window = test_mac_pages.Pages.window

    def talk(self, what, name):
        shutil.copy(ROOT / 'tests' / 'talks.py', self.home / 'tests'); at = ROOT / 'out' / 'evidence' if sys.platform == 'win32' else self.home; at.mkdir(parents=True, exist_ok=True); f = at / name; f.unlink(missing_ok=True)
        self.assertIn('TALKS PASS', self.window('talks', what, str(f))); text = f.read_text('utf-8')
        for word in ('Traceback', 'Juniper', '94499', str(pathlib.Path.home())): self.assertNotIn(word, text)
        return text

    def test_an_order_from_one_message(self): self.assertGreater(self.talk('order', 'order-from-a-message.md').count('**DENBOX asks:** Check this order'), 2)
    def test_scores_and_news(self): self.assertEqual(self.talk('scores', 'scores-and-news.md').count('**You:**'), 8)


if __name__ == '__main__': unittest.main()
