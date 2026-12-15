'use strict';
const {files,sites,stills}=window.VEM;
const $=id=>document.getElementById(id);
const node=(type,parent,text='')=>{
  const el=document.createElement(type);el.textContent=text;parent.append(el);return el;
};
const videos=[$('proxy'),$('result')];
const siteOf=key=>sites.find(s=>s.key===key);
let activeStop;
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
    if(activeStop && activeStop!==stop)activeStop();
    activeStop=stop;
    if(frame===119)seek(0);
    const id=++serial;
    playing=true;play.textContent='Ⅱ Pause';
    function tick(){
      if(id!==serial)return;
      const [a,b]=clips;
      if(a.ended||a.currentTime>=4.99){
        if(!loop){stop();seek(119);return}
        seek(0);start();return;
      }
      if(!b.seeking && b.readyState>=2 && Math.abs(a.currentTime-b.currentTime)>.085)b.currentTime=a.currentTime;
      showTime(Math.floor(a.currentTime*24));
      requestAnimationFrame(tick);
    }
    try{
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
const resetMain=bindPlayer($('video').querySelector('.controller'),videos);
function condition(version){
  const count=version.photos.length;
  return count ? (count===1?'With photo':'With photos') : 'No photo';
}
function choose(site,index=0){
  resetMain();
  const version=site.versions[index];
  $('title').textContent=site.label;
  $('details').textContent=[site.place,site.coords,site.motion].join('   /   ');
  $('places').querySelectorAll('button').forEach(b=>b.setAttribute('aria-pressed',b.dataset.key===site.key));
  $('runs').replaceChildren();
  if(site.versions.length>1)site.versions.forEach((v,i)=>{
    const b=node('button',$('runs'),v.label+' · '+condition(v));b.setAttribute('aria-pressed',index===i);b.onclick=()=>choose(site,i);
  });
  $('condition').textContent=condition(version);
  const guided=site.versions.some(v=>v.photos.length);
  $('compare').href=guided?'#ref-'+site.key:'#references';
  $('compare').textContent=!guided?'Explore five videos made with reference photos ↓':
    site.key==='luxembourg'?'View the platform and train photos ↓':'Compare H3 with and without photos ↓';
  version.pair.forEach((id,i)=>{
    const item=files[id],v=videos[i];v.poster=item.poster;v.src=item.url;v.load();
    $('a'+i).href=item.url;$('a'+i).download=site.key+'-'+version.label+'-'+item.name;
  });
  const notes={
    cologne:'Corrected pullback · Both spires and the supporting towers are visible. The original H3 input and output are paired here. The early incomplete still is retained only in the archive.',
    liege:'Street view · Follow the cyclist approaching the B3 Cultural Centre. The photo-guided run uses a close view of the façade.',
    brussels:'Street view · Follow the blue car toward the Atomium. The wide run uses a revised proxy. The photo-guided run returned a portrait video.',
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
const observations={
  arc:['IGN orthophoto','Compare the radial avenues and the shape of the central island.'],
  eiffel:['Paris aerial view · 2005','Track the Seine and the angle of the bridge as the camera orbits.'],
  liege:['B3 façade','Compare the window pattern and building materials behind the cyclist.'],
  brussels:['Atomium street view','The photo-guided output is shown in its original portrait format. Check the scale of the spheres relative to the car.'],
  luxembourg:['Station platform','CFL train','No completed H3 run without photos is available. The left clip is the input animation.']
};
function original(parent,item,label){
  const a=node('a',parent,label);
  a.href=item.url;a.target='_blank';a.rel='noopener';
  return a;
}
for(const site of sites){
  const guided=site.versions.find(v=>v.photos.length);
  if(!guided)continue;
  const base=site.versions.find(v=>v.baseline),input=files[guided.pair[0]];
  const section=node('article',$('studies'));section.id='ref-'+site.key;
  node('a',$('ref-links'),site.label).href='#'+section.id;
  const head=node('div',section);head.className='still-title';
  node('h3',head,site.label);node('small',head,site.place+' / '+site.motion);
  const grid=node('div',section);grid.className='study-grid';
  const clips=[base?files[base.pair[1]]:input,files[guided.pair[1]]].map((item,i)=>{
    const fig=node('figure',grid),v=node('video',fig);
    const label=i?'H3 · '+condition(guided):base?'H3 · No photo':'Earth Proxy · Input';
    v.muted=true;v.playsInline=true;v.preload='none';v.poster=item.poster;v.src=item.url;
    v.setAttribute('aria-label',site.label+' — '+label);
    node('figcaption',fig,label);
    const a=node('a',fig,'Original ↓');a.href=item.url;a.download=site.key+'-'+(i?'with-photos':base?'no-photo':'proxy')+'.mp4';
    return v;
  });
  const aside=node('div',grid);aside.className='photos';
  const labels=observations[site.key];
  guided.photos.forEach((id,i)=>{
    const a=original(aside,files[id],''),im=node('img',a);
    im.src=files[id].url;im.loading='lazy';im.alt=labels[i];
    node('span',a,labels[i]+' ↗');
  });
  const controls=$('video').querySelector('.controller').cloneNode(true);
  controls.querySelectorAll('[id]').forEach(el=>el.removeAttribute('id'));
  section.append(controls);
  bindPlayer(controls,clips);
  const note=node('p',section);
  if(base){
    const other=files[base.pair[0]];
    if(other.sha256===input.sha256)original(note,input,'Same proxy video ↗');
    else{
      node('strong',note,'Different proxy files · ');
      original(note,other,'No-photo input ↗');
      note.append(' / ');
      original(note,input,'Photo run input ↗');
    }
    note.append(' · ');
  }
  note.append(labels.at(-1));
}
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

