'use strict';
const {files,sites,stills}=window.VEM;
const $=id=>document.getElementById(id);
const node=(type,parent,text='')=>{
  const el=document.createElement(type);el.textContent=text;parent.append(el);return el;
};
const videos=[$('proxy'),$('without'),$('with')];
const orbitVideo=$('proxy_with_video');
const siteOf=key=>sites.find(s=>s.key===key);
// All three panels are cut from one decoded frame, including when seeking.
const stream=$('annotation-stream'), panels=document.querySelectorAll('.panels canvas');
const picker=$('label-site'), secondary=$('label-seek');
for(const site of sites)if(site.labels)node('option',picker,site.label).value=site.key;
function drawLabels(source){
  panels.forEach((el,i)=>el.getContext('2d').drawImage(source,i*640,0,640,360,0,0,640,360));
}
function paint(){
  if(stream.readyState>=2&&!stream.seeking)drawLabels(stream);
}
stream.addEventListener('seeked',paint);
stream.addEventListener('loadeddata',paint);
if(stream.requestVideoFrameCallback){
  const update=()=>{paint();stream.requestVideoFrameCallback(update)};
  stream.requestVideoFrameCallback(update);
}else stream.addEventListener('timeupdate',paint);
function showLabels(site){
  const data=site.labels,air=data.kind==='aerial';
  picker.value=site.key;
  const poster=new Image();
  panels.forEach(el=>el.getContext('2d').clearRect(0,0,640,360));
  poster.onload=()=>{if(picker.value===site.key&&stream.readyState<2)drawLabels(poster)};
  poster.src=data.jpg;
  stream.src=data.mp4;
  stream.load();
  $('label-middle').textContent=air?'Semantic classes':'Projected 2D boxes';
  $('label-last').textContent=air?'Camera-axis depth':'Actor tracks · north up';
  const legend=$('legend'),links=$('label-files');
  legend.replaceChildren();links.replaceChildren();
  function file(title,url){
    const a=node('a',links,title+' ↓');a.href=url;a.download='';
  }
  $('label-rgb').textContent=air?'Label render · RGB':'Proxy RGB';
  if(air){
    for(const [name,hex] of Object.entries(data.classes)){
      const item=node('span',legend);
      node('i',item).style.background='#'+hex;
      item.append(name);
    }
    const depth=node('span',legend,data.limits[0]+' m');
    node('i',depth).className='ramp';
    depth.append(data.limits[1]+' m');
    $('label-info').textContent='120 poses at 24 Hz. The renderer replays each camera pose with OSM class colors. The original depth files store 0.1 m per unit, with 65535 for missing values (black). The preview uses a fixed scale for this route.';
    if(site.key==='sydney')$('label-info').textContent+=' This pass restores the Opera House podium and fills ground gaps. The H3 inputs above predate the geometry correction.';
    if(site.key==='eiffel')$('label-info').textContent+=' This pass fills the ground beneath the tower. It follows the orbit used for the photo run.';
    file('Label render · RGB',files[data.rgb].url);
    file('Semantic masks · MKV',files[data.semantic].url);
    file('16-bit depth · MKV',files[data.depth].url);
    file('Camera poses & class key · JSON',data.json);
  }else{
    $('label-info').textContent='60 states at 12 Hz, each shown twice at 24 Hz. Colors link boxes to tracks. Dots mark the current position, solid lines show past motion and dashes show future motion. Boxes are clipped to the frame without testing occlusion.'+(site.key==='liege'?' Each rider and bicycle share one track and have separate boxes.':'');
    file('2D & 3D boxes, tracks and poses · JSON',data.json);
  }
  file('Synchronized preview · MP4',data.mp4);
  const link=node('a',links,site.orbit?'Orbit videos ↑':'Video pair ↑');link.href='#ref-'+site.key;
}
picker.onchange=()=>{choose(siteOf(picker.value));history.replaceState(null,'','#labels-'+picker.value)};
$('label-play').onclick=()=>$('play').click();
panels.forEach(el=>el.onclick=$('label-play').onclick);
secondary.oninput=()=>{$('seek').value=secondary.value;$('seek').oninput()};
function stepLabel(n){secondary.value=Number(secondary.value)+n;secondary.oninput()}
$('label-prev').onclick=()=>stepLabel(-1);
$('label-next').onclick=()=>stepLabel(1);
function bindPlayer(container,allClips){
  let clips=allClips;
  const [play,loopButton]=container.querySelectorAll('button');
  const seekBar=container.querySelector('input'),time=container.querySelector('output');
  let playing=false,loop=true,frame=60,serial=0;
  function status(text){play.textContent=text;$('label-play').textContent=text}
  function stop(){
    serial++;playing=false;
    clips.forEach(v=>v.pause());
    status('▶ Play');
  }
  function showTime(n){
    frame=Math.max(0,Math.min(119,n));
    seekBar.value=frame;secondary.value=frame;
    $('label-time').textContent=(frame/24).toFixed(2)+' s · '+frame+'/119';
    $('label-prev').disabled=frame===0;
    $('label-next').disabled=frame===119;
    time.textContent=(frame/24).toFixed(2)+' / 5 s';
  }
  function seek(n){
    showTime(n);
    for(const v of clips)if(v.readyState>=1)v.currentTime=frame/24;
  }
  async function start(){
    if(frame===119)seek(0);
    const id=++serial;
    playing=true;status('Loading…');
    function tick(){
      if(id!==serial)return;
      const [a,...followers]=clips;
      if(a.ended||a.currentTime>=4.99){
        if(!loop){stop();seek(119);return}
        seek(0);start();return;
      }
      for(const b of followers)if(!b.seeking && b.readyState>=2 && Math.abs(a.currentTime-b.currentTime)>.055)b.currentTime=a.currentTime;
      showTime(Math.floor(a.currentTime*24));
      requestAnimationFrame(tick);
    }
    try{
      // Wait for all streams to reach the selected frame before starting the clock.
      for(const v of clips)v.preload='auto';
      while(clips.some(v=>v.readyState<2||v.seeking)){
        if(id!==serial)return;
        if(clips.some(v=>v.error))throw Error('Media failed');
        await new Promise(resolve=>setTimeout(resolve,30));
      }
      if(id!==serial)return;
      status('Ⅱ Pause');
      await Promise.all(clips.map(v=>v.play()));
      if(id===serial)requestAnimationFrame(tick);
    }catch(err){
      if(id===serial){stop();time.textContent='Open originals'}
    }
  }
  play.onclick=()=>{
    if(!playing){start();return}
    stop();
    // Snap all decoders to the frame shown on both sliders after playback.
    seek(frame);
  };
  seekBar.oninput=()=>{
    stop();seek(Number(seekBar.value));
    clips.forEach(v=>{if(!v.readyState)v.preload='auto'});
  };
  loopButton.onclick=()=>{loop=!loop;loopButton.setAttribute('aria-pressed',loop)};
  allClips.forEach(v=>{v.onloadedmetadata=()=>{v.currentTime=frame/24};v.onclick=play.onclick});
  return orbit=>{stop();clips=allClips.filter(v=>v!==orbitVideo||orbit);showTime(60)};
}
const resetMain=bindPlayer($('references').querySelector('.controller'),[...videos,stream,orbitVideo]);
const notes={
  eiffel:'Eiffel Tower · These archived runs use different versions of the proxy. Compare the Seine in each input with its output above. The photo-guided video changes the river’s orientation during the orbit.',
  cologne:'Cologne Cathedral · The photo shows a closer view of the cathedral and station. The proxy pulls back to reveal the Rhine.',
  arc:'Arc de Triomphe · The IGN orthophoto is a single overhead view. Follow the position of the roundabout as the camera moves.',
  sydney:'Sydney Opera House · The photo shows the opposite side of Bennelong Point. It supplies cues for the shell tiles and podium.',
  liege:'B3 Cultural Centre · The façade detail shows exterior finishes from a different angle than the approaching cyclist.',
  brussels:'Atomium · The video-only rerun specifies the timing of the camera pullback and passing car. The oncoming car exits at 4.67 s in the proxy, 4.46 s without a photo and 4.38 s with one.'
};
function choose(site){
  const orbit=Boolean(site.orbit), inputs=site.orbit||site.pair;
  resetMain(orbit);showLabels(site);
  $('orbit-figure').hidden=!orbit;
  $('references').querySelector('.inputs').classList.toggle('orbit',orbit);
  $('title').textContent=site.label;
  $('comparison-type').textContent=orbit?'Different proxy renders · MiniMax H3':'Same camera path · MiniMax H3';
  $('details').textContent=[site.place,site.coords,site.motion,orbit?'Illustrative orbit':site.labels.kind==='aerial'?'Paper · aerial':'Gallery extra · street'].join('   /   ');
  if(!orbit&&orbitVideo.hasAttribute('src')){
    orbitVideo.removeAttribute('src');orbitVideo.removeAttribute('poster');orbitVideo.load();
  }
  $('places').querySelectorAll('button').forEach(b=>b.setAttribute('aria-pressed',b.dataset.key===site.key));
  for(const video of (orbit?[...videos,orbitVideo]:videos)){
    const item=files[inputs[video===orbitVideo?'proxy_with':video.id]];video.preload='metadata';
    video.poster=item.poster;video.src=item.url;video.load();
    const link=$('save-'+video.id);link.href=item.url;link.download=site.key+'-'+video.id+'.mp4';
  }
  const image=files[inputs.photo];
  $('photo').href=image.url;$('photo-img').src=image.url;
  $('photo-img').alt=site.label+' — submitted photo';
  $('note').textContent=notes[site.key];
  if(orbit){
    $('score-without').textContent='';$('score-with').textContent='';
    $('scores').textContent='Illustrative only. Different inputs prevent a matched comparison, so these clips are excluded from the paper scores.';
    $('proxy-label').textContent='Without photo';
    $('encodings').hidden=true;
    $('proxy_with').removeAttribute('href');
    return;
  }
  for(const role of ['without','with']){
    $('score-'+role).textContent='CPS '+site.scores[role].toFixed(2);
  }
  $('scores').textContent='Adjusted CPS × 100 · Without photo '+site.scores.without.toFixed(2)+' · With photo '+site.scores.with.toFixed(2)+'. Higher values indicate closer contour agreement.';
  const separate=site.pair.proxy_with!==undefined;
  $('proxy-label').textContent=separate?'Without photo':'Both runs';
  $('encodings').hidden=!separate;
  if(separate){
    $('proxy_with').href=files[site.pair.proxy_with].url;
    $('proxy_with').download=site.key+'-with-photo-proxy.mp4';
  }else $('proxy_with').removeAttribute('href');
}
for(const site of sites){
  node('option',$('site'),site.label).value=site.key;
  if(!site.labels)continue;
  const b=node('button',$('places'));b.dataset.key=site.key;b.title=site.label;
  const im=node('img',b);im.alt='';im.src=files[(site.orbit||site.pair).with].poster;
  node('b',b,site.key==='arc'||site.key==='eiffel'?site.label:site.place.split(',')[0]);
  b.onclick=()=>{choose(site);history.replaceState(null,'','#ref-'+site.key)};
}
function route(){
  if(location.hash==='#credits')$('credits').parentElement.open=true;
  if(location.hash==='#labels'||location.hash.startsWith('#labels-')){
    const site=siteOf(location.hash.slice(8));
    if(site?.labels&&picker.value!==site.key)choose(site);
    $('labels').scrollIntoView();return;
  }
  const key=location.hash.slice(5);
  const site=siteOf(key);
  if(location.hash.startsWith('#ref-')&&site?.labels){
    if(picker.value!==site.key)choose(site);$('references').scrollIntoView();
  }else if(key==='luxembourg'){
    $('site').value=key;list();$('archive').scrollIntoView();
  }else if(location.hash==='#video')$('references').scrollIntoView();
}
choose(sites.find(s=>s.pair));
stills.forEach(({key,model,pair})=>{
  const line=node('div',$('stills'));line.className='still-title';
  if(key==='sydney')line.id='still-sydney';
  node('h3',line,siteOf(key).label);node('small',line,siteOf(key).place);
  const section=node('div',$('stills'));section.className='still';
  pair.forEach((id,i)=>{
    const a=node('a',section);a.href=files[id].url;a.target='_blank';a.rel='noopener';
    const fig=node('figure',a),img=node('img',fig);img.loading='lazy';img.src=a.href;
    const caption=i?model+' · Generated':'Earth Proxy · Input';
    img.alt=siteOf(key).label+' — '+caption;node('figcaption',fig,caption);
  });
});
let page=0;
function list(){
  const query=$('search').value.toLowerCase().trim();
  const matches=files.filter(f=>(!$('site').value||$('site').value===f.site)&&(!$('type').value||$('type').value===f.kind)
    &&(f.path+' '+(siteOf(f.site)?.label||'')).toLowerCase().includes(query));
  const last=Math.max(0,Math.ceil(matches.length/12)-1);
  page=Math.min(page,last);$('files').replaceChildren();
  $('count').textContent=matches.length+' / '+files.length+' files';
  for(const f of matches.slice(page*12,page*12+12)){
    const row=node('div',$('files'));row.className='file';
    const info=node('div',row),a=node('a',info,f.name);
    a.href=f.url;a.target='_blank';a.rel='noopener';
    if(f.archived)node('strong',info,f.site==='sydney'?'Earlier Sydney render · superseded':'Earlier Cologne render');
    node('small',info,f.path.slice(0,-f.name.length));
    node('output',row,(f.size/1e6).toFixed(2)+' MB');
    const save=node('a',row,'Download ↓');save.download=f.name;save.href=f.url;
  }
  if(!matches.length)node('p',$('files'),'No matching files. Try another location or search term.');
  $('page').textContent=(page+1)+' / '+(last+1);$('prev').disabled=!page;$('next').disabled=page===last;
}
for(const id of ['type','site','search'])$(id).oninput=()=>{page=0;list()};
$('prev').onclick=()=>{page--;list();$('archive').scrollIntoView()};
$('next').onclick=()=>{page++;list();$('archive').scrollIntoView()};
list();
window.addEventListener('hashchange',route);route();
const sources=[
  ['Cologne Cathedral','© Raimond Spekking / CC BY-SA 4.0 (via Wikimedia Commons) · resized','Kölner_Dom,_Domplatte_-_Luftaufnahme-0256.jpg'],
  ['Paris orthophotos','IGN France','https://geoservices.ign.fr/'],
  ['Eiffel Tower','NateBW · CC BY-SA 2.0','Aerial_photograph_of_Eiffel_Tower_and_Front_de_Seine,_Paris_2005.jpg'],
  ['Sydney Opera House','Dietmar Rabich · CC BY-SA 4.0','Sydney_(AU),_Opera_House_--_2019_--_2896.jpg'],
  ['Sydney Harbour Bridge','Globalroamer · CC BY-SA 3.0','Aerial_view_of_Sydney_Harbour_Bridge.jpg'],
  ['Liège','Xofc · CC0','Liege_B3_parvis_20240806.jpg'],
  ['B3 facade','Prix de l’architecture et de l’urbanisme de Liège','https://www.pau-liege.be/projet/32'],
  ['Atomium','Rkieferbaum · CC BY-SA 4.0','Atomium,_Brussels,_Belgium_(street_view)_-_20071013.jpg'],
  ['Platform','Zinneke · CC BY-SA 3.0','Luxembourg_City_train_station_platform_12_and_13_2022-12_---1.jpg'],
  ['Train','Willem_90 · CC0','CFL_Class_2200_2203_Luxembourg_Gare.JPG']
];
for(const [subject,credit,url] of sources){
  const p=node('p',$('credits'),subject+' — '),a=node('a',p,credit);
  a.href=url.startsWith('https:')?url:'https://commons.wikimedia.org/wiki/File:'+url;
  const match=credit.match(/SA ([0-9.]+)/);
  if(match)node('a',p,' · License').href='https://creativecommons.org/licenses/by-sa/'+match[1]+'/';
}
node('p',$('credits'),'Reference photographs include resized and cropped copies. Source licenses apply to the respective files.');


