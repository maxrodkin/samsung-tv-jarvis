
'use strict';
function el(id){return document.getElementById(id)}
function face(m,e){
 document.body.dataset.mode=m;document.body.dataset.mood=e;
 var high=e==='surprise', smile=e==='smile', think=m==='think',listen=m==='listen';
 var eyes=el('eyes').children;
 for(var i=0;i<2;i++)eyes[i].setAttribute('ry',high?43:smile?20:listen?35:think&&i===0?17:27);
 el('iris').setAttribute('transform',think?'translate(18 -8)':listen?'translate(0 -4)':'translate(0 0)');
 el('brows').setAttribute('d',think?'M322 200 Q370 170 425 189 M535 180 Q585 150 635 170':'M322 182 Q370 157 426 176 M534 176 Q590 157 638 182');
 el('brows').setAttribute('transform','translate(0 '+(high?-28:listen?-10:0)+')');
 el('mouth').setAttribute('d',high?'M456 350a24 30 0 1 0 48 0a24 30 0 1 0 -48 0':smile?'M408 335 Q480 408 552 335 Q480 369 408 335Z':m==='speak'?'M434 345 Q480 329 526 345 Q480 399 434 345Z':'M435 350 L525 350');
}
var lan=false, timer, expiry, generation=0, failedPolls=0;
function reset(){
 generation++;failedPolls=0;clearTimeout(timer);clearTimeout(expiry);face('idle','calm');
}
function status(text){el('status').textContent=text}
function demo(){
 lan=false;reset();
 var steps=[['listen','calm','Слушаю'],['think','surprise','Думаю'],['speak','smile','Говорю']];
 function step(i){
  if(i===steps.length){face('idle','calm');status('Автономно · готов');return}
  face(steps[i][0],steps[i][1]);status('Тест · '+steps[i][2]);
  timer=setTimeout(function(){step(i+1)},1100);
 }
 step(0);
}
function poll(){
 var stamp=generation,start=performance.now(),x=new XMLHttpRequest();
 x.open('GET','http://__PI_IP__:8766/state',true);x.timeout=900;
 x.onloadend=function(){
  if(stamp!==generation)return;
  var s;try{s=JSON.parse(x.responseText)}catch(e){}
  var ok=x.status===200 && s && typeof s.left==='number' && typeof s.epoch==='string';
  if(!ok){
   failedPolls++;
   if(failedPolls===2){
    clearTimeout(expiry);
    face('offline','calm');
    status('LAN · нет связи');
   }
   timer=setTimeout(poll,700);
   return;
  }
  failedPolls=0;
  var left=s.left-(performance.now()-start);
  clearTimeout(expiry);
  if(left>0){face(s.mode,s.mood);
   if(typeof s.open==='number'){
    var height=Math.round(38*s.open/100);
    el('mouth').setAttribute('d','M435 350 Q480 '+(350-height)+' 525 350 Q480 '+(350+height)+' 435 350Z');
   }
   expiry=setTimeout(function(){face('idle','calm')},left)}
  else face('idle','calm');
  status('LAN · подключено');
  timer=setTimeout(poll,45);
 };
 x.send();
}
function selectMode(network){
 reset();lan=network;status(lan?'LAN · подключение…':'Автономно · готов');
 if(lan&&!document.hidden)poll();
}
document.addEventListener('keydown',function(e){
 if(e.repeat)return;
 if(window.dictationActive)return;
 switch(e.keyCode){
 case 38:if(!testControlClip()){cancelReadyAnswer();tryAudio();}break;
 case 40:closeMic();readMailInRussian();break;
 case 13:if(!acceptOK(Date.now()))break;if(micArmed){tryMic();break}if(confirmQuestion('ok'))break;openDictation();break;
 case 39:cancelReadyAnswer();haltAudio();closeMic();micArmed=false;selectMode(true);break;
 case 37:cancelReadyAnswer();haltAudio();closeMic();micArmed=false;selectMode(false);break;
 case 10009:if(audioDemo||micStream){haltAudio();closeMic();reset();status('Остановлено');}
  else if(lan)selectMode(false);else if(window.tizen)tizen.application.getCurrentApplication().exit();break;
 default:return;
 }
 e.preventDefault();
});
document.addEventListener('visibilitychange',function(){if(document.hidden){haltAudio();closeMic()}selectMode(lan)});
selectMode(false);
