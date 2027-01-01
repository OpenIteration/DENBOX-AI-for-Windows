"""The go-between: runs inside the container together with the model engine and passes words on, one JSON line each way.   python -I between.py

The service cannot reach a port inside the container, so it starts this program there with two pipes. A harmful model file that takes over the
engine finds itself in here: with one model it can read, no other file of the person, no network, and no way to start a program."""
import json, os, pathlib, queue, sys, threading

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import container, engine


def say(**x): print(json.dumps(x), flush=True)


def alone(arguments, env, cwd=None):
    """Starts a program that may start nothing itself. If Windows wants LOCALAPPDATA for that (error 203), it gets the one from here, which is the container's own folder."""
    try: return container.Process(arguments, env, cwd, alone=True)
    except OSError as e:
        if getattr(e, 'winerror', None) != 203 or 'LOCALAPPDATA' not in os.environ: raise
        return container.Process(arguments, env | dict(LOCALAPPDATA=os.environ['LOCALAPPDATA']), cwd, alone=True)


class Alone(engine.Model):
    def begin(self, env):
        p = alone(self.command(), env, self.folder)
        p.stdin.close(); p.stderr = p.stdout
        return p


def main():
    say(container=container.inside())
    model, todo, answers = None, queue.SimpleQueue(), {}

    def read():   # on a thread of its own, so that a stop is heard while an answer is written
        for line in sys.stdin:   # ends when the service closes the pipe or is gone
            x = json.loads(line)
            if 'stop' in x:
                if answer := answers.get(x['stop']): model.stop(answer)
                continue
            if 'answer' in x: answers[x['answer']] = threading.Event()
            todo.put(x)
        todo.put(None)
    threading.Thread(target=read, daemon=True).start()
    while x := todo.get():
        try:
            if 'model' in x:
                model = Alone(x['engine'], x['model'], x['context'], x.get('adapter'))
                model.start()
            else:
                for s in model.stream(x['messages'], x['limit'], answers[x['answer']], think=x['think'], vary=x['vary'], goes_on=x['goes_on'], **({'schema': x['schema']} if 'schema' in x else {})): say(step=s)
            say(end='')
        except engine.Stopped: say(end='', stopped=True)
        except engine.EngineError as e: say(end=str(e), long=isinstance(e, engine.TooLong))
        except OSError as e: say(end=f'The model engine could not be started ({type(e).__name__} {getattr(e, "winerror", None) or e.errno}).', long=False)
        finally: answers.pop(x.get('answer'), None)
    if model: model.close()


if __name__ == '__main__': main()
