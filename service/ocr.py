"""Windows' own text recognition (Windows.Media.Ocr) and its own reader of PDF pages and pictures (Windows.Data.Pdf, Windows.Graphics.Imaging),
called through ctypes, so that nothing has to be added to the app. Only reader.py uses this, inside its container.

Every number below is the place of a method in its interface, as in Windows' own description of it. tests/places.ps1 asks Windows for it."""
import ctypes, re, sys, time, uuid

PIXELS = 40_000_000   # of one picture
SIDE = 2400   # pixels of the longer side of a PDF page, about 200 for each inch of a letter

# name of the interface: (its identifier, {method: place})
FACES = dict(
    IAsyncInfo=('00000036-0000-0000-c000-000000000046', dict(get_Status=7, get_ErrorCode=8)),
    IOcrEngineStatics=('5bffa85a-3384-3540-9940-699120d428a8', dict(get_MaxImageDimension=6, TryCreateFromUserProfileLanguages=10)),
    IOcrEngine=('', dict(RecognizeAsync=6)),
    IOcrResult=('', dict(get_Lines=6)),
    IOcrLine=('', dict(get_Text=7)),
    IPdfDocumentStatics=('433a0b5f-c007-4788-90f2-08143d922599', dict(LoadFromStreamAsync=8)),
    IPdfDocument=('', dict(GetPage=6, get_PageCount=7)),
    IPdfPage=('', dict(RenderWithOptionsToStreamAsync=7, get_Size=10)),
    IPdfPageRenderOptions=('3c98056f-b7cf-4c29-9a04-52d90267f425', dict(put_DestinationWidth=9, put_DestinationHeight=11)),
    IBitmapDecoderStatics=('438ccb26-bcef-4e95-bad6-23a822e58d01', dict(CreateAsync=14)),
    IBitmapDecoder=('', dict(get_FrameCount=8)),
    IBitmapFrame=('72a49a1c-8081-438d-91bc-94ecfc8185c6', dict(get_PixelWidth=12, get_PixelHeight=13)),
    IBitmapFrameWithSoftwareBitmap=('fe287c9a-420c-4963-87ad-691436e08383', dict(GetSoftwareBitmapTransformedAsync=8)),
    IBitmapTransform=('ae755344-e268-4d35-adcf-e995d31a8d34', dict(put_ScaledWidth=7, put_ScaledHeight=9, put_InterpolationMode=11, put_Rotation=15)),
    IRandomAccessStream=('905a0fe1-bc53-11df-8c49-001e4fc686da', dict(Seek=11)))
LIST, RESULTS = dict(GetAt=6, get_Size=7), 8   # IVectorView, and GetResults of every operation

EAST = '\u2e80-\u303f\u3040-\u30ff\u3400-\u9fff\uf900-\ufaff\uff00-\uffef'   # signs of Chinese and Japanese, between which no space is written


def joined(lines):
    """The recognised lines as one text. Windows puts a space between any two signs that it takes for words."""
    return '\n'.join(re.sub(f'(?<=[{EAST}]) +(?=[{EAST}])', '', l).strip() for l in lines if l.strip())


class Failed(Exception):
    """What Windows did not do. `code` is one that files.py knows the sentence for."""
    def __init__(self, code, number=0): self.code, self.number = code, number; super().__init__(code, f'{number & 0xffffffff:#010x}')


def scaled(width, height, most):
    """The size at which nothing is longer than `most`."""
    share = min(1, most / max(width, height))
    return max(1, int(width * share)), max(1, int(height * share))


