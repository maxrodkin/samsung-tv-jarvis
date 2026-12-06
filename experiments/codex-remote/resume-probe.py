import os,socket,json,websocket
from pathlib import Path
d=Path(__file__).parent
import argparse
parser=argparse.ArgumentParser(description="Send one test reply to an existing, dedicated Codex thread.")
parser.add_argument("--thread-id-file",type=Path,required=True)
tid=parser.parse_args().thread_id_file.read_text().strip()
sock=socket.socket(socket.AF_UNIX)
sock.settimeout(8);sock.connect(str(Path.home()/'.codex/app-server-control/app-server-control.sock'))
w=websocket.create_connection('ws://localhost/',socket=sock,timeout=22)
def send(x):w.send(json.dumps(x,ensure_ascii=False))
def recv():return json.loads(w.recv())
def req(i,m,p):
 send(dict(id=i,method=m,params=p))
 while True:
  q=recv()
  if q.get('id')==i:
   if 'error' in q:raise RuntimeError(m+': '+q['error'].get('message','error')[:200])
   return q['result']
try:
 req(1,'initialize',{'clientInfo':{'name':'jarvis_remote_probe','title':'Jarvis Remote Probe','version':'1.0.0'}})
 send(dict(method='initialized'))
 history=req(2,'thread/read',{'threadId':tid,'includeTurns':True})['thread'].get('turns',[])
 if any(item.get('type')=='agentMessage' and 'Мишка на связи' in item.get('text','') for turn in history for item in turn.get('items',[])):
  print('Already present: Мишка на связи.')
  raise SystemExit(0)
 if any(turn.get('status')=='inProgress' for turn in history):
  print('A turn is already running; no retry started.')
  raise SystemExit(0)
 req(3,'thread/resume',{'threadId':tid,'approvalPolicy':'never','sandbox':'read-only'})
 req(4,'turn/start',{'threadId':tid,'input':[{'type':'text','text':'Проверка Jarvis Remote. Не используй инструменты, не читай файлы. Ответь ровно одной фразой: Мишка на связи.'}]})
 out=''
 for _ in range(100):
  q=recv();m=q.get('method');p=q.get('params') or {}
  if m=='item/agentMessage/delta':out+=p.get('delta','')
  if m=='item/completed':
   item=p.get('item') or {}
   if item.get('type')=='agentMessage' and item.get('text'):out=item['text']
  if m=='turn/completed':
   t=p['turn']
   if t.get('status')=='completed' and 'Мишка на связи' in out:print('Verified test reply: Мишка на связи.')
   else:print('Turn not verified:',t.get('status'),'usage limit' if 'usage limit' in str(t.get('error')).lower() else 'no matching reply')
   break
finally:w.close()
