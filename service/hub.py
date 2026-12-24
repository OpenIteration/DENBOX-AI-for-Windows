"""Finds GGUF models on Hugging Face: a search, and what one repository holds. Nothing is downloaded here.

It goes online only when the person opens the catalogue in Preferences, Model, and talks to huggingface.co alone, over HTTPS with the usual checks. It sends the
words of the search and names of models, no account, no key and nothing about the person or the PC. What comes back is somebody else's text: only fields of
the expected kind and length are used, and nothing of it is run. The rules are those of the Mac app (models.py there), which also finds MLX models."""
import http.client, json, os, re, time, urllib.error, urllib.parse, urllib.request

import backends, doctor, memory, online
from pick import best, readings

HUB = 'https://huggingface.co'
REPO = re.compile(r'[A-Za-z0-9][A-Za-z0-9._-]{0,95}/[A-Za-z0-9][A-Za-z0-9._-]{0,95}')
FILE = re.compile(r'(?!.*(^|/)\.)[A-Za-z0-9_-][A-Za-z0-9._-]*(/[A-Za-z0-9_-][A-Za-z0-9._-]*)*')   # no part starts with a dot: no '..', no hidden file
COMMIT, SHA = re.compile('[0-9a-f]{40}'), re.compile('[0-9a-f]{64}')
LABEL = re.compile(r'(?:^|[-_.])((?:UD-|i1-)?(?:I?Q\d(?:_[A-Z0-9]+)*|TQ\d_\d|BF16|F16|F32|MXFP4))(?=$|[-_.])', re.I)   # how strongly a file is compressed, as its name says
# Bits for each number of a model, about, as llama.cpp's own page about compression gives them. Only for the size in the list, where the real one is not published.
BITS = {'Q2_K': 3.2, 'Q3_K_S': 3.6, 'Q3_K_M': 4.0, 'Q3_K_L': 4.3, 'Q4_0': 4.7, 'Q4_K_S': 4.7, 'Q4_K_M': 4.9, 'Q5_0': 5.6, 'Q5_K_S': 5.6, 'Q5_K_M': 5.7, 'Q6_K': 6.6, 'Q8_0': 8.5, 'F16': 16, 'BF16': 16, 'F32': 32}
MOST, PAGES, KEEP = 16 << 20, 5, 600   # bytes of one answer; pages of the hub for one page here; seconds an answer is used again
SPARE = 2 << 30   # bytes that stay free on the disk
UNREAD = 'Hugging Face sent an answer that could not be read. Try again.'
SWITCHED_OFF = 'Going online is switched off for this copy of DENBOX AI, so nothing can be downloaded.'
OFFLINE = 'No connection to Hugging Face. Check your internet connection and try again.'


class HubError(ValueError):
    """The text is for the person."""


class Straight(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *_): raise HubError('Hugging Face sent DENBOX AI to another address, so nothing was read.')


opener = online.Opener(Straight)
kept, cursors = {}, {}   # address → (when, answer, where the next page starts); (words, page) → where it starts


def named(repo): return isinstance(repo, str) and bool(REPO.fullmatch(repo))


def barred():
    """Whether DENBOX_NO_NET is set, as in the checks of the app: then nothing is asked or downloaded, whatever else is wrong. It can only refuse."""
    return bool(os.environ.get('DENBOX_NO_NET'))


def get(path, **query):
    """(when it was fetched, the answer, the mark of the next page or None)."""
    url = f'{HUB}/api/models{path}' + ('?' + urllib.parse.urlencode(query, doseq=True) if query else '')
    if (old := kept.get(url)) and time.time() - old[0] < KEEP: return old
    if barred(): raise HubError(SWITCHED_OFF)
    try:
        with opener.open(urllib.request.Request(url, headers={'User-Agent': 'DENBOX-AI/1.0 (model hub)'}), timeout=20) as r:
            raw, link = r.read(MOST + 1), r.headers.get('Link', '')
        if len(raw) > MOST: raise HubError(UNREAD)
        new = (time.time(), json.loads(raw), following(link))
    except urllib.error.HTTPError as e:
        raise HubError({401: 'That model is not public, or it was not found.', 403: 'This model needs access approval on Hugging Face.', 404: 'That model was not found.',
                        429: 'Hugging Face is limiting requests. Wait a few minutes and try again.'}.get(e.code, f'Hugging Face answered {e.code}. Try again later.')) from None
    except online.Refused as e: raise HubError(str(e)) from None
    except (OSError, http.client.HTTPException): raise HubError(OFFLINE) from None
    except HubError: raise
    except (ValueError, RecursionError): raise HubError(UNREAD) from None
    for k in [k for k, v in list(kept.items()) if time.time() - v[0] >= KEEP or len(kept) > 60]: kept.pop(k, None)
    kept[url] = new
    return new


