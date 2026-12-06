"""Local face bridge. Run with Python 3.8+."""
import ipaddress
import json
import time
import uuid
import argparse
import secrets
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

args = argparse.ArgumentParser()
args.add_argument('--local-test', action='store_true')
args.add_argument('--reuse-key-from', type=Path)
config=args.parse_args()
HOST = '127.0.0.1' if config.local_test else '__PI_IP__'
key = secrets.token_urlsafe(18)
if config.reuse_key_from:
    with config.reuse_key_from.open() as f:
        keys=[line.partition('Ключ команд: ')[2].strip() for line in f if line.startswith('Ключ команд: ')]
    if not keys or len(keys[-1])!=24: raise SystemExit('Missing bridge key')
    key=keys[-1]
lock = threading.Lock()
PORT = 8766
BASE = 'http://%s:%s' % (HOST, PORT)
epoch = uuid.uuid4().hex
revision = 0
lease = None
lease_until = 0
frame_seq = 0
opening = None
mode, mood, deadline = 'idle', 'calm', 0
modes = ('idle', 'listen', 'think', 'speak')
moods = ('calm', 'smile', 'surprise')


def snapshot():
    left = max(0, int(1000 * (deadline - time.monotonic())))
    return dict(epoch=epoch, seq=revision, mode=mode if left else 'idle',
                open=opening if left else None, mood=mood if left else 'calm', left=left)


class Handler(BaseHTTPRequestHandler):
    def setup(self):
        super().setup()
        self.connection.settimeout(2)

    def reply(self, code, body, mime='application/json'):
        self.send_response(code)
        self.send_header('Content-Type', mime)
        if self.path == '/state':
            self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('X-Frame-Options', 'DENY')
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.headers.get('Host') != BASE[7:]:
            return self.reply(403, b'{}')
        if self.path in ('/', '/control'):
            return self.reply(200, Path(__file__).with_name('control.html').read_bytes(),
                              'text/html; charset=utf-8')
        if self.path in ('/safari','/expressions'):
            page='safari.html' if self.path=='/safari' else 'expressions.html'
            return self.reply(200, Path(__file__).with_name(page).read_bytes(),
                              'text/html; charset=utf-8')
        if self.path == '/demo.wav':
            import re
            audio = Path(__file__).with_name('demo.wav').read_bytes()
            length = len(audio)
            start, end, code = 0, length - 1, 200
            requested = self.headers.get('Range')
            if requested is not None:
                match = re.fullmatch(r'bytes=([0-9]{0,18})-([0-9]{0,18})', requested)
                if match and any(match.groups()):
                    first, last = match.groups()
                    if first:
                        start = int(first)
                        end = min(end, int(last)) if last else end
                    else:
                        start = max(0, length - int(last))
                else:
                    start = length
                code = 206 if start <= end else 416
            self.send_response(code)
            self.send_header('Accept-Ranges','bytes')
            self.send_header('Content-Type','audio/wav')
            self.send_header('Cache-Control','no-store')
            if code == 416:
                self.send_header('Content-Range', 'bytes */%d' % length)
                body = b''
            else:
                body = audio[start:end+1]
                if code == 206:
                    self.send_header('Content-Range', 'bytes %d-%d/%d' % (start,end,length))
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if self.path == '/audio.js':
            filename = self.path[1:]
            mime = 'audio/wav' if filename.endswith('.wav') else 'application/javascript'
            return self.reply(200, Path(__file__).with_name(filename).read_bytes(), mime)
        if self.path == '/state':
            with lock:
                body = json.dumps(snapshot()).encode()
            return self.reply(200, body)
        self.reply(404, b'{}')

    def do_POST(self):
        global mode, mood, revision, deadline, lease, lease_until, frame_seq, opening
        if (self.headers.get('Host') != BASE[7:] or
                self.headers.get('Origin', BASE) != BASE):
            return self.reply(403, b'{}')
        if self.path not in ('/event','/begin','/frame','/end'):
            return self.reply(404, b'{}')
        if not secrets.compare_digest(self.headers.get('Authorization','').encode(), ('Bearer '+key).encode()):
            return self.reply(403, b'{}')
        try:
            size = int(self.headers.get('Content-Length', 0))
            if not 0 < size <= 1024 or self.headers.get_content_type() != 'application/json':
                raise ValueError()
            msg = json.loads(self.rfile.read(size))
            if self.path != '/event':
                with lock:
                    now = time.monotonic()
                    if self.path == '/begin':
                        if lease and now < lease_until:
                            return self.reply(409, b'{}')
                        lease = secrets.token_hex(16)
                        lease_until = now + 2
                        frame_seq = 0
                        mode, mood, opening, deadline = 'idle','calm',0,now
                        revision += 1
                        return self.reply(200,json.dumps(dict(session=lease)).encode())
                    if msg.get('session') != lease or not lease or now >= lease_until:
                        return self.reply(409,b'{}')
                    if self.path == '/end':
                        lease = None
                        opening, deadline = None, now
                    else:
                        level, seq = msg['open'], msg['seq']
                        if type(level) is not int or not 0 <= level <= 100 or type(seq) is not int:
                            raise ValueError()
                        next_mode, next_mood = msg.get('mode','idle'), msg.get('mood','calm')
                        if next_mode not in modes or next_mood not in moods:
                            raise ValueError()
                        if seq <= frame_seq:
                            return self.reply(409,b'{}')
                        frame_seq = seq
                        lease_until = now + 2
                        opening, deadline = level, now + .25
                        mode, mood = next_mode,next_mood
                    revision += 1
                    return self.reply(200,b'{}')
            if (msg['mode'] not in modes or msg['mood'] not in moods or
                    type(msg['ttl']) is not int or not 100 <= msg['ttl'] <= 10000 or
                    type(msg['seq']) is not int):
                raise ValueError()
            with lock:
                if lease and time.monotonic() < lease_until:
                    return self.reply(409,b'{}')
                opening = None
                if msg['epoch'] != epoch or msg['seq'] != revision + 1:
                    return self.reply(409, b'{"error":"stale"}')
                mode, mood, revision = msg['mode'], msg['mood'], msg['seq']
                deadline = time.monotonic() + msg['ttl'] / 1000
                accepted = snapshot()
        except (ValueError, KeyError, TypeError, AttributeError):
            return self.reply(400, b'{}')
        self.reply(200, json.dumps(accepted).encode())


class LocalServer(ThreadingHTTPServer):
    def verify_request(self, request, address):
        source = ipaddress.ip_address(address[0])
        return source.is_loopback or source in ipaddress.ip_network('__LAN_CIDR__')


if __name__ == '__main__':
    with LocalServer((HOST, PORT), Handler) as server:
        print('Панель:', BASE+'/control', flush=True)
        print('Ключ команд:', key, flush=True)
        server.serve_forever()
