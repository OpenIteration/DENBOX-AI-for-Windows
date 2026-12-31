"""Builds the page from upstream/ with the Mac app's own bundle.py, then puts in the words of words.json.
    python -X utf8 tools/page.py <new file>

Before the words are changed, the page must be the one the Mac app shows, byte for byte. If it is not, nothing is written. Then the parts in page/ take the place of the older ones: they are
the files of a later commit of the Mac app (tools/copies.py), so the page is the one of that commit."""
import hashlib, json, os, pathlib, runpy, shutil, sys, tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent


def part(name):
    """Where the file lies that the page is built from."""
    return ROOT / ('page' if (ROOT / 'page' / name).is_file() else 'upstream') / name


def built():
    """(the page, the functions of bundle.py that made it), with the parts in page/."""
    here, said = pathlib.Path.cwd(), json.loads((ROOT / 'tests' / 'copies.json').read_text('utf-8'))['engine']
    if (on := json.loads((ROOT / 'UPSTREAM.json').read_text('utf-8'))['commit']) != said['upstream']: sys.exit(f'page/ belongs to {said["upstream"][:12]} of the Mac app, and upstream/ is {on[:12]}: take the copies anew (tools/copies.py)')
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        whole = pathlib.Path(folder) / 'page'; shutil.copytree(ROOT / 'upstream', whole); shutil.copytree(ROOT / 'page', whole, dirs_exist_ok=True)
        try: os.chdir(whole); bundle = runpy.run_path('bundle.py'); return bundle['build'](), bundle   # bundle.py reads its parts from the current folder
        finally: os.chdir(here)


def put(page, words):
    """`file`: only in what the page has from this file. Such an entry comes before the others, while that part is still as it is in the file."""
    for w in words:
        if 'file' in w:
            text = part(w['file']).read_text('utf-8')
            if page.count(text) != 1: sys.exit(f'words.json: {w["file"]} is not in the page as it is')
            page = page.replace(text, put(text, [{k: v for k, v in w.items() if k != 'file'}]))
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
    page, bundle = built()
    words = json.loads((ROOT / 'words.json').read_text('utf-8'))['words']
    ours = bundle['policy'](put(page, words)).encode('utf-8')   # only scripts with a known fingerprint may run, so the fingerprints are new
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(ours)
    print(f'{len(ours)} bytes: the page of the Mac app, with {len(words)} places in the words of Windows')


if __name__ == '__main__': main(pathlib.Path(sys.argv[1]).resolve())
