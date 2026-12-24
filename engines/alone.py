"""For engines/window.ps1: does a program in the container of the engine reach the network, while the app beside it does? The same few lines are run
with the person's own rights, where they must reach it, and in the container, where Windows must refuse them.

    python -I -S -B alone.py <app folder>        while the app has a model loaded: only then the container may read the app's own Python"""
import os, pathlib, socket, sys

app = pathlib.Path(sys.argv[1])
sys.path.insert(0, str(app / 'service'))
import container, engine, guard

TRY = '''import socket, sys
try: socket.create_connection((sys.argv[1], 443), 10).close(); print('reached')
except OSError as e: print('refused', getattr(e, 'winerror', None) or type(e).__name__)'''


def said(site, box, job):
    env = {k: os.environ[k] for k in engine.KEPT if k in os.environ}
    if box: own = os.path.join(box.folder, 'Temp'); env |= dict(LOCALAPPDATA=os.environ['LOCALAPPDATA'], TEMP=own, TMP=own)
    return container.Process([app / 'runtime' / 'python.exe', '-I', '-S', '-B', '-c', TRY, site], env, app / 'service', box, job).stdout.read().decode('utf-8', 'replace').strip()


site, job = socket.gethostbyname('huggingface.co'), container.job()
print('outside:', said(site, None, job))
print('inside:', said(site, container.Container(guard.NAME), job))
