"""Linked Artifacts between the page and the history, for both apps. The page sends one op with its data as a JSON string; this checks it, has
linked_core.py work it out, linked_store.py save it, and gives back the dicts for the page: {'linked': {list | view | preview | evidence |
checkpoints | compare | error}}. It opens no file, shows no window and loads no model: the app reads attachments to text (begin), runs the
prompts of the job on a model of this computer, if there is one, and hands the replies to finish(). Standard library only."""
import functools, json, pathlib, re, runpy, sqlite3, sys, traceback

_load = lambda name: runpy.run_path(str(pathlib.Path(__file__).with_name(name)))
C, X, S, E = (_load('linked_%s.py' % n) for n in ('core', 'extract', 'store', 'export'))
Refused, Conflict = S['Refused'], S['Conflict']   # of the copy of linked_store.py that is called here

FORMATS = {'invitation.docx': ('invitation', 'invitation_docx', 'Invitation.docx'), 'invitation.html': ('invitation', 'invitation_html', 'Invitation.html'),
           'budget.xlsx': ('budget', 'budget_xlsx', 'Budget.xlsx'), 'slides.pptx': ('slides', 'slides_pptx', 'Slides.pptx')}
if sys.platform == 'darwin':   # drawn by WebKit; Windows has a printer of its own, told in linked_export.py
    FORMATS.update({'%s.pdf' % k: (k, '%s_pdf' % k, '%s.pdf' % k.capitalize()) for k in ('invitation', 'budget', 'slides')})
# op: (keys that its data must have, keys that it may have, whether it needs the revision the page was showing)
OPS = {'list': ((), (), False), 'open': ((), (), False), 'form': ((), ('changes',), False), 'preview': (('changes',), (), True), 'apply': (('changes', 'accept'), (), True),
       'refresh': (('accept',), (), True), 'undo': ((), (), True), 'redo': ((), (), True), 'checkpoint': (('label',), (), True), 'checkpoints': ((), (), False),
       'restore': (('rev',), (), True), 'compare': ((), ('rev', 'branch'), False), 'branch': (('name',), ('changes',), True), 'switch': (('branch',), (), False),
       'evidence': (('id',), (), False), 'versions': ((), ('most',), False), 'removeSource': (('key',), (), True), 'delete': ((), (), False),
       'renameBranch': (('branch', 'name'), (), False), 'deleteBranch': (('branch',), (), False), 'adopt': (('branch',), (), True)}
MOST = 200_000   # characters of the data of one message
FILES = 10


def _whole(v): return type(v) is int and 0 < v < 1 << 62


def _data(data, need, may):
    if data is None or data == '': data = '{}'
    if not isinstance(data, str) or len(data) > MOST: raise ValueError('This request cannot be read.')
    try: d = json.loads(data); json.dumps(d, ensure_ascii=False).encode('utf-8')   # half a surrogate pair cannot be kept
    except (ValueError, RecursionError): raise ValueError('This request cannot be read.') from None
    if not isinstance(d, dict) or set(need) - set(d) or set(d) - set(need) - set(may): raise ValueError('This request cannot be read.')
    return d


def _changes(changes):
    """The changes a page may ask for, with nothing in them of a kind that linked_core.py does not expect. The text of a source never comes from the page."""
    plain = lambda v: v is None or type(v) in (str, int, bool)
    words = lambda d: isinstance(d, dict) and all(plain(v) for v in d.values())
    if not isinstance(changes, list) or len(changes) > 2000: raise ValueError('These changes cannot be read.')
    for c in changes:
        if not isinstance(c, dict) or not isinstance(c.get('kind'), str) or c['kind'] in ('replace_source', 'remove_source') or 'against' in c or c['kind'] == 'take' and set(c) != {'kind', 'id'} or not all(
                words(v) if k == 'style' else isinstance(v, list) and all(words(p) for p in v) if k == 'parts' else plain(v) for k, v in c.items()):
            raise ValueError('These changes cannot be read.')
    return changes


