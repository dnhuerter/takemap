'use strict';
// The first screen: one card per module. The chosen card grows into the project menu, the others slide away.
// A new module is a card in index.html, an entry here and its colour in shelf.css.
const modules={
  audiomap:{title:['Your audio.','Sorted.'],line:'Show me your files. I’ll take it from here.',
    docs:'Where are your documents?',audio:'Where are your audio files?',helper:'All in one place? Just pick one folder.',action:'Create project'},
  papercut:{title:['Your script.','Out loud.'],line:'Show me your script. I’ll find the voices.',
    docs:'Where is your script?',audio:'Where are your recordings?',helper:'No script yet? Start with a blank page.',action:'New script'},
  redline:{title:['Your notes.','In one place.'],line:'Client notes, all versions. No note left behind.',
    docs:'Where are your client notes?',audio:'Where are your versions?',helper:'Everything in one folder? Just pick that one.',action:'New project'}
};
const shelf=byId('shelf'),photo=byId('photo');
let sliding=false;
const cardOf=name=>shelf.querySelector('[data-module='+name+']');
function showModule(name){
  const m=modules[name];
  start.dataset.module=name;
  byId('startHome').textContent=name;
  start.querySelectorAll('.intro h1>span>span').forEach((line,i)=>{line.textContent=m.title[i]});
  start.querySelector('.intro p').textContent=m.line;
  for(const id of ['docs','audio'])byId(id).firstElementChild.firstChild.data=m[id];
  byId('helper').textContent=m.helper;
  byId('scan').firstChild.data=m.action+' ';
  showStart();
  photo.querySelector('.art').replaceChildren(cardOf(name).querySelector('img').cloneNode());
}
// Forwards the card takes the place of the menu's picture, backwards it returns to the row.
async function slideCard(name,back){
  if(sliding)return;
  sliding=true;
  const card=cardOf(name),cards=[...shelf.children];
  shelf.hidden=start.hidden=false;
  if(!reduce.matches){
    const place=node=>{const {left,top,width,height}=node.getBoundingClientRect();return {left:left+'px',top:top+'px',width:width+'px',height:height+'px'}};
    const steps=[card,photo].map(place);
    steps[0].borderRadius=getComputedStyle(card).borderRadius;steps[1].borderRadius='0px';
    const picture=node=>{const img=node.querySelector('.art img');return {height:img.offsetHeight/node.offsetHeight*100+'%',objectPosition:getComputedStyle(img).objectPosition}};
    const pictures=[card,photo].map(picture);
    const timing={duration:420,easing:'cubic-bezier(.6,0,.12,1)',fill:'both',direction:back?'reverse':'normal'};
    shelf.classList.add('sliding');start.classList.toggle('entering',!back);start.classList.toggle('waiting',back);
    card.classList.add('chosen');
    const moves=cards.map(c=>c===card?c.animate(steps,timing):
      c.animate([{transform:'none'},{transform:'translateX('+(cards.indexOf(c)<cards.indexOf(card)?-105:105)+'vw)'}],timing));
    moves.push(card.querySelector('.art img').animate(pictures,timing));
    await Promise.allSettled(moves.map(m=>m.finished));
    for(const m of moves)m.cancel();
    card.classList.remove('chosen');shelf.classList.remove('sliding');start.classList.remove('entering','waiting');
  }
  sliding=false;
  // A scan or a project can have taken over in the meantime.
  if(!board.hidden){shelf.hidden=start.hidden=true;return}
  shelf.hidden=!back;start.hidden=back;
  if(back)card.focus({preventScroll:true});
  else focusStart();
}
for(const card of shelf.children)card.onclick=()=>{
  if(sliding)return;
  showModule(card.dataset.module);
  setAdding(false);
  slideCard(card.dataset.module,false);
};
byId('startHome').onclick=()=>{if(checking.hidden)slideCard(start.dataset.module,true)};
// Projects, scans and results belong to this app: they never wait behind the cards.
function leaveShelf(){
  if(start.dataset.module!=='audiomap')showModule('audiomap');
  if(shelf.hidden||sliding)return;
  shelf.hidden=true;
  start.hidden=!board.hidden;
}
// The other modules only share the menu so far. Papercut opens as its own app, redline does not exist yet.
start.addEventListener('click',e=>{
  const button=e.target.closest('button'),name=start.dataset.module;
  if(name==='audiomap'||!button||button.id==='startHome')return;
  e.stopPropagation();
  if(name==='papercut')send('papercut');
  else notice('redline is not ready yet.',4000);
},true);
