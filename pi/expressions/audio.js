(function(){
 var ctx, active=null;
 var note=el('audioState');
 function controls(busy){
  ['play','apply','demo','file','key'].forEach(function(id){el(id).disabled=busy});
  el('stop').disabled=!busy;
 }
 async function post(path,data,key){
  var controller=new AbortController(), timer=setTimeout(function(){controller.abort()},1200);
  try{
   var r=await fetch(path,{method:'POST',headers:{'Content-Type':'application/json',Authorization:'Bearer '+key},
     body:JSON.stringify(data),signal:controller.signal});
   if(!r.ok)throw Error(r.status===403?'Проверьте ключ команд':r.status===409?'Сеанс занят или истёк':'Ошибка моста');
   return await r.json();
  }finally{clearTimeout(timer)}
 }
 async function finish(a,message){
  if(a.closed)return;
  a.closed=true;clearTimeout(a.timer);
  if(a.src){a.src.onended=null;try{a.src.stop()}catch(e){}a.src.disconnect();a.analyser.disconnect()}
  note.textContent=message;
  // Finish after an outstanding begin/frame, without queuing more frames.
  try{await a.pending;if(a.session)await post('/end',{session:a.session},a.key)}catch(e){}
  if(active===a){active=null;controls(false)}
 }
 async function play(){
  if(active)return;
  var key=el('key').value.trim();
  if(!key){note.textContent='Введите ключ команд';return}
  var a={key:key,seq:0};active=a;controls(true);run++;note.textContent='Подготовка записи…';
  try{
   ctx=ctx||new (window.AudioContext||window.webkitAudioContext)();
   await ctx.resume();
   var file=el('file').files[0];
   if(file && file.size>16*1024*1024)throw Error('Выберите файл до 16 МБ');
   var raw=file?await file.arrayBuffer():await (await fetch('/demo.wav')).arrayBuffer();
   var buffer=await ctx.decodeAudioData(raw);
   if(a.closed)return;
   a.pending=post('/begin',{},key).then(function(r){a.session=r.session});
   await a.pending;
   if(a.closed)return;
   a.src=ctx.createBufferSource();a.src.buffer=buffer;
   a.analyser=ctx.createAnalyser();a.analyser.fftSize=1024;
   a.src.connect(a.analyser);a.analyser.connect(ctx.destination);
   var samples=new Float32Array(a.analyser.fftSize);
   a.src.onended=function(){finish(a,'Запись закончилась')};
   a.src.start();note.textContent='Идёт аудиотест';
   async function tick(){
    if(a.closed)return;
    a.analyser.getFloatTimeDomainData(samples);
    var sum=0;for(var i=0;i<samples.length;i++)sum+=samples[i]*samples[i];
    var rms=Math.sqrt(sum/samples.length);
    var level=Math.min(100,Math.round(600*Math.max(0,rms-.004)));
    try{
     a.pending=post('/frame',{session:a.session,seq:++a.seq,open:level},key);
     await a.pending;
     if(!a.closed)a.timer=setTimeout(tick,35);
    }catch(e){finish(a,e.message)}
   }
   tick();
  }catch(e){finish(a,e.message)}
 }
 el('play').onclick=play;
 el('stop').onclick=function(){if(active)finish(active,'Остановлено')};
 document.addEventListener('visibilitychange',function(){if(document.hidden && active)finish(active,'Остановлено')});
})();
