import argparse,getpass,http.client,json,os,re,secrets,ssl,stat,sys,time
from pathlib import Path
from urllib.parse import urlsplit
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from once import Once

HOST='__PI_IP__'
ORIGIN='https://__TLS_HOST__:8444'
ROOT=Path(__file__).resolve().parent

def exchange(conn,path,body,headers):
    try:
        conn.request('POST',path,body,headers)
        r=conn.getresponse()
        return r.status,r.getheader('Location',''),r.read(131072)
    finally:conn.close()

def bridge(path,data):
    status,_,body=exchange(http.client.HTTPConnection(HOST,8766,timeout=2),path,json.dumps(data),
        {'Authorization':'Bearer '+bridge_key,'Content-Type':'application/json'})
    if status!=200:raise OSError('bridge')
    return json.loads(body)

def upstream(path,body,kind):
    return exchange(http.client.HTTPSConnection('api.openai.com',timeout=12),path,body,
        {'Authorization':'Bearer '+api_key,'Content-Type':kind})

def create(sdp):
    boundary=secrets.token_hex(20)
    config={'type':'realtime','model':'gpt-realtime','instructions':'Тебя зовут Джарвис. Говори с Максимом по-русски, естественно и коротко, если он не просит деталей. Учитывай предыдущие реплики этой сессии. Не утверждай, что видишь историю других чатов или телевизор. Если Максим перебивает, слушай новую реплику.','audio':{'input':{'turn_detection':{'type':'server_vad','create_response':True,'interrupt_response':True}},'output':{'voice':'alloy'}}}
    parts=[]
    for name,mime,value in [('sdp','application/sdp',sdp),('session','application/json',json.dumps(config))]:
        parts.extend(['--'+boundary,'Content-Disposition: form-data; name="'+name+'"','Content-Type: '+mime,'',value])
    body='\r\n'.join(parts+['--'+boundary+'--',''])
    status,location,answer=upstream('/v1/realtime/calls',body.encode(),'multipart/form-data; boundary='+boundary)
    identifier=urlsplit(location).path.rsplit('/',1)[-1]
    if status not in (200,201):raise OSError('OpenAI API: HTTP '+str(status))
    if not re.fullmatch(r'[A-Za-z0-9_-]{1,160}',identifier):raise OSError('Call ID missing')
    if not answer.startswith(b'v=0'):
        hangup(identifier)
        raise OSError('sdp')
    return identifier,answer.decode('ascii')

def hangup(identifier):
    for _ in range(2):
        try:
            status,_,_=upstream('/v1/realtime/calls/'+identifier+'/hangup',b'','application/json')
            if status in (200,204,404,410):return
        except OSError:pass
    print('Серверное завершение не подтверждено.',file=sys.stderr)

class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def reply(self,status,data=b'{}',mime='application/json'):
        self.send_response(status)
        for k,v in [('Content-Type',mime),('Content-Length',str(len(data))),('Cache-Control','no-store'),('Content-Security-Policy',"default-src 'self'; connect-src 'self'; media-src 'self' blob:; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'"),('Permissions-Policy','microphone=(self), camera=()')]:self.send_header(k,v)
        self.end_headers();self.wfile.write(data)
    def do_GET(self):
        if self.headers.get('Host')!=ORIGIN[8:]:return self.reply(403)
        files={'/':('index.html','text/html; charset=utf-8'),'/client.js':('client.js','application/javascript')}
        if self.path not in files:return self.reply(404)
        name,mime=files[self.path];self.reply(200,(ROOT/name).read_bytes(),mime)
    def do_POST(self):
        if self.headers.get('Origin')!=ORIGIN or self.headers.get('Host')!=ORIGIN[8:] or not secrets.compare_digest(self.headers.get('Authorization','').encode(),('Bearer '+pin).encode()):return self.reply(403)
        try:
            n=int(self.headers.get('Content-Length','0'))
            if not 0<n<=65536 or self.headers.get_content_type()!='application/json':raise ValueError
            d=json.loads(self.rfile.read(n))
            if self.path=='/begin' and d=={'consent':True}:
                data={'session':gate.begin(lambda:bridge('/begin',{})['session'])}
            elif self.path=='/call' and isinstance(d.get('sdp'),str) and d['sdp'].startswith('v=0'):
                data={'sdp':gate.offer(d['session'],d['sdp'])}
            elif self.path=='/frame' and gate.valid(d.get('session')):
                data=bridge('/frame',d)
            elif self.path=='/end' and gate.session and d.get('session')==gate.session:
                gate.stop();data={}
            else:raise PermissionError
        except PermissionError:return self.reply(403)
        except (ValueError,KeyError,AttributeError):return self.reply(400)
        except OSError as e:
            message=str(e)
            if not (re.fullmatch(r'OpenAI API: HTTP \d{3}',message) or message=='Call ID missing'):message='Ошибка связи.'
            return self.reply(502,json.dumps({'error':message},ensure_ascii=False).encode())
        self.reply(200,json.dumps(data).encode())

class LanServer(ThreadingHTTPServer):
    def verify_request(self, request, address):
        from ipaddress import ip_address, ip_network
        return ip_address(address[0]) in ip_network('__LAN_CIDR__')

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--arm-once',required=True,action='store_true')
    for arg in ('cert','tls-key','api-key-file'):parser.add_argument('--'+arg,type=Path,required=True)
    parser.add_argument('--bridge-log',type=Path)
    parser.add_argument('--pair-file',type=Path)
    a=parser.parse_args()
    if a.api_key_file.stat().st_mode & 0o077:sys.exit('Для файла API-ключа нужны права 0600')
    entry=a.api_key_file.read_text().strip()
    prefix='OPENAI_API_KEY='
    if not entry.startswith(prefix) or '\n' in entry:sys.exit('Нужна одна строка OPENAI_API_KEY=...')
    api_key=entry[len(prefix):]
    if a.bridge_log:
        bridge_key = ''
        with a.bridge_log.open() as f:
            for line in f:
                if line.startswith('Ключ команд: '):
                    bridge_key = line.partition('Ключ команд: ')[2].strip() or bridge_key
    else:
        bridge_key=getpass.getpass('Действующий ключ моста: ').strip()
    if not api_key or not bridge_key:sys.exit('Пустой ключ')
    tls=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER);tls.load_cert_chain(a.cert,a.tls_key)
    gate=Once(create,hangup,lambda session:bridge('/end',{'session':session}),seconds=155)
    pin=secrets.token_urlsafe(12)
    with LanServer((HOST,8444),Handler) as server:
        server.socket=tls.wrap_socket(server.socket,server_side=True)
        if a.pair_file:
            with os.fdopen(os.open(a.pair_file,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600),'w') as out:
                print(pin,file=out)
        else:
            with open('/dev/tty','w') as terminal:print(ORIGIN,'Код:',pin,file=terminal)
        import signal
        def stop_process(sig,frame):
            raise SystemExit(0)
        signal.signal(signal.SIGTERM,stop_process)
        try:server.serve_forever()
        except KeyboardInterrupt:pass
        finally:gate.stop()