// All event panels use a single decoded frame. Display samples repeat each source state twice.
function stationPlayer({program,labels}){
  const train=program.traffic.find(a=>a.mode==='train');
  const video=$('event-stream'),seek=$('event-seek'),play=$('event-play');
  const panels=document.querySelectorAll('.event-panels canvas');
  $('event-data').href=labels.json;
  $('event-video').href=labels.mp4;
  const fps=12,last=Number(seek.max);
  function show(i){
    i=Math.max(0,Math.min(last,i));
    const p=i/last,t=i/fps;
    const speed=train.speed_mps+(train.end_speed_mps-train.speed_mps)*p;
    const keys=program.camera_keyframes;
    const b=keys.findIndex((k,j)=>j>0&&p<=k.progress);
    const start=keys[b-1],end=keys[b];
    const u=(p-start.progress)/(end.progress-start.progress);
    const h=start.follow_camera_m[1]+(end.follow_camera_m[1]-start.follow_camera_m[1])*u*u*(3-2*u);
    $('train-speed').textContent=speed.toFixed(2)+' m/s';
    $('train-distance').textContent=(t*(train.speed_mps+speed)/2).toFixed(2)+' m';
    $('walker-distance').textContent=(t*program.speed_mps).toFixed(2)+' m';
    $('camera-elevation').textContent=h.toFixed(2)+' m';
    $('event-time').textContent=t.toFixed(2)+' s';
    seek.value=i;
  }
  function paint(source){
    panels.forEach((c,j)=>c.getContext('2d').drawImage(source,j*640,0,640,360,0,0,640,360));
  }
  function draw(time){
    if(video.readyState<2||video.seeking)return;
    paint(video);
    show(Math.floor(time*fps+0.0001));
  }
  function jump(i){
    video.pause();show(i);
    video.currentTime=(i+.1)/fps;
  }
  const poster=new Image();
  poster.onload=()=>{if(video.readyState<2&&Number(seek.value)===30)paint(poster)};
  poster.src=labels.jpg;
  video.onloadedmetadata=()=>jump(Number(seek.value));
  video.onseeked=()=>draw(video.currentTime);
  video.onplay=()=>{play.textContent='Ⅱ Pause'};
  video.onpause=()=>{play.textContent='▶ Play'};
  video.onended=()=>draw(last/fps);
  if(video.requestVideoFrameCallback){
    const tick=(_,meta)=>{if(!video.paused)draw(meta.mediaTime);video.requestVideoFrameCallback(tick)};
    video.requestVideoFrameCallback(tick);
  }else video.ontimeupdate=()=>draw(video.currentTime);
  play.onclick=async()=>{
    if(!video.paused){video.pause();return}
    if(Number(seek.value)===last)jump(0);
    try{await video.play()}catch{play.textContent='Retry'}
  };
  $('event-stop').onclick=()=>jump(last);
  seek.oninput=()=>jump(Number(seek.value));
  show(30);
  video.src=labels.mp4;
}
stationPlayer(window.VEM.station);
