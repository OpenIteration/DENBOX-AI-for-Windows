"""The 3D workspace, through the real loop of the service, a real database and the shared scene_store.py. The model and what only Windows can check of a path are stand-ins.
WebView2, its graphics and the file windows are not here: only a run on Windows shows those."""
import base64, hashlib, json, os, pathlib, re, runpy, shutil, sqlite3, struct, subprocess, unittest, unittest.mock, zlib

import test_answers as base
import test_backup as backed
import backends, backup, contract, denbox_service, parts, places, scenewin

ROOT = pathlib.Path(__file__).resolve().parent.parent
StandIn = base.StandIn
CODE = ROOT / 'upstream/scene_store.py'
TABLES = ('scenes', 'scene_revisions', 'scene_assets')


def png(size=1):
    """A picture of noise, so that it is as large in the file."""
    rows = b''.join(b'\0' + os.urandom(size * 3) for _ in range(size))
    chunk = lambda name, data: struct.pack('>I', len(data)) + name + data + struct.pack('>I', zlib.crc32(name + data))
    return b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', size, size, 8, 2, 0, 0, 0)) + chunk(b'IDAT', zlib.compress(rows, 0)) + chunk(b'IEND', b'')


def lamp(name='Lamp', *shas):
    return dict(schema=1, name=name, units='m', next=2, objects=dict(o1=dict(id='o1', name='Shade ü', kind='mesh', parent=None, visible=True, transform=dict(t=[0, 0, 0], r=[0, 45, 0], s=[1, 1, 1]), mat='m1', source=dict(kind='box'))),
                materials=dict(m1=dict(name='Ivory', color=[.9, .85, .7], alpha=1)), lights={}, camera={}, anim=dict(length=2, fps=30, tracks=[]), links=[], assets={f'a{n}': dict(type='image/png', sha256=s) for n, s in enumerate(shas)})


