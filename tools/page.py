"""Builds the page from upstream/ with the Mac app's own bundle.py, then puts in the words of words.json.
    python -X utf8 tools/page.py <new file>

Before the words are changed, the page must be the one the Mac app shows, byte for byte. If it is not, nothing is written."""
import hashlib, json, os, pathlib, runpy, sys

ROOT = pathlib.Path(__file__).resolve().parent.parent


def put(page, words):
    """`file`: only in what the page has from this file of upstream/. Such an entry comes before the others, while that part is still as it is in the file."""
    for w in words:
        if 'file' in w:
            part = (ROOT / 'upstream' / w['file']).read_text('utf-8')
            if page.count(part) != 1: sys.exit(f'words.json: {w["file"]} is not in the page as it is')
            page = page.replace(part, put(part, [{k: v for k, v in w.items() if k != 'file'}]))
            continue
        if (n := page.count(w['from'])) != w.get('times', 1): sys.exit(f'words.json: found {n} times instead of {w.get("times", 1)}: {w["from"][:60]}')
        start = page.index(w['from'])
        end = page.index(w['until'], start) + len(w['until']) if 'until' in w else start + len(w['from'])
        if any(c in w['to'] for c in '\'"\\<>`'): sys.exit(f'words.json: a sign that could end the text: {w["to"][:60]}')
        page = page[:start] + w['to'] + page[end:] if n == 1 else page.replace(w['from'], w['to'])
    return page


def main(out):
    os.chdir(ROOT / 'upstream')   # bundle.py reads its parts from the current folder
    bundle = runpy.run_path('bundle.py')
    page = bundle['build']()
    want = json.loads((ROOT / 'UPSTREAM.json').read_text('utf-8'))['page_sha256']
    if (got := hashlib.sha256(page.encode('utf-8')).hexdigest()) != want: sys.exit(f'The page is not the one of the Mac app: {got}, expected {want}')
    words = json.loads((ROOT / 'words.json').read_text('utf-8'))['words']
    ours = bundle['policy'](put(page, words)).encode('utf-8')   # only scripts with a known fingerprint may run, so the fingerprints are new
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(ours)
    print(f'{len(ours)} bytes: the same page as in the Mac app, with {len(words)} places in the words of Windows')


if __name__ == '__main__': main(pathlib.Path(sys.argv[1]).resolve())
