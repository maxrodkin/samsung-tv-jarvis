/* Playback and local-only mic diagnostics for Tizen 6. */
var media=document.getElementById('voice'), manifest=null, loading=false, audioDemo=false;
var micArmed=false, micStream=null, micContext=null, micGeneration=0;
function loadManifest(){
 if(loading || manifest)return;loading=true;
 var req=new XMLHttpRequest();
 req.open('GET','http://__PI_IP__:8770/tv-demo.json',true);req.timeout=4000;
 req.onloadend=function(){
   loading=false;
   try{
    var m=JSON.parse(req.responseText);
    if(req.status===200 && m.audio==='http://__PI_IP__:8766/demo.wav' && Array.isArray(m.frames) && m.frames.length>20 && m.frames.length<10000 && m.step===.025)manifest=m;
   }catch(e){}
 };
 req.send();
}
function haltAudio(){
 if(audioDemo){audioDemo=false;media.pause();media.currentTime=0;}
}
function faceFrame(m,second){
 var i=Math.min(m.frames.length-1,Math.max(0,Math.floor(second/m.step)));
 return m.frames[i];
}
function drawAudio(){
 if(!audioDemo)return;
 if(replyManifest&&manifest===replyManifest){
  var current=media.currentTime;
  if(priorAudioTime-current>.18)notePlayback('rewind');
  priorAudioTime=current;
 }
 var frame=faceFrame(manifest,media.currentTime);
 if(frame){
  face(frame[0],frame[1]);
  var height=Math.round(38*frame[2]/100);
  el('mouth').setAttribute('d','M435 350 Q480 '+(350-height)+' 525 350 Q480 '+(350+height)+' 435 350Z');
 }
 requestAnimationFrame(drawAudio);
}
function tryAudio(){
 closeMic();micArmed=false;
 if(manifest&&manifest.audio!=='http://__PI_IP__:8766/demo.wav'){haltAudio();manifest=demoManifest;media.src='http://__PI_IP__:8766/demo.wav';}
 if(audioDemo){haltAudio();reset();status('Аудиотест остановлен');return}
 if(!manifest){loadManifest();status('Нет партитуры с «Мишки» · попробуй ↑ ещё раз');return}
 lan=false;reset();
 audioDemo=true;media.currentTime=0;
 status('Тест: звук из ТВ + мимика');
 var p=media.play();
 if(p && p.catch)p.catch(function(e){
  haltAudio();reset();status('Аудио: '+(e.name||'ошибка воспроизведения'));
 });
 requestAnimationFrame(drawAudio);
}
media.addEventListener('ended',function(){
 var spoken=replyManifest&&manifest===replyManifest;
 if(spoken){
  notePlayback('ended');audioDemo=false;reset();
  replyManifest=null;releaseReplyAudio();status('Ответ завершён · OK новый вопрос');
 }else{
  haltAudio();reset();status('Тест звука завершён · ↑ повтор');
 }
});
media.addEventListener('error',function(){if(audioDemo){haltAudio();reset();status('Аудио: ошибка '+((media.error||{}).code||'?'))}});
function closeMic(){
 micGeneration++;
 if(micStream){micStream.getTracks().forEach(function(t){t.stop()});micStream=null}
 if(micContext){micContext.close().catch(function(){});micContext=null}
}
function reportMic(d){
 try {
  var req=new XMLHttpRequest();
  req.open('POST','http://__PI_IP__:8770/mic-check',true);
  req.setRequestHeader('Content-Type','text/plain');
  req.send(JSON.stringify(d));
 }catch(e){}
}
function describeMic(){
 haltAudio();lan=false;reset();
 var api=window.webapis && window.webapis.microphone;
 var md=navigator.mediaDevices;
 var gum=md && typeof md.getUserMedia==='function';
 micArmed=!!gum;
 var current=++micGeneration;
 var samsung=null, standard=null, remoteHint=false, label='', reported=false;
 function result(){
   if(current!==micGeneration)return;
   status('Samsung: '+(samsung===null?'…':samsung)+' · Веб: '+(standard===null?'…':standard)+(label?' · '+label:'')+' · '+(gum?'OK: проба 5 с':'захват недоступен'));
   if(samsung!==null && standard!==null && !reported){
    reported=true;reportMic({samsung:samsung,web:standard,remoteHint:remoteHint,capture:!!gum});
   }
 }
 status('Ищу микрофоны…');
 var timeout=setTimeout(function(){
  if(samsung===null)samsung=-1;if(standard===null)standard=-1;result();
 },2200);
 if(!md || typeof md.enumerateDevices!=='function')standard=-1;
 else md.enumerateDevices().then(function(devices){
   var inputs=devices.filter(function(d){return d.kind==='audioinput'});
   standard=inputs.length;
   remoteHint=remoteHint||inputs.some(function(d){return /remote|smart control|пульт/i.test(d.label||'')});
   result();
 }).catch(function(){standard=-1;result()});
 if(!api || typeof api.getMicrophones!=='function')samsung=-1;
 else try{
  api.getMicrophones(function(devices){
   var list=Array.prototype.map.call(devices||[],function(d){try{return String(d.getName()).slice(0,32)}catch(e){return 'без имени'}});
   samsung=list.length;label=list.slice(0,2).join(', ');
   remoteHint=remoteHint||list.some(function(name){return /remote|smart control|пульт/i.test(name)});
   result();
  },function(){samsung=-1;result()});
 }catch(e){samsung=-1}
 result();
}
function tryMic(){
 if(!micArmed)return;
 micArmed=false;closeMic();
 var gen=micGeneration, now=Date.now();
 status('Проверяю вход 5 с · звук не передаётся');
 navigator.mediaDevices.getUserMedia({audio:true,video:false}).then(function(stream){
  if(gen!==micGeneration){stream.getTracks().forEach(function(t){t.stop()});return}
  micStream=stream;now=Date.now();
  var AC=window.AudioContext||window.webkitAudioContext;
  if(!AC){closeMic();status('Микрофон открыт, измеритель не поддержан');return}
  micContext=new AC();
  var source=micContext.createMediaStreamSource(stream), analyser=micContext.createAnalyser();
  var silence=micContext.createGain();silence.gain.value=0;
  source.connect(analyser);analyser.connect(silence);silence.connect(micContext.destination);
  var a=new Uint8Array(analyser.fftSize), peak=0;
  function tick(){
   if(gen!==micGeneration)return;
   analyser.getByteTimeDomainData(a);
   for(var i=0;i<a.length;i++)peak=Math.max(peak,Math.abs(a[i]-128));
   if(Date.now()-now>=5000){reportMic({peak:peak});closeMic();status('Микрофон: пик '+peak+' из 128 · запись выключена');return}
   status('Говори рядом с пультом · пик '+peak+' · 5 с локально');
   requestAnimationFrame(tick);
  }
  tick();
 }).catch(function(e){if(gen===micGeneration){reportMic({error:e.name||'UnknownError'});closeMic();status('Микрофон: '+(e.name||'нет доступа')+' · не записываю')}});
}
loadManifest();