def following(link):
    """The mark of the next page. Only the mark is taken out of the address they send, never the address."""
    for address, rel in re.findall(r'<([^>]+)>\s*;\s*rel="?([a-z]+)', link or ''):
        mark = urllib.parse.parse_qs(urllib.parse.urlsplit(address).query).get('cursor', [''])[0] if rel == 'next' else ''
        if 0 < len(mark) <= 4096: return mark
    return None


part = lambda v: v if isinstance(v, dict) else {}
many = lambda v: v if isinstance(v, list) else []
word = lambda v, most=60: v if isinstance(v, str) and re.fullmatch(r'[\w. /:+-]{1,%d}' % most, v) else None
number = lambda v, most=1 << 53: v if type(v) is int and 0 <= v < most else None
base = lambda n: n.rsplit('/', 1)[-1]
label = lambda stem: ([m[1].upper() for m in LABEL.finditer(base(stem))] or [None])[-1]


def search(text='', kind='', sort='downloads', page=0):
    """One page of the list for the person: dict(rows, more, at, saved, warning)."""
    text, page = ' '.join(str(text).split())[:80], page if type(page) is int and 0 <= page < 50 else 0
    q = dict(search=text, filter='gguf', sort=sort if sort in ('downloads', 'likes', 'lastModified') else 'downloads', direction='-1', limit='30',
             expand=['downloads', 'gated', 'gguf', 'lastModified', 'likes', 'pipeline_tag', 'sha', 'siblings', 'tags'])
    if kind in ('text-generation', 'image-text-to-text'): q['pipeline_tag'] = kind
    this = (text, q.get('pipeline_tag'), q['sort'])
    if page and (*this, page) not in cursors: raise HubError('Search once more to see more models.')
    mark, rows, at = cursors.get((*this, page)) if page else None, {}, time.time()
    for _ in range(PAGES):   # their pages also hold other kinds of model, so one page here may need a few of them
        when, got, mark = get('', **q, **(dict(cursor=mark) if mark else {}))
        if not isinstance(got, list): raise HubError(UNREAD)
        at = min(at, when)
        rows |= {r['repo']: r for d in got if (r := row(part(d)))}
        if not mark or len(rows) >= 20: break
    if len(cursors) > 200: cursors.clear()
    if mark: cursors[(*this, page + 1)] = mark
    return dict(rows=list(rows.values()), more=bool(mark), at=at, saved=False, warning=None)


def row(d):
    """One model of the list, or None for what cannot answer messages. What is not known stays None and is called unknown."""
    repo = d.get('id')
    if not isinstance(repo, str) or not REPO.fullmatch(repo) or d.get('pipeline_tag') not in ('text-generation', 'image-text-to-text', None): return None
    arch, count = word(part(d.get('gguf')).get('architecture')), number(part(d.get('gguf')).get('total'))
    if arch in doctor.shared()['GGUF_NOT_CHAT']: return None
    labels = {label(f['rfilename'][:-5]) for f in map(part, many(d.get('siblings'))) if isinstance(f.get('rfilename'), str) and FILE.fullmatch(f['rfilename']) and f['rfilename'].lower().endswith('.gguf') and 'mmproj' not in f['rfilename'].lower()}
    bits = [BITS[l.removeprefix('UD-').removeprefix('I1-')] for l in labels if l and l.removeprefix('UD-').removeprefix('I1-') in BITS]
    size = int(count * min(bits) / 8) if count and bits else None   # the smallest one
    blocked = 'Needs access approval from its publisher.' if d.get('gated') else unread(arch) if arch else ''
    return dict(repo=repo, format='GGUF, smallest file', weightBytes=size, weightCeiling=size, downloads=number(d.get('downloads')), likes=number(d.get('likes')), updated=word(d.get('lastModified')), pipeline=d.get('pipeline_tag'), gated=bool(d.get('gated')),
                license=next((t[8:] for t in many(d.get('tags')) if word(t, 80) and t.startswith('license:')), None), commit=d['sha'] if COMMIT.fullmatch(str(d.get('sha'))) else None, architecture=arch, tested='untested', testedText='', fits=fits(size), blocked=blocked)


def unread(arch): return '' if arch in doctor.shared()['GGUF_ARCHS'] else f'The built-in llama.cpp engine does not support this kind of model ({arch}).'


def fits(size):
    """within: there is room now, also for a usual conversation of most models. over: this PC has too little in all. Otherwise it is not known."""
    now, total = memory.free()
    if not size or total is None: return 'unknown'
    return 'over' if bare(size) > total else 'within' if bare(size) + memory.CONTEXT * (128 << 10) <= now else 'unknown'


def bare(size): return memory.need(dict(weights=size, each=None), 0)   # without the conversation: the list does not say how much that takes


