"""What service/hardware.py says about this PC, compared with what Windows says in other ways. Graphics cards need a PC that has one."""
import ctypes, json, pathlib, shutil, struct, subprocess, sys, tempfile, unittest, unittest.mock

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'service'))
import hardware

ASK = '''$ErrorActionPreference='Stop'; [Console]::OutputEncoding=[Text.Encoding]::UTF8
$p=@(Get-CimInstance Win32_Processor); $o=Get-CimInstance Win32_OperatingSystem; $d=Get-CimInstance Win32_LogicalDisk -Filter "DeviceID='%s'"; $x='System.Runtime.Intrinsics.X86.'
@{name=$p[0].Name; cores=($p|Measure-Object NumberOfCores -Sum).Sum; threads=($p|Measure-Object NumberOfLogicalProcessors -Sum).Sum
total=$o.TotalVisibleMemorySize*1024; free=$o.FreePhysicalMemory*1024; disk=$d.Size; disk_free=$d.FreeSpace
features=@(foreach($f in @('SSE4.2','Sse42'),@('AVX','Avx'),@('AVX2','Avx2'),@('AVX-512','Avx512F')){if(($x+$f[1] -as [type])::IsSupported){$f[0]}})
cards=@(Get-CimInstance Win32_VideoController|ForEach-Object Name)}|ConvertTo-Json -Compress'''

# The way of the newer programming interface, in its own Windows PowerShell. The last lines only tell why another old way, the Network List Manager, gave 0x80040154 there.
COST = '''$ErrorActionPreference='Stop'; $null=[Windows.Networking.Connectivity.NetworkInformation,Windows.Networking.Connectivity,ContentType=WindowsRuntime]
$p=[Windows.Networking.Connectivity.NetworkInformation]::GetInternetConnectionProfile(); $c=if($p){$p.GetConnectionCost()}
@{cost="$($c.NetworkCostType)"; roaming=[bool]$c.Roaming; over=[bool]$c.OverDataLimit}|ConvertTo-Json -Compress
$ErrorActionPreference='Continue'; "class: $((Get-ItemProperty 'Registry::HKEY_CLASSES_ROOT\\CLSID\\{DCB00C01-570F-4A9B-8D69-199FDBA5723B}\\InprocServer32' -ErrorAction SilentlyContinue).'(default)')"
"service: $((Get-Service netprofm -ErrorAction SilentlyContinue).Status)"
try{"made by PowerShell: $([Activator]::CreateInstance([Type]::GetTypeFromCLSID('DCB00C01-570F-4A9B-8D69-199FDBA5723B')).IsConnectedToInternet)"}catch{"not made by PowerShell: $($_.Exception.Message)"}'''


