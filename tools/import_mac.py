"""Takes the shared files of the Mac app from the commit that is pinned here, so that the step can be done again.

    python tools/import_mac.py <Mac repository>

When the Mac commit changes before its release, change COMMIT and run this again; look at the difference before you commit it."""
import pathlib, sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import upstream

COMMIT = 'dccc86edfe53c08badcf2d7995894e0f9a9dadd6'   # 0.18.0, a candidate: not yet public
NEW = ['work.js']   # parts the page needs since then

if __name__ == '__main__':
    if len(sys.argv) != 2: raise SystemExit(__doc__)
    print('\n'.join(upstream.take(sys.argv[1], COMMIT, NEW)) or 'nothing changed')