def _resolved(state, changes, sources):
    """The changes with what the sources say now put in: a value that is taken from a changed line is read from it again and follows it from there, and a
    value of the owner is kept for the line as it is now. A page that sends the offered amount as a plain `set` means the same."""
    offers = None; out = []
    for c in changes:
        if c['kind'] in ('set', 'confirm', 'take') and isinstance(c.get('id'), str) and c['id'] in state['fields']:
            if offers is None: offers = _offered(state, sources)
            offer, at = offers.get(c['id'], (None, None)); f = state['fields'][c['id']]
            if c['kind'] == 'set' and offer:
                try: same = C['read_value'](f['type'], c.get('value'), state['currency']) == offer['value']
                except ValueError: same = False
                if same and set(c) == {'kind', 'id', 'value'}: c = {'kind': 'take', 'id': c['id']}
            if c['kind'] == 'take':
                if not offer: raise ValueError('There is nothing new in the file for this value.')
                c = dict(c, value=offer['value'], ref=at, **({'basis': offer['basis']} if 'basis' in offer else {}))
            elif at: c = dict(c, against=at)
        elif c['kind'] == 'take': raise ValueError('There is no such value.')
        out.append(c)
    return out


def _names(accept):
    if not isinstance(accept, list) or len(accept) > 10 or not all(isinstance(a, str) for a in accept): raise ValueError('This request cannot be read.')
    return accept


def check(db, room, project, base=None):
    """(project, branch, state, sources), for a project of this chat only, and at revision `base` if one is given."""
    if not _whole(project): raise Refused('That project is no longer available.')
    got = S['load'](db, project)
    if got[0]['room'] != room: raise Refused('That project belongs to another chat.')
    if base is not None and base != got[1]['head']: raise Conflict('The project has changed since this was shown. Nothing was changed.')
    return got[0], got[1], C['upgrade'](got[2]), got[3]


def _numbered(db, project, state):
    """The state for a change that may add a field: its number is new to the whole project, so that another branch never has it for something else."""
    return dict(state, next=dict(state['next'], f=max(state['next']['f'], S['next_field'](db, project))))


def failed(db, room, project, e):
    """The dicts for the page when something was refused. With a conflict goes the project as it is now. The page waits for an answer
    to every change, so a failure of any kind is one."""
    if not isinstance(e, (Refused, ValueError)):
        traceback.print_exception(e)
        e = Refused('This could not be saved. Check that there is free space on the disk, then try again.' if isinstance(e, (sqlite3.Error, OSError))
                    else 'This could not be done.')
    out = {'error': {'kind': 'conflict' if isinstance(e, Conflict) else 'refused', 'message': str(e)}}
    if isinstance(e, Conflict):
        try: out['view'] = view(db, room, project)
        except Exception: pass
    return [{'linked': out}]


# ---- what the page is shown ----

def _text(state, f, value):
    if value is None: return None
    return C['money'](value, state['currency']) if f['type'] == 'money' else value


def _gap(state, kind):
    """Why a document of this kind cannot be saved yet, or ''."""
    for i, a in state['artifacts'].items():
        if a['kind'] == kind: return next((r['text'] for b in C['render'](state, i) for r in b['runs'] if r.get('gap')), '')
    return 'This project has no %s.' % kind


def _cited(ref, sources):
    """A reference with what is at that place now: the line, moved if it is elsewhere, and the header of a table."""
    if not ref: return None
    out = dict(ref, name=None, header=None, now=None, removed=True); s = sources.get(ref['source'])
    if not s: return out
    status, at = C['relocate'](ref, None, s['text']); lines = X['_lines'](s['text']); n = at.get('line') or 0
    out.update(name=s['name'], removed=False, status=status, line=n, now=lines[n - 1] if 0 < n <= len(lines) else None)
    if ref.get('col') and lines: out['header'] = next((l for l in lines if l.strip()), None)
    return out


