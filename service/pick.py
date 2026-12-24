"""Which model suits this PC. One function without side effects: the same readings always give the same model, and tests/test_pick.py has the table.

Only models that passed on GitHub's Windows machine are in the list it gets (download.py). The engine of this version runs on the processor alone. So a graphics
card is shown to the person, but it changes nothing, and nobody is told that it is used."""
import hardware, memory

GB = 1 << 30
SPARE = 2 * GB   # bytes that a download leaves free on the disk
KEEP = 6 * GB    # and that one leaves which begins by itself
FAST = 6         # cores for a model of more than MIDDLE bytes; with fewer its answers come too slowly to read along
MIDDLE = 3 * GB


KNOWN = ('total', 'free', 'cores', 'avx2', 'disk')


def need(m): return memory.need(dict(weights=m['size'], each=m['each']), memory.CONTEXT)


def readings(pc=None, disk=None, cards=False):
    """What counts for the choice, out of hardware.look(). None: Windows does not say. `cards`: with the graphics cards, which are only for the words."""
    pc = pc or hardware.look(graphics=cards)
    m, p, d = pc['memory'] or {}, pc['processor'], pc['disk'] or {}
    now = [v for v in (m.get('free'), m.get('commit_free')) if v is not None]
    return dict(total=m.get('total'), free=min(now) if now else None, cores=p['cores'], avx2=None if p['features'] is None else 'AVX2' in p['features'], disk=d.get('free') if disk is None else disk,
                graphics=[(g['name'], g['dedicated']) for g in pc['graphics'] or []])


def because(pc):
    """The reason for the choice, in words that go on after "It was"."""
    if any(pc[k] is None for k in KNOWN): return 'the smallest, because this PC could not be read completely'
    return f'chosen for {round(pc["total"] / GB)} GB of memory, {pc["cores"]} processor cores and {round(pc["disk"] / GB)} GB of free storage'


def best(models, pc, here=0):
    """(the model for this PC, what speaks against it or ''). The largest one that has room: it may take a third of the memory, no more than is free now, and
    the disk keeps KEEP. A slow processor gets the smallest, and so does a PC that does not say what it has. When not even the smallest has room, it is
    named with the reason. `here`: bytes of its download that are on the disk already."""
    order = sorted(models, key=lambda m: m['size'])
    small, known = order[0], all(pc[k] is not None for k in KNOWN)
    def fits(m): return need(m) <= min(pc['total'] / 3, pc['free']) and m['size'] + KEEP <= pc['disk'] and (m is small or pc['avx2'] and pc['cores'] >= (FAST if m['size'] > MIDDLE else 4))
    m = next((m for m in reversed(order) if fits(m)), small) if known else small
    if pc['disk'] is not None and (short := m['size'] - here + SPARE - pc['disk']) > 0: return m, f'It does not fit on the disk: {memory.gb(short)} more must be free, with 2 GB in reserve.'
    if pc['total'] is not None and need(m) > pc['total']: return m, 'It needs more memory than this PC has.'
    if pc['free'] is not None and need(m) > pc['free']: return m, 'Little memory is free now, so close other programs before you use it.'
    return m, ''


def told(pc):
    """The readings in words, for the page."""
    out = [f'{round(pc["total"] / GB)} GB of memory, {memory.gb(pc["free"])} free now' if pc['total'] and pc['free'] is not None else 'memory unknown', f'{pc["cores"]} processor cores' if pc['cores'] else 'processor unknown']
    if pc['avx2'] is False: out.append('without AVX2')
    if pc['graphics']: out.append(' and '.join(f'{name}{f" with {memory.gb(size)}" if size else ""}' for name, size in pc['graphics'][:2]) + ' (not used by this version)')
    return ', '.join(out)
