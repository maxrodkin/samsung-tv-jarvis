import argparse, base64, hmac, http.client, io, ipaddress, json, os, re, secrets, struct, subprocess, threading, wave
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import time
from urllib.parse import urlsplit
ap=argparse.ArgumentParser()
ap.add_argument('--mock-wav',type=Path)
ap.add_argument('--key-file',type=Path)
ap.add_argument('--fixture-wav',type=Path)
a=ap.parse_args()
host,port=('127.0.0.1',8879) if a.mock_wav else ('__PI_IP__',8771)
expected_host=f'{host}:{port}'
base='http://'+expected_host
token=secrets.token_urlsafe(24)
media_path='/audio/'+secrets.token_urlsafe(24)
gate=threading.Lock()
spent=0
inflight=False
history=[]
session_seconds=2700
activation_deadline=time.monotonic()+600
ends_at=None
clip=None
def clear_session():
    global clip
    with gate:
        history.clear()
        clip=None
if not (a.mock_wav or a.fixture_wav):
    if a.key_file.stat().st_mode & 0o077: raise SystemExit('Unsafe credential file mode')
    entry=a.key_file.read_text().strip()
    if not re.fullmatch(r'OPENAI_API_KEY=sk-[A-Za-z0-9_-]{20,}',entry): raise SystemExit('Invalid credential format')
    api_key=entry.split('=',1)[1]
class AudioProblem(Exception):pass
def normalize(data):
    if not data or len(data)>4_500_000:raise AudioProblem('Аудио отсутствует или слишком велико.')
    try:
        pcm=subprocess.run(['/usr/bin/ffmpeg','-nostdin','-v','error','-protocol_whitelist','pipe','-i','pipe:0','-map','0:a:0','-t','25','-ac','1','-ar','24000','-f','s16le','pipe:1'],input=data,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,timeout=8,check=True).stdout
    except (subprocess.SubprocessError,OSError):
        raise AudioProblem('API вернул аудио, но декодер не смог открыть формат.')
    if not pcm:raise AudioProblem('Декодер вернул пустой звук.')
    out=io.BytesIO()
    with wave.open(out,'wb') as w:
        w.setparams((1,2,24000,0,'NONE','not compressed'))
        w.writeframes(bytes(12000)+pcm+bytes(48000))
    return out.getvalue()
def messages(q,prior):
    return [{'role':'system','content':'Тебя зовут Джарвис. Отвечай на языке вопроса естественно и коротко, используй предыдущие реплики разговора. Не выдавай себя за участника других чатов. Не повторяй начало ответа. Samsung иногда передаёт русскую речь буквами латиницы, например privet, kak dela, ili rasskazhi pro Pragu. Если понятно, что это русский транслитом, восстанови смысл и отвечай по-русски кириллицей. На явно английский вопрос отвечай по-английски. Если распознавание неоднозначно, не додумывай суть: коротко попроси повторить.'},*prior,{'role':'user','content':q}]
def reply_audio(q,prior=()):
    if a.mock_wav or a.fixture_wav:
        data=(a.mock_wav or a.fixture_wav).read_bytes()
        encoded=base64.b64encode(data).decode()
        caption='Тестовая запись'
    else:
        body={'model':'gpt-audio-1.5','modalities':['text','audio'],'audio':{'voice':'alloy','format':'wav'},
              'max_completion_tokens':1024,
              'messages':messages(q,prior)}
        c=http.client.HTTPSConnection('api.openai.com',timeout=35)
        try:
            c.request('POST','/v1/chat/completions',json.dumps(body),{'Content-Type':'application/json','Authorization':'Bearer '+api_key})
            r=c.getresponse()
            if r.status!=200: raise OSError('OpenAI API: HTTP '+str(r.status))
            raw=r.read(6_000_001)
            if len(raw)>6_000_000: raise AudioProblem('Ответ API превысил лимит размера.')
            choice=json.loads(raw)['choices'][0]
            audio=choice.get('message',{}).get('audio')
            if not isinstance(audio,dict) or not audio.get('data'):
                if choice.get('finish_reason')=='length':
                    raise AudioProblem('Ответ API достиг лимита раньше, чем появилось аудио.')
                raise AudioProblem('API ответил, но в ответе не было аудиодорожки.')
            caption=(audio.get('transcript') or '')[:500]
            try: data=base64.b64decode(audio['data'])
            except (ValueError,TypeError):
                raise AudioProblem('API вернул аудиодорожку в неподходящей кодировке.')
        finally: c.close()
    data=normalize(data)
    encoded=base64.b64encode(data).decode()
    with wave.open(io.BytesIO(data),'rb') as w:
        rate=w.getframerate()
        if not 8000<=rate<=48000 or w.getsampwidth()!=2 or w.getnchannels() not in (1,2) or w.getnframes()>rate*45:
            raise ValueError('Unsupported audio')
        env=[]; step=round(rate*.04)
        while chunk:=w.readframes(step):
            n=len(chunk)//2
            samples=struct.unpack('<'+'h'*n,chunk)
            rms=(sum(s*s for s in samples)/n)**.5/32768
            env.append(max(0,min(100,round((rms-.003)*650))))
    return {'wav':encoded,'text':caption,'env':env,'step':step/rate}

def shape(env,step):
    frames=[]; voiced=-10.; accent=-10.
    for i,level in enumerate(env):
        t=i*step
        if level>8:voiced=t
        mode='speak' if t-voiced<.38 else 'think' if t<.7 else 'listen'
        mood='smile' if mode=='speak' else 'calm'
        if mode=='speak' and level>90 and t-accent>2 and t>.4:accent=t
        if mode=='speak' and t-accent<.27:mood='surprise'
        frames.append([mode,mood,level])
    return frames
