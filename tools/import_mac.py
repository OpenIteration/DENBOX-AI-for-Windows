"""Takes the shared files of the Mac app from the commit that is pinned here, so that the step can be done again.

    python tools/import_mac.py <Mac repository> [commit]

With a commit it is written into COMMIT first. It takes the files of upstream/, the modules in service/ with their sums in tests/copies.json, and host/page.js, all byte for byte.
When the Mac commit changes before its release, run this again; look at the difference before you commit it."""
import json, pathlib, re, subprocess, sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import upstream

COMMIT = 'cfbef6d4a260960baa7ccad2d3e43cd36a8d0c72'   # package.ps1 stops until this is a commit that GitHub has (docs/UPSTREAM.md)
NEW = ['work.js', 'resolve.py', 'linked.js', *('linked%s.py' % n for n in ('', '_core', '_export', '_extract', '_formula', '_store')),
       *(f'tests/linked/{a}/{n}' for a in 'ab' for n in ('brief.txt', 'costs.csv')),
       'flow.js', 'flow.css', 'scene.js', 'scene_store.py',
       'compcontrol.js', 'rest.js', 'turn.js', 'team.js', 'serving.js', 'flight.js', 'netuse.js', 'safe.js', 'compute.js', 'lab.js', 'lab.css', 'runview.js',
       'tests/intent_dev.jsonl',
       'extension/manifest.json', 'extension/page.js', 'extension/popup.css', 'extension/popup.html', 'extension/popup.js', 'extension/tab.js', 'extension/worker.js', *(f'extension/icons/{n}.png' for n in (16, 32, 128)),
       *(f'tests/{n}.py' for n in ('chattown', 'shoptown', 'till', 'madeupweb', 'cartpages', 'offerpages', 'scorepages', 'test_deal', 'test_shoppages', 'test_ordering', 'test_order', 'test_checkout', 'test_tabshare', 'test_robots', 'test_searchpage', 'test_live', 'test_current',
                                   'test_leaving', 'test_carried', 'test_offers', 'test_dealwords', 'test_onceonly', 'test_orders', 'test_beforelookup', 'test_tabdesk', 'test_wishwords', 'test_sendson', 'test_lookagain', 'test_tabagain', 'test_said', 'test_ledger', 'test_truth', 'test_turntruth', 'test_intent', 'test_wishes', 'test_records', 'intentsits', 'truthtexts', 'test_calc')), 'tests/shopfronts.json']   # parts the page and the app need since then, and tests of the shared modules, which tests/test_mac.py runs

OTHER = {'offline.py': 'online.py', 'ownorders.py': 'orders.py'}   # {name here: name there}, where the name was taken (service/macparts.py)


def scene(source, commit):
    """Every file of scene/ in that commit. bundle.py packs those that its ui.mjs and story.mjs reach."""
    names = subprocess.run(['git', '-C', source, 'ls-tree', '--name-only', commit, 'scene/'], check=True, capture_output=True, text=True).stdout.split('\n')
    return [n for n in names if n]


def copies(source, commit, root=upstream.ROOT):
    """The modules that run in service/, and the part of the window for pages that works in a page. Reads all of them first."""
    there = lambda name: subprocess.run(['git', '-C', source, 'show', f'{commit}:{name}'], check=True, capture_output=True).stdout
    sums = root / 'tests' / 'copies.json'; said = json.loads(sums.read_text('utf-8')); old = said['before']   # the files of the built-in engine and of the replies have commits of their own (tools/copies.py)
    new = {root / 'service' / n: there(OTHER.get(n, n)) for n in old} | {root / 'host' / 'page.js': there('browser/page.js')}
    changed = [p.relative_to(root).as_posix() for p, raw in new.items() if not p.is_file() or p.read_bytes() != raw]
    for p, raw in new.items(): p.write_bytes(raw)
    said['before'] = {n: upstream.sha(new[root / 'service' / n]) for n in old}; sums.write_bytes((json.dumps(said, indent=1) + '\n').encode())
    return changed


if __name__ == '__main__':
    if len(sys.argv) not in (2, 3): raise SystemExit(__doc__)
    if len(sys.argv) == 3:
        if not re.fullmatch('[0-9a-f]{40}', sys.argv[2]): raise SystemExit('Give the whole commit id, 40 characters.')
        here = pathlib.Path(__file__); text = here.read_bytes().decode(); here.write_bytes(text.replace(COMMIT, sys.argv[2], 1).encode()); COMMIT = sys.argv[2]
    print('\n'.join([*upstream.take(sys.argv[1], COMMIT, NEW + scene(sys.argv[1], COMMIT)), *copies(sys.argv[1], COMMIT)]) or 'nothing changed')
