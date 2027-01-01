"""Which engine runs a model on Windows, by ID, and what each engine can do. This is the one list; the Mac app has its own (backends.py there).

A record of a chosen model whose ID is missing, damaged or not in the list runs nothing. There is no default engine and no fallback, only a
sentence for the person. Nothing here loads a model or starts a program: files are only named, and of some the first bytes are read."""
import hashlib, json, ntpath, os, pathlib, re, secrets, shutil

import cloud, places, servers

ACTIVE = 'active-model.json'   # in the data folder: {"runtime": ID, "path": full path of the .gguf file}, or the record of a model in another program or in the cloud, see servers.py and cloud.py
APP = pathlib.Path(__file__).resolve().parent.parent
OWN = 'builtin', 'engine-kept'   # where the files of the built-in engine lie, in the app and in the data folder (builtin.py). They are no model for the chat
ENGINES = {   # `can`: only what a test on Windows has shown. A new engine gets an ID of its own, also for another kind of graphics card
    'llama-cpu': dict(name='the built-in llama.cpp engine, on the processor', program='engine/llama-server.exe', format='GGUF', can=frozenset(('text', 'stop'))),
}
# The models that the app may open, choose by itself and download. One gets in only after it has passed engines/answer.ps1 on Windows (docs/ENGINES.md). A file that
# is none of them, byte for byte, is not opened (docs/proposals/own-model-files.md). `each`: bytes for one token of context, see memory.py.
MODELS = [
    dict(repo='Qwen/Qwen3-0.6B-GGUF', commit='23749fefcc72300e3a2ad315e1317431b06b590a', name='Qwen3-0.6B-Q8_0', say='Qwen3 0.6B', size=639446688, each=114688, license='apache-2.0', licence='Apache 2.0',
         sha256='9465e63a22add5354d9bb4b99e90117043c7124007664907259bd16d043bb031', note='It is quick, but it knows little, and its answers are simple and often wrong.'),
    dict(repo='Qwen/Qwen3-1.7B-GGUF', commit='90862c4b9d2787eaed51d12237eafdfe7c5f6077', name='Qwen3-1.7B-Q8_0', say='Qwen3 1.7B', size=1834426016, each=114688, license='apache-2.0', licence='Apache 2.0',
         sha256='061b54daade076b5d3362dac252678d17da8c68f07560be70818cace6590cb1a', note='It is slower than the smallest one and knows more, and it is still often wrong.'),
    dict(repo='Qwen/Qwen3-4B-GGUF', commit='bc640142c66e1fdd12af0bd68f40445458f3869b', name='Qwen3-4B-Q4_K_M', say='Qwen3 4B', size=2497280256, each=147456, license='apache-2.0', licence='Apache 2.0',
         sha256='7485fe6f11af29433bc51cab58009521f205840f5b4ae3a32fa7f92e8534fdf5', note='The largest one of this version, and the slowest. It can still be wrong about facts.'),
]
ON_MAC = {'bundled': 'MLX', 'omlx': 'MLX', 'llama': 'GGUF'}   # IDs of the Mac app, which may come with a copied data folder
AGAIN = ' Choose a model again.'
NONE = 'No AI model is chosen yet. Download it, or choose its file, in Preferences, Model.'
DAMAGED = 'The record of the chosen model is damaged, so nothing was loaded.' + AGAIN
HEAD, SETTINGS = 1 << 23, 1 << 20   # bytes read at most, of the table in a safetensors file and of a settings file
PART = re.compile(r'(.+)-(\d{5})-of-(\d{5})\.gguf', re.I)


class EngineError(ValueError):
    """The model cannot run. The text is for the person."""


class NoEngine(EngineError):
    """Nothing is wrong with a choice: none was made, or this copy of the app has no engine."""


def able(engine, *needs):
    """Whether this engine can do all of that. An unknown engine can do nothing."""
    return isinstance(engine, str) and engine in ENGINES and ENGINES[engine]['can'].issuperset(needs)


def fault(entry):
    """What is wrong with a record, or ''. Only the record itself is looked at, not the disk."""
    if not isinstance(entry, dict): return DAMAGED
    id = entry.get('runtime')
    if not isinstance(id, str) or not id: return 'The record of this model does not say which engine runs it, so nothing was loaded.' + AGAIN
    if ON_MAC.get(id) == 'MLX': return 'The chosen model is in the MLX format, which only Macs with an Apple chip can run, so nothing was loaded. Windows needs a GGUF version of it.'
    if id == cloud.RUNTIME: return cloud.fault(entry)
    if id not in ENGINES and id in servers.shared()['KINDS']: return servers.fault(entry)
    if id in ON_MAC: return 'This model was chosen in the Mac app, so nothing was loaded. Choose its file on this PC.'
    if id not in ENGINES: return 'This model is recorded for an engine that DENBOX AI for Windows does not have (“%s”), so nothing was loaded.' % ''.join(c for c in id if c.isprintable())[:24] + AGAIN
    path = entry.get('path')
    if set(entry) != {'runtime', 'path'} or not isinstance(path, str) or not path.lower().endswith('.gguf'): return DAMAGED
    try: places.written(path)
    except places.Refused: return DAMAGED
    return ''


