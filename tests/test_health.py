"""The checks and the report (service/health.py): what a report may hold, and above all what never gets into it."""
import os, pathlib, re, sys, unittest
from unittest import mock

from test_backup import Data, ROOT
import backup, contract, enginefile, health

SECRETS = ('SECRET', 'hf_', 'Mirela', 'Tandy', 'lantern', 'C:\\', '/Users/', 'diary')


class Health(Data):
    def setUp(self):
        super().setUp()
        self.fill()
        self.start()

    def report(self):
        page, = self.act('healthReport', id=7, path=self.picked('report.txt'))
        self.assertEqual((page['dev']['id'], page['dev']['ok']['done']), (7, ['Saved the report. It is sent nowhere; you decide who gets it.']))
        return (self.root / 'report.txt').read_bytes().decode('utf-8')

    def test_nothing_personal(self):
        """The chats, the files and the log are full of what must not be in it."""
        self.act('update', id=self.service.store.current, key='title', value='SECRET title')
        self.say('SECRET words of lantern quay')
        self.act('memoryAdd', text='SECRET note')
        pathlib.Path('artifacts/SECRET diary.txt').write_text('SECRET')
        when = '2026-12-23T10:00:00Z   1234 ms  '
        known = ['start, WebView2 158.0.4370.61', 'service ready', 'page has the chats', 'refused message: field', 'service: find: ValueError at store.py:310', 'service ended, code 0', 'service version', 'service: answer: KeyError', 'service: the container: PermissionError the go-between is not inside', 'service: the rights of a model could not be taken back yet: PermissionError 5', 'end']
        others = ['service:   File "C:\\Users\\Mirela Tandy\\AppData\\Local\\DENBOX AI\\service\\x.py", line 3', "service: ValueError: 'hf_SECRET'", 'service: find: ValueError at C:\\Users\\Mirela\\store.py:3', 'end SECRET',
                  'refused address https://lantern.example/?key=SECRET', 'service ready\u2028SECRET', 'start failed: Mirela Tandy', 'start failed: Mirëla', 'service: the container: FileNotFoundError C:\\Users\\Mirela', 'service: answer: SECRET words']
        (self.root / 'host.log').write_text('\n'.join([when + l for l in known + others] + ['no line of the log SECRET', '']), 'utf-8')
        text = self.report()
        for l in known: self.assertIn('2026-12-23 10:00:00  ' + l, text)
        for word in (*SECRETS, *{str(pathlib.Path.home()), str(self.root), 'Harbor-', 'zip'}): self.assertNotIn(word, text)
        self.assertRegex(text, r'\n(11|12) other line\(s\) of the log are left out')   # one of them is two lines for Python
        self.assertRegex(text, r'Stored, chats: [\d,]{9,} bytes')
        self.assertNotIn('SECRET', str(self.act('health', op='run', id=1)))   # the page shows the same

    def test_every_line_of_the_log_is_known(self):
        """A new line that the host writes must be added to KNOWN, or the report would silently lose it."""
        known, n = health.KNOWN.pattern.replace('\\', ''), 0
        for file in (ROOT / 'host').glob('*.cs'):
            for line in file.read_text('utf-8').splitlines():
                call = re.search(r'\b(?:log\.Write|Refuse)\((?!string)(.*?)\);', line)
                for text in re.findall(r'"([^"]*)"', call[1]) if call and 'e.Data' not in line else ():
                    n += 1
                    text = text.split('{')[0]
                    with self.subTest(file=file.name, text=text): self.assertIn(text.strip(' :,'), known)
        self.assertGreater(n, 25)

    def test_every_word_of_the_service_is_known(self):
        """The same for what the service writes to its log."""
        n = 0
        for file in (ROOT / 'service').glob('*.py'):
            if file.name in ('between.py', 'engine.py'): continue   # their words stay in the container
            for text in re.findall(r"print\('([^']+):', type\(e\)", file.read_text('utf-8')):
                n += 1
                with self.subTest(file=file.name, text=text): self.assertTrue(health.KNOWN.fullmatch(f'service: {text}: OSError') or health.KNOWN.fullmatch(f'service: {text}: OSError 5'))
        self.assertGreater(n, 8)
        self.assertTrue(health.KNOWN.fullmatch('service: history: put right, 12'))
        self.assertTrue(health.KNOWN.fullmatch('service restore'))   # what host/Service.cs writes after a restore that was cut off

    def test_the_built_in_engine_in_the_log(self):
        for kind in (*enginefile.SAYS, 'OSError'): self.assertTrue(health.KNOWN.fullmatch(f'service: the built-in engine: {kind}'))
        self.assertFalse(health.KNOWN.fullmatch('service: the built-in engine: C:\\x y'))

    def test_about(self):
        """What Privacy and About show, in the form in which the page reads it."""
        got = self.act('about')[0]['about']; self.assertEqual((got['folder'], got['packs']), (os.getcwd(), [])); self.assertTrue(got['version'])
        self.assertGreater(dict(got['stored'])['Chats with their spare copy, the files made in them, Knowledge documents, notes, prompts, assistants, settings, what DENBOX remembers of you, and legal cases and skills from a Mac backup. Also the way for a browser to share a tab, with the record of orders begun there'], 0); self.assertEqual(got['model']['bytes'], 0)

    def test_the_engine(self):
        self.assertEqual(self.act('health', op='status', id=1)[0]['dev']['ok']['engine'], 'None in this copy')
        self.service.answers.job = mock.Mock(turn=1)
        try: self.assertTrue(self.act('health', op='status', id=1)[0]['dev']['ok']['busy'])
        finally: self.service.answers.job = None
        row, = [c for c in self.act('health', op='run', id=2)[0]['dev']['ok']['checks'] if c['key'] == 'model']
        self.assertEqual((row['status'], row['detail']), ('WARN', 'Cannot answer'))

    def test_the_version(self): self.assertIn(f'<Version>{health.system.VERSION}</Version>', (ROOT / 'Common.props').read_text('utf-8'))

    def test_the_page(self):
        first, = self.act('health', op='status', id=1)
        run, = self.act('health', op='run', id=2)
        self.assertEqual((first['dev']['ok']['checks'], run['dev']['id']), ([], 2))
        checks = {c['key']: c for c in run['dev']['ok']['checks']}
        self.assertEqual((checks['database']['status'], checks['disk']['detail'][-2:]), ('OK', 'GB'))
        if sys.platform == 'win32': self.assertRegex(checks['os']['detail'], r'^10\.0, build \d{5}$')
        else: self.assertEqual((checks['os']['status'], checks['os']['detail']), ('WARN', 'Not known'))
        for c in checks.values(): self.assertTrue(c['label'] and type(c['detail']) is str and c['status'] in ('OK', 'WARN', 'FAIL'))
        with mock.patch.object(health.spare, 'ok', return_value=False): self.assertEqual({c['status'] for c in health.checks(None) if c['key'] == 'database'}, {'FAIL'})
        for op in ('models', 'integrity', 'plan', 'do', 'logs', 'load', 'companion', 'help', 'mic', 'other'):
            with self.subTest(op): self.assertIn('not available on Windows', self.act('health', op=op, id=3)[0]['dev']['error'])
        self.assertEqual(self.act('health', op='privacy', page='x'), [])
        self.assertLessEqual(len(contract.line(type='reply', id=1, pages=[run])), 20_000)

    def test_a_report_that_cannot_be_saved(self):
        with mock.patch('os.replace', side_effect=PermissionError): page, = self.act('healthReport', id=7, path=self.picked('report.txt'))
        self.assertIn('could not be saved', page['dev']['error'])
        self.assertEqual(sorted(os.listdir(self.root)), ['data', 'host.log'])


del Data   # its tests belong to test_backup.py
if __name__ == '__main__': unittest.main()