if sys.platform == 'win32':
    from ctypes import wintypes as w
    P, U, HEAD = ctypes.c_void_p, ctypes.c_uint32, ctypes.sizeof(ctypes.c_void_p)
    combase, shcore, shlwapi = (ctypes.WinDLL(n) for n in ('combase', 'shcore', 'shlwapi'))
    for f, back, takes in ((combase.RoInitialize, ctypes.c_long, [ctypes.c_int]), (combase.WindowsCreateString, ctypes.c_long, [w.LPCWSTR, U, P]), (combase.WindowsDeleteString, ctypes.c_long, [P]),
                           (combase.WindowsGetStringRawBuffer, P, [P, P]), (combase.RoGetActivationFactory, ctypes.c_long, [P, P, P]), (combase.RoActivateInstance, ctypes.c_long, [P, P]),
                           (shlwapi.SHCreateMemStream, P, [ctypes.c_char_p, U]), (shcore.CreateRandomAccessStreamOverStream, ctypes.c_long, [P, U, P, P])):
        f.restype, f.argtypes = back, takes


def fine(result, code='windows'):
    if result < 0: raise Failed(code, result)


class Name:
    """A text in the form of the Windows Runtime."""
    def __init__(self, text):
        self.value = P()
        fine(combase.WindowsCreateString(text, len(text), ctypes.byref(self.value)))
    def __enter__(self): return self.value
    def __exit__(self, *_): combase.WindowsDeleteString(self.value)


def mark(face): return ctypes.create_string_buffer(uuid.UUID(FACES[face][0]).bytes_le, 16)


class Thing:
    """One object of Windows, seen through one interface. It is given back when nothing uses it any more."""
    def __init__(self, at, face): self.at, self.places = at, face if isinstance(face, dict) else FACES[face][1]
    def __del__(self):
        if self.at: self.slot(2, ctypes.c_ulong)
    def slot(self, n, back, *given):
        """Calls the method at a place. Another Thing is given as itself and never as its `at`: so it is held until the call is over, also one that has no name."""
        table = ctypes.cast(ctypes.cast(self.at, ctypes.POINTER(P))[0], ctypes.POINTER(P))
        plain = [g.at if isinstance(g, Thing) else g for g in given]
        return ctypes.WINFUNCTYPE(back, P, *(type(g) for g in plain))(table[n])(self.at, *plain)
    def do(self, method, *given): fine(self.slot(self.places[method], ctypes.c_long, *given))
    def get(self, method, kind, *given):
        """A method whose last argument is where it puts the answer."""
        out = kind()
        self.do(method, *given, P(ctypes.addressof(out)))
        return out if kind is P or isinstance(out, ctypes.Structure) else out.value
    def thing(self, method, face, *given):
        out = self.get(method, P, *given)
        return Thing(out, face) if out else None
    def seen(self, face):
        out, name = P(), mark(face)
        fine(self.slot(0, ctypes.c_long, P(ctypes.addressof(name)), P(ctypes.addressof(out))))
        return Thing(out, face)
    def text(self, method):
        out, size = self.get(method, P), U()
        try: return ctypes.wstring_at(combase.WindowsGetStringRawBuffer(out, ctypes.byref(size)), size.value) if out else ''
        finally: combase.WindowsDeleteString(out)
    def later(self, method, face, *given):
        """What an operation gives that Windows does on another thread."""
        run = self.thing(method, {'GetResults': RESULTS}, *given)
        info = run.seen('IAsyncInfo')
        while (state := info.get('get_Status', ctypes.c_int)) == 0: time.sleep(.002)
        if state != 1: raise Failed('windows', info.get('get_ErrorCode', ctypes.c_long))
        if face is None: return fine(run.slot(RESULTS, ctypes.c_long))
        return run.thing('GetResults', face)


def factory(name, face):
    out = P()
    with Name(name) as n: fine(combase.RoGetActivationFactory(n, mark(face), ctypes.byref(out)))
    return Thing(out, face)


def new(name, face):
    out = P()
    with Name(name) as n: fine(combase.RoActivateInstance(n, ctypes.byref(out)))
    return Thing(out, {}).seen(face)


def stream(raw):
    """Bytes in the memory as a stream of the Windows Runtime."""
    old = shlwapi.SHCreateMemStream(raw, len(raw))
    if not old: raise Failed('windows')
    old, out = Thing(P(old), {}), P()
    fine(shcore.CreateRandomAccessStreamOverStream(old.at, 0, mark('IRandomAccessStream'), ctypes.byref(out)))
    return Thing(out, 'IRandomAccessStream')


