"""The tests of the Mac app that read pages of made-up shops, scores and news with the window for pages (see test_mac.py). On Windows that window is the one of the app, unseen, in the test program that
build.ps1 makes; elsewhere DENBOX_TEST_BROWSER names a program as JSON, or they are skipped. The pages are on this PC."""
import json, os, pathlib, sys, unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'tests'))
import test_mac

WINDOW = ROOT / 'out' / 'checks' / 'Checks.exe'


class Pages(test_mac.Home):
    seconds = 700   # the conversations about scores and news open some hundred pages: about 3 minutes on a Mac, twice as long on GitHub's machine

    def window(self, name, *args):
        if sys.platform == 'win32':
            self.assertTrue(WINDOW.is_file(), 'build.ps1 makes this program'); start = [str(WINDOW), '--pages']
        elif not (start := json.loads(os.environ.get('DENBOX_TEST_BROWSER') or 'null')): self.skipTest('no window for pages here')
        return self.run_(name, *args, DENBOX_TEST_BROWSER=json.dumps(start))

    def test_one_thing_to_buy(self): self.assertIn('PASS', self.window('test_deal'))
    def test_words_of_offers(self): self.assertIn('PASS', self.window('test_dealwords'))
    def test_where_a_page_sends_on_to_is_asked_first(self): self.assertRegex(self.window('test_sendson'), r'\nOK')
    def test_scores_and_news_in_a_message(self): self.assertIn('CURRENT PASS', self.window('test_current'))


if __name__ == '__main__': unittest.main()
