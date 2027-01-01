"""Takes the shared files of the Mac app from the commit that is pinned here, so that the step can be done again.

    python tools/import_mac.py <Mac repository>

When the Mac commit changes before its release, change COMMIT and run this again; look at the difference before you commit it."""
import pathlib, subprocess, sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import upstream

COMMIT = '1fac392637132702b77fa895afdc032dba587aa7'   # package.ps1 stops until this is a commit that GitHub has (docs/UPSTREAM.md)
NEW = ['work.js', 'linked.js', *('linked%s.py' % n for n in ('', '_core', '_export', '_extract', '_formula', '_store')),
       *(f'tests/linked/{a}/{n}' for a in 'ab' for n in ('brief.txt', 'costs.csv')),
       'flow.js', 'flow.css', 'scene.js', 'scene_store.py',
       'compcontrol.js', 'rest.js', 'turn.js', 'team.js', 'serving.js', 'flight.js', 'netuse.js', 'safe.js', 'compute.js', 'lab.js', 'lab.css', 'runview.js',
       'tests/test_beforelookup.py']   # parts the page and the app need since then, and the wordings that both apps must understand


def scene(source, commit):
    """Every file of scene/ in that commit. bundle.py packs those that its ui.mjs and story.mjs reach."""
    names = subprocess.run(['git', '-C', source, 'ls-tree', '--name-only', commit, 'scene/'], check=True, capture_output=True, text=True).stdout.split('\n')
    return [n for n in names if n]


if __name__ == '__main__':
    if len(sys.argv) != 2: raise SystemExit(__doc__)
    print('\n'.join(upstream.take(sys.argv[1], COMMIT, NEW + scene(sys.argv[1], COMMIT))) or 'nothing changed')
