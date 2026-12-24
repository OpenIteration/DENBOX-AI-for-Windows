"""Cancel, Pause, closing the app and removing the models while the site was asked and has not answered yet. The made-up site is the one of test_download.py."""
import os, threading, unittest, urllib.error

import test_download
from test_download import DATA, FILE, KEY, Reply
import backup


class Late(test_download.Site):
    def late(self, answer=lambda s: Reply(DATA, s), begun=0):
        """The site is asked and has not answered yet. Returns the service and what makes the answer come."""
        self.part().parent.mkdir(exist_ok=True); self.part().unlink(missing_ok=True); (self.home / 'download.json').unlink(missing_ok=True)
        if begun: self.part().write_bytes(DATA[:begun])
        gate, asked, threads, n = threading.Event(), threading.Event(), [], len(self.asked); self.addCleanup(gate.set)
        def slow(s):
            threads.append(threading.current_thread()); asked.set(); gate.wait(10)
            return answer(s)
        self.answers = [slow]
        t = self.talk(); self.press(t); self.assertTrue(asked.wait(5)); self.assertEqual(len(self.asked), n + 1)
        def comes():
            gate.set(); threads[0].join(5); self.assertFalse(threads[0].is_alive())
        return t, comes

    def test_cancel_while_the_site_is_asked(self):
        for answer in (lambda s: Reply(DATA, s), lambda s: urllib.error.HTTPError('x', 404, 'x', {}, None), lambda s: urllib.error.URLError('gone')):
            t, comes = self.late(answer, begun=300_000); n = len(self.asked)
            v = self.models(t, 'cancel', key=KEY); self.assertEqual((v['first'], v['downloads'], v['paused'], self.noted()['state']), (None, [], [], 'CANCELED')); self.comes(t, 'CANCELED')   # at once, and not when the answer comes
            self.assertIn('still ending', self.models(t, 'check', key=KEY))
            comes(); self.comes(t, 'CANCELED')
            self.assertEqual((self.noted()['state'], self.part().exists(), (self.home / FILE).exists(), len(self.asked)), ('CANCELED', False, False, n))
            v = self.models(t, 'list'); self.assertEqual((v['first'], v['auto']['why']), (None, 'off')); t.end()

    def test_the_next_press_while_the_site_is_still_asked(self):
        """The button right after Cancel, and "Go on" right after Pause: neither is refused, and the late answer changes nothing."""
        for first, then, start in (('cancel', 'download', None), ('pause', 'resume', 300_000)):
            t, comes = self.late(lambda s: Reply(DATA[:-1] + b'x'), begun=300_000); n = len(self.asked)
            self.models(t, first, key=KEY); self.comes(t, 'CANCELED' if first == 'cancel' else 'PAUSED'); v = self.press(t) if then == 'download' else self.models(t, then, key=KEY)
            self.assertEqual((v['first']['state'], self.noted()['state'], self.noted()['held']), ('DOWNLOADING', 'DOWNLOADING', False)); self.assertIn('already on its way', self.press(t))
            comes(); said = [self.comes(t, 'READY')['state']]
            self.assertEqual((said, self.asked[n:], (self.home / FILE).read_bytes() == DATA), (['READY'], [start], True))
            t.end(); (self.home / FILE).unlink(); (self.home / 'active-model.json').unlink()
        t, comes = self.late(begun=300_000); n = len(self.asked)
        self.models(t, 'cancel', key=KEY); self.press(t); self.models(t, 'cancel', key=KEY); comes(); self.comes(t, 'CANCELED')   # and Cancel again, before the second one has asked
        self.assertEqual((self.noted()['state'], self.part().exists(), len(self.asked)), ('CANCELED', False, n))

    def test_cancel_and_quit_while_the_site_is_asked(self):
        for answers_after in (False, True):   # the app may be gone before the answer, or not
            t, comes = self.late(begun=300_000); n = len(self.asked)
            self.models(t, 'cancel', key=KEY); t.end(); self.assertEqual(self.noted()['state'], 'CANCELED')
            if answers_after: comes()
            t = self.talk(); v = self.models(t, 'list'); self.assertEqual((v['first'], v['downloads'], len(self.asked), self.part().exists()), (None, [], n, False)); t.end()
            comes(); self.assertEqual((self.noted()['state'], self.part().exists()), ('CANCELED', False))

    def test_pause_while_the_site_is_asked(self):
        """What is here stays, also when the site would send the file from its beginning."""
        for answer in (lambda s: Reply(DATA, s), lambda s: Reply(DATA), lambda s: urllib.error.HTTPError('x', 404, 'x', {}, None)):
            for quits in (False, True):
                t, comes = self.late(answer, begun=300_000); n = len(self.asked)
                self.assertEqual(self.models(t, 'pause', key=KEY)['first']['state'], 'PAUSED')
                self.comes(t, 'PAUSED')
                if quits: t.end()
                comes(); self.assertEqual((self.noted()['state'], self.noted()['held'], self.noted().get('error'), self.part().read_bytes()), ('PAUSED', True, None, DATA[:300_000]))
                if not quits: self.comes(t, 'PAUSED'); t.end()
                t = self.talk(); self.assertEqual((self.models(t, 'list')['first']['state'], len(self.asked)), ('PAUSED', n)); self.models(t, 'cancel', key=KEY); t.end()

    def test_quit_while_the_site_is_asked(self):
        for answer in (lambda s: Reply(DATA, s), lambda s: Reply(DATA), lambda s: urllib.error.HTTPError('x', 404, 'x', {}, None)):
            t, comes = self.late(answer, begun=300_000); t.end(); comes()
            self.assertEqual((self.noted()['state'], self.part().read_bytes()), ('DOWNLOADING', DATA[:300_000]))
            t = self.talk(); self.comes(t, 'READY'); self.assertEqual(self.asked[-1], 300_000)   # that was no Cancel, so it goes on
            t.end(); (self.home / FILE).unlink(); (self.home / 'active-model.json').unlink()

    def test_all_models_are_removed_while_the_site_is_asked(self):
        def gone(path): os.remove(path); return True
        self.patch(backup, recycle=gone)
        for answers_after in (False, True):
            t, comes = self.late(begun=300_000); n = len(self.asked)
            backup.remove(['models']); t.end()   # the app starts again for it
            if answers_after: comes()
            self.assertIn('The downloaded AI model', backup.resume()); comes()
            t = self.talk(); v = self.models(t, 'list'); self.assertEqual((v['first'], v['auto']['why'], len(self.asked), self.part().exists(), (self.home / FILE).exists()), (None, 'deleted', n, False, False)); t.end()


if __name__ == '__main__': unittest.main()
