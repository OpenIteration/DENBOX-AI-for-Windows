"""The Mac app's own tests of the modules that both apps share: buying, orders, the shared tab, the rules of sites, the search without a key, scores and news. They are in upstream/tests/ byte for byte, and
run here on the copies in service/ with what is different on Windows (tests/site/sitecustomize.py). All shops, pages, prices, people and payments in them are made up and on this PC. Those that open pages are in test_mac_pages.py."""
import os, pathlib, re, shutil, subprocess, sys, tempfile, unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
TESTS = ROOT / 'upstream' / 'tests'
SECONDS = 280
ON_A_SOCKET = ('Greeting.test_files_are_private', 'Greeting.test_other_user')   # rights of a file and a person as numbers; those of the pipe and the folder are in test_tabwin.py and tests/host/Tab.cs
ON_A_MAC = ('Program', 'Joining')   # the Mac's program and its folders of browsers


class Home(unittest.TestCase):
    seconds = SECONDS

    @classmethod
    def setUpClass(cls):
        """A folder that looks like that of the Mac app to them."""
        cls.home = pathlib.Path(tempfile.mkdtemp()); cls.addClassCleanup(shutil.rmtree, cls.home, True)
        for f in (ROOT / 'service').glob('*.py'): shutil.copy(f, cls.home)
        (cls.home / 'tests').mkdir()
        for f in (*TESTS.glob('*.py'), *TESTS.glob('*.json'), *TESTS.glob('*.jsonl')): shutil.copy(f, cls.home / 'tests')
        shutil.copytree(ROOT / 'upstream' / 'extension', cls.home / 'extension')

    def run_(self, name, *args, **env):
        env = {k: v for k, v in os.environ.items() if not k.upper().startswith('PYTHON')} | dict(PYTHONPATH=str(ROOT / 'tests' / 'site'), PYTHONUTF8='1', PYTHONDONTWRITEBYTECODE='1', DENBOX_MAC_TESTS=str(self.home), DENBOX_NO_KEYCHAIN='1') | env
        try: p = subprocess.run([sys.executable, '-B', str(self.home / 'tests' / (name + '.py')), *args], env=env, cwd=self.home, capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=self.seconds)
        except subprocess.TimeoutExpired as e: self.fail('did not end in %d seconds: %s' % (self.seconds, (e.stdout or b'')[-6000:]))
        self.assertEqual(p.returncode, 0, (p.stdout + p.stderr)[-6000:])
        return p.stdout + p.stderr


class Mac(Home):
    def test_pages_of_shops_and_orders(self): self.assertIn('PASS', self.run_('test_shoppages'))
    def test_an_order_from_review_to_end(self): self.assertIn('PASS', self.run_('test_order'))
    def test_paying_at_most_once(self): self.assertIn('PASS', self.run_('test_checkout'))
    def test_rules_of_sites(self): self.assertRegex(self.run_('test_robots'), r'\nOK')
    def test_search_without_a_key(self): self.assertRegex(self.run_('test_searchpage'), r'\nOK')
    def test_scores(self): self.assertRegex(self.run_('test_live'), r'\nOK')
    def test_what_is_asked_before_pages_are_opened(self): self.assertIn('PASS', self.run_('test_leaving'))
    def test_only_what_a_page_says_is_told(self): self.assertRegex(self.run_('test_carried'), r'\nOK')
    def test_offers_as_shops_write_them(self): self.assertIn('PASS', self.run_('test_offers'))
    def test_the_same_thing_only_once(self): self.assertIn('PASS', self.run_('test_onceonly'))
    def test_questions_about_an_order(self): self.assertIn('PASS', self.run_('test_orders'))

    def test_words_of_a_wish(self): self.assertIn('PASS', self.run_('test_wishwords'))
    def test_a_watched_page_is_looked_at_again(self): self.assertIn('PASS', self.run_('test_lookagain'))
    def test_what_a_model_says_that_it_did(self): self.assertIn('PASS', self.run_('test_said'))
    def test_what_became_of_a_step(self): self.assertIn('PASS', self.run_('test_ledger')); self.assertIn('PASS', self.run_('test_records'))
    def test_what_may_be_said_to_be_done(self): self.assertIn('PASS', self.run_('test_truth')); self.assertIn('PASS', self.run_('test_turntruth'))
    def test_what_a_message_wants(self): self.assertIn('PASS', self.run_('test_intent'))
    def test_a_wish_in_other_words(self): self.assertIn('PASS', self.run_('test_wishes'))
    def test_sums_days_and_measures(self): self.assertIn('PASS', self.run_('test_calc'))
    def test_when_the_tab_may_not_be_read_any_more(self): self.assertRegex(self.run_('test_tabagain', DENBOX_TEST_PIPES='1'), r'\nOK')

    def test_one_browser_is_taken_back(self):
        part = self.home / 'tab' / 'DENBOX Tab.app' / 'Contents' / 'MacOS' / 'DENBOX Tab'; part.parent.mkdir(parents=True); part.write_bytes(b'a made-up program')   # nobody starts it
        self.assertRegex(self.run_('test_tabdesk', DENBOX_TEST_PIPES='1'), r'\nOK')

    def test_the_shared_tab(self):
        """What the app accepts from the browser side, against peers that lie: here over the named pipe, on another system over the socket."""
        text = (TESTS / 'test_tabshare.py').read_text('utf-8')
        named = [f'{c}.{t}' for c, body in re.findall(r'(?ms)^class (\w+)\((?:unittest\.TestCase|Case)\):\n(.*?)(?=^class |^if __name__)', text) for t in re.findall(r'(?m)^    def (test_\w+)', body)]
        chosen = [n for n in named if n.split('.')[0] not in ON_A_MAC and not (sys.platform == 'win32' and n in ON_A_SOCKET)]
        self.assertGreater(len(chosen), 55, named)
        said = self.run_('test_tabshare', *chosen, DENBOX_TEST_PIPES='1'); self.assertIn(f'Ran {len(chosen)} tests', said); self.assertRegex(said, r'\nOK')


if __name__ == '__main__': unittest.main()