class Server(ThreadingHTTPServer):
    def verify_request(self,request,address):
        if not a.mock_wav and address[0]!='__TV_IP__':return False
        request.settimeout(8);return True
class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def reply(self,status,data,mime='application/json',hdr=()):
        if not isinstance(data,bytes):data=json.dumps(data,ensure_ascii=False).encode()
        self.send_response(status)
        for k,v in [('Content-Type',mime),('Content-Length',str(len(data))),('Cache-Control','no-store'),('Referrer-Policy','no-referrer'),('Access-Control-Allow-Origin','*'),('X-Content-Type-Options','nosniff'),*hdr]:self.send_header(k,v)
        self.end_headers();self.wfile.write(data)
    def good(self):return self.headers.get('Host')==expected_host
    def do_GET(self):
        if not self.good():return self.reply(403,{})
        global clip
        if self.path=='/control-clip' and a.fixture_wav:
            ans=reply_audio('')
            path='/audio/'+secrets.token_urlsafe(24)
            clip=(path,time.monotonic()+180,base64.b64decode(ans['wav']))
            return self.reply(200,{'audio':base+path,'step':ans['step'],'frames':shape(ans['env'],ans['step'])})
        if self.path=='/status':
            with gate:
                available=time.monotonic()<(ends_at if ends_at is not None else activation_deadline) and not inflight
                next_turn=spent+1
            return self.reply(200,{'available':available,'token':token if available else None,'fixture':bool(a.fixture_wav),'turn':next_turn,'durationMinutes':45})
        current=clip
        if current is None or self.path!=current[0]:return self.reply(404,{})
        _,expiry,audio=current
        if time.monotonic()>=expiry:return self.reply(410,{})
        length=len(audio);start,end=0,length-1
        headers=[('Accept-Ranges','bytes')]
        req=self.headers.get('Range')
        if not req:return self.reply(200,audio,'audio/wav',headers)
        m=re.fullmatch(r'bytes=([0-9]{0,16})-([0-9]{0,16})',req)
        if not m or not any(m.groups()):return self.reply(416,b'','audio/wav',headers+[('Content-Range',f'bytes */{length}')])
        first,last=m.groups()
        if first:
            start=int(first);end=min(end,int(last)) if last else end
        else:start=max(0,length-int(last))
        if start>end:return self.reply(416,b'','audio/wav',headers+[('Content-Range',f'bytes */{length}')])
        self.reply(206,audio[start:end+1],'audio/wav',headers+[('Content-Range',f'bytes {start}-{end}/{length}')])
    def do_POST(self):
        global spent,inflight,clip,ends_at
        if not self.good():return self.reply(403,{})
        if self.path=='/playback':
            try:
                n=int(self.headers.get('Content-Length',0))
                if not 1<=n<=100:raise ValueError()
                d=json.loads(self.rfile.read(n))
                if d.get('event') not in ('play','playing','waiting','seeking','seeked','ended','error','ok-ignored','rewind') or type(d.get('ms')) is not int or not 0<=d['ms']<=30000:raise ValueError()
            except (ValueError,TypeError,AttributeError,OSError):return self.reply(400,{})
            print('Playback:',json.dumps({'event':d['event'],'ms':d['ms']}),flush=True)
            return self.reply(200,{})
        if self.path!='/answer':return self.reply(403,{})
        try:
            n=int(self.headers.get('Content-Length',0))
            if self.headers.get_content_type()!='text/plain' or not 1<=n<=4096:raise ValueError()
            d=json.loads(self.rfile.read(n))
            q=d['q']
            if d.get('confirm') is not True or not isinstance(q,str) or not 1<=len(q.strip())<=160:raise ValueError()
            received=d.get('token')
            if not isinstance(received,str) or not hmac.compare_digest(received.encode(),token.encode()):return self.reply(403,{})
        except (ValueError,TypeError,KeyError,OSError):return self.reply(400,{})
        with gate:
            now=time.monotonic()
            if now>=(ends_at if ends_at is not None else activation_deadline):
                return self.reply(409,{'error':'Время пробного сеанса истекло.'})
            if inflight or type(d.get('turn')) is not int or d['turn']!=spent+1:return self.reply(409,{'error':'Запрос уже в работе или его подтверждение устарело.'})
            if ends_at is None:
                ends_at=now+session_seconds
                cleanup=threading.Timer(session_seconds,clear_session)
                cleanup.daemon=True
                cleanup.start()
            spent+=1
            inflight=True
            prior=list(history[-24:])
        try:
            ans=reply_audio(q.strip(),prior)
            wav=base64.b64decode(ans['wav'])
            path='/audio/'+secrets.token_urlsafe(24)
            with gate:
                if time.monotonic()>=ends_at:return self.reply(409,{'error':'Время пробного сеанса истекло.'})
                clip=(path,min(time.monotonic()+180,ends_at),wav)
                history.append({'role':'user','content':q.strip()})
                if ans['text']:history.append({'role':'assistant','content':ans['text'][:320]})
                del history[:-24]
            self.reply(200,{'audio':base+path,'step':ans['step'],'frames':shape(ans['env'],ans['step'])})
        except AudioProblem as e:return self.reply(502,{'error':str(e)+' Без повтора.'})
        except OSError as e:
            msg=str(e)
            if not re.fullmatch(r'OpenAI API: HTTP \d{3}',msg):msg='Не удалось связаться с API.'
            return self.reply(502,{'error':msg+' Без повтора.'})
        except (ValueError,KeyError,IndexError,TypeError,wave.Error,EOFError):
            return self.reply(502,{'error':'Не удалось обработать звук. Без повтора.'})
        finally:
            with gate:inflight=False

with Server((host,port),Handler) as server:server.serve_forever()

