"""The files a Linked Artifacts project is taken away in: the invitation as DOCX, HTML and PDF, the budget as XLSX with working formulas (and
PDF), three slides as PPTX (and PDF). Standard library only, for both apps; the PDF of the Mac is drawn by WebKit (see _pdf). A file holds the
text and values each document last accepted and nothing else: no sources, file names, quotes, history, author or time.

Two looks, chosen by the face of a document's style. serif, "The table": a laid table under a moon or, for a gathering by day, a sun, with
a lamp or flag for each guest. sans, "Every seat": a poster with one disc for each guest. All colours come from the one accent."""
import base64, decimal, hashlib, html, io, json, math, pathlib, re, runpy, time, unicodedata, zipfile

C = runpy.run_path(str(pathlib.Path(__file__).with_name('linked_core.py')))
D = decimal.Decimal
A = 'http://schemas.openxmlformats.org/drawingml/2006/main'
P = 'http://schemas.openxmlformats.org/presentationml/2006/main'
R = 'http://schemas.openxmlformats.org/officeDocument/2006/relationships'
W = 'http://schemas.openxmlformats.org/wordprocessingml/2006/main'
S = 'http://schemas.openxmlformats.org/spreadsheetml/2006/main'
WP = 'http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing'
MS = 'http://schemas.microsoft.com/office/word/2010/wordprocessing'
CH = 'http://schemas.openxmlformats.org/drawingml/2006/chart'
SD = 'http://schemas.openxmlformats.org/drawingml/2006/spreadsheetDrawing'
TYPES = 'application/vnd.openxmlformats-officedocument.'
DEVA_CSS = '"Kohinoor Devanagari", "Nirmala UI", "Noto Sans Devanagari", Mangal'
FACES = {'serif': ('Georgia', 'Georgia, "Times New Roman", %s, serif' % DEVA_CSS), 'sans': ('Arial', 'Arial, "Helvetica Neue", %s, sans-serif' % DEVA_CSS)}
COMPLEX = 'Nirmala UI'   # what Office uses for Devanagari


def _clean(text):
    """Without the characters XML cannot hold."""
    return re.sub('[^\t\n\r\x20-\ud7ff\ue000-\ufffd\U00010000-\U0010ffff]', '', str(text))


def _x(text): return html.escape(_clean(text))


def _artifact(state, kind):
    found = next((i for i, a in state['artifacts'].items() if a['kind'] == kind), None)
    if not found: raise ValueError('This project has no %s.' % kind)
    return found, state['artifacts'][found]


def _runs(state, artifact_id):
    """{block: [(text, role of its field or None)]} as last accepted. A file is not made with a value missing from it."""
    out = {}
    for block in C['render'](state, artifact_id):
        for run in block['runs']:
            if run.get('gap'): raise ValueError('This cannot be saved yet. ' + run['text'])
        out[block['block']] = [(_clean(r['text']).replace('\r\n', '\n').replace('\r', '\n'), (state['fields'].get(r.get('field')) or {}).get('role')) for r in block['runs']]
    return out


def _plain(runs): return ''.join(r[0] for r in runs)


def _style(artifact):
    s = artifact.get('style') or {}
    accent = s.get('accent', '')
    return (s.get('face') if s.get('face') in FACES else 'serif', accent[1:].upper() if re.fullmatch('#[0-9a-fA-F]{6}', accent) else '222222',
            s.get('align') if s.get('align') in ('left', 'center', 'right') else 'center')


def _xml(body): return '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n' + body


def _rels(*targets):
    """(kind, target) in order: the first is rId1."""
    return _xml('<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">%s</Relationships>'
                % ''.join('<Relationship Id="rId%d" Type="%s/%s" Target="%s"/>' % (n, R, kind, to) for n, (kind, to) in enumerate(targets, 1)))


def _package(main, parts):
    """main: the path of the document part. parts: [(path, content type or None for rels, xml)]. No properties part, and every entry
    has the same date, so a file says nothing of who made it or when."""
    types = _xml('<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                 '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                 '<Default Extension="xml" ContentType="application/xml"/>%s</Types>'
                 % ''.join('<Override PartName="/%s" ContentType="%s%s+xml"/>' % (path, TYPES, kind) for path, kind, _ in parts if kind))
    out = io.BytesIO()
    with zipfile.ZipFile(out, 'w') as z:
        for path, text in [('[Content_Types].xml', types), ('_rels/.rels', _rels(('officeDocument', main)))] + [(p, t) for p, _, t in parts]:
            info = zipfile.ZipInfo(path, (1980, 1, 1, 0, 0, 0))
            info.compress_type, info.create_system, info.external_attr = zipfile.ZIP_DEFLATED, 0, 0
            z.writestr(info, text.encode('utf-8'))
    return out.getvalue()


# ---- colour ----

GOLD, INK = 'FFDD8C', '14161C'


def _mix(a, b, t): return ''.join('%02X' % round(int(a[i:i + 2], 16) * (1 - t) + int(b[i:i + 2], 16) * t) for i in (0, 2, 4))


def _light(c):
    r, g, b = (v / 12.92 if v <= .04045 else ((v + .055) / 1.055) ** 2.4 for v in (int(c[i:i + 2], 16) / 255 for i in (0, 2, 4)))
    return .2126 * r + .7152 * g + .0722 * b


def _contrast(a, b): x, y = sorted((_light(a), _light(b)), reverse=True); return (x + .05) / (y + .05)


def _until(c, to, on):
    """The colour, moved towards `to` until it reads on `on`."""
    return next((m for m in (_mix(c, to, k / 20) for k in range(20)) if _contrast(m, on) >= 4.5), to)


def _bright(c, on):
    """What stands out on a dark ground: the accent where it reads, else gold."""
    return c if _contrast(c, on) >= 4.5 else GOLD


def _on(c): return 'FFFFFF' if _contrast('FFFFFF', c) >= 4.5 else INK


# ---- how much room text takes, worked out the same for every format ----

DEVA = re.compile('[\u0900-\u097f]')
WIDE = bytes.fromhex('192633464058501b2d2d30462126212f46313f3e413c41374441252546464637614c4c48534843515b2d3c52456654524652504144534c715149452d2f2d4646323c41354239273a4423233f2266454042413433284439563b383532273246')   # space to ~ in Georgia Bold, hundredths of an em: the widest face used
BOLD = bytes.fromhex('1c212f38385948182121273a1c211c1c3838383838383838383821213a3a3a3d6248484848433d4e481c38483d53484e434e48433d48435e43433d211c213a3821383d383d38213d3d1c1c381c593d3d3d3d2738213d384e383832271c273a')   # the same in Arial Bold


def _em(text, widths=WIDE):
    w = 0
    for c in text:
        k = unicodedata.category(c)
        if k in ('Mn', 'Me', 'Cf'): continue
        w += widths[ord(c) - 32] / 100 if ' ' <= c <= '~' else .3 if k == 'Mc' else .66 if DEVA.match(c) else 1.05 if ord(c) > 0x2e80 else .35 if k[0] == 'P' else .85 if k == 'Lu' else .66
    return w * 1.015


def _broken(text, pt, box, widths=WIDE):
    """The rows that the text is planned to take."""
    out = []
    for para in text.split('\n'):
        out.append(''); at = 0
        for n, word in enumerate(para.split(' ')):
            w = _em(word, widths) * pt; gap = ' ' if n else ''
            if at and at + w > box: out.append(''); at = 0; gap = ''
            while w > box and len(word) > 1:   # longer than a row by itself
                k = next((k for k in range(1, len(word)) if _em(word[:k + 1], widths) * pt > box), len(word) - 1)
                while k < len(word) - 1 and unicodedata.category(word[k])[0] == 'M': k += 1   # a sign stays with its letter
                out[-1] += gap + word[:k]; out.append(''); word, gap, at = word[k:], '', 0; w = _em(word, widths) * pt
            out[-1] += gap + word; at += w + .28 * pt
    return out


def _rows(text, pt, box, widths=WIDE): return len(_broken(text, pt, box, widths))


def _fit(text, sizes, box, most, widths=WIDE):
    """The first size at which the text takes at most `most(size)` rows, also when a program sets it a little wider, and its longest word fits on one."""
    for pt in sizes:
        if (n := _rows(text, pt, box, widths)) <= most(pt) and n == _rows(text, pt, box * .96, widths) and max(_em(w, widths) for w in text.split() or ['']) * pt <= box * .96: return pt
    return sizes[-1]


def _rtl(text):
    """Whether a paragraph is written from right to left: its first letter says so."""
    return next((unicodedata.bidirectional(c) != 'L' for c in text if unicodedata.bidirectional(c) in ('L', 'R', 'AL')), False)


def _lead(text, latin, deva): return deva if DEVA.search(text) else latin


# ---- drawing: [(name, colour, [polygon])], x to the right, y down ----

def _ring(cx, cy, rx, ry=None, n=72, a=0, b=360):
    ry = rx if ry is None else ry; m = n if b - a == 360 else n + 1
    return [(cx + rx * math.cos(math.radians(a + (b - a) * k / n)), cy + ry * math.sin(math.radians(a + (b - a) * k / n))) for k in range(m)]


def _clip(p, w, h):
    for ax, at, sign in ((0, 0, 1), (0, w, -1), (1, 0, 1), (1, h, -1)):
        out = []
        for i, q in enumerate(p):
            o = p[i - 1]; a, b = (o[ax] - at) * sign, (q[ax] - at) * sign
            if (a >= 0) != (b >= 0): t = a / (a - b); out.append((o[0] + (q[0] - o[0]) * t, o[1] + (q[1] - o[1]) * t))
            if b >= 0: out.append(q)
        p = out
    return p


def _turned(profile, cx, base, s=1):
    """A thing on the table from its half outline [(distance from the middle, height)], made soft (Catmull-Rom)."""
    g = [profile[0], *profile, profile[-1]]; out = []
    for i in range(1, len(g) - 2):
        a, b, c, d = g[i - 1:i + 3]
        for t in (0, .25, .5, .75): out.append(tuple(.5 * (2 * b[j] + (c[j] - a[j]) * t + (2 * a[j] - 5 * b[j] + 4 * c[j] - d[j]) * t * t + (3 * b[j] - a[j] - 3 * c[j] + d[j]) * t ** 3) for j in (0, 1)))
    out.append(profile[-1])
    return [(cx + r * s, base - y * s) for r, y in out] + [(cx - r * s, base - y * s) for r, y in reversed(out)]


THINGS = {'bottle': [(6, 0), (6.4, 1), (6.4, 22), (6, 27), (2.6, 33), (2.2, 36), (2.2, 43), (2.7, 43.4), (2.7, 45), (0, 45)],
          'glass': [(5.4, 0), (5, .7), (1, 1.6), (.6, 4), (.6, 12), (1.2, 14), (5.4, 18), (6.6, 23), (5.6, 31), (0, 31)],
          'candle': [(6, 0), (5.6, 1.4), (1.7, 3), (1.3, 6), (2.3, 9), (1.3, 12), (1.2, 17), (3.6, 19), (3.6, 20.4), (0, 20.4)],
          'fruit': [(5, 0), (5, 1.6), (4, 2.6), (11, 6), (15, 12), (15.6, 14), (0, 14)],
          'jug': [(6, 0), (9, 5), (9.6, 12), (7, 20), (4.2, 26), (4.2, 30), (5.6, 34), (0, 34)],
          'cup': [(4, 0), (6.4, 2), (7.4, 7), (7.6, 13), (0, 13)], 'flowers': [(4, 0), (5.6, 4), (5, 11), (3, 15), (3.6, 18), (0, 18)]}
