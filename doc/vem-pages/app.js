'use strict';
const {files,sites,stills}=window.VEM;
const $=id=>document.getElementById(id);
const node=(type,parent,text='')=>{
  const el=document.createElement(type);el.textContent=text;parent.append(el);return el;
};
const videos=[$('proxy'),$('without'),$('with')];
const siteOf=key=>sites.find(s=>s.key===key);
function bindPlayer(container,clips){
  const [play,loopButton]=container.querySelectorAll('button');
  const seekBar=container.querySelector('input'),time=container.querySelector('output');
  let playing=false,loop=true,frame=60,serial=0;
  function stop(){
    serial++;playing=false;
    clips.forEach(v=>v.pause());
    play.textContent='▶ Play';
  }
  function showTime(n){
    frame=Math.max(0,Math.min(119,n));
    seekBar.value=frame;
    time.textContent=(frame/24).toFixed(2)+' / 5 s';
  }
  function seek(n){
    showTime(n);
    for(const v of clips)if(v.readyState>=1)v.currentTime=frame/24;
  }
  async function start(){
    if(frame===119)seek(0);
    const id=++serial;
    playing=true;play.textContent='Loading…';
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
      // Wait for all three streams to reach the selected frame before starting the clock.
      for(const v of clips)v.preload='auto';
      while(clips.some(v=>v.readyState<2||v.seeking)){
        if(id!==serial)return;
        if(clips.some(v=>v.error))throw Error('Media failed');
        await new Promise(resolve=>setTimeout(resolve,30));
      }
      if(id!==serial)return;
      play.textContent='Ⅱ Pause';
      await Promise.all(clips.map(v=>v.play()));
      if(id===serial)requestAnimationFrame(tick);
    }catch(err){
      if(id===serial){stop();time.textContent='Open originals'}
    }
  }
  play.onclick=()=>playing?stop():start();
  seekBar.oninput=()=>{
    stop();seek(Number(seekBar.value));
    clips.forEach(v=>{if(!v.readyState)v.preload='auto'});
  };
  loopButton.onclick=()=>{loop=!loop;loopButton.setAttribute('aria-pressed',loop)};
  clips.forEach(v=>{v.onloadedmetadata=()=>{v.currentTime=frame/24};v.onclick=play.onclick});
  return ()=>{stop();showTime(60)};
}
const resetMain=bindPlayer($('references').querySelector('.controller'),videos);
const notes={
  cologne:'Cologne Cathedral · The photo shows a closer view of the cathedral and station. The proxy pulls back to reveal the Rhine.',
  arc:'Arc de Triomphe · The IGN orthophoto is a single overhead view. Follow the position of the roundabout as the camera moves.',
  sydney:'Sydney Opera House · The photo shows the opposite side of Bennelong Point. It supplies cues for the shell tiles and podium.',
  liege:'B3 Cultural Centre · The façade detail shows exterior finishes from a different angle than the approaching cyclist.',
  brussels:'Atomium · The video-only rerun specifies the timing of the camera pullback and passing car. The oncoming car exits at 4.67 s in the proxy, 4.46 s without a photo and 4.38 s with one.'
};
function choose(site){
  resetMain();
  $('title').textContent=site.label;
  $('details').textContent=[site.place,site.coords,site.motion].join('   /   ');
  $('places').querySelectorAll('button').forEach(b=>b.setAttribute('aria-pressed',b.dataset.key===site.key));
  for(const video of videos){
    const item=files[site.pair[video.id]];video.preload='metadata';
    video.poster=item.poster;video.src=item.url;video.load();
    const link=$('save-'+video.id);link.href=item.url;link.download=site.key+'-'+video.id+'.mp4';
  }
  const image=files[site.pair.photo];
  $('photo').href=image.url;$('photo-img').src=image.url;
  $('photo-img').alt=site.label+' — submitted photo';
  $('note').textContent=notes[site.key];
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
  if(!site.pair)continue;
  const b=node('button',$('places'));b.dataset.key=site.key;b.title=site.label;
  const im=node('img',b);im.alt='';im.src=files[site.pair.with].poster;
  node('b',b,site.key==='arc'?'Arc de Triomphe':site.place.split(',')[0]);
  b.onclick=()=>{choose(site);history.replaceState(null,'','#ref-'+site.key)};
}
function route(){
  if(location.hash==='#credits')$('credits').parentElement.open=true;
  const key=location.hash.slice(5);
  const site=siteOf(key);
  if(location.hash.startsWith('#ref-')&&site?.pair){
    choose(site);$('references').scrollIntoView();
  }else if(key==='luxembourg'||key==='eiffel'){
    $('site').value=key;list();$('archive').scrollIntoView();
  }else if(location.hash==='#video')$('references').scrollIntoView();
}
choose(sites.find(s=>s.pair));
stills.forEach(({key,model,pair})=>{
  const line=node('div',$('stills'));line.className='still-title';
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
    if(f.archived)node('strong',info,'Earlier Cologne render');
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

