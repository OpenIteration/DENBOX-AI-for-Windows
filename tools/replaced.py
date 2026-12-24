"""One piece of pypdf in DENBOX AI's own version: pypdf says of it that it comes from a program with other terms than its own.
    python tools/replaced.py <app folder>     puts it in its place, with a note; the rest of pypdf is as published. build.ps1 does it, tools/parts.py checks it.
The piece stands alone, because it is copied."""
import ast, pathlib, sys

NAME, FILE = 'is_followed_by_binary_data', 'runtime/Lib/site-packages/pypdf/generic/_image_inline.py'
NOTE = "# Changed by DENBOX AI: this piece is its own version (tools/replaced.py in its source), not the one of pypdf.\n"


def is_followed_by_binary_data(stream, length=10):
    """Say whether what comes after an `EI` cannot be page content, so that this `EI` belongs to the picture. By ISO 32000-1: a page goes on with an operator (Annex A), a number, a name, an array or a comment. pypdf has already read the first sign after the spaces."""
    import re
    here = stream.tell(); stream.seek(max(here - 1, 0)); ahead = stream.read(64).lstrip(b'\x00\t\n\x0c\r '); stream.seek(here)
    operator = rb"[bBf]\*?|B[DM]C|B[ITX]|cm?|CS|cs|d[01]?|D[oP]|E[ITX]|EMC|F|G|gs?|h|ID|i|[jJkKlmMnqQsSvwy]|MP|re|RG|rg|ri|SCN?|scn?|sh|T[*cdDfjJLmrswz]|W\*?|['\"]"
    page = rb'(?:(?:' + operator + rb'|[+-]?(?:\d+\.?\d*|\.\d+)|/[!-~]+)(?=[\x00\t\n\x0c\r ()<>\[\]/%]|$)|\[[\x00\t\n\x0c\r \d.+\-\]]|%)'
    return bool(ahead) and not re.match(page, ahead)


def lines(text):
    """The first and the last line of the piece, with the remarks right above it."""
    node = next((n for n in ast.parse(text).body if getattr(n, 'name', '') == NAME), None)
    if node is None: raise ValueError(f'{FILE} has no {NAME} any more: look at the new version, then change tools/replaced.py')
    first, rows = node.lineno - 1, text.splitlines(keepends=True)
    while first and rows[first - 1].startswith('#'): first -= 1
    return rows, first, node.lineno - 1, node.end_lineno


def with_ours(text):
    own, _, a, b = lines(pathlib.Path(__file__).read_text('utf-8'))
    rows, first, _, last = lines(text)
    return ''.join(rows[:first]) + NOTE + ''.join(own[a:b]) + ''.join(rows[last:])


if __name__ == '__main__':
    file = pathlib.Path(sys.argv[1]) / FILE
    file.write_bytes(with_ours(file.read_text('utf-8')).encode())
