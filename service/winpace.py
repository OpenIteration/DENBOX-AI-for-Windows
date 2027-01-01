"""Reads for enginepace.py what this PC says about itself, as macpace.py does on the Mac. It changes nothing and needs no special rights. What Windows does not say is None.

Two numbers have no counterpart here. Windows gives programs no word for “memory is short” and no temperature, so both are not known; enginepace.py then keeps twice as much memory free, and nothing starts that
needs the temperature, such as a training."""
import ctypes, os, shutil, time

import hardware, memory


class Power(ctypes.Structure):   # SYSTEM_POWER_STATUS
    _fields_ = [('line', ctypes.c_ubyte), ('flags', ctypes.c_ubyte), ('percent', ctypes.c_ubyte), ('saver', ctypes.c_ubyte), ('left', ctypes.c_uint32), ('full', ctypes.c_uint32)]


def status():
    p = Power()
    hardware.sure(hardware.kernel().GetSystemPowerStatus(ctypes.byref(p)))
    return p


def power(read=status):
    """dict(plugged, battery, low). A PC without a battery is always plugged in."""
    p = hardware.known(read)
    if p is None: return dict(plugged=None, battery=None, low=None)
    none = p.flags != 255 and bool(p.flags & 128)
    return dict(plugged=True if none else {0: False, 1: True}.get(p.line), battery=p.percent if p.percent <= 100 and not none else None, low=p.saver == 1)


def times():
    """(idle, all) of all processors since the start of Windows."""
    t = (ctypes.c_uint64 * 3)()
    hardware.sure(hardware.kernel().GetSystemTimes(*(ctypes.byref(t, 8 * n) for n in range(3))))
    return t[0], t[1] + t[2]   # the time of the kernel has the idle time in it


def busy(read=times, wait=1):
    """Percent of all processors in the next moment."""
    was = hardware.known(read); time.sleep(wait); now = hardware.known(read)
    if not was or not now or now[1] <= was[1]: return None
    return round(100 * (1 - (now[0] - was[0]) / (now[1] - was[1])), 1)


def numbers(perf=None, ago=None, limit=None, load=False):
    """The numbers for Pace.see(), with the names of macpace.py. ago(): seconds since mouse or keyboard were used. load: also how busy the processor is, which takes a second. The engine works on the processor here."""
    free, total = memory.free(); p = power()
    out = dict(total=total, free=free, pressure=None, heat=None, low=p['low'], battery=p['battery'], plugged=p['plugged'], graphics=False, cores=os.cpu_count(), limit=None)
    try: out['disk'] = shutil.disk_usage('.').free
    except OSError: out['disk'] = None
    try: out['idle'] = ago() if ago else None
    except Exception: out['idle'] = None
    if load: out['cpu'] = busy()
    return out