def _fact(state, i, status, sources):
    f = state['fields'][i]; original = f.get('original'); first = _cited(original['ref'], sources) if original else None
    if first and (first['removed'] or first['status'] == 'stale'): first.update(earlier=True, name=original['ref'].get('name') or first['name'])   # what was read stood in an earlier version of the file
    return {'id': i, 'role': f['role'], 'label': f['label'], 'type': f['type'], 'value': f['value'], 'text': _text(state, f, f['value']), 'origin': f['origin'],
            'status': status[i], 'reason': f.get('reason') or f.get('blocked') or (C['why_missing'](f) if f['value'] is None else ''),
            'suggested': f['origin'] == 'inferred' and not f.get('confirmed'), 'ref': _cited(f.get('ref') or (C['_anchor'](f) if f['value'] is None and not original else None), sources), 'said': C['said'](f, _budget(state)),
            'original': original and {'value': original['value'], 'text': _text(state, f, original['value']), 'ref': first},
            'choices': [{'index': n, 'value': c['value'], 'text': _text(state, f, c['value']), 'ref': _cited(c['ref'], sources)} for n, c in enumerate(f.get('candidates') or [])],
            **{k: f[k] for k in ('basis', 'note') if k in f}}


def _budget(state): return next((a for a in state['artifacts'].values() if a['kind'] == 'budget'), None)


def _hints(state):
    """What is worth a look but holds nothing up: [{field, text}]. A time or a place that nothing states, and a fact that the invitation does not show."""
    out = []; new = C['accept'](state, list(state['artifacts'])); a = next(((i, a) for i, a in new['artifacts'].items() if a['kind'] == 'invitation'), None)
    if not a: return out
    used = {p['f'] for b in a[1]['blocks'] for p in b['parts'] if 'f' in p}; text = ' '.join(r['text'] for b in C['render'](new, a[0]) for r in b['runs']).casefold()
    for i, f in sorted(state['fields'].items(), key=lambda x: ('title', 'date', 'time', 'place').index(x[1]['role']) if x[1]['role'] in ('title', 'date', 'time', 'place') else 9):
        if f['role'] not in ('title', 'date', 'time', 'place') or f.get('candidates') and f['value'] is None: continue
        if f['value'] is None and i not in used: out.append({'field': i, 'text': f.get('note') or 'The files do not say %s. The invitation leaves it out until you fill it in.' % {'time': 'at what time it starts', 'place': 'where it is'}.get(f['role'], 'its ' + f['role'])})
        elif f['value'] is not None and i not in used and f['value'].casefold() not in text: out.append({'field': i, 'text': 'The invitation does not show the %s (%s).' % (f['role'], f['value'][:80])})
    return out


@functools.lru_cache(maxsize=8)
def _unread_of(files):
    return tuple((r['source'], r['line'], r['quote']) for r in X['extract']([dict(key=k, ext=e, name=n, text=t) for k, e, n, t in files])['unread'])


def _unread(state, sources):
    """The lines of the briefs that nothing was taken from and that no document shows: they can be added to one."""
    head = lambda t: t if len(t) <= 100_000 else t[:t.rfind('\n', 0, 100_000) + 1] or t[:100_000]   # 40 lines are shown at most: a long file is not read whole again for each page
    files = tuple((k, s['ext'].lower(), s['name'], head(s['text'])) for k, s in sorted(sources.items(), key=lambda x: int(x[0][1:])) if s['ext'].lower() not in X['TABLES'])
    shown = {' '.join(''.join(r['text'] for r in b['runs']).casefold().split()) for i in state['artifacts'] for b in C['render'](state, i)} if files else ()
    return [{'source': k, 'name': sources[k]['name'], 'line': n, 'text': text.strip()[:500]} for k, n, text in _unread_of(files) if ' '.join(text.casefold().split()) not in shown][:40]


def form(state, facts):
    """What the owner is asked: conflicts, values that are missing and used somewhere, suggestions, and costs that cannot be counted yet."""
    used = {p['f'] for a in state['artifacts'].values() for b in a.get('blocks', []) for p in b['parts'] if 'f' in p}
    out = []
    for f in facts:
        if f['origin'] == 'computed': continue
        why = ('total' if state['fields'][f['id']].get('total_row') else 'basis') if f['role'] == 'cost' and f['basis'] is None else \
            'conflict' if f['status'] == 'conflict' else 'missing' if f['value'] is None and (f['id'] in used or f['role'] in ('count', 'price', 'cost')) else \
            'suggested' if f['suggested'] else None
        if why: out.append(dict(f, why=why))
    return out