var dictPanel=el('dict-panel'), dictInput=el('dict-text');
window.dictationActive=false;
function openDictation(){
 haltAudio();closeMic();micArmed=false;lan=false;reset();
 dictInput.value='';dictPanel.hidden=false;window.dictationActive=true;
 status('Диктовка: удерживай 🎙, скажи фразу и отпусти.');
 dictInput.focus();
}
function doneDictation(action){
 if(!window.dictationActive)return;
 window.dictationActive=false;
 var value=action==='cancel'?'':dictInput.value.trim();
 dictPanel.hidden=true;dictInput.blur();dictInput.value='';
 if(!value){status('Текст не отправлен · OK говорить');return}
 if(isMailCommand(value)){stageMail(value);if(action==='done')readMail();return}
 cacheReadyQuestion(value);
 if(action==='done')confirmQuestion('done');
}
document.addEventListener('keydown',function(e){
 if(!window.dictationActive)return;
 if(e.keyCode===65376){e.preventDefault();e.stopImmediatePropagation();doneDictation('done')}
 else if(e.keyCode===65385||e.keyCode===10009){e.preventDefault();e.stopImmediatePropagation();doneDictation('cancel')}
},true);
dictInput.addEventListener('blur',function(){setTimeout(function(){if(window.dictationActive && document.activeElement!==dictInput)doneDictation('preview')},280)});
/* Confirm one paid question on the TV, after Samsung IME has returned text. */
var answerBase='http://__PI_IP__:8771', questionReady=null, replyManifest=null, answering=false, demoManifest=null;
var audioURL=null,lastOK=0,playbackStarted=false,fixture=false,remaining=3;
var priorAudioTime=0, approvedToken=null, pendingToken=null;
function notePlayback(event){
 if(!replyManifest||manifest!==replyManifest||replyManifest.gmail)return;
 var t=Math.max(0,Math.round((media.currentTime||0)*1000));
 try{tvRequest('POST','/playback',{event:event,ms:t},function(){})}catch(e){}
}
['play','playing','waiting','seeking','seeked','error'].forEach(function(event){
 media.addEventListener(event,function(){notePlayback(event)});
});

