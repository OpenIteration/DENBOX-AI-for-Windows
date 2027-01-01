"""The process of the engine that belongs to DENBOX (brain.py starts it and ends it). It holds one model and answers one request at a time, in lines of JSON:
  in   {"model": path, "bytes": n, "context": n, "adapter": path or null}      once, first
       {"id": n, "messages": […], "form": {a JSON schema}, "limit": n, "most": n}    a request. most: tokens that it may have
       {"stop": n}                                                             gives up the request with this number
  out  {"ready": {"pid", "context", "memory"}}  or  {"error": kind, "says": words}
       {"id": n, "said": text, "cut": bool, "tokens", "speed", "read", "known", "memory"}  or  {"id": n, "long": tokens}, {"id": n, "error": kind}, {"id": n, "stopped": true}
Nothing of a request is kept, logged or written. Temperature 0, no reasoning before the answer, and the engine is held to the form while it writes. It ends when nobody spoke to it for a while,
so that a forgotten one does not keep the memory. serve() is the same on all systems; make(job) gives the model: llamacpp.Model on the Mac, Model of service/engine.py on Windows."""
import contextlib, json, os, pathlib, queue, re, sys, threading

ALONE = 180   # seconds without a word from the app


def kind(e):
    """What an error of the engine means for the one who asked."""
    return 'memory' if re.search(r'not enough (?:free )?memory|out ?of ?memory|insufficient memory|compute error', str(e), re.I) else 'broken' if type(e).__name__ != 'Schema' else 'format'


def on_mac(job):
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent)); import llamacpp
    file = pathlib.Path(job['model']); more = job.get('adapter')
    return llamacpp.Model(dict(path=str(file.parent), file=file.name, size=job.get('bytes'), context=job.get('context'), **(dict(lora=more) if more else {})))


def used(m):
    """The most memory the engine had at once, in bytes, or None. The mapped file of the model is not in it."""
    with contextlib.suppress(Exception): return sys.modules['llamacpp'].footprint(m.pid) or None


def answer(m, job, stops):
    """The reply to one request. Takes the steps of both engines: they carry the same things under different names."""
    i, messages, had = job['id'], job['messages'], lambda r, *names: next((v for n in names if isinstance(v := getattr(r, n, None), (int, float))), None)   # numbers only: the step of the engine on Windows is a tuple, whose `count` is a function
    size = m.count(messages) if hasattr(m, 'count') else sum(len(x['content']) for x in messages) // 3   # the engine on Windows does not count
    if size > job['most']: return dict(id=i, long=size)
    said, last, run = [], None, m.stream(messages, job['limit'], schema=job['form'])
    try:
        for last in run:
            if i in stops: return dict(id=i, stopped=True)
            if not getattr(last, 'thought', False): said.append(last.text)
    finally: run.close()
    return dict(id=i, said=''.join(said), cut=bool(last is not None and last.cut), tokens=had(last, 'count', 'tokens'), speed=round(had(last, 'generation_tps', 'speed') or 0, 1), read=had(last, 'prompt_tokens', 'prompt'), known=had(last, 'cached'), memory=used(m))


def serve(make, lines, say, alone=ALONE):
    given, stops = queue.Queue(), set()

    def hear():
        with contextlib.suppress(ValueError, OSError):
            for line in lines:
                v = json.loads(line)
                if 'stop' in v: stops.add(v['stop'])
                else: given.put(v)
        given.put(None)   # the app is gone
    threading.Thread(target=hear, daemon=True).start()
    job = given.get()
    if job is None: return
    try: m = make(job)
    except Exception as e: return say(dict(error=kind(e), says=str(e)[:200] if isinstance(e, ValueError) else ''))
    try:
        say(dict(ready=dict(pid=getattr(m, 'pid', None), context=m.context, memory=used(m))))
        while True:
            try: job = given.get(timeout=alone)
            except queue.Empty: return
            if job is None: return
            try: out = dict(id=job['id'], stopped=True) if job['id'] in stops else answer(m, job, stops)
            except Exception as e: out = dict(id=job.get('id'), error=kind(e))
            say(out)
            if out.get('error') in ('broken', 'memory'): return   # it can do nothing more after that
    finally: m.close()


def main(make=on_mac):
    def say(v): sys.stdout.write(json.dumps(v) + '\n'); sys.stdout.flush()
    with contextlib.suppress(OSError): serve(make, sys.stdin, say)   # the app may be gone
    os._exit(0)   # not through Python's own shutdown, which would wait for the thread that reads


if __name__ == '__main__': main()
