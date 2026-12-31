"""The one way in which DENBOX AI reaches a site: over HTTPS, with the proxy that is set in Windows at that moment, and with a certificate that Windows itself has checked.

Python alone reads only the certificate roots that are in the store of Windows already. On a new PC many are missing: Windows fetches one, from Microsoft, when a program asks Windows
to check a certificate that needs it. So the connection is made first, and before a single word is sent over it, crypt32.dll says whether it is the right site. That is also the check
that follows what a company or a protection program has set up on this PC. As in Python, nobody is asked whether a certificate was called back."""
import ctypes, ssl, sys, urllib.error, urllib.request

import flight
from offline import AGAIN, CONNECT, FLIGHT, LOST, NONE, connected, lost, told, why   # whether there is a connection at all, and the words for it: the modules from the Mac app read them here

UNSURE = ('Windows could not confirm that the site that answered is really Hugging Face, so DENBOX AI did not go on. Check the date and the time of this PC. '
          'A protection program, or a network that wants a sign-in first, can also cause this.')
PROXY = 'The proxy server that is set in Windows did not let DENBOX AI through to Hugging Face. It may want a sign-in, which DENBOX AI cannot give.'


class Refused(Exception):
    """The site was reached, or the proxy before it, and trying again does not help. The text is for the person."""


# ---- the check by Windows, as Microsoft describes it for CertGetCertificateChain and CertVerifyCertificateChainPolicy

U32, P = ctypes.c_uint32, ctypes.c_void_p


class Uses(ctypes.Structure): _fields_ = [('count', U32), ('names', ctypes.POINTER(ctypes.c_char_p))]   # CTL_USAGE
class Match(ctypes.Structure): _fields_ = [('how', U32), ('uses', Uses)]   # CERT_USAGE_MATCH; how: 0 is "all of them"
class Wanted(ctypes.Structure): _fields_ = [('size', U32), ('usage', Match)]   # CERT_CHAIN_PARA without its extra fields
class Site(ctypes.Structure): _fields_ = [('size', U32), ('who', U32), ('ignored', U32), ('name', ctypes.c_wchar_p)]   # SSL_EXTRA_CERT_CHAIN_POLICY_PARA; who: 2 is a server
class Policy(ctypes.Structure): _fields_ = [('size', U32), ('flags', U32), ('site', ctypes.POINTER(Site))]   # CERT_CHAIN_POLICY_PARA
class Verdict(ctypes.Structure): _fields_ = [('size', U32), ('error', U32), ('chain', ctypes.c_int32), ('element', ctypes.c_int32), ('more', P)]   # CERT_CHAIN_POLICY_STATUS


