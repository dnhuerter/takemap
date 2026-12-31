"""Read-only projection of AVMapper data for the local Mac app."""
import hashlib
import json
import math
import os
import re
import subprocess
import sys
import time
import unicodedata
from datetime import datetime
from pathlib import Path
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.append(str(Path(__file__).resolve().parents[2]))
import detection
import editorial
import project_docs
import timeline
import project_groups
from drive_preview import DriveError, SignedOut, read_folder

VIDEO = {'.mp4','.mov','.m4v'}  # read for their sound only
AUDIO = VIDEO | detection.AUDIO_EXTENSIONS
DOC = {'.docx','.txt','.doc','.pages','.gdoc','.md','.rtf','.pdf','.odt'}

def progress(phase, **values):
    if streaming:
        print(json.dumps(dict(phase=phase, **values)), flush=True)

streaming = False

def counted(items, phase):
    progress(phase)
    last = time.monotonic()
    for count, item in enumerate(items, 1):
        yield item
        now = time.monotonic()
        if now-last >= .2:
            progress(phase, done=count)
            last = now

def check_recordings(items, total, has_scripts, local):
    phase = 'audio' if local else 'metadata'
    started = last = time.monotonic()
    if total:
        progress(phase, done=0, total=total, scripts=has_scripts)
    for done, item in enumerate(items, 1):
        yield item
        now = time.monotonic()
        if done == total or now-last >= .15:
            progress(phase, done=done, total=total, scripts=has_scripts, elapsed=now-started)
            last = now

def load(path, fallback=None):
    if not path.is_file() and fallback is not None:
        return fallback
    return json.loads(path.read_text(encoding="utf-8"))

def ident(value):
    """Opaque reference, so the view can ask for a recording without knowing its path."""
    return hashlib.sha256(str(value).encode('utf-8')).hexdigest()[:16]

def pretty(name):
    name = unicodedata.normalize("NFC", Path(name).name)
    title = detection.parse_name(name).get('title') or re.sub(r'\.[a-z][a-z0-9]{1,4}$', '', name, flags=re.I)  # "Dr. No" is no extension
    title = re.sub(r'^\([^)]*\)\s*[:–-]?\s*', '', title)
    return title.strip(' ._:–-') or 'Untitled'

def status(review, state, entries, files):
    if not entries and state not in ('mastered','in edit'):
        return 'Documents only'  # no recording yet, so no version or ending to check
    if review.get('gap'):
        return 'Check takes'
    if review.get('longer_version') or review.get('status')=='ambiguous':
        return 'Check version'
    if review.get('missing') or review.get('closure') in ('open','check_answer'):
        return 'Check ending'
    if state=='mastered':
        return 'Mastered'
    if state=='in edit':
        return 'In edit'
    if review.get('status')=='insufficient':
        return 'Short take'
    if any(t.get('script') for t in entries):
        return 'Script matched'
    return 'Check match' if files else 'Audio only'

