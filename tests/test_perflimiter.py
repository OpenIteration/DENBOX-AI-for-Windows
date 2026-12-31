"""What docs/proposals/perflimiter.md says about PerfLimiter for Windows, and that the app does not use its private parts."""
import json, os, pathlib, re, subprocess, unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
FACTS = json.loads((ROOT / 'tests/perflimiter.json').read_text('utf-8'))
SOURCE = os.environ.get('DENBOX_PERFLIMITER')   # a clone of its repository. It is only read


class PerfLimiter(unittest.TestCase):
    def test_the_private_parts_are_not_used(self):
        """Its switches and names are for itself and its installer, and most of them change the PC. No file of the app that speaks of it may hold one."""
        files = [f for folder in ('service', 'host', 'contracts') for f in (ROOT / folder).rglob('*') if f.suffix in ('.py', '.cs', '.js', '.json') and not {'bin', 'obj'} & set(f.parts)]
        self.assertGreater(len(files), 15)
        for f in files:
            text = f.read_text('utf-8').replace(FACTS['repository'], '')   # the page to get it, which is public
            if 'perflimiter' in text.lower(): self.assertEqual([p for p in FACTS['private'] if p in text], [], f.name)

    def test_the_hand_over(self):
        """The app starts it by its file alone, and names the same profiles as the document. The other two starts open a document of Knowledge and the data folder."""
        host, page = ((ROOT / 'host' / n).read_text('utf-8') for n in ('MainWindow.cs', 'adapter.js'))
        self.assertEqual(re.findall(r'new ProcessStartInfo\((.*?)\)', host), ['address!', 'file', 'folder', 'Limiter', f'"{FACTS["repository"]}/releases"'])
        self.assertNotRegex(host, r'\bstart\.(Arguments|ArgumentList|Verb|Environment)|Process\.Start\((?!start\))')
        names = {p['id']: p['name'] for p in FACTS['profiles']} | {None: ''}
        self.assertEqual(re.findall(r"^    \['([^']+)', '([^']*)', '[^']+'\]", page, re.M), [(w['work'], names[w['profile']]) for w in FACTS['workloads']])

    def test_the_document(self):
        text = (ROOT / 'docs/proposals/perflimiter.md').read_text('utf-8')
        for word in (FACTS['version'], FACTS['commit'][:7], FACTS['release']['commit'][:7], *(f'`{c}`' for c in FACTS['commands'] if c)): self.assertIn(word, text)
        names = {p['id']: p['name'] for p in FACTS['profiles']} | {None: 'None'}
        for w in FACTS['workloads']: self.assertIn(f'| {w["work"]} | {names[w["profile"]]} |', text)

    @unittest.skipUnless(SOURCE, 'needs a clone of PerfLimiter-Windows')
    def test_the_source(self):
        """The facts are read again from the source. For a newer version, change `commit` first and see what fails."""
        def git(*a): return subprocess.run(['git', '-C', SOURCE, *a], capture_output=True, check=True).stdout.decode('utf-8')
        at = FACTS['commit']
        self.assertEqual({f: git('rev-parse', f'{at}:{f}').strip() for f in FACTS['files']}, FACTS['files'])
        self.assertEqual('-'.join(re.findall(r'<Version(?:Prefix|Suffix)>(.*?)<', git('show', f'{at}:Common.props'))), FACTS['version'])
        self.assertEqual(set(re.findall(r'"(--[a-z-]+|)"(?= or| when|:)', git('show', f'{at}:src/Program.cs'))), set(FACTS['commands']))
        def value(name, line, usual): return int(m[1]) if (m := re.search(rf'\b{name} = (\d+)', line)) else usual
        found = [dict(id=m[1], name=m[2], cpu_max=value('CpuMax', l, 100), boost=value('Boost', l, None), preference=value('Preference', l, None), awake='Awake = true' in l, plugged_in_only='PluggedInOnly = true' in l)
                 for l in git('show', f'{at}:src/Engine.cs').splitlines() if (m := re.match(r'\s*new\(\) \{ Id = "(\w+)", Name = "([^"]+)"', l))]
        self.assertEqual(found, FACTS['profiles'])
        doors = subprocess.run(['git', '-C', SOURCE, 'grep', '-lE', 'NamedPipeServerStream|HttpListener|TcpListener|MemoryMappedFile|ServiceHost|RegisterTypeForComClients|WM_COPYDATA', at, '--', 'src'], capture_output=True, text=True).stdout.split()
        self.assertEqual(doors, [f'{at}:src/GpuAgent.cs'], 'only the pipe to its own administrator part')


if __name__ == '__main__': unittest.main()
