"""What this PC has: processor, memory, disk and graphics, as Windows tells it. Nothing is started, changed or sent.

What Windows does not tell stays None, which means unknown; it is never guessed and never 0. An empty list of graphics cards means:
none that Windows can use now. There may still be one without a working driver."""
import ctypes, os, shutil, struct, sys

# The kinds of processor for which the engine has parts of its own (engines/build.json), by the numbers of IsProcessorFeaturePresent.
FEATURES = {'SSE4.2': 38, 'AVX': 39, 'AVX2': 40, 'AVX-512': 41}
# Windows draws by itself, with no graphics card behind it. It marks that with DXGI_ADAPTER_FLAG_SOFTWARE, but not when it is the only way to draw; then only the name tells.
SOFTWARE, RENDERER = 2, (0x1414, 'Microsoft Basic Render Driver')


def known(read, *a):
    """The value, or None when Windows does not give it."""
    try: return read(*a)
    except (OSError, AttributeError, ValueError, struct.error): return None


def sure(done):
    if not done: raise ctypes.WinError(ctypes.get_last_error())


def kernel(): return ctypes.WinDLL('kernel32', use_last_error=True)


def processor_name():
    import winreg
    with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r'HARDWARE\DESCRIPTION\System\CentralProcessor\0') as key: return ' '.join(winreg.QueryValueEx(key, 'ProcessorNameString')[0].split()) or None


def features():
    k = kernel()
    k.GetEnabledXStateFeatures.restype = ctypes.c_uint64
    return [name for name, number in FEATURES.items() if k.IsProcessorFeaturePresent(number)] + ['AMX'] * (k.GetEnabledXStateFeatures() >> 18 & 1)   # XSTATE_AMX_TILE_DATA


def cores(raw):
    """(cores, fast cores) from the records of GetLogicalProcessorInformationEx. Some processors have slower cores beside the fast ones."""
    at, classes = 0, []
    while at < len(raw):
        kind, size = struct.unpack_from('<II', raw, at)
        if size < 10 or at + size > len(raw): raise ValueError('not such records')
        if kind == 0: classes.append(raw[at + 9])   # RelationProcessorCore, its EfficiencyClass
        at += size
    if not classes: raise ValueError('no core')
    return len(classes), classes.count(max(classes))


def core_records():
    k, size = kernel(), ctypes.c_uint32(0)
    k.GetLogicalProcessorInformationEx(0, None, ctypes.byref(size))   # says how much room it needs
    raw = ctypes.create_string_buffer(size.value)
    sure(k.GetLogicalProcessorInformationEx(0, raw, ctypes.byref(size)))
    return raw.raw[:size.value]


def threads(): return kernel().GetActiveProcessorCount(0xffff) or None   # of all groups; Python's own count stops at 64 on some versions


class MemoryStatus(ctypes.Structure):   # MEMORYSTATUSEX
    _fields_ = [('size', ctypes.c_uint32), ('load', ctypes.c_uint32), *((n, ctypes.c_uint64) for n in ('total', 'free', 'commit_limit', 'commit_free', 'address', 'address_free', 'extended'))]


def memory():
    m = MemoryStatus(size=ctypes.sizeof(MemoryStatus))
    sure(kernel().GlobalMemoryStatusEx(ctypes.byref(m)))
    return dict(total=m.total, free=m.free, commit_free=m.commit_free)   # commit_free: what programs may still ask for, with the page file


class Adapter(ctypes.Structure):   # DXGI_ADAPTER_DESC1
    _fields_ = [('name', ctypes.c_uint16 * 128), ('vendor', ctypes.c_uint32), ('device', ctypes.c_uint32), ('system', ctypes.c_uint32), ('revision', ctypes.c_uint32),
                ('dedicated', ctypes.c_size_t), ('dedicated_system', ctypes.c_size_t), ('shared', ctypes.c_size_t), ('luid', ctypes.c_uint32 * 2), ('flags', ctypes.c_uint32)]


def cards(found):
    """`dedicated` is the card's own memory, `shared` what it may take of the PC's memory. A part of the processor has little or none of its own."""
    text = lambda a: bytes(a.name).decode('utf-16-le').split('\0')[0].strip()
    return [dict(name=text(a), vendor=a.vendor, dedicated=a.dedicated, shared=a.shared) for a in found if not a.flags & SOFTWARE and (a.vendor, text(a)) != RENDERER]


def adapters():
    """Every graphics adapter that DXGI names. Its objects are called through their tables, by the order of the functions in dxgi.h."""
    def call(thing, place, *a):
        table = ctypes.cast(ctypes.cast(thing, ctypes.POINTER(ctypes.c_void_p))[0], ctypes.POINTER(ctypes.c_void_p))
        kinds = [ctypes.c_uint32 if isinstance(x, int) else ctypes.c_void_p for x in a]
        return ctypes.WINFUNCTYPE(ctypes.c_int32, ctypes.c_void_p, *kinds)(table[place])(thing, *a) & 0xffffffff
    factory, out = ctypes.c_void_p(), []
    guid = (ctypes.c_ubyte * 16).from_buffer_copy(bytes.fromhex('78ae0a77 6ff2 ba4d a829 253c83d1b387'))   # IDXGIFactory1
    if ctypes.WinDLL('dxgi').CreateDXGIFactory1(ctypes.byref(guid), ctypes.byref(factory)): raise OSError('DXGI')
    try:
        for n in range(64):
            one = ctypes.c_void_p()
            said = call(factory, 12, n, ctypes.byref(one))   # EnumAdapters1
            if said == 0x887A0002: return out   # DXGI_ERROR_NOT_FOUND: that was the last one
            if said: raise OSError(f'DXGI {said:#x}')
            try:
                a = Adapter()
                if said := call(one, 10, ctypes.byref(a)): raise OSError(f'DXGI {said:#x}')   # GetDesc1
                out.append(a)
            finally: call(one, 2)   # Release
        return out
    finally: call(factory, 2)


class Hint(ctypes.Structure):
    """NL_NETWORK_CONNECTIVITY_HINT, nldef.h."""
    _fields_ = [('level', ctypes.c_int), ('cost', ctypes.c_int), ('near', ctypes.c_ubyte), ('over', ctypes.c_ubyte), ('roaming', ctypes.c_ubyte)]


def metered(hint=None):
    """Whether the connection costs by use, has a limit, is over it, or is in another network. None: Windows does not say, for example without a connection."""
    if hint is None:
        hint = Hint()
        if said := ctypes.WinDLL('iphlpapi').GetNetworkConnectivityHint(ctypes.byref(hint)): raise OSError(f'network hint {said:#x}')
    if hint.over or hint.roaming: return True
    return {1: False, 2: True, 3: True}.get(hint.cost)   # unrestricted, fixed, variable


def look(folder='.', graphics=True):
    """Everything at once; sizes in bytes. `folder`: on the disk where models would lie. `graphics`: looking at the graphics cards takes longest."""
    windows = sys.platform == 'win32'
    ask = lambda read, *a: known(read, *a) if windows else None
    count, disk, seen = ask(lambda: cores(core_records())), known(shutil.disk_usage, folder), ask(adapters) if graphics else None
    return dict(processor=dict(name=ask(processor_name), cores=count and count[0], fast_cores=count and count[1], threads=ask(threads), features=ask(features)),
                memory=ask(memory), disk=disk and dict(total=disk.total, free=disk.free), graphics=None if seen is None else cards(seen))


if __name__ == '__main__':
    import json
    print(json.dumps(look(*sys.argv[1:2]), indent=1))