def view(db, room, project):
    row, branch, state, sources = check(db, room, project)
    shown = _shown(state, sources); facts = shown['fields']
    return {'room': room, 'project': project, 'title': next((f['value'] for f in facts if f['role'] == 'title' and f['value']), row['title'])[:200], 'rev': branch['head'], 'branch': branch['id'],
            'branches': [{'id': b['id'], 'name': b['name']} for b in S['branches'](db, project)], 'canUndo': branch['can_undo'], 'canRedo': branch['can_redo'],
            **shown, 'form': form(state, facts), 'needsCosts': not any(f['role'] == 'cost' for f in facts),
            'hints': _hints(state), 'unread': _unread(state, sources), 'main': S['branches'](db, project)[0]['id'], 'exports': {name: _gap(state, kind) for name, (kind, _, _) in FORMATS.items()}}


def _order(state):
    """The ids in the order they were made; the place, which older projects got later, after the time."""
    time = C['_role'](state, 'time')
    return sorted(state['fields'], key=lambda i: int(time[1:]) + .5 if i == 'f0' and time else int(i[1:]))


def _shown(state, sources):
    """What the documents of a state show, whether it is the one of now or one of the past."""
    status = C['status'](state, sources)
    facts = [_fact(state, i, status, sources) for i in _order(state)]
    _offers(state, facts, sources)
    artifacts = []
    for i, a in state['artifacts'].items():
        blocks = C['render'](state, i)
        if a['kind'] != 'budget':
            mine = {b['id']: b for b in a['blocks']}
            blocks = [dict(b, role=mine[b['block']]['role'], pinned=mine[b['block']]['pinned'], parts=mine[b['block']]['parts']) for b in blocks]
        artifacts.append({'id': i, 'kind': a['kind'], 'outOfDate': C['out_of_date'](state, i), 'blocks': blocks, **{k: a[k] for k in ('style', 'slides') if k in a}})
    return {'currency': state['currency'], 'wording': state.get('wording'), 'language': state.get('language'), 'words': C['words'](_budget(state)),
            'sources': [{'key': k, **({'name': sources[k]['name'], 'text': sources[k]['text'], 'removed': False} if k in sources else {'name': None, 'text': None, 'removed': True})}
                        for k in sorted(state['sources'], key=lambda k: int(k[1:]))],
            'fields': facts, 'artifacts': artifacts}


def _offers(state, facts, sources):
    """What a changed source line says now, for the owner to take or leave."""
    offers = _offered(state, sources) if any(_changed(f['role'], f['status']) for f in facts) else {}
    for f in facts:
        offer, at = offers.get(f['id'], (None, None))
        if offer: f['offer'] = offer
        if at and at.get('line'): f['lineNow'] = at['quote']


def _changed(role, status): return status == 'stale' or role == 'title' and status == 'moved'   # a title that moved down has another one above it


PAID = {'per_head': 'paid per person', 'once': 'paid once', None: 'and you say how it is paid'}


def _offered(state, sources):
    """{field: ({value, text, basis?} or None, the line it stands for now)} for each value whose line has changed. Costs may share a name: an
    amount is offered only when one line of that name is left that no other cost stands on, and one cost is looking for it. basis is there only
    when the line says something else about how it is paid; None: it does not say it, so that it is asked."""
    status = C['status'](state, sources); read, out = {}, {}
    anchors = {i: r for i, f in state['fields'].items() if (r := C['_anchor'](f)) and r['source'] in sources and f['value'] is not None}
    for i, ref in anchors.items():
        f = state['fields'][i]
        if not _changed(f['role'], status[i]): continue
        key = ref['source']; found = None
        if key not in read: read[key] = X['extract']([sources[key]])
        if f['role'] == 'cost':
            same = [g for g, r in anchors.items() if state['fields'][g]['role'] == 'cost' and state['fields'][g]['label'] == f['label'] and r['source'] == key]
            held = {C['relocate'](anchors[g], None, sources[key]['text'])[1]['line'] for g in same if status[g] != 'stale'}
            free = [c for c in read[key]['costs'] if c['label'] == f['label'] and c['ref']['line'] not in held]
            if len(free) == 1 and sum(status[g] == 'stale' for g in same) == 1: found = free[0]
        else: found = read[key]['fields'].get(f['role'])
        offer = None
        if found and found['value'] is not None and not (found.get('total_row') and not f.get('total_row')):
            value = C['read_value'](f['type'], found['value'], state['currency']); basis = C['SAID'].get(found.get('basis'), found.get('basis'))
            other = f['role'] == 'cost' and basis != f['basis'] and not (basis is None and f.get('paid') == 'owner')
            if value != f['value'] or other: offer = {'value': value, 'text': _text(state, f, value) + (', ' + PAID[basis] if other else ''), **({'basis': basis} if other else {})}
        line = found and found['ref']
        out[i] = offer, dict(line, text=X['_lines'](sources[key]['text'])[line['line'] - 1]) if line else {'source': key, 'line': None, 'col': None, 'quote': ''}
    return out