def overview_items(items, stage, offset=0, size=None):
    """Each of grouping, rows, timeline and recording types accounts for one step."""
    if not streaming:
        yield from items
        return
    size = size if size is not None else len(items)
    if stage:
        progress('overview', done=stage*25, total=100)
    last = time.monotonic()
    for index, item in enumerate(items, offset+1):
        yield item
        if index < size and time.monotonic()-last >= .12:
            progress('overview', done=stage*25 + 25*index//size, total=100)
            last = time.monotonic()

def document_links(links):
    """Drive ID or local file per document, by full name and by file name. Copies that share a file name stay without a link."""
    found = defaultdict(set)
    for name, link in links:
        if re.fullmatch(r'[A-Za-z0-9_-]{10,256}|file:.+',link or ''):
            for key in {name,Path(name).name}:
                found[unicodedata.normalize('NFC',key)].add(link)
    return {name:ids.pop() for name,ids in found.items() if len(ids)==1}

def without_ending(name):
    """The recordings know a script by its name, the index adds .txt to a Google document."""
    name=unicodedata.normalize('NFC',Path(name).name)
    return Path(name).stem if Path(name).suffix.lower() in DOC else name

def script_titles(cache, documents):
    """Episode title each script gives itself, by file name. An index from before it stored them has the text at hand."""
    found=defaultdict(set)
    for d in documents:
        if d.get('kind')=='script':
            text=cache/'document_texts'/(hashlib.sha256((d.get('id') or '').encode('utf-8')).hexdigest()+'.json')
            title=d['title'] if 'title' in d else project_docs.script_title(load(text,{}).get('text') or '')
            if title:
                found[without_ending(d['name'])].add(title)
    return {name:titles.pop() for name,titles in found.items() if len(titles)==1}

def plan_days(project):
    """Days each production plan names. Older indexes do not say which plan an entry is from, a single one is clear."""
    plans=[d['name'] for d in project.get('documents',[]) if d.get('kind')=='plan']
    days=defaultdict(set)
    for entry in project.get('plan') or []:
        name=entry.get('document') or (plans[0] if len(plans)==1 else None)
        if name and entry.get('date'):
            days[name].add(entry['date'])
    return days

def summary(title, tracks, names, states, reviews, when, indexed, links=(), plans=None, papers=(), titles={}):
    links=document_links(links)
    groups=defaultdict(list)
    scripts=defaultdict(list)
    loose=[]
    size=len(names)+len(tracks)
    progress('overview', done=0, total=100)
    for name in overview_items(names, 0, size=size):
        key=editorial.episode(name)
        if key:
            scripts[key].append(name)
            groups[key]
    read={}  # two hosts, the script is heard on one track only: the whole session belongs to it
    for t in sorted(tracks.values(),key=lambda t:t.get('duration_s') or 0):
        if t.get('session') and t.get('script'):
            read[t['session']]=t['script']  # the longest track wins
    for path,t in overview_items(tracks.items(), 0, len(names), size):
        t=dict(t,script=t.get('script') or read.get(t.get('session')))
        t['recorded_at']=project_groups.timestamp(t.get('recorded_at')) if t.get('time_source')!='upload' else ''
        parents=Path(t.get('relative_folder','')).parts
        key=editorial.episode(path,t.get('script'),*parents)
        if key:
            groups[key].append((path,t))
        else:
            loose.append((path,t))
    for k in reviews:
        if re.fullmatch('S[0-9]+E[0-9]+',k):
            groups[k]
    result=[]
    row_for_track={}
    entries=[dict(kind='episode',code=k,pairs=groups[k]) for k in
             sorted(groups,key=lambda k:tuple(map(int,re.findall('[0-9]+',k))))]
    entries.extend(project_groups.collect(loose))
    for entry in overview_items(entries, 1):
        k=entry.get('code','')
        pairs=entry['pairs']
        for path,_ in pairs:
            row_for_track[path]=len(result)
        tg=[t for _,t in pairs]
        docs=list(dict.fromkeys(Path(t['script']).name for t in tg if t.get('script')))
        doc=docs[0] if docs else None
        also=list(dict.fromkeys(Path(t['also']).name for t in tg if t.get('also')))
        docs=list(dict.fromkeys(docs+also))
        best=max(scripts.get(k,()),key=detection.script_rank,default=None)
        doc=doc or best
        label=pretty(best or doc or pairs[0][0]) if doc or pairs else k
        review=reviews.get(k,{})
        state=states.get(k,{}).get('status')
        dates=sorted(t['recorded_at'][:10] for t in tg if t.get('recorded_at'))
        note=editorial.notice(review,'en')
        if not note and review.get('status')=='ambiguous':
            note='More than one script could match.'
        if not note and review.get('status')=='insufficient':
            note='The take is too short to check the ending.'
        if not note and review.get('status')=='matched' and review.get('remaining')==0:
            note='The transcript reaches the final narrative paragraph.'
        label_status=status(review,state,tg,doc)
        if state=='mastered' and note and label_status!='Mastered':
            note='A master is available. '+note
        if not k:
            label=pretty(doc) if doc and entry['kind']=='session' else entry['name']
            note=entry['note']
            label_status=str(len(tg))+(' recording' if len(tg)==1 else ' recordings')
        elif not indexed and label_status=='Check match':
            label_status='Audio and script'  # nothing to check before there is a transcript
        # The script that counts comes first, then every other document that names the episode.
        drafts=sorted(scripts.get(k,()),key=detection.script_rank,reverse=True)
        planned=[n for n,days in (plans or {}).items() if days&set(dates) or k and editorial.episode(n)==k]
        others=[n for n in papers if k and editorial.episode(n)==k]
        paths={}
        for name in drafts+planned+others:
            paths.setdefault(Path(name).name,name)
        shown=list(dict.fromkeys((docs or ([Path(doc).name] if doc else []))+[Path(n).name for n in drafts]))
        planned,others=([*dict.fromkeys(Path(n).name for n in found)] for found in (planned,others))
        ids={}
        for name in shown+planned+others:
            full=paths.get(name,name)
            link=links.get(unicodedata.normalize('NFC',full)) or links.get(unicodedata.normalize('NFC',name))
            if link:
                ids[name]=link
        if doc and entry['kind'] in ('episode','session'):  # one recording can hold two scripts, so both name it
            label=' + '.join(dict.fromkeys([label,*map(pretty,also)]))
            heading=' + '.join(dict.fromkeys(titles.get(without_ending(n)) or pretty(n) for n in [best or doc,*also]))
        else:
            heading=label
        result.append(dict(links=ids,plans=planned,papers=others,code=k,name=heading,file=label if heading!=label else '',kind=entry['kind'],number=entry.get('number'),
            date=dates[-1] if dates else '',status=label_status,
            seconds=round(sum(t.get('duration_s') or 0 for t in tg)),count=len(tg),
            note=note,script=Path(doc).name if doc else '',documents=shown,
            files=[Path(p).name for p,t in pairs]))
    if not result and names:
        result.append(dict(kind='documents',name='Project documents',code='',date='',seconds=0,count=0,
                           status='Documents only',note='',script='',files=[],documents=[Path(n).name for n in names],
                           links={Path(n).name:links[Path(n).name] for n in names if Path(n).name in links}))
    sessions=[]
    for path,t in overview_items(tracks.items(), 2):
        row=row_for_track[path]
        session=t.get('session') or t.get('together')  # the list only splits by sessions of an index
        date=project_groups.timestamp(t.get('recorded_at')) if t.get('time_source')!='upload' else ''
        sessions.append(dict(id=ident(path),session=ident(session) if session else '',row=row,date=date,seconds=round(t.get("duration_s") or 0),
                             code=result[row]["code"],name=Path(path).name,part=detection.part_number(Path(path).stem),
                             video=Path(path).suffix.lower() in VIDEO or t.get('source')=='camera',outside=bool(t.get("outdoors")),
                             kind=timeline.CATEGORIES[timeline.recording_kind(t)][2]))
    progress('overview', done=75, total=100)
    result_data=dict(title=title,timeline=sessions,stamp=datetime.fromtimestamp(when).strftime('%d %b %Y · %H:%M'),
                rows=result,types=timeline.distribution(tracks,'en'),indexed=indexed,
                tracks=len(tracks),docs=len(names),unknown=sum(not t.get('duration_s') for t in tracks.values()))
    progress('overview', done=100, total=100)
    return result_data

def drive_names(project, tracks):
    """The nightly run adds .txt or .csv to the name of a Google document, the recordings know it without."""
    used={Path(t[k]).name for t in tracks.values() for k in ('script','also') if t.get(k)}
    names={d['name']:d['name'][:-4] for d in project.get('documents',[]) if d.get('id')
           and d['name'].endswith(('.txt','.csv')) and Path(d['name']).name not in used}
    return dict(project,documents=[dict(d,name=names.get(d['name'],d['name'])) for d in project.get('documents',[])],
                plan=[dict(e,document=names.get(e.get('document'),e.get('document'))) for e in project.get('plan') or []])

def local_link(cache, name):
    """A document next to the recordings, for projects sorted in the background. finished.json names their folders."""
    folders=load(cache/'finished.json',{})
    root=folders.get('documents') or ''
    root=folders.get('recordings') if root.startswith('drive:') else root
    return 'file:'+name if root and not root.startswith('drive:') and (Path(root)/name).is_file() else None

def saved(cache):
    progress('archive')
    archive=load(cache/'archive_index.json')
    project=load(cache/'project_index.json',{})
    reviews=load(cache/'script_review.json',{})
    title=(project.get('memory') or {}).get('name') or {}
    title=title.get('name') or cache.parent.name
    for path in detection.exact_copies(archive):  # the same audio twice is one recording
        del archive[path]
    project=drive_names(project,archive)
    documents=project['documents']
    docs=[d['name'] for d in documents if d.get('kind')=='script']
    stamp=max(p.stat().st_mtime for p in (cache/'archive_index.json',cache/'script_review.json') if p.is_file())
    detection.add_second_scripts(archive)  # an index from before it stored them, nothing is saved here
    detection.add_shows(archive)
    return summary(title,archive,docs,project.get('workspace',{}).get('episodes',{}),reviews,stamp,True,
                   [(d['name'],d.get('id') or local_link(cache,d['name'])) for d in documents],plan_days(project),
                   [d['name'] for d in documents if d.get('kind') not in ('script','plan')],script_titles(cache,documents))

def files(base,suffixes):
    if not base.is_dir():
        raise FileNotFoundError()
    def fail(e):
        raise e
    for root,dirs,items in os.walk(base,onerror=fail):
        dirs[:]=[d for d in dirs if not d.startswith('.') and not d.endswith(('.logicx','.app','.photoslibrary'))]
        for name in sorted(items):
            path=Path(root)/name
            if (not name.startswith(('.', '~$')) and path.suffix.lower() in suffixes
                and not path.is_symlink() and path.is_file()):
                yield path

def embedded(path):
    """Recording time and device from the file itself, in the form detection reads them."""
    try:
        return dict(tags=detection.bext(path))
    except OSError:
        return {}

def together(tracks):
    """Microphones of one device that ran at the same time, by the rule of the nightly run."""
    days=defaultdict(list)
    for path,t in tracks.items():
        if len(project_groups.timestamp(t['recorded_at']))>10:
            days[t['device'] or t['source'],t['recorded_at'][:10]].append(
                dict(t,file=Path(path).name,recording_id=path,_source_folder=t['folder_key']))
    for reports in days.values():
        for group in detection.group_sessions(reports):
            if len(group['files'])>1:
                for path in group['files']:
                    tracks[path]['together']=group['id']

def duration(p):
    try:
        proc=subprocess.run(['/usr/bin/afinfo',str(p)],timeout=6,capture_output=True,env={'LC_ALL':'C'})
        m=re.search(rb'estimated duration:\s*([\d.]+)',proc.stdout)
        if m and math.isfinite(float(m[1])):
            return float(m[1])
    except (OSError,ValueError,subprocess.TimeoutExpired):
        pass
    return 0

def scan(docs,audio,google=None):
    cloud = docs.startswith('drive:')
    remote = []
    links = {}
    if cloud:
        progress('drive')
        title,names,remote,links = read_folder(docs[6:],DOC,AUDIO,lambda n: progress('drive',done=n),google)
        if not names and audio != docs:
            raise DriveError('No supported documents in this Drive folder. Check the folder and sharing settings.')
    else:
        local = Path(docs)
        names = [str(p.relative_to(local)) for p in counted(files(local,DOC),'documents')]
        links = {n: 'file:'+n for n in names}
        title = Path(audio).parent.name if audio!=docs and Path(audio).parent==local.parent else Path(audio).name
    scripts=[dict(name=Path(n).name,folder=str(Path(n).parent)+'/') for n in names]
    tracks={}
    def add_track(key,relative,seconds,folder_key=None,info={}):
        name=relative.name
        match=detection.match_script(name,scripts)['script']
        source,device=detection.source_type(name,info)
        folder=str(relative.parent)
        tracks[key]=dict(script=match and match['name'],duration_s=seconds,
            relative_folder=folder,folder_key=folder_key or folder,source=source,device=device,
            recorded_at=detection.recorded_at(name,info)[0],
            source_app=detection.source_app(name,{})[0])
    if cloud and audio==docs:
        for ident,name,parent in check_recordings(remote,len(remote),bool(scripts),False):
            add_track(ident+'/'+name,Path(name),0,parent)
    else:
        paths=list(counted(files(Path(audio),AUDIO),'recordings'))
        with ThreadPoolExecutor(max_workers=4) as pool:
            items=zip(paths,pool.map(duration,paths))
            for path,seconds in check_recordings(items,len(paths),bool(scripts),True):
                add_track(str(path),path.relative_to(audio),seconds,info=embedded(path))
        together(tracks)
    if not tracks and not names:
        raise ValueError('empty')
    return summary(title or Path(audio).name,tracks,names,{}, {},datetime.now().timestamp(),False,links.items())

if __name__=='__main__':
    streaming = sys.argv[1:2] == ['--progress']
    if streaming:
        del sys.argv[1]
    google = sys.stdin.read() if sys.argv[1:2] == ['--google'] else None  # refresh token from the app's keychain
    if google is not None:
        del sys.argv[1]
    try:
        info=saved(Path(sys.argv[1])) if len(sys.argv)==2 else scan(sys.argv[1],sys.argv[2],google)
        print(json.dumps(info,ensure_ascii=False,allow_nan=False))
    except SignedOut as exc:
        print(json.dumps(dict(error=str(exc),signedOut=True)))
    except DriveError as exc:
        print(json.dumps(dict(error=str(exc))))
    except FileNotFoundError:
        print(json.dumps(dict(error="Folder unavailable. Is the drive connected?")))
    except PermissionError:
        print(json.dumps(dict(error="Access denied. Choose the folder again.")))
    except (OSError,ValueError,TypeError):
        print(json.dumps(dict(error="No supported files found. Check your folders.")))
