"""For the tests: whether a card number was kept. It is looked for in the bytes as they are. Only for the two looser questions, whether the first group of the number stands there and whether any other number passes
the check digit, a short list of things that are no card numbers is taken out before, each with its reason."""
import re

CARDS = ('4111 1111 1111 1111', '5555 5555 5555 4444', '3782 822463 10005')   # the numbers that card companies publish for tests
WRITINGS = dict(plain=lambda c: c.replace(' ', ''), spaces=lambda c: c, hyphens=lambda c: c.replace(' ', '-'), points=lambda c: c.replace(' ', '.'), **{'spaces that do not break': lambda c: c.replace(' ', '\u00a0')})   # as a person types it
GAP = rb'(?:[^0-9]|\\u[0-9a-f]{4}|&#\d+;){0,%d}'   # between two figures. \u00a0 is how JSON writes a space that does not break
NOT_CARDS = dict(
    time=(rb'(?<![\d.])1[78]\d{8}(?:\d{3}|\d{6}|\d{9})?(?:\.\d+)?(?!\d)', 'seconds since 1970, also in thousandths, millionths and billionths. They begin with 17 or 18 until the year 2030, and no card of the companies that folder.py knows begins with 1'),
    decimals=(rb'(?<![\d.])\d{1,9}\.\d{4,}(?!\d)', 'a measured time or speed: a small number with many places behind its point'),
    mark=(rb'(?<![0-9a-f])(?=(?:\d*[a-f]){3})[0-9a-f]{16,}(?![0-9a-f])', 'a mark of a file or a step, in hexadecimal figures: at least three of them are letters'))


def check(digits):
    """The check digit, in words of its own, so that a mistake in folder.py is not repeated here."""
    return not sum(d if n % 2 == 0 else d * 2 - 9 * (d > 4) for n, d in enumerate(int(c) for c in reversed(digits))) % 10 and any(c != '0' for c in digits)


def found(data, cards=CARDS):
    """What of a card number stands in these bytes, in words: [] is what a test wants."""
    out, data = [], data if isinstance(data, bytes) else str(data).encode()
    for c in cards:
        d = [b'%c' % ord(x) for x in c if x != ' ']
        if re.search((GAP % 40).join(d), data): out.append('the whole number, in one piece or in several')
        elif any(re.search(rb'(?<!\d)' * (a > 0) + (GAP % 3).join(d[a:a + 8]), data) for a in (0, len(d) - 8)): out.append('half of the number')
    rest = data
    for what, _ in NOT_CARDS.values(): rest = re.sub(what, b' ', rest)
    out += ['the first group of the number'] * any(re.search(rb'(?<!\d)' + c.split()[0].encode(), rest) for c in cards)
    out += ['a number of 13 to 19 figures that passes the check digit'] * any(check(re.sub(rb'\D', b'', m[0]).decode()) for m in re.finditer(rb'(?<!\d)(?:\d{13,19}|\d{4}([ -])\d{4}\1\d{4}\1\d{1,7}|\d{4}([ -])\d{6}\2\d{5})(?!\d)', rest))
    return out


def kept(folder):
    """{file: what was found} for a folder with all that is in it."""
    return {p.name: got for p in folder.rglob('*') if p.is_file() and (got := found(p.read_bytes()))}