function acceptOK(now){if(now-lastOK<450)return false;lastOK=now;return true}
function tvRequest(method,path,body,cb){
 var x=new XMLHttpRequest();
 x.open(method,answerBase+path,true);
 x.timeout=method==='POST'?47000:2500;
 if(body)x.setRequestHeader('Content-Type','text/plain; charset=utf-8');
 x.onloadend=function(){
  var response=null;try{response=JSON.parse(x.responseText)}catch(e){}
  cb(x.status,response);
 };
 x.send(body?JSON.stringify(body):null);
}
function cancelReadyAnswer(){
 if(!answering){questionReady=null;pendingToken=null;replyManifest=null;mailPending=null;releaseReplyAudio();}
}
function confirmQuestion(trigger){
 if(answering)return true;
 if(mailPending){if(trigger==='ok')readMail();return true;}
 if(replyManifest){
  if(!audioDemo)playReply();else notePlayback('ok-ignored');
  return true;
 }
 if(!questionReady)return false;
 var question=questionReady;
 questionReady=null;answering=true;
 status('Джарвис думает…');
 face('think','calm');
 tvRequest('GET','/status',null,function(code,auth){
  if(code===200&&auth&&Number.isInteger(auth.remaining))remaining=auth.remaining;
  if(code!==200||!auth||!auth.token){
   answering=false;reset();status(code===200?'Нет доступных запросов':'Шлюз с «Мишки» недоступен');
   return;
  }
  fixture=!!auth.fixture;
  if(!fixture&&approvedToken!==auth.token){
   if(trigger==='ok'&&pendingToken===auth.token){
    approvedToken=auth.token;pendingToken=null;
   }else{
    pendingToken=auth.token;questionReady=question;answering=false;reset();
    status('Вопрос: '+question+' · OK: начать сеанс 45 мин. Каждый вопрос платный.');
    return;
   }
  }
  tvRequest('POST','/answer',{confirm:true,token:auth.token,q:question,turn:auth.turn},function(code,result){
   answering=false;
   if(code!==200||!result||!Array.isArray(result.frames)||!result.frames.length||result.frames.length>10000||!Number.isFinite(result.step)||result.step<=0||!/^http:\/\/__PI_IP_REGEX__:8771\/audio\/[A-Za-z0-9_-]+$/.test(result.audio)){
    reset();status(result&&result.error?String(result.error).slice(0,100):'Голос не получен · запрос не повторяю');
    return;
   }
   answering=true;
   status('Готовлю аудио…');
   if(Number.isInteger(result.remaining))remaining=result.remaining;
   loadReplyAudio(result);
   playReply();
  });
 });
 return true;
}
function releaseReplyAudio(){
 audioURL=null;playbackStarted=false;
}
function loadReplyAudio(result){
 releaseReplyAudio();
 replyManifest=result;
 audioURL=result.audio;
 media.preload='auto';
 media.src=audioURL;
 media.load();
 answering=false;
 status('Ответ готов · OK: воспроизвести на ТВ');
 face('listen','calm');
}
function playReply(){
 if(!replyManifest||!audioURL||playbackStarted||audioDemo)return;
 playbackStarted=true;priorAudioTime=0;
 if(manifest&&manifest.audio==='http://__PI_IP__:8766/demo.wav')demoManifest=manifest;
 manifest=replyManifest;
 closeMic();micArmed=false;lan=false;reset();
 audioDemo=true;
 if(media.ended)media.currentTime=0;
 status('Джарвис отвечает с телевизора');
 var playback=media.play();
 if(playback && playback.catch)playback.catch(function(e){
  haltAudio();playbackStarted=false;reset();status('Аудио: '+(e.name||'ошибка воспроизведения')+' · OK повторить воспроизведение');
 });
 requestAnimationFrame(drawAudio);
}
function cacheReadyQuestion(value){
 questionReady=value.slice(0,160);
 status('Вопрос: '+questionReady+' · OK: отправить');
}