# ---- evidence ----

def _formula(state, i, say):
    """A formula of the recipe in words, `say` giving what stands for a field."""
    f = state['fields'][i]; text = f.get('formula')
    if not text or f['role'] == 'surplus_word': return ''
    if m := re.fullmatch(r'sum\((.*)\)', text): return ' + '.join(say(n) for n in m[1].split(', ') if n) or '0'
    if m := re.fullmatch(r'breakeven\((\w+), (\w+), (\w+)\)', text):
        price, each, fixed = (say(n) for n in m.groups())
        return '%s / (%s - %s), rounded up to a whole number' % (fixed, price, each)
    return re.sub(r'\bf\d+\b', lambda m: say(m[0]), text).replace(' * ', ' × ')


def evidence(state, i, sources):
    """A value, how it was worked out, and every value it comes from, down to the lines of the sources."""
    if not isinstance(i, str) or i not in state['fields']: raise ValueError('There is no such value.')
    status = C['status'](state, sources); seen = []
    def walk(i):
        if i in seen or i not in state['fields']: return
        seen.append(i)
        if formula := state['fields'][i].get('formula'):
            for n in sorted(C['F']['refs'](formula), key=lambda n: int(n[1:])): walk(n)
    walk(i)
    def one(i):
        value = lambda n: _text(state, state['fields'][n], state['fields'][n]['value']) or '?'
        return dict(_fact(state, i, status, sources), words=_formula(state, i, lambda n: state['fields'][n]['label']), numbers=_formula(state, i, value))
    return dict(one(i), inputs=[one(n) for n in seen[1:]])


# ---- ops ----

def handle(db, room, op, data=None, base=None, project=None):
    """The dicts for the page for one op. 'start' and 'stop' belong to the app, which has the files and the model."""
    try: return [{'linked': _handle(db, room, op, data, base, project)}]
    except (Refused, ValueError) as e: return failed(db, room, project, e)


