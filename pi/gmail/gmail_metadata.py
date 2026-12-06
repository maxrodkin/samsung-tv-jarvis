#!/usr/bin/env python3
"""Jarvis Gmail metadata only. Remote API credentials stay on the Pi."""
import argparse,base64,hashlib,hmac,http.client,json,os,re,secrets,ssl,tempfile,time
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlencode,urlsplit,parse_qs,quote

SCOPE='https://www.googleapis.com/auth/gmail.metadata'
HOST='__TLS_HOST__:8444'
REDIRECT='https://'+HOST+'/google/callback'
EMAIL='__GMAIL_ACCOUNT__'
ROOT=Path.home()/'.config/jarvis-gmail'
CLIENT=ROOT/'client.json'
TOKEN=ROOT/'token.json'

def secure_json(path):
    if path.is_symlink() or path.stat().st_mode & 0o077: raise RuntimeError('Unsafe file mode')
    return json.loads(path.read_text())
def write_secret(path,data):
    if path.parent.is_symlink(): raise RuntimeError('Unsafe directory')
    path.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
    path.parent.chmod(0o700)
    fd,tmp=tempfile.mkstemp(dir=path.parent)
    try:
        with os.fdopen(fd,'w') as f:json.dump(data,f)
        os.replace(tmp,path)
    finally:
        if os.path.exists(tmp):os.unlink(tmp)
def credentials():
    c=secure_json(CLIENT)['web']
    if REDIRECT not in c['redirect_uris']:raise RuntimeError('Redirect URI is missing')
    return c['client_id'],c['client_secret']
def call(host,path,form=None,auth=None):
    if host not in ('oauth2.googleapis.com','gmail.googleapis.com'):raise RuntimeError('Unexpected host')
    c=http.client.HTTPSConnection(host,timeout=10)
    try:
        h={'Accept':'application/json'}
        if auth:h['Authorization']='Bearer '+auth
        if form is not None:h['Content-Type']='application/x-www-form-urlencoded'
        c.request('POST' if form is not None else 'GET',path,urlencode(form) if form is not None else None,h)
        r=c.getresponse()
        if r.status!=200:raise RuntimeError('Google HTTP '+str(r.status))
        raw=r.read(140000)
        return json.loads(raw)
    finally:c.close()
def access_from(refresh):
    client_id,secret=credentials()
    ans=call('oauth2.googleapis.com','/token',{'grant_type':'refresh_token','client_id':client_id,'client_secret':secret,'refresh_token':refresh})
    if ans.get('scope') and ans['scope'].split()!=[SCOPE]:raise RuntimeError('Unexpected grant scope')
    return ans['access_token']
def header_rows(fetch,limit=5):
    root='/gmail/v1/users/me/'
    query=urlencode([('labelIds','INBOX'),('labelIds','UNREAD'),('maxResults',str(limit)),('fields','messages(id)')])
    listing=fetch(root+'messages?'+query)
    data=[]
    for item in listing.get('messages',[])[:limit]:
        msgid=item['id']
        if not re.fullmatch(r'[A-Za-z0-9_-]{1,128}',msgid):continue
        query=urlencode([('format','metadata'),('metadataHeaders','From'),('metadataHeaders','Subject'),('fields','payload(headers(name,value))')])
        msg=fetch(root+'messages/'+quote(msgid,safe='')+'?'+query)
        hdr={}
        for h in msg.get('payload',{}).get('headers',[]):
            key=h.get('name','').lower()
            if key in ('from','subject') and key not in hdr:
                hdr[key]=re.sub(r'[\x00-\x1f\x7f]',' ',str(h.get('value',''))).strip()[:180]
        data.append({'sender':hdr.get('from',''), 'subject':hdr.get('subject','')})
    return data
def read_headers(limit=2):
    saved=secure_json(TOKEN)
    if saved.get('account')!=EMAIL or saved.get('scope')!=SCOPE:raise RuntimeError('Unexpected Gmail account or scope')
    auth=access_from(saved['refresh_token'])
    return header_rows(lambda p:call('gmail.googleapis.com',p,auth=auth),limit=limit)