def details(repo, free=None, revision='main'):
    """What a repository holds in one exact revision, with its GGUF variants. `free`: bytes free on the disk."""
    if not named(repo) or not (revision == 'main' or COMMIT.fullmatch(revision)): raise HubError('That is not the name of a model on Hugging Face.')
    _, d, _ = get(f'/{repo}/revision/{revision}', blobs='true')
    d = part(d)
    commit = str(d.get('sha'))
    if not COMMIT.fullmatch(commit) or not isinstance(d.get('siblings'), list): raise HubError(UNREAD)
    if revision not in ('main', commit): raise HubError('Hugging Face answered with another revision than the one that was asked for.')
    files = [dict(name=f['rfilename'], size=number(f.get('size')), sha256=sha if SHA.fullmatch(sha := str(part(f.get('lfs')).get('sha256'))) else None) for f in map(part, d['siblings']) if isinstance(f.get('rfilename'), str) and FILE.fullmatch(f['rfilename'])]
    card, gguf = part(d.get('cardData')), part(d.get('gguf'))
    given = card.get('license_name') if card.get('license') == 'other' and card.get('license_name') else card.get('license')
    made = card.get('base_model')
    info = dict(repo=repo, commit=commit, publisher=repo.split('/')[0], license=', '.join(l for l in (given if isinstance(given, list) else [given])[:3] if word(l, 80)) or None, gated=bool(d.get('gated')), source=f'{HUB}/{repo}/tree/{commit}',
                made_from=[m for m in (made if isinstance(made, list) else [made]) if isinstance(m, str) and REPO.fullmatch(m)][:3], architecture=word(gguf.get('architecture')), context=number(gguf.get('context_length'), 10 ** 9), files=[f for f in files if f['name'].lower().endswith('.gguf')])
    found = variants(info, free)
    return info | dict(variants=found, status='unknown', reasons=[] if found else ['There is no GGUF model in this repository, and the engine on Windows needs one. Many models have a second page with GGUF in its name.'], kind='text', size=None, card='', storage=None, tested='')


def recommended():
    """For the top of the catalogue, without asking anybody: the model for this PC, out of those that were tried on Windows."""
    m, _ = best(backends.MODELS, readings())
    return dict(repo=m['repo'], tier='small', commit=m['commit'], size=m['size'], license=m['license'], status='supported', reasons=[], note='It was tried on Windows. ' + m['note'])


def variants(info, free=None):
    """The models in a repository, smallest first. One in numbered parts is one entry with all its files."""
    D, arch, sets = doctor.shared(), info['architecture'], {}
    for f in info['files']:
        name = base(f['name']).lower()
        if 'imatrix' in name or 'mmproj' in name: continue   # a help for making variants; the part of a model that sees pictures
        m = D['GGUF_SHARD'].match(f['name'])
        sets.setdefault((m[1], int(m[3])) if m else (f['name'][:-5], 1), {})[int(m[2]) if m else 1] = f
    common = ['Needs access approval from its publisher on Hugging Face.'] if info['gated'] else []
    if arch in D['GGUF_NOT_CHAT']: common.append(f'A model of type {arch} does not answer messages.')
    elif arch and unread(arch): common.append(unread(arch))
    labels, out = [label(stem) for stem, _ in sets], []
    for (stem, total), parts in sets.items():
        files, bad, doubt = [parts[i] for i in sorted(parts)], list(common), [] if arch else ['The repository does not say what kind of model it is.']
        if set(parts) != set(range(1, total + 1)): bad.append(f'It has {total} parts, and {len(set(range(1, total + 1)) - set(parts))} of them are not in the repository.')
        if any(f['size'] == 0 for f in files): bad.append('One of its files is empty.')
        if any(f['size'] is None for f in files): doubt.append('Its size is not published.')
        if not all(f['sha256'] for f in files): doubt.append('No checksum is published for it, so a download could not be checked.')
        size = sum(f['size'] for f in files) if all(f['size'] for f in files) and not bad[len(common):] else None
        room = fits(size)
        if room == 'over': bad.append('It needs more memory than this PC has.')
        if len(files) != 1 or files[0]['sha256'] not in {m['sha256'] for m in backends.MODELS}: doubt.append('This version of DENBOX AI cannot open it. It can open only ' + ' and '.join(m['name'] for m in backends.MODELS) + ' so far.')
        name = l if (l := label(stem)) and labels.count(l) == 1 else base(stem)
        out.append(dict(id=files[0]['name'], label=name, name=base(stem), files=[f['name'] for f in files], parts=total, size=size, need=size and round(bare(size) / 2 ** 30, 1), fits=room, picture=None, pictureWhy='',
                        storage=space(size, free) if size and free is not None else None, status='incompatible' if bad else 'unknown' if doubt else 'supported', reasons=bad + doubt))
    return sorted(out, key=lambda v: (v['size'] is None, v['size'] or 0, v['name']))


def space(size, free, have=0):
    need = max(0, size - have) + SPARE
    return dict(required=need, shortfall=max(0, need - free))


def pick(info, id):
    """The files of one variant, and no others: [{name, size, sha256}], in the order of its parts. For a download of exactly this revision."""
    v = next((v for v in info['variants'] if v['id'] == id), None)
    if not v: raise HubError('That variant is not in this revision of the model.')
    if v['status'] != 'supported': raise HubError(' '.join(v['reasons']))
    files = {f['name']: f for f in info['files']}
    return [files[n] for n in v['files']]