def tokens(*texts):
    """A careful count, for specialist.py: a price is named by it."""
    import attach   # it is read when this is asked, because it needs parts that begin with this one
    return min(1 << 15, sum(attach.tokens(t) for t in texts))


def chosen(*needs):
    """The checked record of the chosen model, with its `name` and, unless another program has it, its real place. `needs`: what the engine must be able to do for this question."""
    try:
        with open(ACTIVE, 'rb') as f: entry = json.loads(f.read(SETTINGS).decode('utf-8'))
    except FileNotFoundError: raise NoEngine(NONE) from None
    except (OSError, ValueError, RecursionError): raise EngineError(DAMAGED) from None
    if entry == {'runtime': 'none'}: raise NoEngine(NONE)
    if bad := fault(entry): raise EngineError(bad)
    if 'path' not in entry:
        if not servers.CAN.issuperset(needs): raise EngineError('A model of another program cannot do that.')
        return entry | dict(name=entry['model'])
    engine = ENGINES[entry['runtime']]
    if not able(entry['runtime'], *needs): raise EngineError(f'The engine of this model ({engine["name"]}) cannot do that.')
    if not (APP / engine['program']).is_file(): raise NoEngine('This copy of DENBOX AI has no model engine.')
    try: return entry | dict(path=places.usual(model(entry['path'])), name=called(entry['path']))
    except places.Refused as e: raise EngineError(f'The chosen model cannot be used. {e}{AGAIN}') from None


def made():
    """Whether a choice was ever made and is still meant, also when it is damaged now or its file is gone."""
    try:
        with open(ACTIVE, 'rb') as f: return json.loads(f.read(SETTINGS)) != {'runtime': 'none'}
    except FileNotFoundError: return False
    except (OSError, ValueError, RecursionError): return True


def called(path):
    """The name for people: of the model that has this size, otherwise of the file."""
    size = os.path.getsize(path) if os.path.isfile(path) else 0
    return next((m['name'] for m in MODELS if m['size'] == size), os.path.basename(path).removesuffix('.gguf'))


def known(file, stopped=lambda: False):
    """Whether this open file is one of MODELS, byte for byte."""
    size = file.seek(0, 2)
    want = {m['sha256'] for m in MODELS if m['size'] == size}
    if not want: return False
    file.seek(0)
    sha = hashlib.sha256()
    while (part := file.read(1 << 22)) and not stopped(): sha.update(part)
    return sha.hexdigest() in want or stopped()


def only():
    """What is said about any other file."""
    return ('This file is none of the AI models that this version of DENBOX AI can open, or it was changed, so it was not opened. It can open: '
            + '; '.join(f'{m["name"]}.gguf from huggingface.co/{m["repo"]}' for m in MODELS) + '.')


def own(path):
    """Whether this file belongs to the built-in engine."""
    return any(os.path.normcase(path).startswith(os.path.normcase(places.usual(os.path.realpath(p))) + os.sep) for p in (APP / OWN[0], OWN[1]))


def choose(path):
    """Records a file or folder that the person picked as the model for new questions, or says why it cannot be used. The old choice stays then."""
    entry = dict(runtime='llama-cpu', path=places.usual(model(path)))
    if bad := fault(entry): raise EngineError(bad)
    if own(entry['path']):
        raise EngineError('This file belongs to the built-in engine of DENBOX AI, which may replace it with every update. Download the model in Preferences, Model, or choose a copy of your own.')
    with places.still(entry['path']) as file:
        if not known(file): raise EngineError(only())
    write(entry)
    return entry


def forget(): write(dict(runtime='none'))


def listing(memory=None):
    """What the page's list of models shows. `trouble` is why the chosen model cannot answer."""
    out = dict(chip='', installed=[], active=None, trouble='', downloads=[], paused=[], servers=servers.states(), first=None, token=False, consent=False, memory=memory and round(memory / 2 ** 30), free=round(shutil.disk_usage('.').free / 2 ** 30))
    try: entry = chosen('text')
    except EngineError as e: return out | dict(trouble='' if str(e) == NONE else str(e))   # no model yet is no trouble: the page offers one
    if 'path' not in entry: return out | dict(active=dict(key=f'{entry["runtime"]}:{entry["model"]}', kind='text') | entry)
    name = os.path.basename(entry['path'])
    size = os.path.getsize(entry['path'])
    m = dict(key='local:' + name, model=entry['name'], size=size, kind='text', runtime='llama', state='READY', imported=True)
    return out | dict(installed=[m], active=m)