def _handle(db, room, op, data, base, project):
    if not isinstance(op, str) or op not in OPS: raise ValueError('This request is not known.')
    need, may, based = OPS[op]; d = _data(data, need, may)
    if op == 'list': return {'list': {'room': room, 'projects': S['projects'](db, room)}}
    if based and not _whole(base): raise ValueError('This request does not say what it was made for.')
    _, branch, state, sources = check(db, room, project, base if based else None)
    now = lambda: {'view': view(db, room, project)}
    def changed_by(changes):
        adds = any(c['kind'] == 'cost' and 'id' not in c for c in _changes(changes))
        return C['change'](_numbered(db, project, state) if adds else state, _resolved(state, changes, sources), sources)
    def save(new, kind):
        if new != state: S['commit'](db, project, base, new, kind)
        return now()
    if op == 'open': return now()
    if op == 'form':
        if 'changes' not in d: return now()
        if not _whole(base): raise ValueError('This request does not say what it was made for.')
        check(db, room, project, base)
        # documents that were up to date take the values filled in here; one that the owner holds back stays held back
        current = [i for i in state['artifacts'] if not C['out_of_date'](state, i)]
        return save(C['accept'](changed_by(d['changes'])[0], current), 'form')
    if op == 'preview':
        new, changed = changed_by(d['changes'])
        return {'preview': dict(C['diff'](state, new), project=project, base=base, changed=sorted(changed, key=lambda i: int(i[1:])))}
    if op in ('apply', 'refresh'):
        new = changed_by(d.get('changes', []))[0]
        return save(C['accept'](new, _names(d['accept'])), op)
    if op == 'undo': S['undo'](db, project, base); return now()
    if op == 'redo': S['redo'](db, project, base); return now()
    if op == 'checkpoint':
        if not isinstance(d['label'], str): raise ValueError('Give the checkpoint a name.')
        S['checkpoint'](db, project, base, d['label']); return {'checkpoints': {'project': project, 'list': S['checkpoints'](db, project)}, **now()}
    if op == 'versions':   # what the documents showed before, oldest first. Only the last one has the text of its files: the others would send it again and again.
        most = d.get('most', 12)
        if not _whole(most) or most > 24: raise ValueError('This request cannot be read.')
        had = S['past'](db, project, most); out = []
        for n, (rev, kind, at, label, was, files) in enumerate(had):
            seen = _shown(C['upgrade'](was), files)
            if n: seen['sources'] = [dict(s, text=None) for s in seen['sources']]
            out.append({'rev': rev, 'kind': kind, 'at': at, 'label': label, 'view': seen})
        return {'versions': {'room': room, 'project': project, 'rev': branch['head'], 'branch': branch['id'], 'title': S['load'](db, project)[0]['title'], 'list': out[::-1]}}
    if op == 'checkpoints': return {'checkpoints': {'project': project, 'list': S['checkpoints'](db, project)}}
    if op == 'restore':
        if not _whole(d['rev']): raise ValueError('That point in the history of the project is not there.')
        S['restore'](db, project, base, d['rev']); return now()
    if op == 'compare':
        if len(d) != 1: raise ValueError('This request cannot be read.')
        if 'rev' in d:   # from that point to now
            if not _whole(d['rev']): raise ValueError('That point in the history of the project is not there.')
            pair = C['upgrade'](S['read'](db, project, d['rev'])), state
        else:   # from the branch that is open to the other one
            head = next((b['head'] for b in S['branches'](db, project) if type(d['branch']) is int and b['id'] == d['branch']), None)
            if head is None: raise ValueError('That branch is not there.')
            pair = state, C['upgrade'](S['read'](db, project, head))
        return {'compare': dict(C['diff'](*pair, proposed=False), project=project, **d, views=[_shown(s, S['sources_of'](db, project, s)) for s in pair])}
    if op == 'branch':
        if not isinstance(d['name'], str) or not d['name'].strip(): raise ValueError('Give the branch a name.')
        if d['name'].strip()[:64].casefold() in (b['name'].casefold() for b in S['branches'](db, project)): raise ValueError('There is a branch with that name already. Give this one another name.')
        new = None
        if d.get('changes'):
            new = changed_by(d['changes'])[0]; new = C['accept'](new, list(new['artifacts']))
        S['branch'](db, project, base, d['name'], new); return now()
    if op == 'switch':
        if not _whole(d['branch']): raise ValueError('That branch is not there.')
        S['switch'](db, project, d['branch']); return now()
    if op in ('renameBranch', 'deleteBranch', 'adopt'):
        if not _whole(d['branch']): raise ValueError('That branch is not there.')
        if op == 'renameBranch':
            if not isinstance(d['name'], str) or not d['name'].strip(): raise ValueError('Give the branch a name.')
            if d['name'].strip()[:64].casefold() in (b['name'].casefold() for b in S['branches'](db, project) if b['id'] != d['branch']): raise ValueError('There is a branch with that name already. Give this one another name.')
            S['rename_branch'](db, project, d['branch'], d['name'])
        elif op == 'deleteBranch': S['delete_branch'](db, project, d['branch'])
        else: S['adopt'](db, project, base, d['branch'])
        return now()
    if op == 'evidence': return {'evidence': dict(evidence(state, d['id'], sources), project=project)}
    if op == 'removeSource':
        if not isinstance(d['key'], str): raise ValueError('There is no such source.')
        return save(C['change'](state, [{'kind': 'remove_source', 'key': d['key'], 'was': (sources.get(d['key']) or {}).get('name')}], sources)[0], 'remove_source')
    S['delete'](db, project)
    return {'list': {'room': room, 'projects': S['projects'](db, room)}}


