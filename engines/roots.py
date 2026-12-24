"""For engines/window.ps1: what Python alone says about huggingface.co, with the certificate roots that are in the store of Windows at this moment. On a new PC the one behind this site can be
missing; Python then refuses the site, and the app has to come further than that (service/online.py). Nothing is sent but the first words of the connection."""
import socket, ssl

try:
    with socket.create_connection(('huggingface.co', 443), 20) as s, ssl.create_default_context().wrap_socket(s, server_hostname='huggingface.co'): print('accepted')
except ssl.SSLCertVerificationError as e: print('refused', e.verify_message)
except OSError as e: print('no answer', type(e).__name__)
