'use strict';
// The recording days of a project as month sheets. Pointing at a day lists its recordings, a click opens the first one.
const months='Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec'.split(' ');
function calendar(tracks){
  const card=element('div',undefined,'calendar'),sheets=element('div',undefined,'sheets'),panel=element('div',undefined,'day');
  const pad=n=>String(n).padStart(2,'0'),now=new Date(),today=now.getFullYear()+'-'+pad(now.getMonth()+1)+'-'+pad(now.getDate());
  const days=new Map();  // tracks come sorted by date, those without one first
  for(const t of tracks){const d=t.date.slice(0,10);days.set(d,[...(days.get(d)||[]),t])}
  const total=list=>list.reduce((sum,t)=>sum+t.seconds,0);
  const title=d=>d?day(d):'Undated',count=n=>n+(n===1?' recording':' recordings');
  const last=tracks.at(-1).date.slice(0,10);
  let shown,timer;

  function show(d,mark=true){
    clearTimeout(timer);
    const list=days.get(d);
    if(d!==shown){
      shown=d;
      const head=element('h3',title(d));
      if(d===last)head.append(element('small','Latest'));
      const takes=element('div',undefined,'day-list');
      for(const t of list){
        const take=element('button'),row=current.rows[t.row],kind=t.kind==='Other'?'':t.kind;
        take.title=t.name;
        take.append(element('span',t.date.slice(11,16)),element('span',[kind,t.code].filter(Boolean).join(' · ')||t.name),element('span',fmt(t.seconds)));
        take.onclick=()=>openEpisode(row,t,take);
        takes.append(take);
      }
      const weekday=d&&new Date(d+'T12:00:00').toLocaleDateString('en-GB',{weekday:'short'});
      panel.replaceChildren(head,element('p',[weekday,count(list.length),fmt(total(list))].filter(Boolean).join(' · ')),takes);
    }
    for(const dot of sheets.querySelectorAll('button'))dot.classList.toggle('shown',dot.dataset.day===d);
    const rows=new Set(list.map(t=>t.row));
    listed.forEach((row,i)=>row.classList.toggle('dim',mark&&!rows.has(i)));
  }
  const clear=()=>{clearTimeout(timer);for(const row of listed)row.classList.remove('dim')};

  function dot(d){
    const list=days.get(d),many=list.length>1,cell=element('button',undefined,'cell'),circle=element('span',many?list.length:'','mark');
    // The area grows with the length and is full at six hours. A number needs 16 px.
    circle.style.width=circle.style.height=Math.round(Math.max(many?16:8,Math.min(22,8+14*Math.sqrt(total(list)/21600))))+'px';
    cell.dataset.day=d;
    cell.setAttribute('aria-label',['Open '+title(d),count(list.length),fmt(total(list))].join(' · '));
    cell.append(circle);
    cell.onclick=()=>{show(d);openEpisode(current.rows[list[0].row],list[0],cell)};
    cell.onfocus=()=>show(d);
    // A short wait, so the way to the list on the right does not pick every day it crosses.
    cell.onmouseenter=()=>{clearTimeout(timer);timer=setTimeout(()=>show(d),90)};
    cell.onmouseleave=()=>clearTimeout(timer);
    return cell;
  }
  function sheet(name,year){
    const box=element('div',undefined,'sheet'),head=element('h3',name+(year?' ':''));
    if(year)head.append(element('span',year));
    box.append(head);sheets.append(box);
    return box;
  }
  function month(index){
    const year=Math.floor(index/12),m=index%12,grid=element('div',undefined,'grid');
    for(const letter of 'MTWTFSS')grid.append(element('small',letter,'cell'));
    const length=new Date(year,m+1,0).getDate();
    for(let i=1;i<=length;i++){
      const d=year+'-'+pad(m+1)+'-'+pad(i);
      const cell=days.has(d)?dot(d):element('span',undefined,'cell empty'+(d>today?' later':''));
      if(d===today){cell.classList.add('today');cell.title='Today'}
      if(i===1)cell.style.gridColumn=(new Date(year,m,1).getDay()+6)%7+1;
      grid.append(cell);
    }
    sheet(months[m],year).append(grid);
  }
  function gap(quiet){
    const years=quiet>36,n=years?Math.round(quiet/12):quiet,strokes=element('div',undefined,'strokes');
    for(let i=0;i<Math.min(n,36);i++)strokes.append(element('i'));
    const box=sheet(n+(years?' quiet years':' quiet months'));
    box.classList.add('pause');box.append(strokes);
  }

  if(days.has('')){
    const grid=element('div',undefined,'grid');
    grid.append(dot(''));
    const box=sheet('Undated');
    box.classList.add('undated');box.append(grid);
  }
  const used=[...new Set([...days.keys(),today].filter(Boolean).map(d=>d.slice(0,4)*12+ +d.slice(5,7)-1))].sort((a,b)=>a-b);
  used.forEach((index,i)=>{
    const before=i?used[i-1]+1:index;
    if(index-before>2)gap(index-before);
    else for(let empty=before;empty<index;empty++)month(empty);
    month(index);
  });

  const key=element('div',undefined,'keys');
  const mark=(text,...signs)=>{const item=element('span');item.append(...signs,text);key.append(item)};
  mark('Recordings, larger is longer',element('i',undefined,'mark small'),element('i',undefined,'mark'));
  mark('Several in one day',element('i','3','mark'));
  mark('Today',element('i',undefined,'ring'));

  sheets.tabIndex=0;
  sheets.setAttribute('role','region');
  sheets.setAttribute('aria-label','Recording calendar. Scroll sideways to browse.');
  sheets.onkeydown=e=>{
    const step=e.key==='ArrowRight'?1:e.key==='ArrowLeft'?-1:0;
    if(!step||!episode.hidden)return;
    e.preventDefault();
    if(e.target===sheets)return sheets.scrollBy({left:step*198,behavior:'instant'});
    const dots=[...sheets.querySelectorAll('button')];
    dots[dots.indexOf(e.target)+step]?.focus();
  };
  card.onmouseleave=clear;
  card.addEventListener('focusout',e=>{if(!card.contains(e.relatedTarget))clear()});
  card.append(sheets,panel,key);
  show(last,false);
  // Once the card is on the page. Coming months fill the free space, otherwise it opens at today, or at the latest recording when both do not fit.
  card.settle=left=>{
    for(let index=used.at(-1)+1;sheets.scrollWidth<=sheets.clientWidth;index++){
      month(index);
      if(sheets.scrollWidth>sheets.clientWidth){sheets.lastChild.remove();break}
    }
    sheets.scrollLeft=left??sheets.scrollWidth;
    if(left!==undefined)return;
    const x=[...sheets.querySelectorAll('button')].at(-1).getBoundingClientRect().left-sheets.getBoundingClientRect().left;
    if(x<0)sheets.scrollLeft+=x-sheets.clientWidth/2;
  };
  return card;
}