def _added(state, old, new):
    """(the cost lines of a replaced table that no cost of the project answers for, the costs without an amount that a line gives one to now).
    A line the old file had is not new, even if the owner removed it; one that changed belongs to the cost that quotes the old line, or to the one
    whose amount the owner wrote over."""
    if new['ext'] not in X['TABLES']: return [], []
    costs = X['extract']([new])['costs']; was = [(c['label'], c['basis'], c['value']) for c in X['extract']([old])['costs']] if old else []
    left = []
    for c in costs:
        said = c['label'], c['basis'], c['value']
        if said in was: was.remove(said)
        else: left.append(c)
    # as the costs stand against the new text, also for a file that had been removed
    status = C['status'](dict(state, sources={**state['sources'], new['key']: {'row': 0}}), {new['key']: new}); mine = {}
    for i, f in state['fields'].items():
        if f['role'] == 'cost': mine[i] = C['_anchor'](f)
    held = {C['relocate'](r, None, new['text'])[1]['line'] for i, r in mine.items() if r and r['source'] == new['key'] and state['fields'][i]['value'] is not None and status[i] in ('ok', 'moved')}
    left = [c for c in left if c['ref']['line'] not in held]; filled = []
    for i, r in mine.items():
        f = state['fields'][i]
        if f['value'] is None and 'original' not in f and (not r or r['source'] == new['key']):   # its amount could not be read, or nobody has given one
            if same := next((c for c in [*left, *costs] if c['label'] == f['label'] and c['ref']['line'] not in held), None):
                filled.append(dict({k: same.get(k) for k in ('value', 'ref', 'note')}, id=i, **({} if f.get('paid') == 'owner' or f.get('total_row') or same['total_row'] else {'basis': same['basis']}))); held.add(same['ref']['line'])
                if same in left: left.remove(same)
        elif r and r['source'] == new['key'] and status[i] == 'stale':
            if same := next((c for c in left if c['label'] == f['label']), None): left.remove(same)
    return left, filled


def _stated(state, sources):
    """(the facts that had no value, or two, and that the files settle now, {slot: what all files say about it} for those that have one)."""
    read = X['extract'](list(sources.values()))['fields']; out = []
    for i, f in state['fields'].items():
        got = read.get(f['role'])
        if f['role'] == 'cost' or f['origin'] == 'computed' or f['value'] is not None or 'original' in f or not got: continue
        if got['value'] is not None: out.append({'id': i, 'value': got['value'], 'ref': got['ref']})
        elif got['candidates']: out.append({'id': i, 'candidates': got['candidates'], 'ref': None})
    return out, {k: read[k] for k in ('date', 'time', 'place', 'count', 'price')}


def replace_source(db, room, project, base, key, file):
    """file: {name, ext, text, sha256} as for begin(). The values stay; those whose quoted line changed show as stale, and those about which the
    files now say two things are asked again."""
    try:
        _, _, state, sources = check(db, room, project, base)
        _whole_file(file)
        added, filled, said = [], [], {}
        if key in state['sources']:
            if key not in sources and (was := S['before'](db, project, key)) is not None: state = C['quoted'](state, key, was)   # removed by a version that did not keep the lines
            source = {'key': key, 'name': file['name'], 'ext': file['ext'].lower(), 'text': file['text']}
            if X['other_currency'](source, state['currency']):
                raise Refused('The new file uses another currency than this project (%s). Nothing was changed. Start a new project for it.' % (state['currency']['code'] or state['currency']['sign'].strip()))
            added, filled = _added(state, sources.get(key), source)
            if source['ext'] not in X['TABLES']: filled, said = _stated(state, {**sources, key: source})
        new = C['change'](_numbered(db, project, state) if added else state, [{'kind': 'replace_source', 'key': key, 'source': {'text': file['text']}, 'added': added, 'filled': filled, 'said': said, 'was': (sources.get(key) or {}).get('name')}], sources)[0]
        S['commit'](db, project, base, new, 'replace_source', [dict(file, key=key)])
        return [{'linked': {'view': view(db, room, project)}}]
    except (Refused, ValueError) as e: return failed(db, room, project, e)