SETTING = [('fruit', 0), ('glass', -24), ('glass', 25), ('candle', -37), ('candle', 38), ('loaf', -59), ('jug', 57), ('bottle', -80), ('glass', 75),
           ('plates', -98), ('plates', 94), ('glass', -115), ('candle', 113), ('candle', -128), ('loaf', 134), ('glass', -141), ('bottle', 157), ('jug', -158),
           ('candle', -181), ('candle', 178), ('plates', -202), ('glass', 194), ('glass', -222), ('fruit', 219), ('loaf', -247), ('glass', 244), ('candle', -271), ('plates', 266)]
BY_DAY = {'glass': 'cup', 'candle': 'flowers', 'bottle': 'jug'}


def _colours(accent, night):
    """The picture's colours, all from the accent; only the moon and the lamps keep their own gold."""
    a = _until(accent, '05080F', 'FFFFFF')
    if night: return dict(sky=_mix(a, '14123A', .74), far=_mix(a, '14123A', .50), mid=_mix(a, '14123A', .18), near=_mix(a, GOLD, .34), star=_mix(a, 'FFF6E0', .72), disc=GOLD, sea='F3C263',
                          roof=_mix(a, '14123A', .56), wire=_mix(a, GOLD, .45), lamp='FFF1C2', other='FFF1C2', dark=_mix(a, '05080F', .93))
    return dict(sky=_mix(a, 'FFFFFF', .80), far=_mix(a, 'FFFFFF', .86), mid=_mix(a, 'FFFBEE', .92), near='FFF3CF', star='FFFFFF', disc='F9C74F', sea='F9C74F',
                roof=_mix(a, 'FFFFFF', .62), wire=_mix(a, 'FFFFFF', .25), lamp=a, other='F2A93B', dark=_mix(a, '05080F', .30))


def _table(w, h, accent, night, guests=12, at=(.5, .40), r=None, s=1.):
    """at: the middle of the moon, across and above the bottom, as parts of the picture. linked.js draws the same for the page."""
    c = _colours(accent, night); r = r or min(h * .27, w * .24); mx, my = w * at[0], h * (1 - at[1]); out = []

    def add(name, colour, polys):
        polys = [q for q in (_clip(p, w, h) for p in polys) if len(q) > 2]
        if polys: out.append((name, c[colour], polys))
    add('Sky', 'sky', [[(0, 0), (w, 0), (w, h), (0, h)]])
    for name, colour, k in (('Glow 1', 'far', 2.4), ('Glow 2', 'mid', 1.82), ('Glow 3', 'near', 1.34)): add(name, colour, [_ring(mx, my, r * k, n=120)])
    g = 7; stars = []   # always in the same places
    if night:
        for _ in range(int(w * h / 420 / s ** 2.4)):
            v = []
            for _ in 'xyz': g = g * 16807 % 2147483647; v.append(g / 2147483647)
            x, y = 4 * s + v[0] * (w - 8 * s), 4 * s + v[1] * h * .6; q = (.35 + .5 * v[2] * v[2]) * s
            if math.hypot(x - mx, y - my) > r * 1.82 + 2 and all(math.hypot(x - o[0][0], y - o[0][1]) > 9 * s for o in stars):
                stars.append([(x, y - 2 * q), (x + .5 * q, y - .5 * q), (x + 2 * q, y), (x + .5 * q, y + .5 * q), (x, y + 2 * q), (x - .5 * q, y + .5 * q), (x - 2 * q, y), (x - .5 * q, y - .5 * q)])
    else: stars = [_ring(w * x + dx * s, h * y + dy * s, rr * s, rr * s * .62) for x, y in ((.13, .34), (.86, .27), (.70, .46)) for dx, dy, rr in ((-9, 1, 8), (0, -2, 11), (10, 1, 8))]
    add('Stars' if night else 'Clouds', 'star', stars)
    add('Moon' if night else 'Sun', 'disc', [_ring(mx, my, r, n=120)])
    if night: add('Seas of the moon', 'sea', [_ring(mx + a * r, my + b * r, x * r, y * r, 40) for a, b, x, y in
                  ((-.36, -.40, .30, .22), (-.08, -.52, .22, .15), (.30, -.34, .20, .24), (.46, -.08, .15, .19), (-.50, .02, .22, .28), (-.22, .26, .17, .12), (.16, .44, .10, .08))])
    roofs = []; x = -6 * s; k = 0
    while x < w:
        bw = (15, 22, 12, 17, 26, 13)[k % 6] * s; top = h - (17, 26, 21, 33, 15, 23, 29, 18, 36, 22, 14, 27)[k % 12] * s
        roofs.append([(x, h), (x, top), *([(x + bw / 2, top - 6 * s)] if k % 4 == 1 else [(x + 3 * s, top), (x + 3 * s, top - 5 * s), (x + 6 * s, top - 5 * s), (x + 6 * s, top)] if k % 4 == 3 else []), (x + bw, top), (x + bw, h)])
        x += bw; k += 1
    add('Roofs', 'roof', roofs)
    # two swags with a lamp or a flag for each guest
    top, sag = h * .055, h * .13; y = lambda t: top + sag * (1 - (2 * ((t * 2) % 1) - 1) ** 2); b = min(1., w / guests / (7 * s)) * s
    line = [(w * k / 60, y(k / 60) if k not in (30, 60) else top) for k in range(61)]
    add('String', 'wire', [[(a, b_ - .3 * s) for a, b_ in line] + [(a, b_ + .3 * s) for a, b_ in reversed(line)]])
    hang = [(w * (k + .5) / guests, y((k + .5) / guests)) for k in range(guests)]
    if night:
        add('Lamp holders', 'wire', [[(x - .9 * b, v), (x + .9 * b, v), (x + .9 * b, v + 2.4 * b), (x - .9 * b, v + 2.4 * b)] for x, v in hang])
        add('Lamps', 'lamp', [_ring(x, v + 4.4 * b, 2.3 * b, 2.6 * b, 28) for x, v in hang])
    else:
        for n, colour in enumerate(('lamp', 'other')): add('Flags %d' % (n + 1), colour, [[(x - 3.1 * b, v), (x + 3.1 * b, v), (x, v + 7 * b)] for x, v in hang[n::2]])
    dark, bright = [], []
    for kind, off in SETTING:
        X = w / 2 + off * s
        if not -20 * s < X < w + 20 * s: continue
        if not night: kind = BY_DAY.get(kind, kind)
        if kind in THINGS: dark.append(_turned(THINGS[kind], X, h, s))
        if kind == 'jug': dark.append([(X + (6.5 + a) * s, h - (21 + b) * s) for a, b in _ring(0, 0, 8.4, 9.4, 24, -100, 100)] + [(X + (6.5 + a) * s, h - (21 + b) * s) for a, b in reversed(_ring(0, 0, 6, 7, 24, -100, 100))])
        if kind == 'cup': dark.append([(X + (7 + a) * s, h - (7.5 + b) * s) for a, b in _ring(0, 0, 4, 4.4, 20, -100, 100)] + [(X + (7 + a) * s, h - (7.5 + b) * s) for a, b in reversed(_ring(0, 0, 2.4, 2.8, 20, -100, 100))])
        if kind == 'candle': dark.append([(X - 1.7 * s, h - 20 * s), (X - 1.7 * s, h - 39 * s), (X + 1.7 * s, h - 39.6 * s), (X + 1.7 * s, h - 20 * s)]); bright.append(_turned([(0, 40), (1.6, 42), (2, 44.4), (1, 48), (0, 51.5)], X, h, s))
        if kind == 'flowers':
            for dx, dy, q in ((-5, 25, 3.4), (4.6, 27, 3.8), (0, 33, 4.2)):
                dark.append([(X - .4 * s, h - 16 * s), (X + dx * s - .4 * s, h - dy * s), (X + dx * s + .4 * s, h - dy * s), (X + .4 * s, h - 16 * s)])
                bright += [_ring(X + (dx + .62 * q * math.cos(v)) * s, h - (dy + .62 * q * math.sin(v)) * s, .52 * q * s, n=20) for v in (.3, 1.557, 2.813, 4.07, 5.327)]
        if kind == 'fruit': dark += [_ring(X + dx * s, h - dy * s, q * s, n=36) for dx, dy, q in ((-7.5, 15.5, 5), (7.4, 15.4, 5.2), (0, 17.5, 6))]
        if kind == 'loaf': dark += [[(X - 17 * s, h), (X - 17 * s, h - 2 * s), (X + 17 * s, h - 2 * s), (X + 17 * s, h)], _ring(X, h - 2.4 * s, 13.5 * s, 9.5 * s, 36, 180, 360)]
        if kind == 'plates': dark += [[(X - 6 * s, h - k * 2.2 * s), (X - 11.5 * s, h - (k * 2.2 + 1.7) * s), (X - 11.5 * s, h - (k * 2.2 + 2.3) * s), (X + 11.5 * s, h - (k * 2.2 + 2.3) * s), (X + 11.5 * s, h - (k * 2.2 + 1.7) * s), (X + 6 * s, h - k * 2.2 * s)] for k in range(3)]
    add('Table', 'dark', dark); add('Flames' if night else 'Flowers', 'lamp' if night else 'other', bright)
    return out


