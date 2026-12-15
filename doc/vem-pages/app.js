'use strict';
const {files,sites,stills}=window.VEM;
const $=id=>document.getElementById(id);
const node=(type,parent,text='')=>{
  const el=document.createElement(type);el.textContent=text;parent.append(el);return el;
};
const videos=[$('proxy'),$('result')];
const siteOf=key=>sites.find(s=>s.key===key);
let current,run,playing=false,loop=true,frame=60,serial=0;
function stop(){
  playing=false;
  videos.forEach(v=>v.pause());
  $('play').textContent='▶ Play';
}
function showTime(n){
  frame=Math.max(0,Math.min(119,n));
  $('seek').value=frame;
  $('time').textContent=(frame/24).toFixed(2)+' / 5 s';
}
function seek(n){
  showTime(n);
  for(const v of videos)if(v.readyState>=1)v.currentTime=frame/24;
}
function tick(){
  if(!playing)return;
  const [a,b]=videos;
  if(a.ended||a.currentTime>=4.99){
    if(!loop){stop();seek(119);return}
    seek(0);start();return;
  }
  if(!b.seeking && b.readyState>=2 && Math.abs(a.currentTime-b.currentTime)>.085)b.currentTime=a.currentTime;
  showTime(Math.floor(a.currentTime*24));
  requestAnimationFrame(tick);
}
async function start(){
  const id=serial;
  if(frame===119)seek(0);
  playing=true;$('play').textContent='Ⅱ Pause';
  try{
    await Promise.all(videos.map(v=>v.play()));
    if(id===serial&&playing)requestAnimationFrame(tick);
  }catch(err){
    if(id===serial && playing){stop();$('note').textContent='Playback unavailable. Open either original file to inspect the clip.'}
  }
}
$('play').onclick=()=>playing?stop():start();
$('seek').oninput=()=>{stop();seek(Number($('seek').value))};
$('loop').onclick=()=>{loop=!loop;$('loop').setAttribute('aria-pressed',loop)};
videos.forEach(v=>{v.onloadedmetadata=()=>{if(!playing)v.currentTime=frame/24};v.onclick=$('play').onclick});
function choose(site,index=0){
  serial++;stop();current=site;run=index;
  const version=site.versions[index];
  $('title').textContent=site.label;
  $('details').textContent=[site.place,site.coords,site.motion].join('   /   ');
  $('places').querySelectorAll('button').forEach(b=>b.setAttribute('aria-pressed',b.dataset.key===site.key));
  $('runs').replaceChildren();
  if(site.versions.length>1)site.versions.forEach((v,i)=>{
    const b=node('button',$('runs'),v.label);b.setAttribute('aria-pressed',index===i);b.onclick=()=>choose(site,i);
  });
  showTime(60);
  version.pair.forEach((id,i)=>{
    const item=files[id],v=videos[i];v.poster=item.poster;v.src=item.url;v.load();
    $('a'+i).href=item.url;$('a'+i).download=site.key+'-'+version.label+'-'+item.name;
  });
  const notes={
    cologne:'Corrected pullback · Both spires and the supporting towers are visible. The original H3 input and output are paired here. The early incomplete still is retained only in the archive.',
    liege:'Street view · Follow the cyclist approaching the B3 Cultural Centre. A facade photograph guided the materials.',
    brussels:'Street view · Follow the blue car toward the Atomium. Notice the difference in vehicle size near the end.',
    luxembourg:'Street view · A passenger walks along the platform as a train approaches on the left.',
    sydney:'Aerial view · Both runs use the proxy without an external photograph. Run B expands harbour coverage.',
    arc:'Aerial view · Run A uses the proxy alone. Run B adds an IGN orthophoto for surface appearance.',
    eiffel:'Aerial view · Compare the position of the Seine. Run B includes a historical photograph for materials.'
  };
  $('note').textContent=notes[site.key];
}
sites.forEach(site=>{
  const b=node('button',$('places'));b.dataset.key=site.key;b.title=site.label;
  const im=node('img',b);im.alt='';im.src=files[site.versions[0].pair[1]].poster;
  node('b',b,site.key==='arc'?'Arc de Triomphe':site.key==='eiffel'?'Eiffel Tower':site.place.split(',')[0]);
  b.onclick=()=>choose(site);
  node('option',$('site'),site.label).value=site.key;
});
choose(sites[0]);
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
const sources=[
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

