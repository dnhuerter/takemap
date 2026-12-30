const {chromium}=require('playwright'),path=require('path'), {pathToFileURL}=require('url'),assert=require('assert');
(async()=>{
const browser=await chromium.launch({executablePath:process.env.CHROME||'/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',headless:true,args:['--disable-gpu','--disable-background-networking']});
try {
const page=await browser.newPage({viewport:{width:1200,height:780},offline:true});
const errors=[];page.on('pageerror',e=>{errors.push(e.message);console.log(e.stack)});
page.setDefaultTimeout(2500);await page.clock.setFixedTime(new Date('2026-12-01T12:00:00'));await page.goto(pathToFileURL(path.resolve('web/index.html')).href);
await page.evaluate(()=>document.fonts.ready);
const measure=async(mode='dated')=>page.evaluate(mode=>{
 const timeline=Array.from({length:1000},(_,i)=>({name:'Take '+(i+1)+'.wav',date:mode==='dated'?new Date(Date.UTC(2026,0,1+Math.floor(i/3))).toISOString().slice(0,10):mode==='day'?'2026-03-01':'',kind:'Studio',row:i,seconds:60+i%500}));
 const rows=timeline.map((t,i)=>({...t,name:'Recording '+(i+1),code:'',status:'Audio only',files:[t.name],count:1}));
 const t=performance.now();
 window.accept('data',{title:'Field notes',tracks:1000,docs:7,stamp:'01 Dec 2026',indexed:true,unknown:0,types:[],rows,timeline});
 const layout=Math.round(performance.now()-t),sheets=document.querySelector('.sheets');
 return {days:sheets?.querySelectorAll('button').length||0,months:sheets?.querySelectorAll('.sheet').length||0,scrolled:sheets?.scrollLeft||0,width:document.documentElement.scrollWidth,layout};
},mode);
const stats=await measure();
console.log(stats);
await page.waitForTimeout(330);
await page.screenshot({path:'checks/large.png'});
assert(stats.width<=1200&&stats.scrolled>0);
assert.deepEqual([stats.days,stats.months],[334,12]);
const dots=page.locator('.sheets button'),heading=page.locator('.calendar .day h3');
assert.equal(await heading.textContent(),'30 Nov 2026Latest');
const latest=dots.last();
await page.locator('.sheets').focus();await page.keyboard.press('ArrowLeft');
assert(await page.locator('.sheets').evaluate(s=>s.scrollLeft)<stats.scrolled);
await latest.click();
assert.equal(await page.locator('#episodeTitle').textContent(),'Recording 1000');
for(let i=0;i<15;i++)await page.keyboard.press('ArrowLeft');
assert.equal(await page.locator('#episodeTitle').textContent(),'Recording 985');
await page.keyboard.press('Escape');
await page.locator('.episode-row').nth(335).click();
assert.equal(await page.locator('#heads [aria-current] b').textContent(),'Take 336.wav');
await page.keyboard.press('Escape');
// 1000 recordings on one day: the list scrolls, a click on the day opens the first.
const one=await measure('day');
assert.equal(one.days,1);
assert.equal(await page.locator('.pause h3').textContent(),'8 quiet months');
assert.equal(await page.locator('.day-list button').count(),1000);
await dots.first().click();
assert.equal(await page.locator('#episodeTitle').textContent(),'Recording 1');
await page.keyboard.press('Escape');
await measure('undated');
assert(await page.locator('#plot').isHidden());
// Some recordings without a date, some from a camera whose clock was never set.
await page.evaluate(()=>{
 const rows=['Old clock','No clock','Harbour'].map(name=>({name,code:'',status:'Audio only',files:['a.wav'],count:1,seconds:600,date:''}));
 const timeline=['1980-01-01T00:00:00','','2026-11-20T09:05:00'].map((date,row)=>({id:String(row),name:row+'.wav',date,code:'',kind:'Other',row,seconds:600}));
 window.accept('data',{title:'Clocks',tracks:3,docs:0,stamp:'01 Dec 2026',indexed:true,unknown:0,types:[],rows,timeline});
});
assert.deepEqual((await page.locator('.sheet h3').allTextContents()).slice(0,5),['Undated','Jan 1980','47 quiet years','Nov 2026','Dec 2026']);
assert.equal(await page.locator('.day-list button').textContent(),'09:052.wav00:10:00');
await page.waitForTimeout(330);
await page.screenshot({path:'checks/clocks.png'});
await dots.first().click();
assert.equal(await page.locator('#episodeTitle').textContent(),'No clock');
await page.keyboard.press('Escape');
// Document-only episodes come first in the data and fold below the recordings.
await page.evaluate(()=>{
 const paper=n=>({name:'Script '+n,code:'S1E'+n,kind:'episode',status:'Documents only',files:[],count:0,seconds:0,date:''});
 const rows=[paper(1),paper(2),...['Harbour 1','Harbour 2'].map(name=>({name,code:'',kind:'folder',status:'7 recordings',files:[],count:7,seconds:4200,date:''}))];
 const timeline=Array.from({length:14},(_,i)=>({id:String(i),name:'Track '+i+'.wav',date:'',code:'',kind:'',row:i<7?2:3,seconds:600}));
 window.harbour={title:'Harbour tapes',tracks:14,docs:2,stamp:'01 Dec 2026',indexed:false,unknown:0,types:[],rows,timeline};
 window.accept('data',window.harbour);
});
const visible=()=>page.locator('.episode-row:visible').evaluateAll(l=>l.map(r=>r.children[0].textContent+' '+r.children[1].textContent));
assert.deepEqual(await visible(),['1 Harbour 1','2 Harbour 2']);
assert.equal(await page.locator('#total').textContent(),'2 folders.');
assert(await page.locator('#basis').isVisible());
// Numbered files without a date are no timeline.
assert(await page.locator('#plot').isHidden());
// Every moment up to the finished project says where it stands and what can be done.
for(const [name,state,text,button] of [
 ['new',{available:true},'Based on file names. Transcripts are next.',''],
 ['alone',{available:false},'Based on file names. No transcripts yet.',''],
 ['starting',{available:true,active:true},'The transcription is starting.','Stop'],
 ['running',{available:true,active:true,done:5,total:14},'Transcribing 5 of 14. Until then, the list is based on file names.','Stop'],
 ['guess',{available:true,active:true,done:0,total:14,seconds:125000},'Transcribing 0 of 14 (~0%), about 4 h left, first guess. Until then, the list is based on file names.','Stop'],
 ['measured',{available:true,active:true,done:5,total:14,seconds:125000,heard:98000,speed:10},'Transcribing 5 of 14 (~78%), about 45 min left. Until then, the list is based on file names.','Stop'],
 ['drive',{available:true,active:true,done:5,total:14,seconds:0,heard:50000,speed:10},'Transcribing 5 of 14 (~36%), about 2.5 h left. Until then, the list is based on file names.','Stop'],
 ['inside',{available:true,active:true,done:0,total:14,seconds:112000,heard:0,since:700},'Transcribing 0 of 14 (~5%), about 4 h left, first guess. Until then, the list is based on file names.','Stop'],
 ['slept',{available:true,active:true,done:13,total:14,seconds:112000,heard:104000,speed:8,since:90000},'Transcribing 13 of 14 (~99%), a few minutes left. Until then, the list is based on file names.','Stop'],
 ['unplugged',{available:true,active:true,done:0,total:0},'Waiting for the folder with the recordings. Is the drive connected?','Stop'],
 ['sorting',{available:true,active:true,done:14,total:14},'Everything is transcribed. I’m sorting the recordings now.','Stop'],
 ['documents',{available:true,active:true,done:14,total:14,step:{name:'documents',done:40,total:300}},'The transcripts are done. Reading documents 40 of 300, then I check the sound.','Stop'],
 ['sound-new',{available:true,active:true,done:14,total:14,step:{name:'sound',done:0,total:14}},'The transcripts are done. Checking the sound 0 of 14, then I sort the recordings.','Stop'],
 ['sound',{available:true,active:true,done:13,total:14,step:{name:'sound',done:5,total:14,seconds:100000,heard:40000,speed:10,since:0}},'The transcripts are done. Checking the sound 5 of 14 (~40%), about 1.5 h left, then I sort the recordings.','Stop'],
 ['last-step',{available:true,active:true,done:14,total:14,step:{name:'sorting',total:14}},'Everything is read. I’m sorting the 14 recordings now, the last step.','Stop'],
 ['sorting-failed',{available:true,failed:true,done:14,total:14},'Everything is transcribed, but a problem stopped the steps after it. Finished transcripts are kept.','Try again'],
 ['stopped',{available:true,done:5,total:14},'Stopped at 5 of 14. Finished transcripts are kept.','Continue'],
 ['stopped-early',{available:true,stopped:true,done:0,total:14},'Stopped at 0 of 14. Finished transcripts are kept.','Continue'],
 ['failed',{available:true,failed:true,done:5,total:14},'A problem stopped the transcription at 5 of 14. Finished transcripts are kept.','Try again'],
 ['refused',{available:true,failed:true,problem:'Share the folder with reader@example.org.'},'The transcription could not start. Share the folder with reader@example.org.','Try again'],
 ['ready',{ready:true},'Transcripts are ready. The recordings are sorted.','Show results'],
]){
 await page.evaluate(s=>window.accept('transcription',s),state);
 assert.equal(await page.locator('#basis').textContent(),text);
 assert.equal(await page.locator('#transcribe').textContent(),button);
 assert.equal(await page.locator('#transcribe').isHidden(),!button);
 await page.screenshot({path:'checks/state-'+name+'.png'});
}
await page.waitForTimeout(330);
await page.screenshot({path:'checks/documents.png'});
await page.getByText('2 episodes with documents only').click();
assert.equal((await visible()).length,4);
await page.locator('.episode-row').last().click();
assert.equal(await page.locator('#episodeTitle').textContent(),'Script 2');
await page.keyboard.press('Escape');
await page.evaluate(()=>window.accept('data',{...window.harbour,indexed:true}));
assert(await page.locator('#transcribe').isHidden());
assert(await page.locator('#plot').isHidden());
assert.deepEqual(errors,[]);
}finally{await browser.close()}
})().catch(err=>{console.error(err.stack);process.exit(1)});