def write(entry):
    new = f'{ACTIVE}.{secrets.token_hex(4)}.tmp'
    try:
        with open(new, 'x', encoding='utf-8') as f: json.dump(entry, f); f.flush(); os.fsync(f.fileno())
        places.patient(os.replace, new, ACTIVE)
    finally: pathlib.Path(new).unlink(missing_ok=True)


def model(path):
    """The real place of the one GGUF model in this file or folder. Everything else ends in a sentence that says what to do."""
    try:
        there = places.allowed(path)
        if not os.path.lexists(there): raise FileNotFoundError   # allowed() also lets a new name in a folder pass
        folder, only = (there, None) if os.path.isdir(there) else os.path.split(there)
        names = sorted(e.name for e in os.scandir(folder) if e.is_file() and not e.name.startswith('.'))
        found = [n for n in names if n.lower().endswith('.gguf') and 'mmproj' not in n.lower()]   # mmproj: the part of a model that sees pictures, no model by itself
        if only: found = [n for n in found if n.lower() == only.lower()]
        whole = {(m[1].lower(), m[3]) if (m := PART.fullmatch(n)) else n: n for n in reversed(found)}   # numbered parts are one model, named by the first
        if len(whole) > 1: raise EngineError(f'There are {len(whole)} models in this folder. Choose the one .gguf file that you want.')
        if not whole: raise EngineError(other(folder, names))
        name = found[0]
        if m := PART.fullmatch(name):
            here = {n.lower() for n in names}
            parts = [f'{m[1]}-{n:05}-of-{m[3]}.gguf' for n in range(1, int(m[3]) + 1)]
            missing = [n for n in parts if n.lower() not in here]
            if missing or not parts: raise EngineError(f'This model has {int(m[3])} parts, and {len(missing)} of them are not in the folder. Download all parts into the same folder.')
            name = parts[0]
        with opened(folder, name) as f: start = f.read(8)
    except FileNotFoundError: raise EngineError('The file of this model is not where it was.' + AGAIN) from None
    except OSError: raise EngineError('Windows did not allow reading this model. A program may have it open, or the file belongs to somebody else.') from None
    if start[:4] != b'GGUF' or int.from_bytes(start[4:], 'little') not in (2, 3): raise EngineError('This file ends in .gguf, but it is not a GGUF model that the engine can read. Download it again.')
    return os.path.join(folder, name)


def opened(folder, name):
    """The open file with this name in a folder that is already checked."""
    there = os.path.join(folder, name)
    if os.path.islink(there): raise EngineError('This folder holds only a link to the model, not the model itself. Copy the files of the model into a folder on this PC and choose that.')
    return places.opened(there)


def beginning(folder, name, table=False):
    """The settings in a JSON file, or the table at the start of a safetensors file. {} when there is something else in it. A file that cannot be opened
    is no such case: that ends with its own sentence, and not with a guess about the format."""
    with opened(folder, name) as f:
        size = int.from_bytes(f.read(8), 'little') if table else SETTINGS
        raw = f.read(size) if size <= HEAD else b''
    try: v = json.loads(raw)
    except (ValueError, RecursionError): return {}
    return v if isinstance(v, dict) else {}


def other(folder, names):
    """What a folder without a GGUF model holds, and what to do about it."""
    ends = lambda *e: [n for n in names if n.lower().endswith(e)]
    name = re.split(r'(?i)[-_ .](?:mlx|\d+-?bit|bf16|fp16|dwq)(?![a-z0-9])', ntpath.basename(places.usual(folder)))[0]
    name = '' if re.fullmatch('[0-9a-f]{40}', name) else ''.join(c for c in name if c.isprintable())[:60]   # a folder of Hugging Face's own cache has a number as its name
    search = f'Search Hugging Face for “{name + " " if name else ""}GGUF”' + ('' if name else ' and the name of this model') + ', and download one file that ends in .gguf.'
    if weights := ends('.safetensors'):
        made = beginning(folder, weights[0], True).get('__metadata__')
        packed = beginning(folder, 'config.json').get('quantization') if 'config.json' in names else None
        if (isinstance(made, dict) and made.get('format') == 'mlx') or (isinstance(packed, dict) and 'group_size' in packed):
            return 'This model is in the MLX format, which only Macs with an Apple chip can run. Windows needs a GGUF version of the same model. ' + search
        return 'This model is in the safetensors format, which the engine on Windows cannot read. It needs a GGUF version of the same model. ' + search
    if ends('.bin', '.pt', '.pth', '.ckpt', '.pkl'): return 'The files of this model can hold programs, so they were not opened. DENBOX AI needs a GGUF version of the same model. ' + search
    if ends('.onnx'): return 'This model is in the ONNX format, which the engine on Windows cannot read. It needs a GGUF version of the same model. ' + search
    return 'There is no model here that DENBOX AI can read. Choose a file that ends in .gguf, or the folder with it.'