def _seats(n, x, y, w, h, align='left', most=1e9):
    """[(middle x, middle y, radius)] for n guests, as large as fits, with a full last row where that costs little."""
    best = None
    for c in range(1, n + 1):
        r = math.ceil(n / c); p = min(w / c, h / r, most); score = p * (.65 + .35 * ((n - 1) % c + 1) / c)
        if not best or score > best[0] + 1e-9: best = score, c, p
    _, c, p = best; x += {'left': -.06 * p, 'center': (w - c * p) / 2, 'right': w - c * p + .06 * p}[align]
    return [(x + (k % c + .5) * p, y + (k // c + .5) * p - .06 * p, .44 * p) for k in range(n)]


def _svg(art, w, h):
    path = lambda p: 'M' + 'L'.join('%.1f %.1f' % q for q in p) + 'Z'
    out = ''
    for _, c, ps in art:
        if ps[0] == 'discs': out += ''.join('<circle fill="#%s" cx="%.1f" cy="%.1f" r="%.1f"/>' % (c, *d) for d in ps[1])
        elif ps[0] == 'rings': out += ''.join('<circle fill="none" stroke="#%s" stroke-width="%.1f" cx="%.1f" cy="%.1f" r="%.1f"/>' % (c, r * .07, x, y, r * .965) for x, y, r in ps[1])
        elif ps[0] == 'frame': out += '<rect fill="none" stroke="#%s" stroke-width="1.5" x="%.1f" y="%.1f" width="%.1f" height="%.1f"/>' % (c, ps[1][0] + .75, ps[1][1] + .75, ps[1][2] - 1.5, ps[1][3] - 1.5)
        else: out += '<path fill="#%s" d="%s"/>' % (c, ''.join(map(path, ps)))
    return '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 %.1f %.1f" aria-hidden="true">%s</svg>' % (w, h, out)


E = 12700   # EMU in a point


def _emu(v): return round(v * E / 1000) * 1000   # a thousand EMU are finer than print


def _geometry(polys):
    """(x, y, cx, cy, xml) in EMU: one shape that a person can recolour, move and edit point by point. Each outline is filled by itself.
    Its points are in EMU too: Quick Look does not scale them."""
    x0, y0 = (min(q[k] for p in polys for q in p) for k in (0, 1)); x1, y1 = (max(q[k] for p in polys for q in p) for k in (0, 1))
    cx, cy = _emu(x1 - x0), _emu(y1 - y0); point = lambda q: '<a:pt x="%d" y="%d"/>' % (min(cx, _emu(q[0] - x0)), min(cy, _emu(q[1] - y0)))
    if len(polys) == 1 and len(polys[0]) == 4 and {q[0] for q in polys[0]} == {x0, x1} and {q[1] for q in polys[0]} == {y0, y1}: inner = '<a:prstGeom prst="rect"><a:avLst/></a:prstGeom>'
    else: inner = ('<a:custGeom><a:avLst/><a:gdLst/><a:ahLst/><a:cxnLst/><a:rect l="0" t="0" r="r" b="b"/><a:pathLst>%s</a:pathLst></a:custGeom>'
                   % ''.join('<a:path w="%d" h="%d"><a:moveTo>%s</a:moveTo>%s<a:close/></a:path>' % (cx, cy, point(p[0]), ''.join('<a:lnTo>%s</a:lnTo>' % point(q) for q in p[1:])) for p in polys))
    return _emu(x0), _emu(y0), cx, cy, inner


def _objects(art):
    """[(name, x, y, cx, cy, geometry, fill, line)]: every disc is an object of its own."""
    solid = '<a:solidFill><a:srgbClr val="%s"/></a:solidFill>'; preset = '<a:prstGeom prst="%s"><a:avLst/></a:prstGeom>'; out = []
    outline = lambda name, x, y, w, h, kind, colour, line: (name, _emu(x + line / 2), _emu(y + line / 2), _emu(w - line), _emu(h - line), preset % kind, '<a:noFill/>', '<a:ln w="%d">%s</a:ln>' % (_emu(line), solid % colour))
    for name, colour, polys in art:
        if polys[0] == 'discs': out += [('%s %d' % (name, n), _emu(x - r), _emu(y - r), _emu(2 * r), _emu(2 * r), preset % 'ellipse', solid % colour, '<a:ln><a:noFill/></a:ln>') for n, (x, y, r) in enumerate(polys[1], 1)]
        elif polys[0] == 'rings': out += [outline('%s %d' % (name, n), x - r, y - r, 2 * r, 2 * r, 'ellipse', colour, r * .07) for n, (x, y, r) in enumerate(polys[1], 1)]
        elif polys[0] == 'frame': out.append(outline(name, *polys[1], 'rect', colour, 1.5))
        else: out.append((name, *_geometry(polys), solid % colour, '<a:ln><a:noFill/></a:ln>'))
    return out


# ---- invitation ----

PAGE, SIDE, TOP = (595.28, 841.89), 45.36, 39.69   # A4 in points, and its margins: 16 and 14 mm
TEXT, ROOM = 504.56, 740   # the width of the text, and the height used inside the margins; a little is kept for a line that wraps otherwise in Word
#                        size, line height, space after
SPEC = {'serif': {'when': (20, 1.25, 4), 'line': (15, 1.35, 3), 'price': (15, 1.35, 3), 'pinned': (17, 1.35, 0)},
        'sans': {'when': (25, 1.2, 0), 'line': (17, 1.3, 0), 'price': (17, 1.3, 0), 'pinned': (19, 1.35, 0)}}
PAD, GAP = 28, 9   # inside the poster; above and below each of its lines


def _guests(state, artifact):
    """How many this document says there are, or None."""
    n = artifact['shown'].get(next((i for i, f in state['fields'].items() if f['role'] == 'count'), None))
    return int(n) if n and re.fullmatch(r'\d{1,6}', str(n)) and int(n) else None


def _night(state):
    """Whether the invitation speaks of an evening. A gathering with no hour is one."""
    aid = next((i for i, a in state['artifacts'].items() if a['kind'] == 'invitation'), None)
    said = ' '.join(r['text'] for b in C['render'](state, aid) for r in b['runs'] if not r.get('gap')).lower() if aid else ''
    if m := re.search(r'(?:(बिहान|सबेरै|दिउँसो|दिउसो)|(साँझ|साझ|बेलुका|बेलुकी|राति))\s+[\d०-९:.]+\s*बजे', said): return bool(m[2])
    if m := re.search(r'\b(\d{1,2})(?:[:.]\d\d)?\s*([ap])\.?m\b', said): hour = int(m[1]) % 12 + 12 * (m[2] == 'p'); return hour >= 17 or hour < 5
    if re.search('evening|night|supper|dinner|sunset|moon|साँझ|राति|रात|बेलुका', said): return True
    if m := re.search(r'\b(\d{1,2}):\d\d\b', said): return int(m[1]) >= 17 or int(m[1]) < 5
    return not re.search('morning|noon|breakfast|brunch|lunch|picnic|बिहान|दिउँसो', said)


def _plan(state):
    """Everything the two forms of the invitation share. Heights in points."""
    aid, a = _artifact(state, 'invitation'); runs = _runs(state, aid); face, accent, align = _style(a); spec = SPEC[face]
    blocks = [(b['role'] if b['role'] == 'title' or b['role'] in spec else 'line', _plain(runs[b['id']])) for b in a['blocks']]
    title = next((t for role, t in blocks if role == 'title'), ''); poster = face == 'sans'; box = TEXT - 2 * PAD if poster else TEXT; tall = _lead(title, 1.04 if poster else 1.1, 1.4)
    size = _fit(title, (92, 88, 84, 80, 76, 72, 68, 64, 60, 56, 53, 50, 47, 44, 41, 38, 35, 32, 29, 25) if poster else (60, 57, 54, 51, 48, 44, 42, 40, 38, 36, 34, 32, 30, 28, 26, 24), box, lambda p: (int(250 / p / tall) if poster else 1 if p > 48 else int(150 / p / tall)), letters := BOLD if poster else WIDE)
    head = _rows(title, size, box, letters) * size * tall; used = 0
    for role, t in blocks:
        if role != 'title': pt, lh, after = spec[role]; used += _rows(t, pt, TEXT) * pt * _lead(t, lh, lh + .2) + after + ((2 * GAP + 1.5 if role != 'pinned' else 24) if poster else 26 if role == 'pinned' else 0)
    n = _guests(state, a); room = ROOM - used - 14
    if poster:
        inner = max(90., min(470., room - head - 2 * PAD - 22)); on = _on(accent); yours = GOLD if on == 'FFFFFF' else 'FFFFFF'
        discs = _seats(n, PAD, 0, box, inner, align) if n and n <= 120 else [(TEXT / 2 + {'left': -1, 'center': 0, 'right': 1}[align] * (box - inner) / 2, inner / 2, inner / 2)]
        inner = max(y + r for _, y, r in discs)
        art = [*([('Seat', on, ['discs', discs[:-1]])] if discs[1:] else []), ('Your seat', yours, ['discs', discs[-1:]])]; high = inner
    else:
        high = max(170., min(500., room - head - 34)); art = _table(TEXT, high, accent, _night(state), n if n and 4 <= n <= 24 else 12, (.5, .40), None, round(max(.62, min(1, high / 354)) * 2.835, 3))
    return dict(a=a, head=head, blocks=blocks, title=title, size=size, tall=tall, high=high, art=art, face=face, accent=accent, align=align, poster=poster, spec=spec)


def _word(p, bold=False, italic=False, colour=None, size=0, font='', nepali=False, rtl=False):
    return '<w:rPr><w:rFonts w:ascii="{0}" w:hAnsi="{0}" w:cs="{1}"/>{2}{3}{4}<w:sz w:val="{5}"/><w:szCs w:val="{5}"/>{6}</w:rPr>'.format(
        font or FACES[p['face']][0], ('Arial' if p['poster'] else 'Times New Roman') if rtl else COMPLEX, '<w:b/><w:bCs/>' if bold else '', '<w:i/>' if italic and not nepali else '', '<w:color w:val="%s"/>' % colour, size * 2, '<w:rtl/>' if rtl else '')


def _behind(art):
    """The picture at the top of the page, behind the text, each part a shape of its own. The title keeps the room for it, so
    that the page is laid out the same where shapes are not drawn. (Quick Look draws no free shape that is in a group.)"""
    return ''.join('<w:r><mc:AlternateContent><mc:Choice Requires="wps"><w:drawing><wp:anchor distT="0" distB="0" distL="0" distR="0" simplePos="0" relativeHeight="%d" behindDoc="1" locked="0" layoutInCell="1" allowOverlap="1"><wp:simplePos x="0" y="0"/>'
        '<wp:positionH relativeFrom="page"><wp:posOffset>%d</wp:posOffset></wp:positionH><wp:positionV relativeFrom="page"><wp:posOffset>%d</wp:posOffset></wp:positionV><wp:extent cx="%d" cy="%d"/>'
        '<wp:effectExtent l="0" t="0" r="0" b="0"/><wp:wrapNone/><wp:docPr id="%d" name="%s"/><wp:cNvGraphicFramePr/><a:graphic xmlns:a="%s"><a:graphicData uri="%sShape">'
        '<wps:wsp><wps:cNvSpPr/><wps:spPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="%d" cy="%d"/></a:xfrm>%s%s%s</wps:spPr><wps:bodyPr/></wps:wsp></a:graphicData></a:graphic></wp:anchor></w:drawing></mc:Choice></mc:AlternateContent></w:r>'
        % (n, x + _emu(SIDE), y + _emu(TOP), w, h, n, name, A, MS, w, h, *look) for n, (name, x, y, w, h, *look) in enumerate(_objects(art), 1))


def invitation_docx(state):
    p = _plan(state); poster, accent = p['poster'], p['accent']; ink = '111111' if poster else _mix(accent, INK, .85); on = _on(accent); body = []; drawing = ''
    for role, t in p['blocks']:
        ne = bool(DEVA.search(t)); rtl = _rtl(t); jc = {'left': 'right', 'right': 'left'}.get(p['align'], p['align']) if rtl else p['align']   # in such a paragraph Word means the other side
        frame = indent = ''; before = 0
        if role == 'title':
            size, lh, after = p['size'], p['tall'], 0 if poster else 8; run = _word(p, True, False, on if poster else _until(accent, '000000', 'FFFFFF'), size, nepali=ne, rtl=rtl)
            if poster:
                # the poster is as high as the planned rows, and the text below it starts there: the rows are broken where they were planned
                t = '\n'.join(_broken(t, size, TEXT - 2 * PAD, BOLD))
                field = 2 * PAD + p['head'] + 22 + p['high']; before, after = PAD, field - PAD - p['head'] + 14 - GAP; indent = '<w:ind w:left="{0}" w:right="{0}"/>'.format(PAD * 20)
                drawing = _behind([('Poster', accent, [[(0, 0), (TEXT, 0), (TEXT, field), (0, field)]])] + [(n, c, ['discs', [(x, y + PAD + p['head'] + 22, r) for x, y, r in ps[1]]]) for n, c, ps in p['art']])
            else: drawing = _behind(p['art']); before = round(p['high']) + 20
            if ne:   # Nepali letters set their own row height, about 1.2 sizes: the rest of the planned room goes below the title
                if poster: after += p['head'] * (1 - 1.2 / lh)
                lh = 1.2; after += 12 if poster else 0   # and a little more, for a program that sets them tighter
        else:
            size, lh, after = p['spec'][role]; lh = _lead(t, lh, lh + .2); pinned = role == 'pinned'
            run = _word(p, role == 'when', pinned, _until(accent, '000000', 'FFFFFF') if pinned and not poster else ink, size, 'Georgia' if pinned else '', ne, rtl)
            if poster and not pinned: frame = '<w:pBdr><w:top w:val="single" w:sz="12" w:space="%d" w:color="111111"/></w:pBdr>' % GAP; before = GAP; after = GAP
            if pinned: before = 24; frame = '' if poster else '<w:pBdr><w:top w:val="single" w:sz="6" w:space="12" w:color="%s"/></w:pBdr>' % _mix(accent, 'FFFFFF', .70)
        text = '<w:br/>'.join('<w:t xml:space="preserve">%s</w:t>' % _x(s) for s in t.split('\n'))
        body.append('<w:p><w:pPr>%s%s%s<w:spacing w:before="%d" w:after="%d" w:line="%d" w:lineRule="%s"/>%s<w:jc w:val="%s"/></w:pPr><w:r>%s%s</w:r></w:p>'
                    % ('<w:pStyle w:val="Title"/>' if role == 'title' else '', frame, '<w:bidi/>' if rtl else '', round(before * 20), round(after * 20), *((round(size * lh * 20), 'atLeast' if ne else 'exact') if role == 'title' else (round(lh * (185 if ne else 211)), 'auto')), indent, jc, run, text))
    head = _xml('<w:hdr xmlns:w="%s" xmlns:wp="%s" xmlns:mc="http://schemas.openxmlformats.org/markup-compatibility/2006" xmlns:wps="%sShape"><w:p><w:pPr><w:spacing w:before="0" w:after="0"/></w:pPr>%s</w:p></w:hdr>' % (W, WP, MS, drawing))
    document = _xml('<w:document xmlns:w="%s" xmlns:r="%s"><w:body>%s<w:sectPr><w:headerReference w:type="first" r:id="rId2"/><w:pgSz w:w="11906" w:h="16838"/>'
                    '<w:pgMar w:top="794" w:right="907" w:bottom="794" w:left="907" w:header="240" w:footer="400" w:gutter="0"/><w:titlePg/></w:sectPr></w:body></w:document>' % (W, R, ''.join(body)))
    styles = _xml('<w:styles xmlns:w="%s"><w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/></w:style>'
                  '<w:style w:type="paragraph" w:styleId="Title"><w:name w:val="Title"/><w:basedOn w:val="Normal"/></w:style></w:styles>' % W)
    return _package('word/document.xml', [('word/document.xml', 'wordprocessingml.document.main', document),
                                          ('word/styles.xml', 'wordprocessingml.styles', styles),
                                          ('word/_rels/document.xml.rels', None, _rels(('styles', 'styles.xml'), ('header', 'header1.xml'))), ('word/header1.xml', 'wordprocessingml.header', head)])


def _page(title, css, body):
    # the one style sheet is allowed by its hash; nothing can be fetched or run
    css += '@media print{*{-webkit-print-color-adjust:exact;print-color-adjust:exact}}'
    allow = base64.b64encode(hashlib.sha256(css.encode()).digest()).decode()
    return ('<!doctype html>\n<html><head><meta charset="utf-8">'
            '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'sha256-%s\'">'
            '<meta name="viewport" content="width=device-width, initial-scale=1"><title>%s</title><style>%s</style></head>'
            '<body>%s</body></html>\n' % (allow, _x(title), css, body)).encode('utf-8')


def _lang(text): return ' lang="ne"' if DEVA.search(text) else ' dir="rtl"' if _rtl(text) else ''


def invitation_html(state):
    p = _plan(state); poster, accent = p['poster'], p['accent']; dark = _until(accent, '000000', 'FFFFFF')
    css = ('@page{size:A4;margin:14mm 16mm}*{box-sizing:border-box}body{margin:0;background:#fff;color:#%s;font-family:%s;text-align:%s}main{max-width:178mm;margin:0 auto}'
           'svg{display:block;width:100%%;height:auto}h1,p{margin:0;white-space:pre-wrap;overflow-wrap:break-word}h1{font-weight:700;text-wrap:balance;font-size:%gpt;line-height:%g}'
           % ('111111' if poster else _mix(accent, INK, .85), FACES[p['face']][1], p['align'], p['size'], p['tall']))
    for role, (pt, lh, after) in p['spec'].items(): css += '.%s{font-size:%gpt;line-height:%g;margin-bottom:%gpt}.%s:lang(ne){line-height:%g}' % (role, pt, lh, after, role, lh + .2)
    css += 'p{text-wrap:pretty}.when{font-weight:700}.pinned{font-family:%s;font-style:italic}.pinned:lang(ne){font-style:normal}' % FACES['serif'][1]
    if poster: css += '.field{background:#%s;color:#%s;padding:%dpt 0;margin-bottom:14pt}h1{padding:0 %dpt 22pt;}.when,.line,.price{border-top:1.5pt solid #111;padding:%dpt 0}.pinned{margin-top:16pt}' % (accent, _on(accent), PAD, PAD, GAP)
    else: css += 'h1{color:#%s;margin:18pt 0 8pt}.pinned{color:#%s;margin-top:13pt;padding-top:13pt;border-top:.75pt solid #%s}' % (dark, dark, _mix(accent, 'FFFFFF', .70))
    css += '@media screen{main{max-width:210mm;padding:clamp(14px,4vw,14mm) clamp(14px,4vw,16mm)}h1{font-size:clamp(24pt,%gvw,%gpt)}}' % (p['size'] / 6.2, p['size'])
    art = _svg(p['art'], TEXT, p['high']); body = ''
    for role, t in p['blocks']:
        body += '<h1%s>%s</h1>' % (_lang(t), _x(t)) if role == 'title' else '<p class="%s"%s>%s</p>' % (role, _lang(t), _x(t))
    if poster: body = '<div class="field">%s</div>%s' % (body[:(cut := body.find('</h1>') + 5)] + art, body[cut:]) if '</h1>' in body else body
    else: body = art + body
    return _page(p['title'], css, '<main>%s</main>' % body)


# ---- budget ----

def _hopeless(least, price, each, fixed):
    """Whether no number of tickets covers the costs."""
    return least is None and None not in (price, each, fixed) and (D(price) < D(each) or D(price) == D(each) and bool(D(fixed)))


def _budget_look(state):
    """The budget has no style of its own: it goes with the invitation."""
    a = next((a for a in state['artifacts'].values() if a['kind'] == 'invitation'), {}); face, accent, _ = _style(a); poster = face == 'sans'
    head = accent if poster else _colours(accent, True)['sky']; end = '111111' if poster else 'FDEBC2'
    ink = '111111' if poster else _mix(accent, INK, .85)
    return dict(poster=poster, font=FACES[face][0], css=FACES[face][1], accent=accent, head=head, on=_on(head), ink=ink, soft=_mix(ink, 'FFFFFF', .25), line=_mix(accent, 'C9C9C9', .85), tint=_mix(accent, 'FFFFFF', .90),
                end=end, end_ink='FFFFFF' if poster else ink, result=_bright(accent, end) if poster else _until(accent, '000000', end), less='FF8A7A' if poster else 'C00000')


def _text(ref, text, style=0):
    """Always an inline string: a name that starts with = stays a name."""
    return '<c r="%s" s="%d" t="inlineStr"><is><t xml:space="preserve">%s</t></is></c>' % (ref, style, _x(text))


def _number(ref, value, style):
    return '<c r="%s" s="%d"/>' % (ref, style) if value is None else '<c r="%s" s="%d"><v>%s</v></c>' % (ref, style, format(D(value), 'f'))


def _sum(ref, formula, cached, style):
    """A formula the app wrote, with the value it last worked out to."""
    words = cached is None or not re.fullmatch(r'-?\d+(?:\.\d+)?', str(cached))
    return '<c r="%s" s="%d"%s><f>%s</f><v>%s</v></c>' % (ref, style, ' t="str"' if words else '', _x(formula), _x(cached or '') if words else format(D(cached), 'f'))


def _sheet(rows, heights, widths, front=False, after='', drawing=''):
    return _xml('<worksheet xmlns="%s" xmlns:r="%s"><sheetPr><pageSetUpPr fitToPage="1"/></sheetPr><sheetViews><sheetView showGridLines="0"%s workbookViewId="0"><pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/>'
                '<selection pane="bottomLeft" activeCell="B2" sqref="B2"/></sheetView></sheetViews><sheetFormatPr defaultRowHeight="15"/><cols>%s</cols><sheetData>%s</sheetData>%s<printOptions horizontalCentered="1"/>'
                '<pageMargins left="0.6" right="0.6" top="0.7" bottom="0.7" header="0.3" footer="0.3"/><pageSetup paperSize="9" orientation="portrait" fitToHeight="0"/>%s</worksheet>'
                % (S, R, ' tabSelected="1"' if front else '', ''.join('<col min="{0}" max="{0}" width="{1}" customWidth="1"/>'.format(n, w) for n, w in enumerate(widths, 1)),
                   ''.join('<row r="%d" ht="%g" customHeight="1">%s</row>' % (n, heights(n), ''.join(cells)) for n, cells in sorted(rows.items())), after, drawing))


def _bars(k, names, amounts, money):
    """A chart of takings against cost that Excel keeps drawing from the cells. names, amounts: [(cell, text or value)]."""
    where = lambda cells: '(%s)' % ','.join('Budget!$%s$%s' % (c[0], c[1:]) for c, _ in cells); points = lambda cells: ''.join('<c:pt idx="%d"><c:v>%s</c:v></c:pt>' % (n, _x(v)) for n, (_, v) in enumerate(cells) if v not in (None, ''))
    fill = lambda c: '<a:solidFill><a:srgbClr val="%s"/></a:solidFill>' % c; shape = lambda c: '<c:spPr>%s<a:ln><a:noFill/></a:ln></c:spPr>' % fill(c); none = '<c:spPr><a:noFill/><a:ln><a:noFill/></a:ln></c:spPr>'
    words = lambda pt, b=0: '<c:txPr><a:bodyPr/><a:lstStyle/><a:p><a:pPr><a:defRPr sz="%d" b="%d">%s<a:latin typeface="Arial"/></a:defRPr></a:pPr><a:endParaRPr lang="en-US"/></a:p></c:txPr>' % (pt * 100, b, fill(k['ink']))
    axis = '<c:scaling><c:orientation val="%s"/>%s</c:scaling><c:delete val="%d"/><c:axPos val="%s"/>'; gold = k['accent'] if k['poster'] else 'F3C263'; cost = '111111' if k['poster'] else _until(k['accent'], '000000', 'FFFFFF')
    return _xml('<c:chartSpace xmlns:c="%s" xmlns:a="%s" xmlns:r="%s"><c:roundedCorners val="0"/><c:chart><c:autoTitleDeleted val="1"/><c:plotArea><c:layout/><c:barChart><c:barDir val="bar"/><c:grouping val="clustered"/><c:varyColors val="0"/>'
                '<c:ser><c:idx val="0"/><c:order val="0"/>%s<c:invertIfNegative val="0"/><c:dPt><c:idx val="1"/><c:invertIfNegative val="0"/><c:bubble3D val="0"/>%s</c:dPt>'
                '<c:dLbls>%s%s<c:showLegendKey val="0"/><c:showVal val="1"/><c:showCatName val="0"/><c:showSerName val="0"/><c:showPercent val="0"/><c:showBubbleSize val="0"/></c:dLbls>'
                '<c:cat><c:strRef><c:f>%s</c:f><c:strCache><c:ptCount val="2"/>%s</c:strCache></c:strRef></c:cat><c:val><c:numRef><c:f>%s</c:f><c:numCache><c:formatCode>%s</c:formatCode><c:ptCount val="2"/>%s</c:numCache></c:numRef></c:val></c:ser>'
                '<c:gapWidth val="45"/><c:axId val="111"/><c:axId val="222"/></c:barChart><c:catAx><c:axId val="111"/>%s<c:majorTickMark val="none"/><c:minorTickMark val="none"/><c:tickLblPos val="low"/>%s%s<c:crossAx val="222"/></c:catAx>'
                '<c:valAx><c:axId val="222"/>%s<c:majorTickMark val="none"/><c:minorTickMark val="none"/><c:tickLblPos val="none"/><c:crossAx val="111"/></c:valAx>%s</c:plotArea><c:plotVisOnly val="1"/><c:dispBlanksAs val="gap"/></c:chart>%s</c:chartSpace>'
                % (CH, A, R, shape(gold), shape(cost), none, words(12, 1), where(names), points(names), where(amounts), money, points(amounts),
                   axis % ('maxMin', '', 0, 'l'), none, words(11), axis % ('minMax', '<c:min val="0"/>', 1, 't'), none, none))


def _budget(state):
    """(shown, {role: row}, costs, heading, its words) of the budget as accepted."""
    _, a = _artifact(state, 'budget'); role = lambda r: (state['fields'].get(r['f']) or {}).get('role', 'cost' if 'basis' in r else None); code = state['currency'].get('code'); w = C['words'](a)
    return a['shown'], {role(r): r for r in a['rows'] if 'basis' not in r}, [r for r in a['rows'] if 'basis' in r], '%s (%s)' % (w['amount'], code) if code else w['amount'], w


def budget_xlsx(state):
    shown, by, costs, heading, w = _budget(state); currency = state['currency']; k = _budget_look(state); PER, ONCE, UNKNOWN, NONE = (w[n] for n in ('per_head', 'once', 'unknown', 'none'))
    value = lambda name: shown.get(by[name]['f'])
    # name: (number format, font, fill, border, side, indent)
    fonts = [(11, k['ink'], 0, 'Arial'), (18 if k['poster'] else 15, k['on'], 1, k['font']), (11, k['ink'], 1, 'Arial'), (15, k['end_ink'], 1, k['font']), (11, k['soft'], 0, 'Arial'), (11, k['on'], 0, 'Arial'), (16, k['result'], 1, 'Arial')]
    edges = [('', ''), ('', ('hair', k['soft'])), (('thin', k['ink']), ('hair', k['soft'])), (('medium', k['ink']), ('double', k['ink'])), (('hair', k['soft']), ('hair', k['soft']))]
    LOOK = {'blank': (0, 0, 0, 0, '', 0), 'head': (0, 1, 2, 0, 'left', 1), 'headn': (0, 5, 2, 0, 'right', 1), 'name': (0, 0, 0, 1, 'left', 1), 'sub': (0, 4, 0, 1, 'left', 3), 'money': (164, 0, 0, 1, 'right', 1), 'whole': (3, 0, 0, 1, 'right', 1),
            'type': (164, 2, 3, 4, 'right', 1), 'typen': (3, 2, 3, 4, 'right', 1), 'pick': (0, 0, 3, 4, 'left', 1), 'sumname': (0, 2, 0, 2, 'left', 1), 'sum': (164, 2, 0, 2, 'right', 1), 'endname': (0, 3, 4, 3, 'left', 1), 'end': (164, 6, 4, 3, 'right', 1), 'strongname': (0, 2, 0, 1, 'left', 1), 'strong': (3, 2, 0, 1, 'right', 1)}
    Z = {name: n for n, name in enumerate(LOOK)}; label = {'money': 'name', 'whole': 'name', 'sum': 'sumname', 'end': 'endname', 'strong': 'strongname'}

    inputs = {1: [_text('A1', w['input'], Z['head']), _text('B1', w['value'], Z['headn']), _number('C1', None, Z['head'])],
              2: [_text('A2', by['count']['label'], Z['name']), _number('B2', value('count'), Z['typen'])],
              3: [_text('A3', by['price']['label'], Z['name']), _number('B3', value('price'), Z['type'])],
              5: [_text('A5', w['cost'], Z['head']), _text('B5', heading, Z['headn']), _text('C5', w['charged'], Z['headn'])]}
    first, last = 6, 5 + len(costs); names = {2: by['count']['label'], 3: by['price']['label']}; said = {}
    for n, r in enumerate(costs, first):
        names[n] = r['label']
        inputs[n] = [_text('A%d' % n, r['label'], Z['name']), _number('B%d' % n, shown.get(r['f']), Z['type']),
                     _text('C%d' % n, {'per_head': PER, 'once': ONCE}.get(r['basis'], UNKNOWN), Z['pick'])]

    budget = {1: [_text('A1', w['budget'], Z['head']), _text('B1', heading, Z['headn'])]}; at = {}

    def line(name, text, formula, cached, style, sub=False):
        n = len(budget) + 1; at[name] = 'B%d' % n; said[n] = text; style, words = Z[style], Z['sub' if sub else label[style]]
        budget[n] = [_text('A%d' % n, text, words), _number(at[name], None, style) if formula is None else _sum(at[name], formula, cached, style)]

    # A blank cell counts as 0 in a spreadsheet, so each formula stays blank while something it needs is blank.
    copy = lambda cell: 'IF(Inputs!{0}="","",Inputs!{0})'.format(cell)
    need = lambda *cells: 'COUNT(%s)<%d' % (','.join(cells), len(cells))
    line('count', by['count']['label'], copy('B2'), value('count'), 'whole')
    line('price', by['price']['label'], copy('B3'), value('price'), 'money')
    line('revenue', by['revenue']['label'], 'IF(%s,"",%s*%s)' % (need(at['count'], at['price']), at['count'], at['price']), value('revenue'), 'sum')
    for n, r in enumerate(costs, first): line(r['f'], r['label'], copy('B%d' % n), shown.get(r['f']), 'money', True)
    # A cost that says neither how it is paid nor a number would be left out of the sum: then there is no sum. Only a row that was emptied whole counts for nothing.
    named, amounts, basis = ('Inputs!$%s$%d:$%s$%d' % (c, first, c, last) for c in 'ABC')
    for name, word in (('per_head', PER), ('fixed', ONCE)):
        formula = ('IF(ROWS({b})-COUNTIF({b},"{p}")-COUNTIF({b},"{o}")-COUNTIFS({n},"",{a},"",{b},"")+COUNTIF({b},"{w}")-COUNTIFS({b},"{w}",{a},">=0")-COUNTIFS({b},"{w}",{a},"<0")>0,"",SUMIF({b},"{w}",{a}))'
                   .format(n=named, a=amounts, b=basis, p=PER, o=ONCE, w=word)) if costs else None
        line(name, by[name]['label'], formula, value(name), 'money')
    n, price, each, fixed = at['count'], at['price'], at['per_head'], at['fixed']
    line('total', by['total']['label'], 'IF(%s,"",%s+%s*%s)' % (need(fixed, each, n), fixed, each, n), value('total'), 'sum')
    line('surplus', by['surplus']['label'], 'IF(%s,"",%s-%s)' % (need(at['revenue'], at['total']), at['revenue'], at['total']), value('surplus'), 'end')
    least = value('min_tickets'); p, v, x = value('price'), value('per_head'), value('fixed')
    if _hopeless(least, p, v, x): least = NONE
    line('min_tickets', by['min_tickets']['label'],
         'IF({0},"",IF({1}<{2},"{4}",IF({3}=0,0,IF({1}={2},"{4}",ROUNDUP(ROUND({3}/({1}-{2}),9),0)))))'.format(need(price, each, fixed), price, each, fixed, NONE), least, 'strong')

    sign = _clean(currency.get('sign') or currency.get('code') or '').replace('"', '')
    if sign[-1:].isalpha(): sign += ' '
    places = '.' + '0' * currency['places'] if currency['places'] else ''
    money = _x(('"%s"' % sign if sign else '') + '#,##0' + places)
    side = lambda name, how: '<%s style="%s"><color rgb="FF%s"/></%s>' % (name, *how, name) if how else '<%s/>' % name
    styles = _xml('<styleSheet xmlns="%s"><numFmts count="1"><numFmt numFmtId="164" formatCode="%s"/></numFmts><fonts count="%d">%s</fonts>'
                  '<fills count="5"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill>%s</fills><borders count="%d">%s</borders>'
                  '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs><cellXfs count="%d">%s</cellXfs>'
                  '<cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles><dxfs count="1"><dxf><font><color rgb="FF%s"/></font></dxf></dxfs></styleSheet>' % (
                      S, money, len(fonts), ''.join('<font>%s<sz val="%d"/><color rgb="FF%s"/><name val="%s"/></font>' % ('<b/>' if b else '', pt, c, f) for pt, c, b, f in fonts),
                      ''.join('<fill><patternFill patternType="solid"><fgColor rgb="FF%s"/><bgColor indexed="64"/></patternFill></fill>' % c for c in (k['head'], k['tint'], k['end'])),
                      len(edges), ''.join('<border><left/><right/>%s%s<diagonal/></border>' % (side('top', a), side('bottom', b)) for a, b in edges), len(LOOK),
                      ''.join('<xf numFmtId="%d" fontId="%d" fillId="%d" borderId="%d" xfId="0" applyNumberFormat="1" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment%s vertical="center"%s%s/></xf>'
                              % (f, t, l, b, ' horizontal="%s"' % h if h else '', ' wrapText="1"' if h == 'left' else '', ' indent="%d"' % i if i else '') for f, t, l, b, h, i in LOOK.values()), k['less']))

    def tall(texts, big):
        return lambda n: 38 if n in big else max(24, _rows(texts.get(n, ''), 11.5, 215) * _lead(texts.get(n, ''), 15, 19) + 9)
    end = int(at['surplus'][1:]); below = len(budget) + 1   # rows count from 0 in a drawing
    drawing = _xml('<xdr:wsDr xmlns:xdr="%s" xmlns:a="%s"><xdr:twoCellAnchor><xdr:from><xdr:col>0</xdr:col><xdr:colOff>0</xdr:colOff><xdr:row>%d</xdr:row><xdr:rowOff>0</xdr:rowOff></xdr:from>'
                   '<xdr:to><xdr:col>2</xdr:col><xdr:colOff>0</xdr:colOff><xdr:row>%d</xdr:row><xdr:rowOff>0</xdr:rowOff></xdr:to><xdr:graphicFrame macro=""><xdr:nvGraphicFramePr><xdr:cNvPr id="2" name="Takings and cost"/><xdr:cNvGraphicFramePr/></xdr:nvGraphicFramePr>'
                   '<xdr:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/></xdr:xfrm><a:graphic><a:graphicData uri="%s"><c:chart xmlns:c="%s" xmlns:r="%s" r:id="rId1"/></a:graphicData></a:graphic></xdr:graphicFrame><xdr:clientData/></xdr:twoCellAnchor></xdr:wsDr>'
                   % (SD, A, below, below + 9, CH, CH, R))
    chart = _bars(k, [('A' + at[r][1:], by[r]['label']) for r in ('revenue', 'total')], [(at[r], value(r)) for r in ('revenue', 'total')], money)
    choose = ('<dataValidations count="1"><dataValidation type="list" allowBlank="0" showErrorMessage="1" sqref="C%d:C%d"><formula1>"%s,%s,%s"</formula1></dataValidation></dataValidations>' % (first, last, PER, ONCE, UNKNOWN)) if costs else ''
    red = '<conditionalFormatting sqref="B%d"><cfRule type="cellIs" dxfId="0" priority="1" operator="lessThan"><formula>0</formula></cfRule></conditionalFormatting>' % end
    book = _xml('<workbook xmlns="%s" xmlns:r="%s"><sheets><sheet name="Inputs" sheetId="1" r:id="rId1"/>'
                '<sheet name="Budget" sheetId="2" r:id="rId2"/></sheets><calcPr calcId="191029" fullCalcOnLoad="1"/></workbook>' % (S, R))
    return _package('xl/workbook.xml', [
        ('xl/workbook.xml', 'spreadsheetml.sheet.main', book),
        ('xl/_rels/workbook.xml.rels', None, _rels(('worksheet', 'worksheets/sheet1.xml'), ('worksheet', 'worksheets/sheet2.xml'), ('styles', 'styles.xml'))),
        ('xl/styles.xml', 'spreadsheetml.styles', styles),
        ('xl/worksheets/sheet1.xml', 'spreadsheetml.worksheet', _sheet(inputs, tall(names, (1, 5)), (40, 20, 18), True, choose)),
        ('xl/worksheets/sheet2.xml', 'spreadsheetml.worksheet', _sheet(budget, tall(said, (1, end)), (44, 24), False, red, '<drawing r:id="rId1"/>')),
        ('xl/worksheets/_rels/sheet2.xml.rels', None, _rels(('drawing', '../drawings/drawing1.xml'))),
        ('xl/drawings/drawing1.xml', 'drawing', drawing), ('xl/drawings/_rels/drawing1.xml.rels', None, _rels(('chart', '../charts/chart1.xml'))),
        ('xl/charts/chart1.xml', 'drawingml.chart', chart)])


def budget_html(state):
    """The budget as a page, for print."""
    shown, by, costs, heading, w = _budget(state); PER, ONCE, UNKNOWN, NONE = (w[n] for n in ('per_head', 'once', 'unknown', 'none')); k = _budget_look(state); currency = state['currency']
    places = currency['places']; money = lambda v: '' if v is None else (t := C['money'](v, currency)) + ('' if '.' in t[-places - 1:] or not places else '.' + '0' * places)
    row = lambda kind, r, text: '<tr class="%s"><td%s>%s</td><td class="n">%s</td></tr>' % (kind, _lang(r['label']), _x(r['label']), _x(text) or '<i>%s</i>' % UNKNOWN); amount = lambda name: money(shown.get(by[name]['f']))
    least, p, v, x = (shown.get(by[n]['f']) for n in ('min_tickets', 'price', 'per_head', 'fixed')); rows = [row('', by['count'], shown.get(by['count']['f']) or ''), row('', by['price'], amount('price')), row('sum', by['revenue'], amount('revenue')),
            *('<tr class="sub"><td%s>%s <small>%s</small></td><td class="n">%s</td></tr>' % (_lang(r['label']), _x(r['label']), {'per_head': PER, 'once': ONCE}.get(r['basis'], w['ask']), _x(money(shown.get(r['f']))) or '<i>%s</i>' % UNKNOWN) for r in costs),
            row('', by['per_head'], amount('per_head')), row('', by['fixed'], amount('fixed')), row('sum', by['total'], amount('total')), '<tr class="end%s"><td colspan="2"><span><b%s>%s</b><b class="n">%s</b></span></td></tr>' % (' less' if D(shown.get(by['surplus']['f']) or 0) < 0 else '', _lang(by['surplus']['label']), _x(by['surplus']['label']), _x(amount('surplus')) or '<i>%s</i>' % UNKNOWN), row('strong', by['min_tickets'], least if least is not None else NONE if _hopeless(least, p, v, x) else '')]
    got, cost, least_, guests = (float(shown.get(by[n]['f']) or 0) if (shown.get(by[n]['f']) or 0) != NONE else 0 for n in ('revenue', 'total', 'min_tickets', 'count')); bars = ''
    colours = dict(fg=k['ink'], strong=k['ink'], got=k['accent'] if k['poster'] else 'F3C263', cost='111111' if k['poster'] else _until(k['accent'], '000000', 'FFFFFF')); colours['seat'] = colours['cost'] if not k['poster'] else k['accent'] if _contrast(k['accent'], 'FFFFFF') > 1.6 else '111111'

    def drawn(figure, high): nonlocal bars; bars += '<div>%s</div>' % _svg(figure[0], TEXT, high).replace('</svg>', ''.join('<text x="%.1f" y="%.1f" font-size="%g" font-weight="%d" fill="#%s" text-anchor="%s">%s</text>' % (
        x + (w if side == 'right' else 0), y + 4 + pt * .85, pt, 700 if bold else 400, colour, 'end' if side == 'right' else 'start', _x(t)) for x, y, w, h, t, pt, colour, bold, side in figure[1]) + '</svg>')
    if got > 0 and cost > 0: drawn(_figure('bars', ((got, by['revenue']['label'], amount('revenue')), (cost, by['total']['label'], amount('total')), ''), (0, 0, TEXT, 146), colours, 'left', False), 146)
    if least_ >= 1 and (least_ > 60 or 0 < guests < least_): drawn(_figure('bars', ((guests, by['count']['label'], shown[by['count']['f']]), (least_, by['min_tickets']['label'], least), ''), (0, 0, TEXT, 146), colours, 'left', False), 146)
    elif least_ >= 1:
        said = '%s: %s' % (by['min_tickets']['label'], least); every = int(guests) if 1 <= guests <= 60 else None; n = max(int(least_), every or 0); high = 32 + math.ceil(n / 20) * min(34, TEXT / min(n, 20))
        drawn(_figure('seats', (int(least_), every, said), (0, 4, TEXT, high - 4), colours, 'left', False), high)
    css = ('@page{size:A4;margin:14mm 16mm}*{box-sizing:border-box}body{margin:0;background:#fff;color:#%(ink)s;font:11.5pt/1.35 Arial,"Helvetica Neue",' + DEVA_CSS + ',sans-serif}main{max-width:178mm;margin:0 auto}svg{display:block;width:100%%;height:auto}div{margin-top:26pt;break-inside:avoid}'
           'table{border-collapse:collapse;width:100%%;font-variant-numeric:tabular-nums lining-nums}td{text-align:left}tr.h{background:#%(head)s}th{color:#%(on)s;font:700 24pt/1 %(css)s;padding:14pt 12pt;text-align:left}span{display:flex;justify-content:space-between;align-items:baseline;gap:16pt}th small{font:400 11pt Arial}td{padding:7pt 12pt;border-bottom:.5pt solid #%(line)s;overflow-wrap:anywhere}'
           '.n{text-align:right;white-space:nowrap}.sub td:first-child{padding-left:28pt;color:#%(soft)s}small{font-size:9pt}i{font:400 10pt Arial;color:#%(soft)s}.end i{color:inherit}.sum td,.strong td{font-weight:700}.sum td{border-top:1pt solid #%(ink)s}'
           '.end td{font:700 18pt/1.2 %(css)s;color:#%(end_ink)s;border-top:1.5pt solid #%(ink)s;border-bottom:3pt double #%(ink)s;padding:12pt}.end .n{color:#%(result)s;font-size:21pt}'
           'tr.end{background:#%(end)s}.less .n{color:#%(less)s}@media screen{main{padding:14mm 16px}}') % k
    return _page(w['budget'], css, '<main><table><tr class="h"><th colspan="2"><span><b%s>%s</b><small>%s</small></span></th></tr>%s</table>%s</main>' % (_lang(w['budget']), _x(w['budget']), _x(heading), ''.join(rows), bars))


# ---- slides ----

WIDE_, HIGH = 12192000, 6858000
SW, SH, SKY = 960, 540, 190
NS = 'xmlns:a="%s" xmlns:r="%s" xmlns:p="%s"' % (A, R, P)
TREE = '<p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr><p:grpSpPr/>'
MOONS = ((.16, .24), (.5, .42), (.84, .60))   # it rises from slide to slide
STRONG = ('price', 'surplus', 'min_tickets', 'total', 'revenue', 'per_head', 'fixed', 'cost')   # values that stand out in a line


def _theme(accent, font):
    colours = ''.join('<a:%s><a:srgbClr val="%s"/></a:%s>' % (k, v, k) for k, v in zip(
        ('dk1', 'lt1', 'dk2', 'lt2', 'accent1', 'accent2', 'accent3', 'accent4', 'accent5', 'accent6', 'hlink', 'folHlink'),
        ('000000', 'FFFFFF', '222222', 'EEEEEE', accent, 'F3C263', '4F7A2E', '7A6A2E', '5B2E7A', '2E7A6A', '0563C1', '954F72')))
    font = '<a:latin typeface="%s"/><a:ea typeface=""/><a:cs typeface="%s"/>' % (font, COMPLEX)
    fill = '<a:solidFill><a:schemeClr val="phClr"/></a:solidFill>'
    return _xml('<a:theme xmlns:a="%s" name="Plain"><a:themeElements><a:clrScheme name="Plain">%s</a:clrScheme>'
                '<a:fontScheme name="Plain"><a:majorFont>%s</a:majorFont><a:minorFont>%s</a:minorFont></a:fontScheme>'
                '<a:fmtScheme name="Plain"><a:fillStyleLst>%s</a:fillStyleLst><a:lnStyleLst>%s</a:lnStyleLst>'
                '<a:effectStyleLst>%s</a:effectStyleLst><a:bgFillStyleLst>%s</a:bgFillStyleLst></a:fmtScheme></a:themeElements></a:theme>'
                % (A, colours, font, font, fill * 3, ('<a:ln w="9525">%s</a:ln>' % fill) * 3, '<a:effectStyle><a:effectLst/></a:effectStyle>' * 3, fill * 3))


def _needs(line, pt, big, box):
    """The height of one line of text whose values are `big` times as large."""
    n = at = 0; now = tall = 0
    for text, role in line:
        size = pt * big if role in STRONG else pt
        for word in re.findall(r'\S+\s*|\s+', text):
            w = _em(word.rstrip()) * size
            if at and at + w > box: n += now; at = now = 0
            while w > box: n += size * _lead(word, 1.22, 1.5); w -= box
            now = max(now, size * _lead(word, 1.22, 1.5)); at += w + (.28 * size if word[-1:].isspace() else 0)
    return n + now


def _figure(kind, values, box, k, align, poster):
    """(drawing, [(x, y, w, h, text, size, colour, bold, side)]) that says with shapes what the slide says in words."""
    x, y, w, h = box; rect = lambda a, b, c, d: [(a, b), (a + c, b), (a + c, b + d), (a, b + d)]
    if kind == 'bars':
        (got, name, text), (cost, name2, text2), rest = values; scale = w / max(got, cost); art, words = [], []; step = min(118 if poster else 86, (h - (26 if rest else 0)) / 2); thick = step - 40
        y += h - 2 * step - (26 if rest else 0) if poster else 0
        for n, (v, a, b, colour) in enumerate(((got, name, text, k['got']), (cost, name2, text2, k['cost']))):
            top = y + n * step; big = _fit(b, (20, 17, 14, 11), w * .5, lambda _: 1); left = w - _em(b) * big - 12
            words += [(x, top + 1, left, 24, a, _fit(a, (16, 14, 12, 10, 8), left, lambda _: 1), k['fg'], False, 'left'), (x + w * .4, top - 3, w * .6, 26, b, big, k['fg'], True, 'right')]
            art.append((a, colour, [rect(x, top + 27, v * scale, thick)]))
        a, b = sorted((got, cost)); top = y + (step if got >= cost else 0) + 27
        if b - a > 0: art.append(('Difference', k['fg'], ['frame', (x + a * scale, top, (b - a) * scale, thick)]))   # the open part is the difference
        if rest: words.append((x, y + 2 * step - 6, w, 26, rest, 15, k['strong'], True, 'right'))
        return art, words
    full, every, text = values; discs = _seats(max(full, every or 0), x, y + (28 if text else 0), w, h - (28 if text else 0), 'left' if text else align, (118 if poster else 74) if text else 1e9)
    art = [('Seat', k['seat'], ['discs', discs[:full]])] + ([('Seat over', k['seat'], ['rings', discs[full:]])] if discs[full:] else [])
    return art, [(x, y - 5, w, 26, text, _fit(text, (17, 15, 13, 11, 9), w, lambda _: 1), k['fg'], True, 'left')] if text else []


def _deck(state, whole=False):
    """(style, [slide]) in points, for both forms of the slides. whole: for a file that would cut off what does not fit, so that is refused; in
    PowerPoint the text is all there, below the edge of its slide."""
    aid, a = _artifact(state, 'slides'); runs = _runs(state, aid); face, accent, align = _style(a); poster = face == 'sans'; roles = {b['id']: b['role'] for b in a['blocks']}
    if len(a['slides']) != 3: raise ValueError('This project does not have three slides.')
    ids = {f['role']: i for i, f in state['fields'].items() if f['role'] != 'cost'}; guests = _guests(state, a); night = _night(state); drawn = False; out = []; dark = _until(accent, '000000', 'FFFFFF')
    for n, blocks in enumerate(a['slides']):
        head = [runs[b] for b in blocks if roles[b] == 'heading']; lines = [part for b in blocks if roles[b] != 'heading' for part in _split(runs[b])]; have = {r: t for line in lines for t, r in line if r}
        # a value is called what the slide itself calls it
        said = {line[1][1]: line[0][0].strip(' :') for line in lines if len(line) > 1 and line[1][1] and line[0][0].rstrip().endswith(':')}; label = lambda r: C['said'](state['fields'][ids[r]], a); called = lambda r: said.get(r) or label(r)
        number = lambda r: float(a['shown'][ids[r]]) if r in have and a['shown'].get(ids[r]) is not None else None
        got, cost, least = number('revenue'), number('total'), number('min_tickets'); figure = None
        if got and cost and got > 0 and cost > 0 and not drawn: figure = 'bars', ((got, called('revenue'), have['revenue']), (cost, called('total'), have['total']), '%s: %s' % (label('surplus'), C['money'](a['shown'][ids['surplus']], state['currency'])) if 'surplus' in have else '')
        elif least and guests and (least > 60 or guests < least): figure = 'bars', ((guests, label('count'), a['shown'][ids['count']]), (least, called('min_tickets'), have['min_tickets']), '')   # too many to draw one by one, or more than are coming
        elif least and 1 <= least <= 60: figure = 'seats', (int(least), guests if guests and guests <= 60 else None, '%s: %s' % (called('min_tickets'), have['min_tickets']))
        elif poster and n == 0 and guests and guests <= 120: figure = 'guests', (guests, None, '')
        drawn = drawn or bool(got and cost and figure and figure[0] == 'bars')
        k = dict(bg='FFFFFF', fg=_mix(accent, INK, .85), head=dark, strong=dark, got='F3C263', cost=dark, seat=dark); art = []; sky = (270 if len(lines) == 2 else 316) if not figure and len(lines) <= 2 and sum(len(_plain(line)) for line in lines) < 120 else SKY; left, wide, top = 56, SW - 112, sky + 20
        if poster:
            k = dict(bg='FFFFFF', fg='111111', head='111111', strong='111111', got=accent, cost='111111', seat=accent); left, wide, top = 48, SW - 96, 40
            if n == 0: c = _on(accent); k.update(bg=accent, fg=c, head=c, strong=c, got=c, cost=GOLD if c == 'FFFFFF' else 'FFFFFF', seat=c)
            if n == 2: k.update(bg='111111', fg='FFFFFF', head='FFFFFF', strong=_bright(accent, '111111'), got=_bright(accent, '111111'), cost='FFFFFF', seat='FFFFFF')
        else: art = _table(SW, sky, accent, night, guests if guests and 4 <= guests <= 24 else 12, MOONS[n] if sky == SKY else (.5, .40), 58 if sky == SKY else 92, 1.6 if sky == SKY else 2.3)
        split = poster and n == 2 and figure and figure[0] == 'seats'
        if split: art = [('Panel', accent, [[(600, 0), (SW, 0), (SW, SH), (600, SH)]])]; k.update(seat=_on(accent)); wide = 600 - 48 - 32
        title = '\n'.join(map(_plain, head)); tall = _lead(title, 1.08, 1.4)
        size = _fit(title, (76, 68, 60, 54, 48, 42, 36, 30, 26, 22) if poster else ((60, 54, 48) if sky == 316 else ()) + (44, 40, 36, 32, 28, 24, 20), wide, lambda p: int(170 / p / tall) if poster else 1 if p > 36 else 2); high = _rows(title, size, wide) * size * tall + 6
        # a heading that is not at the left stands over its text, not over the drawing beside it
        if figure and not split and align != 'left':
            rows = lambda p: _rows(title, p, 456 * .96, letters); fits = lambda p: p <= size and max(_em(w, letters) for w in title.split() or ['']) * p <= 456 * .96; letters = BOLD if poster else WIDE
            one = next((p for p in (76, 68, 60, 54, 48, 44, 40, 36, 32) if fits(p) and rows(p) <= (2 if poster and rows(60) > 1 else 1)), None)
            if one: wide, size = 456, one; high = rows(one) * size * tall + 6
        at = top + high + (18 if poster else 12); end = SH - (44 if poster else 28); body = wide if split or not figure else 456
        few = len(lines) <= 2 and all(sum(r in STRONG for _, r in line) == 1 for line in lines); best = None
        # one value to a line: the words large enough to read, the value twice as large, each on one row
        for pt, big in ([(p, b) for b in (2.4, 2.1, 1.8) for p in (32, 30, 28, 26, 24, 22, 20)] if few else []) + [(p, 1.35 if any(r in STRONG for line in lines for _, r in line) else 1) for p in (32, 30, 28, 26, 24, 22, 20, 18, 16, 14, 12, *((11, 10, 9, 8) if whole else ()))]:
            best = pt, big
            if sum(_needs(line, pt, big, body) + pt * .5 for line in lines) <= end - at and (not few or big < 1.8 or all(_needs(line, pt, big, body * .96) < pt * big * 1.6 for line in lines)): break
        else:
            if whole and lines: raise ValueError('Slide %d has more text than fits on it, so the end would be cut off. Shorten it, or save the slides as PowerPoint.' % (n + 1))
        words = []
        if figure:
            box = (644, 44, 272, SH - 88) if split else (560, y := top if poster and wide == 456 else at + 4, SW - left - 560, end - y)
            kk = dict(k, fg=_on(accent)) if split else k; more, words = _figure(figure[0], figure[1], box, kk, 'right', poster); art += [('Chart', None, more)]
        out.append(dict(k, art=art, title=title, size=size, tall=tall, left=left, wide=wide, top=top, high=high, lines=lines, at=at, body=body, end=end, pt=best[0], big=best[1], words=words, low=poster))
    return dict(face=face, accent=accent, align=align), out


def _split(runs):
    """The lines of one block, which may hold line breaks."""
    out = [[]]
    for text, role in runs:
        for n, part in enumerate(text.split('\n')):
            if n: out.append([])
            if part: out[-1].append((part, role))
    return out


def slides_html(state):
    """The slides as pages, for print."""
    look, slides = _deck(state, True); body = ''
    css = ('@page{size:960pt 540pt;margin:0}body{margin:0;background:#fff;font-family:%s;text-align:%s}section{position:relative;width:960pt;height:540pt;overflow:hidden;break-after:page}section:last-child{break-after:auto}'
           'svg{position:absolute;left:0;top:0;width:960pt;height:540pt}h2,p,div{margin:0;overflow-wrap:break-word;white-space:pre-wrap}h2,div{position:absolute}h2{font-weight:700;text-wrap:balance}p{line-height:1.22;text-wrap:pretty}p:lang(ne){line-height:1.5}b{line-height:1}' % (FACES[look['face']][1], look['align']))
    for n, s in enumerate(slides, 1):
        art = [x for a in s['art'] for x in (a[2] if a[1] is None else [a])]; words = ''
        css += '#s%d{background:#%s;color:#%s}#h%d{left:%gpt;top:%gpt;width:%gpt;font-size:%gpt;line-height:%g;color:#%s}#t%d{left:%gpt;%s;width:%gpt;font-size:%gpt}#t%d p{margin-bottom:%gpt}#t%d b{color:#%s;font-size:%gem}' % (
            n, s['bg'], s['fg'], n, s['left'], s['top'], s['wide'], s['size'], s['tall'], s['head'], n, s['left'], 'bottom:%gpt' % (SH - s['end'] - s['pt'] * .5) if s['low'] else 'top:%gpt' % s['at'], s['body'], s['pt'], n, s['pt'] * .5, n, s['strong'], s['big'])
        for k, (x, y, w, h, t, pt, colour, bold, side) in enumerate(s['words']):
            css += '#w%d-%d{left:%gpt;top:%gpt;width:%gpt;font-size:%gpt;color:#%s;text-align:%s;font-weight:%d}' % (n, k, x, y, w, pt, colour, side, 700 if bold else 400); words += '<div id="w%d-%d"%s>%s</div>' % (n, k, _lang(t), _x(t))
        body += '<section id="s%d">%s<h2 id="h%d"%s>%s</h2><div id="t%d">%s</div>%s</section>' % (n, _svg(art, SW, SH), n, _lang(s['title']), _x(s['title']), n, ''.join(
            '<p%s>%s</p>' % (_lang(_plain(line)), ''.join('<b>%s</b>' % _x(t) if r in STRONG else _x(t) for t, r in line)) for line in s['lines']), words)
    return _page('Slides', css, body)


def _box(n, name, x, y, w, h, paragraphs, align, low=False):
    """A text box. paragraphs: ([(text, size, colour, bold)], line height, space after)."""
    out = ''
    for runs, lh, after in paragraphs:
        way = {'left': 'l', 'center': 'ctr', 'right': 'r'}[align]; rtl = _rtl(_plain(runs))
        out += '<a:p><a:pPr algn="%s"%s><a:lnSpc><a:spcPct val="%d"/></a:lnSpc><a:spcAft><a:spcPts val="%d"/></a:spcAft></a:pPr>%s</a:p>' % (way, ' rtl="1"' if rtl else '', round(lh * 88000 if lh < 1.4 else lh * 77000), round(after * 100), ''.join(
            '<a:r><a:rPr lang="%s" sz="%d" b="%d"><a:solidFill><a:srgbClr val="%s"/></a:solidFill><a:latin typeface="+mn-lt"/><a:cs typeface="%s"/></a:rPr><a:t>%s</a:t></a:r>' % ('ne-NP' if DEVA.search(t) else ('he-IL' if re.search('[\u0590-\u05ff]', t) else 'ar-SA') if _rtl(t) else 'en-US', round(pt * 100), bold, colour, 'Arial' if _rtl(t) else '+mn-cs', _x(t)) for t, pt, colour, bold in runs))
    return ('<p:sp><p:nvSpPr><p:cNvPr id="%d" name="%s"/><p:cNvSpPr txBox="1"/><p:nvPr/></p:nvSpPr><p:spPr><a:xfrm><a:off x="%d" y="%d"/><a:ext cx="%d" cy="%d"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom><a:noFill/></p:spPr>'
            '<p:txBody><a:bodyPr wrap="square" lIns="0" tIns="0" rIns="0" bIns="0" anchor="%s"><a:normAutofit/></a:bodyPr><a:lstStyle/>%s</p:txBody></p:sp>') % (n, name, *(round(v * E) for v in (x, y, w, h)), 'b' if low else 't', out or '<a:p/>')


def _group(n, name, inner):
    size = '<a:off x="0" y="0"/><a:ext cx="{0}" cy="{1}"/><a:chOff x="0" y="0"/><a:chExt cx="{0}" cy="{1}"/>'.format(WIDE_, HIGH)
    return '<p:grpSp><p:nvGrpSpPr><p:cNvPr id="%d" name="%s"/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr><p:grpSpPr><a:xfrm>%s</a:xfrm></p:grpSpPr>%s</p:grpSp>' % (n, name, size, inner)


def _shape(n, s): return '<p:sp><p:nvSpPr><p:cNvPr id="%d" name="%s"/><p:cNvSpPr/><p:nvPr/></p:nvSpPr><p:spPr><a:xfrm><a:off x="%d" y="%d"/><a:ext cx="%d" cy="%d"/></a:xfrm>%s%s%s</p:spPr></p:sp>' % (n, _x(s[0]), *s[1:])


def slides_pptx(state):
    look, slides = _deck(state); align = look['align']; background = '<p:bg><p:bgPr><a:solidFill>%s</a:solidFill><a:effectLst/></p:bgPr></p:bg>'
    parts = [('ppt/presentation.xml', 'presentationml.presentation.main', _xml(
        '<p:presentation %s><p:sldMasterIdLst><p:sldMasterId id="2147483648" r:id="rId1"/></p:sldMasterIdLst><p:sldIdLst>%s</p:sldIdLst>'
        '<p:sldSz cx="%d" cy="%d"/><p:notesSz cx="%d" cy="%d"/></p:presentation>'
        % (NS, ''.join('<p:sldId id="%d" r:id="rId%d"/>' % (256 + k, 2 + k) for k in range(3)), WIDE_, HIGH, HIGH, WIDE_))),
        ('ppt/_rels/presentation.xml.rels', None, _rels(('slideMaster', 'slideMasters/slideMaster1.xml'),
            *(('slide', 'slides/slide%d.xml' % n) for n in (1, 2, 3)), ('theme', 'theme/theme1.xml'))),
        ('ppt/theme/theme1.xml', 'theme', _theme(look['accent'], FACES[look['face']][0])),
        ('ppt/slideMasters/slideMaster1.xml', 'presentationml.slideMaster', _xml(
            '<p:sldMaster %s><p:cSld>%s<p:spTree>%s</p:spTree></p:cSld><p:clrMap bg1="lt1" tx1="dk1" bg2="lt2" tx2="dk2" accent1="accent1" '
            'accent2="accent2" accent3="accent3" accent4="accent4" accent5="accent5" accent6="accent6" hlink="hlink" folHlink="folHlink"/>'
            '<p:sldLayoutIdLst>%s</p:sldLayoutIdLst></p:sldMaster>' % (NS, background % '<a:schemeClr val="bg1"/>', TREE, ''.join('<p:sldLayoutId id="%d" r:id="rId%d"/>' % (2147483648 + n, n) for n in (1, 2, 3))))),
        ('ppt/slideMasters/_rels/slideMaster1.xml.rels', None, _rels(*(('slideLayout', '../slideLayouts/slideLayout%d.xml' % n) for n in (1, 2, 3)), ('theme', '../theme/theme1.xml')))]
    for n, s in enumerate(slides, 1):
        picture = _objects([a for a in s['art'] if a[1] is not None]); chart = _objects([x for a in s['art'] if a[1] is None for x in a[2]]); ids = iter(range(10, 1000))
        text = [([(t, s['pt'] * (s['big'] if r in STRONG else 1), s['strong'] if r in STRONG else s['fg'], r in STRONG) for t, r in line], _lead(_plain(line), 1.22, 1.5), s['pt'] * .5) for line in s['lines']]
        ground = background % '<a:srgbClr val="%s"/>' % s['bg']
        inner = _box(2, 'Heading', s['left'], s['top'], s['wide'], s['high'], [([(t, s['size'], s['head'], True)], s['tall'], 0) for t in s['title'].split('\n')], align)
        inner += _box(3, 'Text', s['left'], s['at'], s['body'], s['end'] - s['at'], text, align, s['low'])
        if chart: inner += _group(5, 'Chart', ''.join(_shape(next(ids), x) for x in chart) + ''.join(_box(next(ids), 'Chart text', x, y, w, h, [([(t, pt, colour, bold)], _lead(t, 1.2, 1.45), 0)], side) for x, y, w, h, t, pt, colour, bold, side in s['words']))
        parts += [('ppt/slides/slide%d.xml' % n, 'presentationml.slide', _xml(
            '<p:sld %s><p:cSld>%s<p:spTree>%s%s</p:spTree></p:cSld><p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:sld>' % (NS, ground, TREE, inner))),
            ('ppt/slides/_rels/slide%d.xml.rels' % n, None, _rels(('slideLayout', '../slideLayouts/slideLayout%d.xml' % n))),
            # the picture is in the layout of the slide, out of the way of a person who edits words; View, Slide Master opens it
            ('ppt/slideLayouts/slideLayout%d.xml' % n, 'presentationml.slideLayout', _xml(
                '<p:sldLayout %s preserve="1"><p:cSld name="Picture %d">%s<p:spTree>%s%s</p:spTree></p:cSld><p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:sldLayout>' % (NS, n, ground, TREE, ''.join(_shape(k, x) for k, x in enumerate(picture, 2))))),
            ('ppt/slideLayouts/_rels/slideLayout%d.xml.rels' % n, None, _rels(('slideMaster', '../slideMasters/slideMaster1.xml')))]
    return _package('ppt/presentation.xml', parts)


# ---- print-ready PDF ----

# Where the pages may be cut: not through a line of text, a picture or a row of a table.
MEASURE = '''(()=>{let out=[],add=r=>r.height&&out.push([r.top+scrollY,r.bottom+scrollY]),w=document.createTreeWalker(document.body,4),n;
for(let e of document.querySelectorAll('svg,tr'))add(e.getBoundingClientRect());
while(n=w.nextNode()){let r=document.createRange();r.selectNodeContents(n);for(let q of r.getClientRects())add(q)}
return JSON.stringify([document.documentElement.scrollHeight,out])})()'''


def _pdf(page, paper=PAGE, margin=(SIDE, TOP), pages=0, limit=20):
    """The PDF of a page made above, on a Mac: a WKWebView that is in no window lays it out as for print, createPDF gives the text and shapes of
    each sheet, and Quartz puts them on paper of the right size. Call it on the main thread: it lets the run loop turn until WebKit answers.
    pages: how many full sheets there are; 0 cuts the length between lines.

    Windows makes the same file from the same HTML with WebView2, also without a window: CreateCoreWebView2Controller with HWND_MESSAGE as its
    parent, NavigateToString, and after NavigationCompleted PrintToPdf(path, settings, handler), or PrintToPdfAsync, with ShouldPrintBackgrounds
    true, ShouldPrintHeaderAndFooter false, PageWidth and PageHeight in inches (paper / 72) and the four margins in inches (margin / 72). It cuts
    the pages itself by the @page and break rules. Pass its bytes through _anonymous() too."""
    try: import Foundation, Quartz, WebKit
    except ImportError: raise ValueError('A PDF is made by the app itself on this system.') from None
    if not Foundation.NSThread.isMainThread(): raise ValueError('A PDF can only be made on the main thread.')
    end = time.monotonic() + limit; scale = .75   # a CSS pixel in points

    def wait(ready):
        while not ready():
            if time.monotonic() > end: raise ValueError('The PDF could not be made in time. Try again.')
            Foundation.NSRunLoop.currentRunLoop().runMode_beforeDate_(Foundation.NSDefaultRunLoopMode, Foundation.NSDate.dateWithTimeIntervalSinceNow_(.02))

    def answer(ask):
        got = []; ask(lambda value, error: got.append((value, error))); wait(lambda: got)
        if got[0][1] is not None or got[0][0] is None: raise ValueError('The PDF could not be made.')
        return got[0][0]
    config = WebKit.WKWebViewConfiguration.new(); config.setWebsiteDataStore_(WebKit.WKWebsiteDataStore.nonPersistentDataStore())
    wide, tall = (paper[0] - 2 * margin[0]) / scale, (paper[1] - 2 * margin[1]) / scale
    view = WebKit.WKWebView.alloc().initWithFrame_configuration_(((0, 0), (wide, tall)), config); view.setMediaType_('print'); view.loadHTMLString_baseURL_(page.decode('utf-8'), None)
    run = lambda code: answer(lambda f: view.evaluateJavaScript_completionHandler_(code, f)); wait(lambda: not view.isLoading()); wait(lambda: run("document.readyState+(document.body?.childElementCount?1:0)") == 'complete1')
    if pages: cuts = [(n * tall, tall) for n in range(pages)]
    else:
        height, kept = json.loads(run(MEASURE)); cuts, at = [], 0; height = max((b for _, b in kept), default=height)
        while at < height - 1 and len(cuts) < 200:
            to = at + tall
            if to < height:
                for a, b in sorted(kept, reverse=True):
                    if a < to < b and b - a < tall and a > at + 1: to = a
            cuts.append((at, min(to, height) - at)); at = to
    data = Foundation.NSMutableData.data(); box = ((0, 0), paper); out = Quartz.CGPDFContextCreate(Quartz.CGDataConsumerCreateWithCFData(data), box, None)
    for at, high in cuts:
        ask = WebKit.WKPDFConfiguration.new(); ask.setRect_(((0, at), (wide, high)))
        sheet = Quartz.CGPDFDocumentGetPage(Quartz.CGPDFDocumentCreateWithProvider(Quartz.CGDataProviderCreateWithCFData(answer(lambda f: view.createPDFWithConfiguration_completionHandler_(ask, f)))), 1)
        Quartz.CGPDFContextBeginPage(out, None); Quartz.CGContextTranslateCTM(out, margin[0], paper[1] - margin[1] - high * scale); Quartz.CGContextScaleCTM(out, scale, scale)
        Quartz.CGContextDrawPDFPage(out, sheet); Quartz.CGPDFContextEndPage(out)
    Quartz.CGPDFContextClose(out)
    return _anonymous(bytes(data))


def _anonymous(data):
    """A PDF without the date, the programs and the identifier that its maker wrote in. Every replacement is as long as what it replaces, so the table of places stays right."""
    data = re.sub(rb'(/(?:CreationDate|ModDate)\s*\()([^)]*)(\))', lambda m: m[1] + b"D:19800101000000Z00'00'".ljust(len(m[2]))[:len(m[2])] + m[3], data)
    data = re.sub(rb'(/(?:Producer|Creator|Author|Title)\s*\()((?:\\.|[^\\)])*)(\))', lambda m: m[1] + b' ' * len(m[2]) + m[3], data)
    return re.sub(rb'(/ID\s*\[)([^\]]*)(\])', lambda m: m[1] + re.sub(rb'[0-9a-fA-F]', b'0', m[2]) + m[3], data)


def invitation_pdf(state): return _pdf(invitation_html(state))


def budget_pdf(state): return _pdf(budget_html(state))


def slides_pdf(state): return _pdf(slides_html(state), (SW, SH), (0, 0), 3)
