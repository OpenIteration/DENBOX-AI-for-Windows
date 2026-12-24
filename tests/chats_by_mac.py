"""Makes the reference of tests/test_chats.py with the code of DENBOX AI for Mac:   python -B -X utf8 tests/chats_by_mac.py <folder with the Mac source>

chats_by_mac.zip is a backup of a made-up history, written by backup.py of that source. chats_by_mac.json is what the store of that source says about it after
a new start: every chat with its branches and versions, the hits of searches, projects, notes, assistants, prompts, and the choices of models. Nothing of Windows
takes part. To be made again only when the Mac's store has learned something new; test_chats.py then has to pass with both."""
import json, os, pathlib, runpy, subprocess, sys, tempfile, time

HERE = pathlib.Path(__file__).resolve().parent
SEARCHES = ['kompost', 'KOMPOST', 'straße', 'STRASSE', '"kalt"', '“kalt”', "l'eau", 'l’eau', 'Café', 'Cafe\u0301', 'zwei Zeilen', 'erste Fassung', 'zweite Fassung', 'Archivwort', 'Papierkorb', 'Flüchtig', '100 %', '_genau_', 'gibt es nicht', '茶']


class Installed:
    """The models that were there when the person chose them. They are not on the PC that opens the backup."""
    ENGINE, TESTED = dict(own=lambda r: r == 'bundled'), dict(look=lambda k, e: dict(can={}), coded=lambda m: False)
    def installed(self): return {k: dict(state='READY', runtime='bundled', repo=r, kind='text') for k, r in (('made-up__Garden-4B@1', 'made-up/Garden-4B'), ('made-up__Once-2B@1', 'made-up/Once-2B'))}


def fill(s, routes):
    """The history, through the same calls that the window of the Mac app makes. Returns the numbers of the chats by name."""
    do, ids = lambda a, **x: s.manage(dict(action=a, **x)), {}
    def say(q, a, slot=None, model='Qwen4-35B', files=(), **stats):
        i = s.insert(q, slot)
        s.db.execute('update turns set response=?,stats=?,files=? where id=?', (a, json.dumps(dict(tokens=12, speed=41.5, read=80, load=2.1, model=model) | stats), json.dumps(list(files)), i)); s.db.commit()
        return i
    def chat(name, title, **x): do('new', **x); ids[name] = s.current; do('update', id=s.current, key='title', value=title)
    do('assistantSave', name='Köchin', instructions='Du kochst. Nenne {Menge} und "Zeit".', docs=[]); do('assistantSave', name='Archivar', instructions='Nur aus den Akten.', docs=[3, 1])
    do('assistantSave', name='Gelöscht', instructions='weg', docs=[])
    chat('garden', 'Garten', project='Garten')
    do('update', id=s.current, key='instructions', value='Antworte kurz.\nNur Deutsch.'); do('update', id=s.current, key='pin', value=True)
    first = say('Wie lege ich einen Kompost an?', 'Kompost braucht Luft. Die Straße dorthin sei breit.')
    old = say('Und im Winter?', 'Das ist die erste Fassung.'); mid = say('Und im Winter?', 'Das ist die zweite Fassung, "kalt" und 茶.', s.replacing(old), 'Gemma5-9B')
    say('Und im Winter, bitte?', 'Das ist die dritte Fassung.', s.replacing(mid), 'Qwen4-35B', cut=True)
    do('version', id=s.rows()[-1][0], step=-1); do('feedback', id=mid, value='helpful'); do('feedback', id=first, value='unhelpful')
    do('branch', id=first); ids['branch'] = s.current; say('Welche Würmer?', "Rote. L'eau und Café nur wenig.")
    do('branch', id=s.rows()[0][0]); ids['second branch'] = s.current
    do('select', id=ids['garden']); do('branch', id=first, project='Haus'); ids['branch in a project'] = s.current
    do('select', id=ids['garden']); assert s.replacing(first) is None; ids['edited'] = s.current; say('Wie lege ich ein Beet an?', 'Mit Erde.\nZwei\n  Zeilen.')
    do('duplicate', id=ids['garden']); ids['copy'] = s.current
    chat('helper', 'Suppe', assistant=1); say('Was koche ich?', 'Suppe, 100 % _genau_ so.')
    chat('documents', 'Akten', assistant=2); say('Was steht da?', 'Nichts.')
    chat('left', 'Ohne Helfer', assistant=3); say('Noch da?', 'Ja.'); do('assistantDelete', id=3)
    chat('house', 'Haus', project='Haus'); say('Was kostet das?', 'Viel.', files=['Harbor-900.txt']); pathlib.Path('artifacts/Harbor-900.txt').write_text('made up')
    chat('knowledge', 'Aus Akten'); say('Was sagt der Vertrag?', 'Er endet. [1]\n\n**Sources**\n- [1] vertrag.pdf, page 2'); s.keep_local('knowledge')
    chat('case', 'Fall', project='Case: Muster'); say('Vergleiche.', 'Zwei Widersprüche.')
    chat('long', 'Lang')
    for n in range(40): say(f'Frage {n}', f'Antwort {n}')
    chat('archived', 'Alt'); say('Alt?', 'Hier steht Archivwort.'); do('update', id=s.current, key='archive', value=True); do('update', id=s.current, key='fav', value=True)
    chat('parent gone', 'Eltern'); gone = say('Elternfrage', 'Papierkorb eins'); do('branch', id=gone); ids['orphan'] = s.current; do('trash', ids=[ids['parent gone']])
    chat('once', 'Einmal'); i = say('Nur hier ein anderes Modell', 'Gut.', model='Once-2B'); s.db.execute('update turns set pick=? where id=?', ('made-up__Once-2B@1', i)); s.db.commit()
    chat('draft', 'Entwurf'); do('draft', id=s.current, text='Noch nicht\ngesendet “…”')
    routes.set('Garten', 'chat', 'made-up__Garden-4B@1')
    do('promptSave', title='Zusammenfassen', text='Fasse zusammen: {Text}'); do('promptSave', id=1, title='Zusammenfassen', text='Fasse in drei Punkten zusammen: {Text}'); do('promptSave', id=1, title='Kurz', text='Drei Punkte.')
    do('promptSave', title='Übersetzen', text='Nach Englisch.'); do('promptSave', title='Weg', text='x'); do('promptDelete', id=3)
    for text, project in (('Ich mag kurze Antworten.', ''), ('Der Garten liegt im Schatten.', 'Garten'), ('Das Haus ist alt.', 'Haus'), ('Abgeschaltet.', '')): do('memoryAdd', text=text, project=project)
    do('memoryUpdate', id=4, text='Abgeschaltet.', on=False)
    for k, v in dict(theme='Dusk', size='18', density='Compact', depth='Quick', sort='Title', filter='All chats', send='Command Enter', motion='Reduced').items(): do('pref', key=k, value=v)
    chat('temporary', 'Flüchtig', temp=True); say('Flüchtig?', 'Flüchtig.')
    do('select', id=ids['garden'])
    return {k: v for k, v in ids.items() if k != 'temporary'}