class Size(ctypes.Structure): _fields_ = [('width', ctypes.c_float), ('height', ctypes.c_float)]


class Eyes:
    """The recogniser for the languages of the person. Failed('language') when Windows has none of them."""
    def __init__(self):
        fine(combase.RoInitialize(1))   # threads do not matter here
        maker = factory('Windows.Media.Ocr.OcrEngine', 'IOcrEngineStatics')
        self.most = maker.get('get_MaxImageDimension', U)
        self.engine = maker.thing('TryCreateFromUserProfileLanguages', 'IOcrEngine')
        if not self.engine: raise Failed('language')
        self.decoders = factory('Windows.Graphics.Imaging.BitmapDecoder', 'IBitmapDecoderStatics')

    def picture(self, source):
        """(text, number of pictures in the file) of the first picture in a stream."""
        try: decoder = self.decoders.later('CreateAsync', 'IBitmapDecoder', source)
        except Failed as e: raise Failed('picture', e.number) from None
        frame = decoder.seen('IBitmapFrame')
        width, height = frame.get('get_PixelWidth', U), frame.get('get_PixelHeight', U)
        if width * height > PIXELS: raise Failed('pixels')
        best = ''
        for turn in range(4):   # upright, and when there is next to nothing in it, the other ways
            text = self.turned(decoder, scaled(width, height, self.most), turn)
            if len(text) > len(best): best = text
            if turn == 0 and len(best) >= 20: break
        return best, decoder.get('get_FrameCount', U)

    def turned(self, decoder, size, turn):
        how = new('Windows.Graphics.Imaging.BitmapTransform', 'IBitmapTransform')
        how.do('put_ScaledWidth', U(size[0])); how.do('put_ScaledHeight', U(size[1])); how.do('put_InterpolationMode', ctypes.c_int(3)); how.do('put_Rotation', ctypes.c_int(turn))   # Fant, the smooth one
        try: bitmap = decoder.seen('IBitmapFrameWithSoftwareBitmap').later('GetSoftwareBitmapTransformedAsync', {}, ctypes.c_int(87), ctypes.c_int(2), how, ctypes.c_int(1), ctypes.c_int(0))   # Bgra8, no transparency, upright as the camera says, colours as they are
        except Failed as e: raise Failed('picture', e.number) from None
        lines = self.engine.later('RecognizeAsync', 'IOcrResult', bitmap).thing('get_Lines', LIST)
        return joined([lines.thing('GetAt', 'IOcrLine', U(n)).text('get_Text') for n in range(lines.get('get_Size', U))])


class Pages:
    """The pages of a PDF as Windows draws them."""
    def __init__(self, raw, eyes):
        self.eyes = eyes
        try: self.document = factory('Windows.Data.Pdf.PdfDocument', 'IPdfDocumentStatics').later('LoadFromStreamAsync', 'IPdfDocument', stream(raw))
        except Failed as e: raise Failed('locked' if e.number & 0xffffffff == 0x8007052b else 'damaged', e.number) from None   # ERROR_WRONG_PASSWORD
        self.count = self.document.get('get_PageCount', U)

    def text(self, number):
        """The text in the picture of one page, counted from 1."""
        page = self.document.thing('GetPage', 'IPdfPage', U(number - 1))
        size, how = page.get('get_Size', Size), new('Windows.Data.Pdf.PdfPageRenderOptions', 'IPdfPageRenderOptions')
        if not (size.width > 0 and size.height > 0): raise Failed('damaged')
        share = SIDE / max(size.width, size.height)
        how.do('put_DestinationWidth', U(max(1, int(size.width * share)))); how.do('put_DestinationHeight', U(max(1, int(size.height * share))))
        drawn = new('Windows.Storage.Streams.InMemoryRandomAccessStream', 'IRandomAccessStream')
        page.later('RenderWithOptionsToStreamAsync', None, drawn, how)
        drawn.do('Seek', ctypes.c_uint64(0))
        return self.eyes.picture(drawn)[0]
