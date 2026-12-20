#!/bin/bash
cd "$(dirname "$0")" || exit 1
python3 -u - <<'END'
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
import webbrowser,subprocess,re
from pathlib import Path
from secrets import token_urlsafe
page=Path('voz.html').read_bytes()
path='/'+token_urlsafe(12)
class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path!=path:
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header('Content-Type','text/html; charset=utf-8')
        self.send_header('Content-Length',str(len(page)))
        self.end_headers()
        self.wfile.write(page)
    def log_message(self,*args):pass
with ThreadingHTTPServer(('',0),Handler) as server:
    def url(ip):return f'http://{ip}:{server.server_port}{path}'
    print("En este Mac:",url("127.0.0.1"))
    for ip in re.findall(r'inet (\d+\.\d+\.\d+\.\d+)',subprocess.check_output(['/sbin/ifconfig'],text=True)):
        if ip.startswith(('192.168.','10.')) or re.match(r'^172\.(1[6-9]|2\d|3[01])\.',ip):
            print("Otros equipos de tu red privada:",url(ip))
    print("Solo se comparte la página de prueba. Ctrl+C para cerrar.")
    webbrowser.open(url('127.0.0.1'))
    try:server.serve_forever()
    except KeyboardInterrupt:pass
END
