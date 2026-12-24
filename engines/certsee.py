"""For engines/window.ps1, only when the download has failed: what Windows says about huggingface.co at this moment. Writes the certificates that the site sent into a folder."""
import pathlib, socket, ssl, sys, time

sys.path.insert(0, sys.argv[1])   # the service folder of the app
import online

context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT); context.check_hostname, context.verify_mode = False, ssl.CERT_NONE
with socket.create_connection(('huggingface.co', 443), 20) as s, context.wrap_socket(s, server_hostname='huggingface.co') as line:
    chain = [c.public_bytes(2) for c in line._sslobj.get_unverified_chain()]
for n, raw in enumerate(chain): pathlib.Path(sys.argv[2], f'sent{n}.cer').write_bytes(raw)
for n in range(3):
    print(f'try {n}: {len(chain)} certificates sent, Windows says {online.windows(chain, "huggingface.co") & 0xffffffff:#x}')
    time.sleep(5)
