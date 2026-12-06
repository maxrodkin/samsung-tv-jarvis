import ipaddress,json,math,struct,wave
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
wav=Path(__file__).resolve().parents[1]/'expressions'/'demo.wav'
rows=[]
with wave.open(str(wav),'rb') as w:
    assert w.getsampwidth()==2
    rate=w.getframerate()
    step=.025
    k=0
    while data:=w.readframes(round(rate*step)):
        n=len(data)//2
        samples=struct.unpack('<'+'h'*n,data)
        rms=math.sqrt(sum(v*v for v in samples)/n)/32768
        t=k*step;k+=1
        mode='listen' if t<.24 else 'speak' if (t<1.78 or t>=3.28) else 'think'
        mood='smile' if mode=='speak' else 'calm'
        if 1.76<t<2.1 or 3.28<=t<3.65:mood='surprise'
        rows.append([mode,mood,max(0,min(100,round((rms-.003)*650)))])
assert len(rows)>20 and min(r[2] for r in rows)==0 and max(r[2] for r in rows)>50
manifest=json.dumps(dict(audio='http://__PI_IP__:8766/demo.wav',step=step,frames=rows)).encode()
class Handler(BaseHTTPRequestHandler):
    def log_message(self,*a):pass
    def do_POST(self):
        if self.client_address[0]!='__TV_IP__' or self.path!='/mic-check' or self.headers.get('Host')!='__PI_IP__:8770':
            return self.send_error(403)
        try:
            n=int(self.headers.get('Content-Length',0))
            if not 1<=n<=200:raise ValueError()
            d=json.loads(self.rfile.read(n))
            if set(d)=={'samsung','web','remoteHint','capture'}:
                if any(type(d[x]) is not int or not -1<=d[x]<=20 for x in ('samsung','web')) or any(type(d[x]) is not bool for x in ('remoteHint','capture')):raise ValueError()
            elif set(d)=={'peak'}:
                if type(d['peak']) is not int or not 0<=d['peak']<=128:raise ValueError()
            elif set(d)=={'error'}:
                if d['error'] not in ('NotReadableError','NotAllowedError','NotFoundError','OverconstrainedError','AbortError','SecurityError','TypeError','UnknownError'):raise ValueError()
            else:raise ValueError()
        except (ValueError,TypeError):
            return self.send_error(400)
        print('Mic diagnostic:',json.dumps(d),flush=True)
        self.send_response(204);self.send_header('Access-Control-Allow-Origin','*');self.end_headers()
    def do_GET(self):
        if self.headers.get('Host')!='__PI_IP__:8770' or self.path!='/tv-demo.json':return self.send_error(404)
        self.send_response(200);self.send_header('Content-Type','application/json');self.send_header('Content-Length',str(len(manifest)))
        self.send_header('Access-Control-Allow-Origin','*');self.send_header('Cache-Control','no-store');self.end_headers();self.wfile.write(manifest)
class LAN(ThreadingHTTPServer):
    def verify_request(self,request,address):return ipaddress.ip_address(address[0]) in ipaddress.ip_network('__LAN_CIDR__')
with LAN(('__PI_IP__',8770),Handler) as s:s.serve_forever()
