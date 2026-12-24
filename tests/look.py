"""Why the text recognition does not work: every step of service/ocr.py by itself, with its time and the number that Windows gives.   python -c <this text> <folder service>

tests/test_files.py starts it after a failure, at the place of the reader and at places with fewer fences, so that one run on Windows tells which fence it was, or that it was none.
In come a line of JSON, {"places": {interface: {method: place}}, "files": [[name, bytes]]}, and the files. It decides nothing."""
import faulthandler, json, os, sys, time, traceback

faulthandler.enable(sys.stdout)   # also when a call into Windows ends the program
faulthandler.dump_traceback_later(14, exit=True, file=sys.stdout)   # and where it was when nothing comes back
sys.path.insert(0, sys.argv[1])
began = time.perf_counter()


def say(*words): print(f'{(time.perf_counter() - began) * 1000:6.0f} ms', *words, flush=True)


def step(what, do):
    say(what)
    try: got = do()
    except Exception as e:
        say('   FAILED', type(e).__name__, e)
        if type(e).__name__ != 'Failed': say('   ' + traceback.format_exc(-3).replace('\n', '\n          '))
        return None
    say('   gave', ascii(got)[:900])
    return got


def followed(call, name, before=False):
    """The same call, with its time or its error in the output."""
    def do(*given):
        what, at = name(*given), time.perf_counter()
        if before and what: say('     waits for', what)
        try: out = call(*given)
        except Exception as e: say('    ', what or 'a call', type(e).__name__, e); raise
        if what: say('    ', what, f'{(time.perf_counter() - at) * 1000:.0f} ms')
        return out
    return do


asked = json.loads(sys.stdin.buffer.readline())
given = [(name, sys.stdin.buffer.read(size)) for name, size in asked['files']]
import container, ocr
windows = os.environ.get('SystemRoot', '')
step('the container', container.inside)
step('variables', lambda: sorted(os.environ))
step('languages on the disk', lambda: os.listdir(os.path.join(windows, 'OCR')))
for name in ('Windows.Media.Ocr.dll', 'Windows.Data.Pdf.dll', 'WindowsCodecs.dll'): step(name, lambda: len(open(os.path.join(windows, 'System32', name), 'rb').read(100)))
ocr.Thing.do = followed(ocr.Thing.do, lambda thing, method, *_: '' if method in ('GetAt', 'get_Text', 'get_Size', 'get_Status') else method)
ocr.Thing.later = followed(ocr.Thing.later, lambda thing, method, *_: method, True)
ocr.factory, ocr.new = followed(ocr.factory, lambda name, _: name), followed(ocr.new, lambda name, _: name)
places = asked['places']


def tag(thing): return thing.text('get_LanguageTag')


def languages():
    maker = ocr.factory('Windows.Media.Ocr.OcrEngine', 'IOcrEngineStatics')
    maker.places = places['IOcrEngineStatics']
    have = maker.thing('get_AvailableRecognizerLanguages', ocr.LIST)
    return [tag(have.thing('GetAt', places['ILanguage'], ocr.U(n))) for n in range(have.get('get_Size', ocr.U))]


def chosen():
    eyes.engine.places = eyes.engine.places | places['IOcrEngine']
    return tag(eyes.engine.thing('get_RecognizerLanguage', places['ILanguage']))


def opened(raw): return ocr.factory('Windows.Graphics.Imaging.BitmapDecoder', 'IBitmapDecoderStatics').later('CreateAsync', 'IBitmapDecoder', ocr.stream(raw)).get('get_FrameCount', ocr.U)


step('RoInitialize', lambda: ocr.fine(ocr.combase.RoInitialize(1)))
step('languages that Windows can recognise', languages)
eyes = step('the recogniser for the languages of the person', ocr.Eyes)
if eyes: step('its language', chosen)
for name, raw in given:
    if name.endswith('.pdf'):
        pdf = step(f'{name}: opened', lambda: ocr.Pages(raw, eyes))
        for n in range(1, pdf.count + 1) if pdf else (): step(f'{name}: page {n} from its picture', lambda: pdf.text(n))
    else:
        step(f'{name}: opened', lambda: opened(raw))
        if eyes: step(f'{name}: read', lambda: eyes.picture(ocr.stream(raw)))
say('the end')
sys.stdout.flush()
os._exit(0)
