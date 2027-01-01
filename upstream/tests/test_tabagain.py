"""When the shared tab may not be read any more, the person is asked for what helps, once: to finish what is private there, or to share the tab again. Unit test: a made-up tab that only refuses, no browser.
And what the order knows of a step that failed: the real tab program (tabshare.py) with a browser that test_tabshare.py plays, and the real ordering.py on top."""
import pathlib, runpy, sys, threading, types, unittest
HERE = pathlib.Path(__file__).resolve().parents[1]; sys.path.insert(0, str(HERE / 'tests')); import test_tabshare as S; O = runpy.run_path(str(HERE / 'ordering.py')); W = runpy.run_path(str(HERE / 'tabshare.py')); Refused = W['Refused']
PAGE = dict(url='https://shop.example/cart', host='shop.example', title='Cart', text='Cart', links=[], controls=[])


def no(code, fault, words='Not now.'): e = Refused(words, code); e.fault = fault; return e


class Tabs:
    """answers: what the next looks at the tab bring, one after the other. A share that is given clears the rest of the refusals of one kind."""
    def __init__(self, answers, yes=True): self.answers, self.yes, self.asks, self.state = list(answers), yes, [], 'on'
    def view(self, task=None, revision=None): return dict(state=self.state, why='You did not want to share a tab.' if self.state == 'none' else '', site='shop.example', access='fill', purpose='To see your orders.', joined=True)
    def ask(self, task, purpose, access='read', revision=0, site='', minutes=30): self.asks.append((purpose, access, site)); self.state = 'on' if self.yes else 'none'
    def cancel(self, *a, **k): pass
    def read(self, *a):
        v = self.answers.pop(0)
        if isinstance(v, Exception):
            self.state = {'suspended': 'suspended', 'ended': 'ended'}.get(v.code, 'on'); raise v
        return v


class Again(unittest.TestCase):
    def look(self, *answers, yes=True, says='yes'):
        self.asked = []; self.tabs = Tabs(answers, yes)
        def ask(kind, **shown): self.asked.append((kind, shown.get('title', '') + ' ' + str(shown.get('note', '')))); return says if kind == 'formyours' else 'shared'
        t = types.SimpleNamespace(ask=ask, st=dict(open=[], deal=dict(task='job')), show=lambda *a, **k: None, remark=lambda *a: None); s = O['Shop'].__new__(O['Shop'])
        s.t, s.tabs, s.stop = t, self.tabs, threading.Event(); s.ready = lambda: ''; self.open = t.st['open']; return s.read()

    def test_signed_in_when_asked(self):
        self.assertEqual(self.look(no('private', '', 'It asks for a password.'), no('suspended', 'new'), PAGE), PAGE); self.assertEqual([k for k, _ in self.asked], ['formyours', 'tab'])
        self.assertIn('You signed in', self.asked[1][1]); self.assertEqual(self.tabs.asks, [('To see your orders.', 'fill', 'shop.example')]); self.assertEqual(self.open, [])

    def test_a_page_without_a_name(self):
        self.assertEqual(self.look(no('suspended', 'unsure'), PAGE), PAGE); self.assertEqual([k for k, _ in self.asked], ['tab']); self.assertIn('does not show whose account', self.asked[0][1])

    def test_a_page_that_did_not_load(self): self.assertEqual(self.look(no('ended', 'lost'), PAGE), PAGE); self.assertIn('did not load', self.asked[0][1])

    def test_signed_out_and_in_again(self): self.assertEqual(self.look(no('suspended', 'out'), PAGE), PAGE); self.assertEqual([k for k, _ in self.asked], ['formyours']); self.assertEqual(self.tabs.asks, [])

    def test_each_question_once(self):
        self.assertIsNone(self.look(no('private', ''), no('suspended', 'new'), no('suspended', 'unsure', 'Still no name.'), PAGE)); self.assertEqual([k for k, _ in self.asked], ['formyours', 'tab']); self.assertEqual(self.open, ['Still no name.'])

    def test_a_no_is_a_no(self):
        for end in ('stopped', 'taken', 'closed', 'elsewhere', 'over'):
            with self.subTest(end): self.assertIsNone(self.look(no('ended', end, 'It has ended.'), PAGE)); self.assertEqual((self.asked, self.tabs.asks), ([], []))
        self.assertIsNone(self.look(no('suspended', 'unsure'), PAGE, yes=False)); self.assertEqual(len(self.tabs.asks), 1)
        self.assertIsNone(self.look(no('private', ''), PAGE, says='no')); self.assertEqual([k for k, _ in self.asked], ['formyours'])


class Both(S.Case):
    """A step of the order that fails, from the browser up to what ordering.py makes of it. unsure means that it may have happened, so the cart is looked at and nothing is pressed again."""
    start, shop = S.Acting.start, S.Acting.shop
    BUTTON = dict(kind='button', label='Add to cart', to=S.SHOP + '/add', submit=True, near=['', ''])
    def press(self, does, yes=True, **button):
        self.start(self.shop(dict(self.BUTTON, **button), does), yes); s = O['Shop'].__new__(O['Shop']); s.t = types.SimpleNamespace(st=dict(deal=dict(task='t1'))); s.tabs, s.step, s.stop, s.gate, s.browse = self.tabs, self.ask, self.stop, self.gate, None
        why = s.press(O['ADD'], ('button',)); self.tabs.stop(); self.peers[-1].close(); S.until(lambda: not self.tabs.links); return why, s.unsure
    def test_it_went_out(self):
        gone = lambda m: (self.peers[-1].say(op='gone', grant=self.peers[-1].grant, tab=7, why='closed'), dict(ok=True))[1]
        for what, does in dict(another=lambda m: dict(ok=True, marks=S.BEN), no_name=lambda m: dict(ok=True, marks=dict(state='unknown')), not_loaded=lambda m: dict(ok=True, lost=True), closed=gone).items():
            with self.subTest(what): why, unsure = self.press(does); self.assertTrue(why); self.assertTrue(unsure, why)
        self.assertEqual(self.press(lambda m: dict(ok=True)), ('', False))
    def test_it_never_went_out(self):
        for what, does in dict(pays=lambda m: dict(pays=True), left=lambda m: dict(left=True), changed=lambda m: dict(changed=True), covered=lambda m: dict(covered=True), signed_out=lambda m: dict(account='out', marks=dict(state='out')), private=lambda m: dict(private='card')).items():
            with self.subTest(what): why, unsure = self.press(does); self.assertTrue(why); self.assertFalse(unsure, why)
        self.assertEqual(self.press(lambda m: dict(ok=True), yes=False), ('You did not want that.', False))


if __name__ == '__main__': unittest.main()