class WithoutTheStore(unittest.TestCase):
    """What needs neither the shared file nor a history."""
    def test_large_answers_go_in_parts(self):
        big = dict(scene=dict(view=dict(id=1, text='"\\ü🙂' * 700_000)))
        pieces, rest = scenewin.split([dict(notice='a'), big, dict(scene=dict(busy=None))])
        self.assertEqual(rest, [dict(notice='a'), dict(scene=dict(busy=None))])
        self.assertGreater(len(pieces), 1)
        for p in pieces: self.assertLessEqual(len(contract.line(type='step', pages=[p])), contract.LIMITS['answer_bytes'])
        self.assertEqual(json.loads(''.join(p['scenePart']['data'] for p in pieces)), big)
        self.assertEqual([p['scenePart']['last'] for p in pieces], [False] * (len(pieces) - 1) + [True])

    def test_a_project_with_much_text_goes_in_parts_too(self):
        big = dict(linked=dict(view=dict(project=1, text='x' * 9_000_000)))
        pieces, rest = scenewin.split([big, dict(notice='a')])
        self.assertEqual((rest, json.loads(''.join(p['scenePart']['data'] for p in pieces))), ([dict(notice='a')], big))

    def test_without_the_shared_file_it_says_so(self):
        s = scenewin.Scenes(unittest.mock.Mock(current=1), None, None, None, 'nothing/scene_store.py')
        self.assertEqual(s.act(dict(action='scene', op='list')), [dict(scene=dict(error=dict(kind='refused', message=scenewin.MISSING, op='list')))])

    def test_the_windows_of_the_host(self):
        host = (ROOT / 'host/MainWindow.cs').read_text('utf-8')
        for action in ('sceneImport', 'sceneSave'): self.assertIn(f'"{action}" =>', host)
        offered = re.search(r'"sceneImport" => .*\|([^|"]+)" }', host)[1]
        shared = runpy.run_path(str(CODE))
        self.assertEqual({e.removeprefix('*.') for e in offered.split(';')}, set(shared['IMPORTS']))
        for format in shared['FORMATS']: self.assertIn(shared['FORMATS'][format][0], host)

    def test_graphics_are_not_switched_off(self):
        """WebGL2 is on in WebView2 unless a switch takes it away, and a lost graphics process is no reason to load the page again."""
        host = '\n'.join(f.read_text('utf-8') for f in (ROOT / 'host').glob('*.cs') if f.name != 'PagesWindow.cs')   # that one shows pages of the web, not this app
        for switch in ('AdditionalBrowserArguments', 'disable-gpu', 'disable-webgl', 'disable-3d-apis', 'swiftshader'): self.assertNotIn(switch, host)
        self.assertIn('ProcessFailedKind.GpuProcessExited) GraphicsLost();', host)
        self.assertNotIn('Reload', host[host.index('void GraphicsLost()'):host.index('void NewChat()')])

    @unittest.skipUnless(shutil.which('node'), 'needs Node')
    def test_the_adapter_and_the_service_speak_of_the_same_parts(self):
        """host/adapter.js sends large messages in parts, small ones as they are, and all in order; and it joins what comes in parts."""
        adapter = (ROOT / 'host/adapter.js').read_text('utf-8')
        code = adapter[adapter.index('  // 3D scenes.'):adapter.index('  // end of the 3D scenes')]
        pieces, _ = scenewin.split([dict(scene=dict(view='x"🙂' * 700_000))])
        script = 'const out = []; const host = {postMessage: t => out.push(JSON.parse(t))};\n' + code + '''
const text = 'ü🙂"'.repeat(400000), file = Buffer.from('ab'.repeat(1000001)).toString('base64')
sceneSend(JSON.stringify({action: 'scene', op: 'save', id: 1, base: 2, data: text}))
sceneSend(JSON.stringify({action: 'sceneSave', id: 1, format: 'png', data: file}))
sceneSend(JSON.stringify({action: 'scene', op: 'list'}))
for (let n = 0; n < 100 && going; n++) sceneHeard({scenePart: {part: going.message.part, whole: true}})
const joined = PIECES.map(p => sceneHeard(p)).filter(Boolean)
const same = sceneHeard({notice: 'x'}).notice
sceneSend(JSON.stringify({action: 'scene', op: 'save', id: 1, base: 2, data: text}))
const begun = going.message.part
sceneHeard({scenePart: {part: begun, whole: false}})
const refused = out[out.length - 1]
sceneSend(JSON.stringify({action: 'scene', op: 'save', id: 1, base: 2, data: text})); sceneSend('{"action":"sceneImport","id":1}')
console.log(JSON.stringify({out: out.slice(0, 30), text, file, joined, same, refused, lost: sceneLost(), free: going === null}))'''.replace('PIECES', json.dumps(pieces))
        got = json.loads(subprocess.run(['node', '-'], input=script, capture_output=True, text=True, encoding='utf-8', check=True, timeout=60).stdout)
        out = got['out']
        ends = [n for n, m in enumerate(out) if m['action'] != 'scenePart'][:3]
        self.assertEqual([out[n]['action'] for n in ends], ['scene', 'sceneSave', 'scene'])
        store = scenewin.Scenes(unittest.mock.Mock(current=1), None, None, None, CODE)
        store.shared = dict(FILE=1 << 28)
        for m in out[:ends[2] + 1]:
            self.assertLess(len(json.dumps(m)), contract.LIMITS['page_bytes'])
            contract.body(m, m['action'] == 'none') if m['action'] != 'sceneSave' else contract.body(m)
            if m['action'] == 'scenePart': self.assertEqual(store.part(m), [dict(scenePart=dict(part=m['part'], whole=True))])
        self.assertEqual(store.whole(out[ends[0]]['part'], True), got['text'])
        self.assertEqual(store.whole(out[ends[1]]['part'], False), got['file'])
        self.assertEqual(got['joined'], [dict(scene=dict(view='x"🙂' * 700_000))])
        self.assertEqual((got['same'], got['refused']['op'], got['free']), ('x', 'save', True))
        self.assertEqual([v['scene']['error']['op'] for v in got['lost']], ['save', 'sceneSave', 'list', 'save', 'save', 'sceneImport'])   # nothing was answered here, so the page hears about all of it

    @unittest.skipUnless(shutil.which('node'), 'needs Node')
    def test_what_has_no_answer_yet_when_the_service_ends(self):
        """The page waits for every answer. What the service had already got, in parts or as it is, is told as lost once, and what was answered is not."""
        adapter = (ROOT / 'host/adapter.js').read_text('utf-8')
        code = adapter[adapter.index('  // 3D scenes.'):adapter.index('  // end of the 3D scenes')]
        script = 'const host = {postMessage: () => {}};\n' + code + '''
const send = (op, data, action = 'scene') => sceneSend(JSON.stringify({action, ...(action === 'scene' ? {op} : {}), id: 1, base: 2, ...(data ? {data} : {})}))
const lost = () => sceneLost().map(v => v.scene.error.op), large = 'x'.repeat(800000), out = {}
const whole = () => { while (going) sceneHeard({scenePart: {part: going.message.part, whole: true}}) }
send('save', large); whole(); send('rename', 'a'); send('', null, 'sceneImport')
out.all = lost(); out.again = lost()
send('save', large); whole(); send('open'); send('', 'eA==', 'sceneSave'); send('ask', 'a'); send('list')
sceneHeard({scene: {busy: 'Waiting for the model'}}); sceneHeard({scene: {saved: {id: 1, rev: 3}}}); sceneHeard({scene: {error: {kind: 'conflict', op: 'open'}, view: {id: 1}}}); sceneHeard({scene: {list: {}}})
out.some = lost()
send('ask', 'a'); send('stop'); send('open'); sceneHeard({scenePart: {key: 1, at: 0, last: true, data: JSON.stringify({scene: {view: {id: 1}}})}})
out.none = lost()
send('save', 'a'); sceneHeard({rows: [], current: 7}); send('list')
out.elsewhere = lost()
send('save', 'a'); send('', 'eA==', 'sceneSave'); send('list')   // the window for the file is still open: the answer comes after it, from the service that was started again
out.open = sceneLost('sceneSave').map(v => v.scene.error.op); out.after = lost()
send('save', 'a'); out.shut = sceneLost('sceneSave').map(v => v.scene.error.op)
console.log(JSON.stringify(out))'''
        got = json.loads(subprocess.run(['node', '-'], input=script, capture_output=True, text=True, encoding='utf-8', check=True, timeout=60).stdout)
        self.assertEqual(got, dict(all=['save', 'rename', 'sceneImport'], again=[], some=['sceneSave', 'ask'], none=[], elsewhere=['list'], open=['save', 'list'], after=['sceneSave'], shut=['save']))
        self.assertIn("sceneLost(e.data.picking)", adapter)
        self.assertRegex((ROOT / 'host/MainWindow.cs').read_text('utf-8'), r'"restart", picking\);')