def start_auth(cert,tls_key,code_file):
    client_id,secret=credentials()
    setup='/google/start/'+secrets.token_urlsafe(27)
    state=secrets.token_urlsafe(32)
    verifier=secrets.token_urlsafe(48)
    challenge=base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip('=')
    auth_url='https://accounts.google.com/o/oauth2/v2/auth?'+urlencode({'client_id':client_id,'redirect_uri':REDIRECT,'scope':SCOPE,'response_type':'code','access_type':'offline','prompt':'consent','state':state,'code_challenge':challenge,'code_challenge_method':'S256','login_hint':EMAIL})
    deadline=time.monotonic()+600
    used=False
    import threading,ipaddress
    lock=threading.Lock()
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*a):pass
        def page(self,code,body,loc=None,cookie=None):
            data=body.encode()
            self.send_response(code)
            self.send_header('Content-Type','text/plain; charset=utf-8')
            self.send_header('Content-Length',str(len(data)));self.send_header('Cache-Control','no-store');self.send_header('Referrer-Policy','no-referrer')
            if loc:self.send_header('Location',loc)
            if cookie:self.send_header('Set-Cookie',cookie)
            self.end_headers();self.wfile.write(data)
        def do_GET(self):
            nonlocal used
            if self.headers.get('Host')!=HOST or time.monotonic()>deadline or len(self.path)>4096:return self.page(403,'Ссылка для подключения недействительна.')
            path=urlsplit(self.path)
            if path.path==setup:
                return self.page(302,'Переход в Google.',auth_url,'JarvisGoogleState='+state+'; Secure; HttpOnly; SameSite=Lax; Path=/google/callback; Max-Age=600')
            if path.path!='/google/callback':return self.page(404,'Не найдено.')
            q=parse_qs(path.query,max_num_fields=16)
            cookies=[v.strip() for v in self.headers.get('Cookie','').split(';')]
            if ('JarvisGoogleState='+state) not in cookies or not hmac.compare_digest(q.get('state',[''])[0].encode(),state.encode()):return self.page(403,'Недействительный запрос подключения.')
            code=q.get('code',[''])[0]
            if not code or len(code)>2000:return self.page(400,'Доступ не был выдан.')
            with lock:
                if used:return self.page(409,'Подключение уже обработано.')
                used=True
            try:
                ans=call('oauth2.googleapis.com','/token',{'code':code,'redirect_uri':REDIRECT,'client_id':client_id,'client_secret':secret,'code_verifier':verifier,'grant_type':'authorization_code'})
                if ans['scope'].split()!=[SCOPE]:raise RuntimeError('Unexpected scope')
                identity=call('gmail.googleapis.com','/gmail/v1/users/me/profile?fields=emailAddress',auth=ans['access_token'])
                if identity['emailAddress'].casefold()!=EMAIL.casefold():return self.page(403,'Это не тот Gmail-аккаунт. Доступ не сохранён.')
                write_secret(TOKEN,{'account':EMAIL,'scope':SCOPE,'refresh_token':ans['refresh_token']})
                self.page(200,'Gmail подключён только для отправителей и тем. Эту вкладку можно закрыть.')
            except (OSError,ValueError,TypeError,KeyError,RuntimeError,TimeoutError):
                self.page(502,'Не удалось завершить подключение. Токен не сохранён.')
    class Lan(ThreadingHTTPServer):
        def verify_request(self,request,address):
            request.settimeout(4)
            return ipaddress.ip_address(address[0]) in ipaddress.ip_network('__LAN_CIDR__')
    tls=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER);tls.load_cert_chain(cert,tls_key)
    with Lan(('__PI_IP__',8444),Handler) as s:
        s.socket=tls.wrap_socket(s.socket,server_side=True)
        write_secret(code_file,{'url':'https://'+HOST+setup})
        try:s.serve_forever()
        finally:code_file.unlink(missing_ok=True)
if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('--setup',action='store_true')
    for n in ('cert','tls-key','link-file'):ap.add_argument('--'+n,type=Path)
    a=ap.parse_args()
    if not(a.setup and a.cert and a.tls_key and a.link_file):ap.error('Use --setup with certificate and link file')
    start_auth(a.cert,a.tls_key,a.link_file)

