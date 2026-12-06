'use strict';
const el=id=>document.getElementById(id), speaker=el('speaker');
let active=null;
function syncPin(){
 const fragment=location.hash.slice(1);
 if(/^[A-Za-z0-9_-]{16}$/.test(fragment)){
  sessionStorage.setItem('jarvis-full-test-pin',fragment);
  history.replaceState(null,'',location.pathname);
 }
 const pin=sessionStorage.getItem('jarvis-full-test-pin');
 if(pin)el('key').value=pin;
 if(!active)el('live').disabled=false;
}
syncPin();
window.addEventListener('hashchange',syncPin);

async function post(a,path,data){
 const controller=new AbortController(), timeout=setTimeout(()=>controller.abort(),path==='/call'?16500:2500);
 try{
  const r=await fetch(path,{method:'POST',headers:{Authorization:'Bearer '+a.key,'Content-Type':'application/json'},body:JSON.stringify(data),signal:controller.signal});
  const response=await r.json();
  if(!r.ok)throw Error(response.error||path+' · '+r.status);
  return response;
 }finally{clearTimeout(timeout)}
}
function current(a){if(a.closed)throw Error('Сеанс завершён')}
async function keepScreenAwake(a){
 try{
  if(!navigator.wakeLock)return;
  const lock=await navigator.wakeLock.request('screen');
  if(a.closed){await lock.release();return}
  a.wakeLock=lock;
 }catch{}
}
async function stop(a,message){
 if(!a||a.closed)return;
 a.closed=true;if(a.wakeLock)a.wakeLock.release().catch(()=>{});clearTimeout(a.timer);clearTimeout(a.limit);a.abort.abort();
 if(a.mic)a.mic.getTracks().forEach(t=>t.stop());
 if(a.pc)a.pc.close();
 if(a.buffer){a.buffer.onended=null;try{a.buffer.stop()}catch(e){}}
 speaker.pause();speaker.srcObject=null;
 if(a.ctx)a.ctx.close().catch(()=>{});
 el('level').value=0;el('status').textContent=message;
 try{await a.pending}catch(e){}
 try{if(a.session)await post(a,'/end',{session:a.session})}catch(e){}
 active=null;el('live').disabled=true;el('stop').disabled=true;
}
// Incoming response track and local recording both enter this same playback/analysis path.
async function output(a,stream){
 current(a);
 a.input=a.ctx.createMediaStreamSource(stream);
 a.analyser=a.ctx.createAnalyser();a.analyser.fftSize=1024;
 a.input.connect(a.analyser);
 a.silent=a.ctx.createGain(); a.silent.gain.value=0;
 a.analyser.connect(a.silent); a.silent.connect(a.ctx.destination);
 speaker.srcObject=stream;await speaker.play();current(a);
 el('status').textContent=a.live?'Разговор · до трёх минут':'Идёт запись';
}
function expression(a,level,now){
 if(a.userTalking)return {mode:'listen',mood:'calm',open:0};
 if(level>8){
  if(now-(a.lastVoice??-10000)>370){
   a.startVoice=now;
   a.accentUntil=0;
  }
  a.lastVoice=now;
  if(level>90 && now-(a.startVoice??now)>220 && now-(a.lastAccent??-10000)>3500){
    a.lastAccent=now;a.accentUntil=now+310;
  }
 }
 if(now-(a.lastVoice??-10000)<430)return {mode:'speak',mood:now<(a.accentUntil??0)?'surprise':'smile',open:level};
 if(a.thinking)return {mode:'think',mood:'calm',open:0};
 return {mode:'listen',mood:'calm',open:0};
}
function onConversationEvent(a,type){
 if(type==='input_audio_buffer.speech_started'){
  a.userTalking=true;a.thinking=false;a.lastVoice=-10000;a.accentUntil=0;
 }else if(type==='input_audio_buffer.speech_stopped'){
  a.userTalking=false;a.thinking=true;
 }else if(type==='response.created'){
  a.thinking=true;
 }else if(type==='response.done'){
  a.thinking=false;
 }
}
async function pump(a){
 if(a.closed)return;
 let sum=0;
 if(a.analyser){a.analyser.getFloatTimeDomainData(a.samples);for(const v of a.samples)sum+=v*v}
 const level=Math.min(100,Math.round(600*Math.max(0,Math.sqrt(sum/a.samples.length)-.004)));
 el('level').value=level;
 const e=expression(a,level,performance.now());
 try{a.pending=post(a,'/frame',{session:a.session,seq:++a.seq,open:e.open,mode:e.mode,mood:e.mood});await a.pending;
 if(!a.closed)a.timer=setTimeout(()=>pump(a),35)}catch(e){stop(a,e.message)}
}
async function start(live){
 if(active)return;
 if(!el('key').value.trim() || (live&&!el('consent').checked)){el('status').textContent='Проверьте ключ и разрешение';return}
 const a={live,key:el('key').value.trim(),seq:0,samples:new Float32Array(1024),abort:new AbortController()};
 active=a;el('live').disabled=true;el('stop').disabled=false;
 el('status').textContent='Подключение…';
 try{
  keepScreenAwake(a);
  a.limit=setTimeout(()=>stop(a,'Время теста истекло'),157000);
  a.ctx=new (window.AudioContext||window.webkitAudioContext)();
  // Unlock the native phone player from the tap before asynchronous I/O.
  a.bus=a.ctx.createMediaStreamDestination();
  speaker.srcObject=a.bus.stream;
  await Promise.all([speaker.play(),a.ctx.resume()]);current(a);
  a.pending=post(a,'/begin',{consent:true}).then(r=>a.session=r.session);
  await a.pending;current(a);pump(a);
  const mic=await navigator.mediaDevices.getUserMedia({audio:true});
  if(a.closed){mic.getTracks().forEach(t=>t.stop());return}
  a.mic=mic;a.pc=new RTCPeerConnection();
  a.pc.ontrack=e=>output(a,new MediaStream([e.track])).catch(err=>stop(a,err.message));
  a.pc.onconnectionstatechange=()=>{if(['disconnected','failed','closed'].includes(a.pc.connectionState))stop(a,'Связь прервана')};
  a.pc.addTrack(mic.getAudioTracks()[0],mic);
  const events=a.pc.createDataChannel('oai-events');
  events.onmessage=e=>{try{const type=JSON.parse(e.data).type;if(type==='error')stop(a,'Ошибка голосовой сессии');else onConversationEvent(a,type)}catch(err){stop(a,'Ошибка протокола')}};
  const offer=await a.pc.createOffer();await a.pc.setLocalDescription(offer);current(a);
  const answer=await post(a,'/call',{session:a.session,sdp:a.pc.localDescription.sdp});current(a);
  await a.pc.setRemoteDescription({type:'answer',sdp:answer.sdp});
 }catch(e){stop(a,e.message)}
}
window.addEventListener('pagehide',()=>stop(active,'Страница закрыта. Микрофон выключен.'));
el('key').addEventListener('input',()=>{if(!active)el('live').disabled=false;});
el('live').onclick=()=>start(true);
el('stop').onclick=()=>stop(active,'Остановлено кнопкой «Стоп».');
document.addEventListener('visibilitychange',()=>{if(document.hidden)stop(active,'Страница ушла в фон или экран погас. Микрофон выключен.')});