class Scenes(unittest.TestCase):
    until = base.Answers.until

    def setUp(self):
        base.Answers.setUp(self)
        for module, names in ((places, ('allowed', 'held', 'place')), (backup, ('recycle',))):
            for n in names: self.addCleanup(setattr, module, n, getattr(module, n))
        exec(backed.STAND_INS, dict(places=places, backup=backup))

    def talk(self): return base.Answers.talk(self)

    def send(self, t, op, data=None, **more): return t.do(action='scene', op=op, **({} if data is None else dict(data=json.dumps(data))), **more)

    def create(self, t, *raws):
        shas = [hashlib.sha256(r).hexdigest() for r in raws]
        got = self.send(t, 'create', dict(title='My lamp', state=lamp('Lamp', *shas), assets={s: base64.b64encode(r).decode() for s, r in zip(shas, raws)}))[0]['scene']
        self.assertIn('view', got, got)
        return got['view']

    def in_parts(self, t, number, data, size=675_000):
        for at in range(0, len(data), size):
            got = t.do(action='scenePart', part=number, at=at, data=base64.b64encode(data[at:at + size]).decode(), last=at + size >= len(data))
            self.assertEqual(got, [dict(scenePart=dict(part=number, whole=True))])

    def rows(self):
        db = sqlite3.connect('history.db')
        try: return [db.execute(f'select count(*) from {n}').fetchone()[0] for n in TABLES]
        finally: db.close()

    def test_save_conflict_restore_and_purge(self):
        t = self.talk()
        v = self.create(t, png())
        self.assertEqual(self.send(t, 'list')[0]['scene']['list']['scenes'][0]['title'], 'My lamp')
        new = dict(v['state'], name='Other')
        saved = self.send(t, 'save', dict(state=new, kind='edit'), id=v['id'], base=v['rev'])[0]['scene']['saved']
        self.assertEqual(self.send(t, 'save', dict(state=v['state'], kind='edit'), id=v['id'], base=v['rev'])[0]['scene']['error']['kind'], 'conflict')
        self.assertEqual(self.send(t, 'restore', dict(rev=v['rev']), id=v['id'], base=saved['rev'])[0]['scene']['view']['state']['name'], 'Lamp')
        t.do(action='new')
        self.assertEqual(self.send(t, 'open', id=v['id'])[0]['scene']['error']['kind'], 'refused')   # another chat has no way to it
        t.do(action='trash', ids=[self.room]); t.do(action='purge', ids=[self.room])
        self.assertEqual(self.rows(), [0, 0, 0])
        t.end()

    def test_large_scenes_in_parts_both_ways(self):
        t, raw = self.talk(), png(1800)   # 9.7 MB, more than a line of the service holds
        sha = hashlib.sha256(raw).hexdigest()
        self.in_parts(t, 1, json.dumps(dict(title='Größe', state=lamp('Lamp', sha), assets={sha: base64.b64encode(raw).decode()}), ensure_ascii=False).encode())
        self.assertEqual(t.do(action='scene', op='create', part=1), [])
        pieces = [p['scenePart'] for p in t.steps if 'scenePart' in p]
        view = json.loads(''.join(p['data'] for p in pieces))['scene']['view']
        self.assertEqual((view['title'], base64.b64decode(view['assets'][sha]) == raw), ('Größe', True))
        self.in_parts(t, 2, raw)
        out = self.home / 'Bild ü.png'
        self.assertEqual(t.do(action='sceneSave', id=view['id'], format='png', part=2, path=str(out)), [dict(scene=dict(saved=dict(id=view['id'], format='png', file='Bild ü.png')))])
        self.assertEqual(out.read_bytes(), raw)
        self.assertIn('whole', t.do(action='sceneSave', id=view['id'], format='png', part=2, path=str(out))[0]['scene']['error']['message'])   # used up
        self.assertEqual(t.do(action='scenePart', part=3, at=3, data='eA==', last=True), [dict(scenePart=dict(part=3, whole=False))])   # its beginning is missing
        self.assertEqual(self.send(t, 'save', id=view['id'], base=view['rev'], part=3)[0]['scene']['error']['op'], 'save')
        t.end()

    def test_another_chat_is_opened_while_a_scene_arrives(self):
        """The scene belongs to the chat in which its first part was sent, and the page of the other chat is not given a view that it did not ask for."""
        t = self.talk(); v = self.create(t); first = self.room
        def sent(number, data):
            half = len(data) // 6 * 3
            for at, piece in ((0, data[:half]), (half, data[half:])):
                self.assertEqual(t.do(action='scenePart', part=number, at=at, data=base64.b64encode(piece).decode(), last=at > 0), [dict(scenePart=dict(part=number, whole=True))])
                if not at: other = t.do(action='new')[0]['current']; self.assertNotEqual(other, first)
        sent(1, json.dumps(dict(title='Mine', state=lamp())).encode())
        self.assertEqual(t.do(action='scene', op='create', part=1), [])
        self.assertEqual(self.send(t, 'list')[0]['scene']['list']['scenes'], [])
        t.do(action='select', id=first)
        self.assertEqual({s['title'] for s in self.send(t, 'list')[0]['scene']['list']['scenes']}, {'Mine', 'My lamp'})
        sent(2, json.dumps(dict(state=dict(v['state'], name='Other'), kind='edit')).encode())
        self.assertEqual(t.do(action='scene', op='save', id=v['id'], base=v['rev'], part=2), [])
        t.do(action='select', id=first)
        self.assertEqual(self.send(t, 'open', id=v['id'])[0]['scene']['view']['state']['name'], 'Other')
        sent(3, json.dumps(dict(state=v['state'], kind='edit')).encode())
        self.assertIn('was not saved', t.do(action='scene', op='save', id=v['id'], base=v['rev'], part=3)[0]['notice'])   # made for an older state
        t.end()

    def test_a_whole_scene_comes_back_in(self):
        """Also one that is larger than any single picture in it may be."""
        t = self.talk(); raws = [png(2150), png(2150)]; v = self.create(t, png())
        shas = [hashlib.sha256(r).hexdigest() for r in raws]; state = lamp('Lamp', *shas)
        for a, r in zip(state['assets'].values(), raws): a['bytes'] = base64.b64encode(r).decode()
        whole, out = json.dumps(state).encode(), self.home / 'Lamp.denbox-scene.JSON'
        self.assertGreater(len(whole), 33 << 20)
        self.in_parts(t, 1, whole)
        self.assertIn('saved', t.do(action='sceneSave', id=v['id'], format='scene', part=1, path=str(out))[0]['scene'])
        self.assertEqual(out.read_bytes(), whole)
        t.steps.clear(); t.do(action='sceneImport', id=v['id'], path=str(out))
        pieces = []
        while not pieces or not pieces[-1]['last']: pieces.append(t.until(lambda p: 'scenePart' in p or 'error' in p.get('scene', {}))['scenePart'])
        got = json.loads(''.join(p['data'] for p in pieces))['scene']['imported']
        self.assertEqual((got['type'], base64.b64decode(got['bytes']) == whole), ('json', True))
        large = self.home / 'large.glb'; large.write_bytes(b'glTF' + bytes(33 << 20))   # the limit for every other kind stays
        t.do(action='sceneImport', id=v['id'], path=str(large))
        self.assertIn('32 MB', t.until(lambda p: 'error' in p.get('scene', {}))['scene']['error']['message'])
        t.end()

    def test_files_in_and_out(self):
        t = self.talk(); v = self.create(t)
        for name, raw, kind in (('model.glb', b'glTF' + bytes(20), 'glb'), ('points.xyz', b'0 0 0\n1 1 1\n', 'xyz'), ('Foto.PNG', png(), 'png')):
            file = self.home / name; file.write_bytes(raw)
            self.assertEqual(t.do(action='sceneImport', id=v['id'], path=str(file)), [])
            got = t.until(lambda p: 'imported' in p.get('scene', {}))['scene']['imported']
            self.assertEqual((got['name'], got['type'], base64.b64decode(got['bytes'])), (name, kind, raw))
        for name, raw in (('false.png', b'MZ'), ('a.exe', b'MZ')):
            file = self.home / name; file.write_bytes(raw)
            t.do(action='sceneImport', id=v['id'], path=str(file))
            self.assertEqual(t.until(lambda p: 'error' in p.get('scene', {}))['scene']['error']['op'], 'sceneImport')
        t.do(action='sceneImport', id=v['id'], path=str(self.home / 'gone.glb'))
        self.assertIn('opened', t.until(lambda p: 'error' in p.get('scene', {}))['scene']['error']['message'])
        out = self.home / 'x.glb'
        for format, data in (('glb', b'PK\x03\x04'), ('exe', b'glTF')):   # not what it says, and a kind that there is not
            self.assertIn('error', t.do(action='sceneSave', id=v['id'], format=format, data=base64.b64encode(data).decode(), path=str(out))[0]['scene'])
        self.assertFalse(out.exists())
        t.end()

    def test_the_model_inside_answers_and_can_be_stopped(self):
        t = self.talk(); v = self.create(t)
        def words(this, q, messages, limit, think):
            StandIn.asked.append((q, limit))
            yield base.engine.Step('hm', True, 1, 20.0, 5)
            yield base.engine.Step('<think>x</think>[{"op":"set"}]', False, 2, 20.0, 5)
            while 'endless' in q:
                if this.halt.wait(.02): raise base.engine.Stopped()
                yield base.engine.Step(' ', False, 3, 20.0, 5)
        with unittest.mock.patch.object(StandIn, 'words', words):
            self.assertEqual(self.send(t, 'ask', dict(prompt='Make it copper'), id=v['id']), [dict(scene=dict(busy='Waiting for the model'))])
            self.assertEqual(t.until(lambda p: 'reply' in p.get('scene', {}))['scene'], dict(reply='[{"op":"set"}]', id=v['id']))
            self.assertEqual(StandIn.asked, [('Make it copper', scenewin.REPLY)])
            StandIn.asked.clear()
            self.send(t, 'ask', dict(prompt='endless'), id=v['id'])
            self.until(lambda: StandIn.asked)
            self.assertEqual(self.send(t, 'ask', dict(prompt='too'), id=v['id'])[0]['scene']['error']['message'], scenewin.BUSY)
            self.assertIn('still being written', t.do(action='ask', q='hello', room=self.room, files=[])[0]['notice'])
            self.assertEqual(self.send(t, 'stop'), [dict(scene=dict(busy=None))])
            t.until(lambda p: p.get('scene') == dict(busy=None))
            self.send(t, 'ask', dict(prompt='once more'), id=v['id'])   # the model is free again
            t.until(lambda p: 'reply' in p.get('scene', {}))
        with unittest.mock.patch.object(backends, 'chosen', unittest.mock.Mock(side_effect=backends.EngineError('none'))):
            self.assertEqual(self.send(t, 'ask', dict(prompt='x'), id=v['id'])[0]['scene']['error']['message'], scenewin.NONE)
        t.end()

    def test_a_backup_brings_it_back(self):
        t = self.talk(); raw = png(20); v = self.create(t, raw)
        saved = str(self.home.parent / (self.home.name + '.zip')); self.addCleanup(lambda: pathlib.Path(saved).unlink(missing_ok=True))
        t.do(action='backupMake', path=saved); t.until(lambda p: p.get('backupBusy') is False)
        self.send(t, 'delete', id=v['id'])
        self.assertEqual(self.rows(), [0, 0, 0])
        t.do(action='backupRestore', path=saved); t.until(lambda p: 'restoreCheck' in p)
        self.assertEqual(t.do(action='restoreConfirm'), [dict(reopen=True)])
        self.room = t.do(action='load')[0]['current']
        back = self.send(t, 'open', id=v['id'])[0]['scene']['view']
        self.assertEqual((back['state'], back['assets'], back['missing']), (v['state'], v['assets'], []))
        t.end()
        db = sqlite3.connect('history.db')
        try:
            found = db.execute("select name,sql from sqlite_master where name like 'scene%'").fetchall()
            self.assertEqual({n for n, _ in found}, set(TABLES))
            for name, sql in found: self.assertTrue(parts.known(parts.PARTS[0], 'table', name, sql), name)
        finally: db.close()


if __name__ == '__main__': unittest.main()
