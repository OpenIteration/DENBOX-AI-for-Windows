"""What a model needs in memory, worked out before it is loaded, and what to do when there is too little.

Three parts. The weights: the size of the files, once. The engine reads them into its own memory (`--load-mode none`, engine.py); when it maps the file instead, it keeps
that beside a second copy in an order that suits the processor, on Windows to the end. engines/answer.py compares this with the engine's own figures for every model that gets into the app.
The conversation: llama.cpp takes room for the whole context at the start, a key and a value of 16 bits for every layer, head and token; the head of the file has these
numbers. And working space, which is the only guess: for the three models that were measured on Windows it was 79 to 162 MB (docs/ENGINES.md); the upper end here is
more than that, and grows with the model. Nothing is loaded for this."""
import functools, os, pathlib, runpy

import backends, hardware, places

CONTEXT, LEAST, STEP = 4096, 2048, 512   # tokens for the conversation and the answer together: usual, least, and how finely it gets smaller
WORK, RESERVE, GROWS = 75 << 20, 256 << 20, .05   # working space: lower end, and upper end with a part of the weights


@functools.cache
def reader(): return runpy.run_path(str(pathlib.Path(__file__).resolve().parent.parent / 'upstream/doctor.py'))['gguf_header']


@functools.lru_cache(4)
def header(path, size, changed):
    facts, bad = reader()(pathlib.Path(places.ready(path)))
    return {} if bad else facts['numbers']


def look(path):
    """{weights, each, most}: bytes of all its files, bytes for one token of context, and the longest context it was made for. None: the file does not say."""
    folder, name = os.path.split(path)
    m = backends.PART.fullmatch(name)
    files = [os.path.join(folder, f'{m[1]}-{n:05}-of-{m[3]}.gguf') for n in range(1, int(m[3]) + 1)] if m else [path]
    there = [os.stat(places.ready(f)) for f in files]
    return cost(sum(s.st_size for s in there), header(path, there[0].st_size, there[0].st_mtime_ns))


def cost(weights, numbers):
    layers, heads, head = (numbers.get(k) for k in ('layers', 'kv_heads', 'head_size'))
    return dict(weights=weights, each=4 * layers * heads * head if layers and heads and head else None, most=numbers.get('context'))


def free():
    """(bytes that a program can get now, bytes in all), each None when Windows does not say. The first counts the page file, too: without one, less can be asked for than is free."""
    try: m = hardware.memory()
    except (OSError, AttributeError): return None, None
    return min(m['free'], m['commit_free']), m['total']


def need(m, context): return int(m['weights'] * (1 + GROWS)) + (m['each'] or 0) * context + RESERVE   # the upper end


def plan(m, back=0):
    """(context, what to tell the person). A context of 0: there is no room, and nothing should be loaded. What is not known is left to the engine, which
    says itself when it gets too little. `back`: bytes that will be free, too, when the loaded model goes."""
    most = min(CONTEXT, m['most'] or CONTEXT)
    now, total = free()
    if now is not None: now += back
    if now is None or need(m, most) <= now: return most, ''
    if m['each'] and (fits := (now - need(m, 0)) // m['each'] // STEP * STEP) >= LEAST:
        return fits, f'Only {gb(now)} of memory is free for the model. So it can use less of this chat at once: about {words(fits)} words instead of {words(most)}, together with its answer. The chat itself stays complete. Close other programs for more.'
    least = need(m, min(LEAST, most))
    first = min(backends.MODELS, key=lambda m: m['size'])
    small = need(first | dict(weights=first['size']), LEAST)
    other = f' Or choose a smaller model: {first["name"]} needs about {gb(small)}.' if m['weights'] > first['size'] and small <= now else ''
    if total and least > total: return 0, f'This model needs about {gb(least)} of memory, and this PC has {gb(total)} in all, so it was not loaded.{other}'
    return 0, f'This model needs about {gb(least)} of free memory, even for a short conversation, and {gb(now)} is free now. Close other programs and try again.{other}'


def problems(m, total, now):
    """(what no closing of programs can help with, what is short only now), each a sentence or ''. For the check of a model file."""
    most = min(CONTEXT, m['most'] or CONTEXT)
    least, usual = need(m, min(LEAST, most)), need(m, most)
    if total and least > total: return f'This model needs about {gb(least)} of memory, and this PC has {gb(total)} in all.', ''
    return '', f'This model needs about {gb(usual)} of memory, and {gb(now)} is free now.' if now is not None and usual > now else ''


def fit(m, context, room):
    """The same for the page, as a range and with its parts. `room`: free memory, or None."""
    context = min(context, CONTEXT, m['most'] or CONTEXT)
    talk = m['each'] and m['each'] * context
    parts = [dict(name='model', source='file', low=m['weights'], high=m['weights']), dict(name='work', source='estimate', low=WORK, high=RESERVE + int(m['weights'] * GROWS)),
             dict(name='talk', source='estimate' if talk else 'unknown', low=talk or 0, high=talk)]
    low, high = sum(p['low'] for p in parts), sum(p['high'] for p in parts) if talk else None
    return dict(parts=parts, low=low, high=high, room=room, context=context, verdict='unknown' if room is None else 'over' if low > room else 'unknown' if high is None else 'fits' if high <= room else 'tight')


def gb(n): return f'{n / 2 ** 30:.1f} GB'
def words(tokens): return f'{tokens * 2 // 3 // 100 * 100:,}'