def export_bytes(db, project, format):
    """(filename, bytes) of one document with the values last accepted."""
    if not isinstance(format, str) or format not in FORMATS: raise ValueError('This kind of file cannot be made.')
    row, _, state, _ = S['load'](db, project); state = C['upgrade'](state)
    if db.execute("select 1 from rooms where id=? and local like 'mended%'", (row['room'],)).fetchone():   # store.held()
        raise Refused('This chat was not allowed to leave this computer yet.')
    kind, make, name = FORMATS[format]
    if why := _gap(state, kind): raise Refused('This cannot be saved yet. ' + why)
    return name, E[make](state)


# ---- starting a project ----

def request_of(data):
    """(request, ids of the attachments) from the data of 'start'."""
    d = _data(data, ('request', 'staged'), ())
    if not isinstance(d['request'], str) or not isinstance(d['staged'], list) or not 0 < len(d['staged']) <= FILES or not all(isinstance(i, str) for i in d['staged']) \
            or len(set(d['staged'])) != len(d['staged']): raise ValueError('Attach the brief and the cost sheet first.')
    return d['request'].strip()[:2000], d['staged']


def _whole_file(f):
    if not isinstance(f, dict) or not all(isinstance(f.get(k), str) for k in ('name', 'ext', 'text')) or not f['text'].strip():
        raise ValueError('One of the files has no text that can be read.')


def begin(files, request):
    """The job for files that were read: [{name, ext, text, sha256}]. job['prompts'] are for the model of this computer."""
    if not 0 < len(files) <= FILES: raise ValueError('Attach the brief and the cost sheet first.')
    for f in files: _whole_file(f)
    sources = [dict({k: f[k] for k in ('name', 'text')}, ext=f['ext'].lower(), key='s%d' % n, sha256=f.get('sha256') or '') for n, f in enumerate(files, 1)]
    draft = X['extract'](sources, request)
    asked = (('extract', X['extraction_prompt'](sources, draft), 600), ('wording', X['wording_prompt'](draft, request), 900))
    return {'request': request, 'sources': sources, 'draft': draft, 'prompts': [{'name': n, 'text': t, 'limit': most} for n, t, most in asked if t]}


def finish(db, room, job, outputs):
    """Makes the project of a chat. outputs: {prompt name: reply of the model}; {} without a model. What a reply says is used only as far as linked_extract.py bears it out."""
    try:
        draft, sources = job['draft'], job['sources']
        if outputs.get('extract'): draft = X['validate_suggestions'](outputs['extract'], sources, draft)
        wording = X['validate_wording'](outputs.get('wording'), draft); language = C['language']([s.get('text') for s in sources if s.get('ext') not in X['TABLES']])
        if language == 'ne':   # words of another language are not mixed into a Nepali document
            said = lambda lines: all(X['DEVA'].search(l) or not re.search(r'[^\W\d_]', re.sub(r'\{\w+\}', '', l)) for l in lines)
            wording = {'invitation': wording['invitation'] if wording['invitation'] and said(wording['invitation']) else None, 'slides': [s if s and said([s['title'], *s['lines']]) else None for s in wording['slides']]}
        state = C['upgrade'](C['build'](dict(draft, sources=[{'key': s['key']} for s in sources], language=language), wording))
        state['wording'] = {'invitation': bool(wording['invitation']), 'slides': [bool(s) for s in wording['slides']]}   # False: the plain template
        title = next(f['value'] for f in state['fields'].values() if f['role'] == 'title')
        project = S['create'](db, room, (title or 'Project')[:60], state, sources)
        return [{'linked': {'view': view(db, room, project), 'started': True}}]
    except (Refused, ValueError) as e: return failed(db, room, None, e)
