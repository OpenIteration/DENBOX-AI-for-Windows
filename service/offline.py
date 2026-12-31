"""Whether this computer has a connection at all, and what to say when something on the web did not answer. Asks only the system; nothing is sent to find out.

A connection that is there can still lead nowhere (a hotel's sign-in page, a router without a line). That shows only when something is asked for, so what failed is looked at too."""
import ctypes, os, re, socket, sys

NONE = 'There is no internet connection.'
CONNECT = 'There is no internet connection. Connect this %s to the internet, and I go on by myself.' % ('PC' if os.name == 'nt' else 'Mac')
AGAIN = 'There is no internet connection. Connect this %s to the internet and try again.' % ('PC' if os.name == 'nt' else 'Mac')
FLIGHT = 'Flight mode is on, so nothing is looked up on the web. Turn it off to go on.'
# what the parts of the app and the system say when there is no line. Not: a site that answers with an error
LOST = re.compile(r'nodename nor servname|name or service not known|getaddrinfo|temporary failure in name|network is (?:unreachable|down)|no route to host|appears? to be offline|not connected to the internet|network connection was lost|ERR_INTERNET_DISCONNECTED|ERR_NAME_NOT_RESOLVED|HostNameNotResolved|Disconnected', re.I)


class _Address(ctypes.Structure):
    _fields_ = [('len', ctypes.c_uint8), ('family', ctypes.c_uint8), ('port', ctypes.c_uint16), ('addr', ctypes.c_uint32), ('zero', ctypes.c_uint8 * 8)]


def connected():
    """True, False, or None if the system does not say."""
    try:
        if sys.platform == 'darwin':
            s = ctypes.CDLL('/System/Library/Frameworks/SystemConfiguration.framework/SystemConfiguration')
            c = ctypes.CDLL('/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation')
            s.SCNetworkReachabilityCreateWithAddress.restype = ctypes.c_void_p
            s.SCNetworkReachabilityCreateWithAddress.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
            s.SCNetworkReachabilityGetFlags.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint32)]
            c.CFRelease.argtypes = [ctypes.c_void_p]
            a, flags = _Address(ctypes.sizeof(_Address), socket.AF_INET), ctypes.c_uint32()   # 0.0.0.0: any way out
            r = s.SCNetworkReachabilityCreateWithAddress(None, ctypes.byref(a))
            if not r: return None
            try:
                if not s.SCNetworkReachabilityGetFlags(r, ctypes.byref(flags)): return None
            finally: c.CFRelease(r)
            return bool(flags.value & 2) and not flags.value & 4   # reachable, and no connection has to be made first
        if os.name == 'nt':
            flags = ctypes.c_ulong()
            return bool(ctypes.windll.wininet.InternetGetConnectedState(ctypes.byref(flags), 0))
    except (OSError, AttributeError, ValueError): pass
    return None


def lost(error, now=connected):
    """Whether this failed because there is no connection, and not because of the site."""
    text = ' '.join(str(e) for e in (error, getattr(error, 'reason', ''), getattr(error, '__cause__', ''), getattr(error, '__context__', '')) if e)
    return now() is False or bool(LOST.search(text)) and now() is not True


def why(other, error=None, now=connected):
    """The words for a person when something on the web did not work: that there is no connection, if that is so, and otherwise `other`."""
    return AGAIN if (now() is False if error is None else lost(error, now)) else other


def told(error, now=connected):
    """What an error of the system says to a person: AGAIN if there is no connection and the error is about that, otherwise its own words. For places that can also reach the own network without the internet."""
    return AGAIN if LOST.search(str(error)) and now() is False else str(error)