def windows(chain, name):
    """0 when Windows takes the first certificate for the server with this name, otherwise the number of its reason. The other ones are what the server sent along: they help to find
    the way to a root, and none is trusted for being there. Windows may ask Microsoft for a missing root here, which takes some seconds."""
    crypt = ctypes.WinDLL('crypt32', use_last_error=True)
    for call, gives, takes in ((crypt.CertOpenStore, P, [P, U32, P, U32, P]), (crypt.CertCloseStore, ctypes.c_int, [P, U32]),
                               (crypt.CertAddEncodedCertificateToStore, ctypes.c_int, [P, U32, ctypes.c_char_p, U32, U32, ctypes.POINTER(P)]), (crypt.CertFreeCertificateContext, ctypes.c_int, [P]),
                               (crypt.CertGetCertificateChain, ctypes.c_int, [P, P, P, P, ctypes.POINTER(Wanted), U32, P, ctypes.POINTER(P)]), (crypt.CertFreeCertificateChain, None, [P]),
                               (crypt.CertVerifyCertificateChainPolicy, ctypes.c_int, [P, P, ctypes.POINTER(Policy), ctypes.POINTER(Verdict)])): call.restype, call.argtypes = gives, takes
    def sure(done):
        if not done: raise ctypes.WinError(ctypes.get_last_error())
    first, found = P(), P()
    sure(store := crypt.CertOpenStore(2, 0, None, 0, None))   # in memory only
    try:
        for n, raw in enumerate(chain): sure(crypt.CertAddEncodedCertificateToStore(store, 1, raw, len(raw), 4, None if n else ctypes.byref(first)))
        server = (ctypes.c_char_p * 1)(b'1.3.6.1.5.5.7.3.1')   # what the certificate has to be for
        wanted = Wanted(ctypes.sizeof(Wanted), Match(0, Uses(1, server)))
        sure(crypt.CertGetCertificateChain(None, first, None, store, ctypes.byref(wanted), 0, None, ctypes.byref(found)))
        site, verdict = Site(ctypes.sizeof(Site), 2, 0, name), Verdict(size=ctypes.sizeof(Verdict))
        sure(crypt.CertVerifyCertificateChainPolicy(4, found, ctypes.byref(Policy(ctypes.sizeof(Policy), 0, ctypes.pointer(site))), ctypes.byref(verdict)))   # 4: the rules for HTTPS
        return verdict.error
    finally:
        if found: crypt.CertFreeCertificateChain(found)
        if first: crypt.CertFreeCertificateContext(first)
        crypt.CertCloseStore(store, 0)


class Checked(ssl.SSLContext):
    """Gives out only connections whose certificate Windows has accepted. Python's own check is off, because it does not know the roots that are still missing."""
    def __new__(cls):
        self = super().__new__(cls, ssl.PROTOCOL_TLS_CLIENT)
        self.check_hostname, self.verify_mode = False, ssl.CERT_NONE
        return self

    def wrap_socket(self, sock, *, server_hostname):
        line = super().wrap_socket(sock, server_hostname=server_hostname)   # with the handshake, in which the server proves that the certificate is its own
        try:
            try: why = windows([c.public_bytes(2) for c in line._sslobj.get_unverified_chain()], server_hostname)   # 2: DER
            except Exception as e: why = getattr(e, 'winerror', None) or type(e).__name__   # whatever went wrong: not checked is not accepted
            if why != 0: raise ssl.SSLCertVerificationError(f'{server_hostname}: ' + (f'Windows says {why & 0xffffffff:#x}' if isinstance(why, int) else f'not checked, {why}'))
        except BaseException:
            line.close()
            raise
        return line

    def wrap_bio(self, *_, **__): raise NotImplementedError('only with the check')


context = Checked if sys.platform == 'win32' else ssl.create_default_context


class Opener:
    """`open` as urllib has it, made anew for every request: a proxy or VPN may be switched on or off, and a certificate may arrive, while the app is open."""
    def __init__(self, redirects, https=urllib.request.HTTPSHandler, way='D2'): self.redirects, self.https, self.way = redirects, https, way   # `way`: for flight mode and the sign at the message box (flight.py)

    def open(self, request, timeout):
        try: go = flight.shared().out(self.way, to=request.full_url)
        except flight.shared().Grounded as e: raise Refused(str(e)) from None
        r = None
        try:
            flight.shared().count(up=len(request.data or b'') + 400)
            r = flight.Counted(urllib.request.build_opener(self.redirects, self.https(context=context())).open(request, timeout=timeout), go)
            go.ends(r._thing.close)
            return r
        except urllib.error.HTTPError: raise
        except urllib.error.URLError as e:
            why = str(e.reason)
            if isinstance(e.reason, ssl.SSLCertVerificationError):
                print('certificate:', why[:200], file=sys.stderr, flush=True)
                raise Refused(UNSURE) from None
            if why.startswith(('Tunnel connection failed: 407', 'Tunnel connection failed: 403')):
                print('proxy:', why[:29], file=sys.stderr, flush=True)
                raise Refused(PROXY) from None
            raise
        finally:
            if not r: go.close()