class Hardware(unittest.TestCase):
    def test_cores(self):
        one = lambda kind, speed, size=48: struct.pack('<IIBB', kind, size, 1, speed) + bytes(size - 10)
        self.assertEqual(hardware.cores(one(0, 1) + one(0, 0) + one(3, 9, 80) + one(0, 1)), (3, 2))
        self.assertEqual(hardware.cores(one(0, 0) * 4), (4, 4))
        for raw in (b'', one(3, 0), one(0, 0)[:20], struct.pack('<II', 0, 0)): self.assertIsNone(hardware.known(hardware.cores, raw))

    def test_cards(self):
        def card(name, dedicated, shared, flags=0, vendor=0x10de):
            a = hardware.Adapter(vendor=vendor, dedicated=dedicated, shared=shared, flags=flags)
            raw = name.encode('utf-16-le'); ctypes.memmove(a.name, raw, len(raw))
            return a
        self.assertEqual(hardware.cards([card('A card ™', 8 << 30, 16 << 30), card('Another name', 0, 8 << 30, hardware.SOFTWARE), card('Microsoft Basic Render Driver', 0, 8 << 30, vendor=0x1414)]),
                         [dict(name='A card ™', vendor=0x10de, dedicated=8 << 30, shared=16 << 30)])
        self.assertEqual(hardware.cards([card('Microsoft Basic Render Driver', 0, 8 << 30, vendor=0x1414)]), [])   # as on GitHub's machine, which has no graphics card
        self.assertEqual(ctypes.sizeof(hardware.Adapter), 312); self.assertEqual(ctypes.sizeof(hardware.MemoryStatus), 64)   # as in Windows, 64-bit

    def test_what_is_not_told_stays_unknown(self):
        """One sensor that fails hides none of the others, and nothing turns into 0 or "no card"."""
        def no(*a): raise OSError
        with unittest.mock.patch.multiple(hardware, processor_name=no, features=no, core_records=no, threads=no, memory=no, adapters=no): v = hardware.look()
        self.assertEqual((v['processor'], v['memory'], v['graphics']), (dict(name=None, cores=None, fast_cores=None, threads=None, features=None), None, None))
        self.assertEqual(v['disk']['total'], shutil.disk_usage('.').total)
        self.assertIsNone(hardware.look(str(ROOT / 'no such folder'))['disk'])

    def test_with_and_without_the_cards(self):
        """The way of Windows, on every system: its answers have stand-ins, the graphics cards are asked for only when they are wanted."""
        card = hardware.Adapter(vendor=0x10de, dedicated=8 << 30); ctypes.memmove(card.name, 'A card'.encode('utf-16-le'), 12)
        asked = unittest.mock.Mock(return_value=[card]); no = lambda *a: None
        with unittest.mock.patch.object(hardware.sys, 'platform', 'win32'), unittest.mock.patch.multiple(hardware, processor_name=no, features=no, core_records=lambda: b'', threads=no, memory=no, adapters=asked):
            self.assertEqual([c['name'] for c in hardware.look()['graphics']], ['A card']); self.assertIsNone(hardware.look(graphics=False)['graphics'])
        self.assertEqual(asked.call_count, 1)

    def test_what_a_connection_costs(self):
        for one, said in ((dict(cost=0), None), (dict(cost=1), False), (dict(cost=2), True), (dict(cost=3), True), (dict(cost=9), None), (dict(cost=1, near=1), False), (dict(cost=1, over=1), True), (dict(cost=0, roaming=1), True)):
            with self.subTest(one): self.assertIs(hardware.metered(hardware.Hint(level=3, **one)), said)
        self.assertEqual((ctypes.sizeof(hardware.Hint), hardware.Hint.roaming.offset), (12, 10))

    @unittest.skipUnless(sys.platform == 'win32', 'asks Windows')
    def test_whether_the_connection_costs(self):
        """Windows is asked in a second way. Whatever that says for certain, ours must say too. GitHub's machine showed that the second way may not know (Unknown) what
        ours knows (unrestricted): then ours may say no or nothing, but not that it costs. What a metered connection says can only be seen on one."""
        ours = hardware.metered()
        ran = subprocess.run(['powershell.exe', '-NoProfile', '-NonInteractive', '-Command', COST], capture_output=True, text=True, timeout=100)
        print('  info  metered:', ours, '| the other way:', ' '.join(ran.stdout.split()), ran.stderr.strip()[:300])
        theirs = json.loads(ran.stdout.splitlines()[0])
        self.assertIn(theirs['cost'], ('Unknown', 'Unrestricted', 'Fixed', 'Variable'))
        self.assertIn(ours, (True,) if theirs['roaming'] or theirs['over'] else {'Unrestricted': (False,), 'Fixed': (True,), 'Variable': (True,), 'Unknown': (False, None)}[theirs['cost']])

    @unittest.skipUnless(sys.platform == 'win32', 'asks Windows')
    def test_as_windows_says(self):
        with tempfile.TemporaryDirectory() as folder: v = hardware.look(folder); drive = pathlib.Path(folder).resolve().drive
        w = json.loads(subprocess.run(['pwsh', '-NoProfile', '-NonInteractive', '-Command', ASK % drive], capture_output=True, check=True, timeout=100).stdout.decode('utf-8'))
        print('  info  this PC:', json.dumps(v)); print('  info  Windows:', json.dumps(w))
        p = v['processor']
        self.assertEqual((p['name'], p['cores'], p['threads'], [f for f in p['features'] if f != 'AMX']), (' '.join(w['name'].split()), w['cores'], w['threads'], w['features']))
        self.assertTrue(1 <= p['fast_cores'] <= p['cores'])
        self.assertEqual((v['memory']['total'], v['disk']['total']), (w['total'], w['disk']))
        self.assertLess(abs(v['memory']['free'] - w['free']), 1 << 30); self.assertLess(abs(v['disk']['free'] - w['disk_free']), 1 << 30)
        self.assertIsNotNone(v['graphics']); self.assertLessEqual({g['name'] for g in v['graphics']}, set(w['cards']))


if __name__ == '__main__': unittest.main()