def said(s, ids):
    """What the store answers. test_chats.py asks the service the same."""
    do, out = lambda a, **x: s.manage(dict(action=a, **x)), {}
    out['rooms'] = {}
    for name, id in ids.items():
        p = do('select', id=id)
        if not p: continue
        p = p | dict(votes=s.feedback()); whole = p
        while whole['more']: whole = do('more')
        turns = [r[0] for r in whole['rows']]
        out['rooms'][name] = dict({k: p[k] for k in ('current', 'parent', 'branches', 'rows', 'votes', 'more')}, all=turns, versions=[do('versions', id=r[0])['versions'] for r in p['rows'] if r[6] > 1],
                                  notes=s.notes(), assistant=s.assistant(next(r[12] for r in p['rooms'] if r[0] == id)), past=s.past(), markdown=s.transcript(id), html=s.transcript(id, True))
    p = do('select', id=ids['garden'])
    out |= dict(list=p['rooms'], assistants=p['assistants'], prefs={k: v for k, v in p['prefs'].items() if k not in ('current', 'lastturn', 'local.seen', 'last.rooms', 'last.assistants', 'last.schedules')}, prompts=do('prompts')['prompts'],
                history=[do('promptHistory', id=n)['promptHistory'] for n in (1, 2)], memory=do('memory')['memory'], export=s.export(), library=[f[:6] for f in s.library()],
                found={f'{t}|{a}': do('find', term=t, archive=a) for t in SEARCHES for a in (False, True)})
    return json.loads(json.dumps(out))


def main(source):
    source, clock = pathlib.Path(source).resolve(), iter(range(1766000000, 1767000000))
    commit = subprocess.run(['git', '-C', str(source), 'rev-parse', 'HEAD'], capture_output=True, text=True).stdout.strip() if (source / '.git').exists() else (source / 'COMMIT').read_text().strip()
    with tempfile.TemporaryDirectory() as folder:
        os.chdir(folder); os.mkdir('artifacts')
        real, time.time = time.time, lambda: float(next(clock))
        Store = runpy.run_path(str(source / 'store.py'))['Store']
        s = Store(); ids = fill(s, runpy.run_path(str(source / 'routing.py'))['Routes'](s.db, Installed())); s.db.close()
        s = Store(); s.db.execute('vacuum'); s.db.commit()   # a new start: the temporary chat goes
        time.time = real
        runpy.run_path(str(source / 'backup.py'))['make'](HERE / 'chats_by_mac.zip', '0.16.3')
        answers = said(s, ids); s.db.close(); os.chdir(HERE)
    (HERE / 'chats_by_mac.json').write_text(json.dumps(dict(about=f'What the store of DENBOX AI for Mac ({commit[:7]}) says about the made-up chats in chats_by_mac.zip. Written by chats_by_mac.py. Do not edit.', ids=ids) | answers, indent=1, ensure_ascii=False) + '\n', 'utf-8')


if __name__ == '__main__': main(sys.argv[1])