var controlManifest=null;
function refreshControl(){
 tvRequest('GET','/control-clip',null,function(code,m){
  if(code===200&&m&&Array.isArray(m.frames)&&typeof m.audio==='string'&&m.audio.indexOf(answerBase+'/audio/')===0)controlManifest=m;
 });
}
function testControlClip(){
 if(!fixture)return false;
 if(audioDemo)return true;
 if(!controlManifest){refreshControl();status('Готовлю проверку звука · потом ↑');return true}
 haltAudio();loadReplyAudio(controlManifest);playReply();
 return true;
}
tvRequest('GET','/status',null,function(code,data){if(code===200&&data){fixture=!!data.fixture;if(Number.isInteger(data.remaining))remaining=data.remaining;if(fixture)refreshControl();}});

var mailPending=null;
var mailBase='https://__TLS_HOST__:8444', mailPair='__MAIL_PAIR__';
function translitMail(text){
 var x=text.toLowerCase().replace(/[^a-z ]/g,' ').replace(/\s+/g,' ').trim();
 return /\b(?:pocht[auoyei]|pochtoo|potchtu|potchtoo|p[oau]ch[t]a|pis(?:ma|em|mo))\b/.test(x) &&
 /\b(?:pr[oa]v[eai]r(?:i|it|te)?|prochit[aeiy](?:i|y)?|pokaz(?:hi|i)|nazovi|nov(?:ye|ie)|neprochitann(?:ye|ie|ih)|zagolovki)\b/.test(x);
}
function isMailCommand(text){
 var x=text.toLowerCase();
 if(/^(?:почта|pochta|p[oau]chta|g\s*mail)[.!?\s]*$/.test(x.trim()))return true;
 var en=/\b(?:g\s*mail|e[\s-]*mails?|inbox|mail)\b/.test(x);
 var req=/\b(?:read|check|show|list|tell|new|unread|header|headers|sender|subject|any|what|do i have)\b/.test(x);
 var ru=/почт|письм|писем|гмейл|джимейл|входящ/.test(x)&&/прочита|прочти|провер|новы|непрочитан|заголов|покаж|прочест|отправител|тем[уыа]|есть ли/.test(x);
 return (en&&req)||ru||translitMail(x);
}
function stageMail(text){
 questionReady=null;pendingToken=null;
 mailPending={language:(/[А-Яа-яЁё]/.test(text)||translitMail(text)||/^p[oau]chta[.!?\s]*$/i.test(text.trim()))?'ru':'en'};
 status('Gmail · OK: озвучить отправителей и темы · ← отменить');
}
function readMail(){
 if(!mailPending || answering)return;
 var entry=mailPending;mailPending=null;answering=true;
 status('Читаю только отправителей и темы Gmail…');
 face('think','calm');
 var x=new XMLHttpRequest();
 x.open('POST',mailBase+'/mail-read',true);x.timeout=45000;
 x.setRequestHeader('Content-Type','text/plain; charset=utf-8');
 x.onloadend=function(){
  var reply=null;try{reply=JSON.parse(x.responseText)}catch(e){}
  answering=false;
  if(x.status!==200||!reply||typeof reply.audio!=='string'||reply.audio.indexOf(mailBase+'/mail/audio/')!==0||!Array.isArray(reply.frames)){
   reset();status(reply&&reply.error?String(reply.error).slice(0,100):'Нет защищённой связи с Gmail · проверь DNS телевизора');
   return;
  }
  loadReplyAudio(reply);playReply();
 };
 x.send(JSON.stringify({intent:'unread_headers',confirm:true,key:mailPair,language:entry.language}));
}
try{
 var mailHealth=new XMLHttpRequest();
 mailHealth.open('GET',mailBase+'/mail-status',true);
 mailHealth.timeout=3500;
 mailHealth.send();
}catch(e){}

function readMailInRussian(){if(answering||audioDemo)return;stageMail('Почта');readMail();}
