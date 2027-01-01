"""Chats, single answers and notes as files: saved where the person chose in a window of Windows, and read back. The store does the work, as on the Mac."""
import html, json, pathlib, runpy, sqlite3

import door, places, servers, windows

BIGGEST = 100_000_000


def save(path, text, sorry):
    try: places.write(path, text.encode('utf-8'), picked=True)
    except places.Refused as e: return str(e)
    except OSError: return sorry + ' Check free space, close the file in other programs, and choose a folder where you may save.'


def notes(store):
    """The notes and the settings of the character, as the Mac app writes them. Its key in the history is an old internal one, so the file gets the key that newer versions of the Mac app use."""
    known = runpy.run_path(str(pathlib.Path(__file__).resolve().parent.parent / 'upstream' / 'characters.py'))['keys']()
    return dict(app=f'DENBOX AI {windows.VERSION} for Windows', notes=[dict(project=p, text=t, used=bool(on)) for _, p, t, on, *_ in store.memory()], settings={'mascot.' + k.split('.', 1)[1]: v for k, v in store.prefs.items() if k in known})


def allow(store, room):
    """The person has looked through a chat of a damaged history. What else was noted about it counts as before."""
    with store.db as db: n = db.execute("update rooms set local=ltrim(substr(local,7)) where id=? and local like 'mended%'", (room,)).rowcount
    if n: store.mark_local([room]); store.db.commit()


def held(store, rooms=None):
    """Of these chats, or of those a person has, the ones out of a damaged history that are not allowed yet."""
    found = store.db.execute("select id,temp,trashed from rooms where local like 'mended%'").fetchall()
    return [r for r, temp, trashed in found if (not temp and not trashed if rooms is None else r in rooms)]


def hold(room): return [dict(notice='Nothing was saved. ' + servers.MENDED, allow=room)]


def act(store, x, show=lambda text, change=str: text):
    """Returns what the page is to receive. `show` puts in the words of a temporary chat."""
    action, path = x['action'], x['path']
    if action == 'exportChats':
        ids, waiting, left = x.get('ids'), held(store, x.get('ids')), ''
        if waiting:
            if ids is not None and len(ids) == 1: return hold(waiting[0])
            if ids is None: ids = [r for r, in store.db.execute('select id from rooms where trashed=0 and temp=0 order by id')]
            ids = [i for i in ids if i not in waiting]
            left = f' {len(waiting)} chat(s) from a damaged history were left out. To export one of them, choose Export in its own menu and allow it.'
        data = store.export(ids)
        if not data['chats']: return [dict(notice=('No file was written.' + left) if left else 'No saved chats to export. No file was written.')]
        wrong = save(path, json.dumps(data, indent=1, ensure_ascii=False), 'The export could not be saved.')
        return [dict(notice=wrong or f'Exported {len(data["chats"])} chat(s). Only current messages are included. Files and drafts stay on this PC.{left}')]
    if action == 'exportChat':
        web = x.get('format') == 'html'
        room = store.current if x.get('id') is None else x['id']
        if held(store, [room]): return hold(room)
        try: text = show(store.transcript(room, web), html.escape if web else str)
        except ValueError as e: return [dict(notice=str(e))]
        return [dict(notice=save(path, text, 'The conversation could not be saved.') or f'Saved the conversation as {"HTML" if web else "Markdown"}.')]
    if action == 'saveText':
        if held(store, [store.current]): return hold(store.current)
        return [dict(notice=save(path, x['text'], 'The answer could not be saved.') or 'Saved the answer.')]
    if action == 'memoryExport':
        data = notes(store)
        return [dict(notice=save(path, json.dumps(data, indent=1, ensure_ascii=False), 'The notes could not be saved.') or f'Saved {len(data["notes"])} note(s) and the character settings.')]
    try:
        with places.read(path, picked=True) as file: data = file.read(BIGGEST + 1)
        if len(data) > BIGGEST: raise ValueError('That file is over 100 MB.')
        data = json.loads(data.decode('utf-8-sig'))
        if isinstance(data, dict) and isinstance(data.get('chats'), list):
            if door.crowded(store, data['chats']): raise ValueError('With the chats of this file, the list of your chats would be too long to show. Nothing was imported.')
            for c in data['chats']:   # results of a legal case that the file does not call new get the warning of the Mac app (door.warned)
                if isinstance(c, dict) and c.get('known') is not True and str(c.get('project') or '').lower().startswith('case: ') and isinstance(c.get('messages'), list):
                    for m in c['messages']:
                        if isinstance(m, dict) and isinstance(m.get('answer'), str): m['answer'] = door.warned(m['answer'])
            data['chats'] = [{k: v for k, v in c.items() if k != 'known'} if isinstance(c, dict) else c for c in data['chats']]   # a file can say that its texts came from nowhere special, but anybody can write that: as after a restore (door.checked)
        count = store.load(data)
    except sqlite3.Error: return [dict(notice='The chats could not be saved. Nothing was imported.')]
    except RecursionError: return [dict(notice='The JSON is nested too deeply. Nothing was imported.')]
    except (json.JSONDecodeError, UnicodeDecodeError, OSError): return [dict(notice='Not a readable chat export.')]
    except ValueError as e: return [dict(notice=str(e))]
    return [store.packet(), dict(notice=f'Imported {count} chat(s).')]
