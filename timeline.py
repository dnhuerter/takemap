"""Archive timeline: every session as a strand along the time axis, every track as a fibre.

html(archive)  -> a self-contained page with full-text search (written to .cache/timeline.html, local only;
                  `python3 timeline.py` rebuilds it)
png(archive, new, out) -> small picture for the update mail, the new session highlighted (needs matplotlib;
                          runs in .venv-analysis: `python timeline.py png archive.json out.png [original ...]`)
archive = .cache/archive_index.json: {original path: {display_name, recorded_at, duration_s, kind, outdoors, ...}}
"""
from __future__ import annotations

import base64
import json
import math
import os
import sys
from datetime import datetime


def sessions(archive: dict, new=()) -> list[dict]:
    """Group the archive's tracks into sessions; sessions without a date sort to the end."""
    out: dict[str, dict] = {}
    for original, a in archive.items():
        s = out.setdefault(a.get("session") or original, {
            "id": a.get("session") or original, "at": a.get("recorded_at"), "kind": "other",
            "outdoors": bool(a.get("outdoors")), "duration_s": 0.0, "score": None, "new": False, "unassigned": True, "tracks": []})
        s["duration_s"] = max(s["duration_s"], a.get("duration_s") or 0.0)
        if a.get("score") is not None:
            s["score"] = a["score"] if s["score"] is None else min(s["score"], a["score"])
        if a.get("kind") and s["kind"] in ("other", "ambience"):  # a voice track decides over an ambience track
            s["kind"] = a["kind"]
        s["new"] |= original in new
        s["unassigned"] &= bool(a.get("unassigned"))  # one assigned track places the whole session
        s["tracks"].append({"name": a.get("display_name") or original, "kind": a.get("kind"), "original": original, "link": a.get("drive_link"),
                            "script": a.get("script"), "also": a.get("also"), "text": a.get("transcript") or "",
                            "story": a.get("story") if a.get("unassigned") else None,
                            # for grouping in the list: index only, the files stay where they are
                            "episode": None if a.get("unassigned") else os.path.basename(a.get("episode_dir") or "").split("_", 1)[-1] or None,
                            "people": a.get("people") or [], "places": [p for p in a.get("places") or [] if p],
                            "source": a.get("source"), "device": a.get("device")})
    # Different recorder sessions can start in the very same minute.
    return sorted(out.values(), key=lambda s: (s["at"] is None, s["at"] or ""))


def status(archive: dict) -> dict:
    ss = sessions(archive)
    return {"sessions": len(ss), "hours": sum(s["duration_s"] for s in ss) / 3600, "tracks": len(archive)}


def html(archive: dict, plan=()) -> str:
    """plan: planned dates from releases.events(), drawn dashed ahead of the recorded sessions."""
    from search import STOP, tags  # imported here: the png path runs isolated (-I) without the repo on sys.path
    ss = sessions(archive)
    for s in ss:
        for t in s["tracks"]:
            t["tags"] = tags(archive[t["original"]])  # place, source, people: found by everyday words
    data = json.dumps(ss, ensure_ascii=False).replace("</", "<\\/")
    keys = "".join(f'<span><i class="k {k}"></i>{label}</span>' for k, label in
                   [("latest", "latest"), ("ambience", "ambience"), ("open", "not assigned")] + [("open mute", "planned")] * bool(plan))
    with open(FONT, "rb") as f:  # inside the page: the local server hands out no other file
        font = base64.b64encode(f.read()).decode()
    return PAGE.replace("${KEYS}", keys).replace("/*DATA*/[]", data).replace("/*PLAN*/[]", json.dumps(list(plan))).replace("/*STOP*/[]", json.dumps(sorted(STOP), ensure_ascii=False)).replace("/*STAMP*/", datetime.now().strftime("%d %b %Y · %H:%M")).replace("/*FONT*/", font)


# Pitch v3, pages 8–10. Order, labels and colours are used by timeline.distribution (Mac app).
FONT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "macos/web/schibstedgrotesk.ttf")  # as in the app
PAPER, INK, RED = "#F3F0E7", "#161614", "#BE2616"
CATEGORIES = {
    "interview": ("#FF563B", "Interview", "Interview"),
    "podcast": ("#D9A441", "Podcast", "Podcast"),
    "studio": ("#DAD5C8", "Studio", "Studio"),
    "ambience": ("#8E8B83", "Atmo", "Ambience"),
    "field": ("#E4D9BD", "Reportage", "Field"),
    "memo": ("#BDBAB0", "Sprachmemo", "Voice memo"),
    "whatsapp": ("#766F65", "WhatsApp", "WhatsApp"),
    "other": ("#AC9D8F", "Sonstiges", "Other"),
}


def recording_kind(track: dict) -> str:
    """One category per file. Only a positive app match identifies WhatsApp."""
    if (track.get("source_app") or "").lower() == "whatsapp":
        return "whatsapp"
    kind = track.get("kind")
    if kind in CATEGORIES and kind != "other":
        return kind
    return {"field_recorder": "field", "studio": "studio", "voice_memo": "memo",
            "messenger": "memo", "remote": "interview"}.get(track.get("source"), "other")


def distribution(archive: dict, lang: str = "en") -> list[dict]:
    """File seconds per recording type, subdivided by device and then by file."""
    groups = {}
    for track in archive.values():
        seconds = track.get("duration_s") or 0
        if seconds <= 0 or not math.isfinite(seconds):
            continue
        device = track.get("device") or track.get("source_app") or track.get("source") or ""
        groups.setdefault(recording_kind(track), {}).setdefault(device, []).append(seconds)
    return [{"kind": k, "label": de if lang == "de" else en, "colour": colour,
             "seconds": sum(sum(files) for files in groups[k].values()), "devices": list(groups[k].values())}
            for k, (colour, de, en) in CATEGORIES.items() if k in groups]


def minutes(seconds: float) -> str:
    return "<1" if 0 < seconds < 60 else str(round(seconds / 60))


def _canvas(width, height, background):
    from matplotlib.figure import Figure
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib import font_manager, rcParams
    font_manager.fontManager.addfont(FONT)
    rcParams["font.family"] = "Schibsted Grotesk"
    fig = Figure(figsize=(width / 72, height / 72), dpi=144, facecolor=background)
    FigureCanvasAgg(fig)
    ax = fig.add_axes([0, 0, 1, 1], xlim=(0, width), ylim=(height, 0))
    ax.set_axis_off()
    return fig, ax


def _strand(ax, start, axis, end, y, colour, width):
    """Layered strokes adapted from the pitch's views.py, using a fixed seed per stroke."""
    import random
    from matplotlib.collections import LineCollection
    rng = random.Random(int(start * 10 + axis + y * 37))
    bend = min(97, (end - start) * .64)
    paths, widths, alphas = [], [], []
    drift = rng.uniform(-1.9, .45)
    for i in range(14):
        d = width * ([-.45, -.28, 0, .24, .46][i] if i < 5 else rng.uniform(-.56, .56))
        points = []
        for j in range(41):
            t = j / 40
            v = t * t * (3 - 2 * t)
            points.append((start + (.5 * t + .5 * v) * bend + d * v * .62,
                           axis + (y - axis) * v + d * (.18 + .82 * v) + rng.uniform(-.3, .3)))
        for j in range(1, 31):
            t = j / 30
            points.append((start + bend + (end - start - bend) * t + d * .62,
                           y + d + math.sin(t * 5) * width * .05 + drift * t + rng.uniform(-.26, .26)))
        paths.append(points)
        widths.append(width * (.18 if i in (0, 4) else .35) if i < 5 else .6)
        alphas.append(.93 if i < 5 else rng.uniform(.26, .65))
    ax.add_collection(LineCollection(paths, colors=colour, linewidths=widths, alpha=alphas,
                                     capstyle="round", joinstyle="round"))


def png(archive: dict, new, out: str, lang: str = "en", days: int = 3) -> None:
    """Compact update timeline. Indoor sessions rise, outdoor sessions fall."""
    today = datetime.now().date().isoformat()
    grouped = {}
    for s in sessions(archive, set(new)):
        if s["at"] or s["new"]:
            grouped.setdefault((s["at"] or today)[:10], []).append(s)
    if not grouped:
        return
    # Prefer new recording days, even for an import from a much older card.
    recent = sorted(grouped, key=lambda d: (any(s["new"] for s in grouped[d]), d))
    dates = sorted(recent[-max(1, days):])
    fig, ax = _canvas(660, 316, PAPER)
    step, axis = 648 / len(dates), 176
    ax.plot([4, 656], [axis, axis], color=INK, lw=1.8, zorder=0)
    for i, day in enumerate(dates):
        left = 4 + i * step
        ax.plot([left, left], [6, 310], color="#C3BFB5", lw=1.4, zorder=0)
        ax.text(left + 10, 30, day[8:10] + "." + day[5:7] + ".", color="#625F58", fontsize=19)
        parts = grouped[day]
        fresh = [s for s in parts if s["new"]]
        if fresh:
            amount = minutes(sum(s["duration_s"] for s in fresh))
            tag = "Neu" if lang == "de" else "New"
            if amount != "0":
                tag += f" · {amount} Min." if lang == "de" else f" · {amount} min"
            ax.text(left + step - 8, 56, tag, color=RED, ha="right",
                    fontsize=min(20, (step - 14) / (.6 * len(tag))))
        for outdoor in (False, True):
            side = [s for s in parts if s["outdoors"] == outdoor]
            for j, s in enumerate(side):
                n = len(side)
                x = left + 18 + j * (step - 36) / n
                end = left + 18 + (j + 1) * (step - 36) / n
                depth = (106 if outdoor else 94) * (j + 1) / n
                tracks = len(s["tracks"])
                gap = min(14, depth * .65 / max(1, tracks - 1), 68 / (n * tracks))
                colour = RED if s["new"] else "#96948B"
                for k in range(tracks):
                    y = axis + (depth - k * gap) * (1 if outdoor else -1)
                    _strand(ax, x, axis, end, y, colour, min(9, gap * .67))
                if s["new"]:
                    ax.plot([x], [axis], "o", ms=13, color=RED, zorder=4)
    fig.savefig(out, format="png")


PAGE = r"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>takemap archive</title>
<style>
/* Colours and type of the Mac app, see macos/web/style.css. */
@font-face{font-family:Sans;font-weight:400 900;src:url(data:font/ttf;base64,/*FONT*/)}
:root{color-scheme:light dark;--ink:light-dark(#161614,#f3f0e7);--red:light-dark(#be2616,#ff644b);--sand:light-dark(#e6e1d3,#161614);--paper:light-dark(#f3f0e7,#161614);
--line:light-dark(#c3bfb5,#67655f);--soft:light-dark(#625f58,#b7b6ac);--rest:light-dark(#a5a196,#858176);--tint:light-dark(#1616140a,#f3f0e714);--pad:max(4.1vw,20px)}
*{box-sizing:border-box}
body{margin:0;background:var(--paper);color:var(--ink);font:430 16px/1.4 Sans,Arial,sans-serif;letter-spacing:-.008em;-webkit-font-smoothing:antialiased}
header{display:flex;flex-wrap:wrap;align-items:center;gap:4px 5vw;min-height:46px;padding:8px var(--pad);background:var(--sand);font-size:15px}
header b{font-size:21px;font-weight:750;line-height:1;letter-spacing:-.04em}header a{margin-left:auto;text-decoration:none}
main{padding:0 var(--pad) 64px}
.headline{display:flex;flex-wrap:wrap;gap:8px 20px;align-items:center;justify-content:space-between;padding:20px 0}
h1{font-size:clamp(36px,5vw,86px);font-weight:700;line-height:1.04;letter-spacing:-.04em;margin:0}
#total{font-size:clamp(16px,1.42vw,22px)}.mute,.keys,.note{color:var(--soft)}.headline .mute,.keys{font-size:14px}
input,select{font:inherit;color:inherit;background:none;border:1px solid var(--line);border-radius:8px}
input{width:100%;padding:12px 14px;font-size:clamp(16px,1.3vw,20px)}input::placeholder{color:var(--soft);opacity:1}select{padding:5px 8px;margin-left:6px}
:is(input,select):focus{outline:none;border-color:var(--ink)}a:focus-visible{outline:2px solid var(--ink);outline-offset:3px}
.keys{display:flex;flex-wrap:wrap;gap:6px 20px;margin:16px 0 12px}
.k{display:inline-block;width:18px;border-top:3px solid var(--ink);margin-right:7px;vertical-align:middle}
.k.latest{border-color:var(--red)}.k.ambience{border-color:var(--rest)}.k.open{border-top-style:dashed}.k.mute{border-color:var(--rest);border-top-width:2px}
.wrap{margin:0 calc(-1*var(--pad));border:solid var(--line);border-width:1px 0;overflow-x:auto;overscroll-behavior-x:contain;scrollbar-width:thin}
svg{display:block}svg text{fill:var(--soft);font-size:12px}svg .take{fill:var(--ink);font-size:17px}
svg a{color:var(--ink)}svg a:hover,svg .latest{color:var(--red)}svg .latest text,svg a:hover text{fill:var(--red)}
.note{max-width:62em;margin:14px 0 36px}
h2{font-size:clamp(22px,2vw,30px);font-weight:680;line-height:1.15;letter-spacing:-.025em;margin:34px 0 8px}h2 span{font-size:14px;font-weight:430;letter-spacing:0}
ul{list-style:none;padding:0;margin:0}
li{display:grid;grid-template-columns:11em minmax(0,1fr) 11em;gap:2px 20px;padding:12px;margin:0 -12px;border-radius:8px;overflow-wrap:anywhere}
li:hover,li:target{background:var(--tint)}li>div>div+div{margin-top:6px}li>span{color:var(--soft);font-size:14px;line-height:1.6}
a{color:inherit;text-decoration-color:var(--line);text-underline-offset:4px}a:hover{text-decoration-color:currentColor}
mark{background:none;color:var(--red)}
@media(max-width:670px){li{grid-template-columns:minmax(0,1fr)}}
</style></head><body>
<header><b>takemap</b><span>Archive</span><a href="map.html">Project map →</a></header><main>
<div class="headline"><h1>The archive</h1><div><div id="total"></div><div class="mute">Updated /*STAMP*/</div></div></div>
<input id="q" type="search" placeholder="Ask Recall, e.g. voice memo Person A in the car" aria-label="Search the archive">
<div class="keys">${KEYS}</div>
<div class="wrap" tabindex="0" role="region" aria-label="Timeline, scroll sideways to browse"><svg id="map" role="img" aria-label="Timeline of all recording sessions"></svg></div>
<p class="note">One strand is one session, one line in it is one track. Above the axis indoors, below outdoors. Faint strands have weaker sound. Search by person, place, source, script or anything that was said. A name in the list opens the untouched original.</p>
<label class="mute">Group by <select id="by">
<option value="episode">episode</option><option value="session">session</option><option value="person">person</option>
<option value="place">place</option><option value="source">source</option><option value="device">device</option></select></label>
<div id="list"></div>
</main><script>{
const S=/*DATA*/[],P=/*PLAN*/[];
const $=id=>document.getElementById(id),esc=s=>String(s).replace(/[&<>"']/g,c=>'&#'+c.charCodeAt(0)+';');
const fileUrl=p=>'file://'+encodeURI(p).replace(/#/g,'%23').replace(/\?/g,'%3F');
const hours=S.reduce((a,s)=>a+s.duration_s,0)/3600;
$('total').textContent=`${S.length} sessions · ${S.reduce((a,s)=>a+s.tracks.length,0)} tracks · ${hours.toFixed(1)} hours`;
const DAYS=[...new Set([...S.filter(s=>s.at).map(s=>s.at.slice(0,10)),...P.map(e=>e.at)])].sort();
const STOP=new Set(/*STOP*/[]),norm=t=>(' '+t).toLowerCase().replace(/[^\p{L}\p{N}_]+/gu,' ');
const hit=(s,w)=>w.every(x=>s.tracks.some(t=>norm(t.name+' '+(t.tags||'')+' '+(t.script||'')+' '+t.text).includes(' '+x)));
const KIND={interview:'Interview',podcast:'Podcast',studio:'Studio',field:'Field',ambience:'Atmo',memo:'Memo',other:'Recording'};
const dur=s=>s.duration_s>=3600?(s.duration_s/3600).toFixed(1)+' h':Math.max(1,Math.round(s.duration_s/60))+' min';
const MONTH='Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec'.split(' '),day=d=>`${d.slice(8,10)} ${MONTH[d.slice(5,7)-1]} ${d.slice(0,4)}`;
const DW=222,PL=78,LATEST=S.filter(s=>s.at).at(-1),STEP={recording:'recording planned',script:'script due',cut:'final cut due',release:'release'};
const left=d=>PL+DAYS.indexOf(d)*DW,tall=s=>50+s.tracks.length*6;
// A day is one column. Its sessions stack away from the axis, the earliest outermost and furthest left, so no strand crosses another.
const PLACED=DAYS.flatMap(d=>[false,true].flatMap(outdoors=>{let y=0;
  const ss=S.filter(s=>s.at?.slice(0,10)==d&&s.outdoors==outdoors);
  return ss.map((s,i)=>({s,x:left(d)+16+i*Math.min(14,90/ss.length)})).reverse().map(v=>({...v,y:y+=tall(v.s)}))}));
const most=o=>Math.max(60,...PLACED.filter(v=>v.s.outdoors==o).map(v=>v.y));
const TOP=44+16*Math.max(0,...DAYS.map(d=>P.filter(e=>e.at==d).length)),AXIS=TOP+most(false),HIGH=AXIS+most(true)+12;
function draw(w){
  const svg=$('map'),W=Math.max(PL+DW*DAYS.length+20,svg.parentNode.clientWidth),per={};
  let g=DAYS.map(d=>`<path d="M${left(d)} 12V${HIGH-10}" style="stroke:var(--line)"/><text x="${left(d)+12}" y="26"${d==LATEST?.at.slice(0,10)?' style="fill:var(--red)"':''}>${day(d)}</text>`).join('');
  for(const e of P){const x=left(e.at)+12,i=per[e.at]=(per[e.at]||0)+1,y=AXIS-30;  // planned: dashed and grey, never a recorded strand
    g+=`<text x="${x}" y="${28+i*16}">${esc(STEP[e.step]+' · E'+e.episode)}</text>`;
    if(e.step=='recording'&&!PLACED.some(v=>v.s.at.slice(0,10)==e.at&&!v.s.outdoors))
      g+=`<path d="M${x+4} ${AXIS} C${x+19} ${AXIS} ${x+63} ${y} ${x+79} ${y} H${x+193}" fill="none" style="stroke:var(--rest)" stroke-width="2" stroke-dasharray="6 5"/>`}
  g+=`<path d="M${PL} ${AXIS}H${W}" style="stroke:var(--ink)" stroke-width="1.5"/><text x="12" y="${AXIS-10}">indoors</text><text x="12" y="${AXIS+20}">outdoors</text>`;
  for(const{s,x,y}of PLACED){const dir=s.outdoors?1:-1,n=s.tracks.length,end=left(s.at.slice(0,10))+205;
    const from=AXIS+dir*(y-tall(s)+14),far=from+dir*n*6;  // the label sits on the far side of the strand
    const lines=s.tracks.map((t,i)=>{const ly=from+dir*i*6;
      return`<path d="M${x} ${AXIS} C${x+15} ${AXIS} ${x+59} ${ly} ${x+75} ${ly} H${end-i*1.5}" style="stroke:${t.kind=='ambience'&&s.kind!='ambience'?'var(--rest)':'currentColor'}"/>`}).join('');
    const facts=[s.unassigned&&'not assigned',n>1&&n+' tracks',dur(s)].filter(Boolean).join(' · ');
    g+=`<a href="#${encodeURIComponent(s.id)}"${s==LATEST?' class="latest"':''} opacity="${!w.length||hit(s,w)?1:.12}"><title>${esc(s.tracks.map(t=>t.name).join('\n'))}</title>
      <path d="M${x} ${Math.min(AXIS,far)}H${end}V${Math.max(AXIS,far)}H${x}Z" fill="transparent"/>
      <g fill="none" stroke-width="4"${s.unassigned?' stroke-dasharray="9 5"':''} opacity="${s.score?.45+.11*s.score:1}">${lines}</g><circle cx="${x}" cy="${AXIS}" r="4" fill="currentColor"/>
      <text class="take" x="${end}" y="${far+(dir<0?-2:14)}" text-anchor="end">${KIND[s.kind]}</text><text x="${end}" y="${far+(dir<0?-20:30)}" text-anchor="end">${facts}</text></a>`}
  svg.setAttribute('width',W);svg.setAttribute('height',HIGH);svg.innerHTML=g;
}
function snip(t,w){if(!w.length)return'';const i=t.toLowerCase().indexOf(w[0]);if(i<0)return'';
  return '…'+esc(t.slice(Math.max(0,i-60),i))+'<mark>'+esc(t.substr(i,w[0].length))+'</mark>'+esc(t.slice(i+w[0].length,i+w[0].length+90))+'…'}
const PLACE={small_room:'Indoors, small room',hall:'Indoors, hall',public_space:'Indoors, public space',outdoors_urban:'Outdoors, street',outdoors_nature:'Outdoors, nature'};
const BY={episode:t=>[t.episode||'Not assigned yet'],person:t=>t.people.length?t.people:['Unknown voice'],
  place:t=>t.places.length?t.places.map(p=>PLACE[p]||p):['Place unknown'],source:t=>[(t.source||'unknown').replace('_',' ')],device:t=>[t.device||'Device unknown']};
const card=(s,ts,w)=>`<li id="${esc(s.id)}"><span>${s.at?day(s.at)+', '+esc(s.at.slice(11,16)):'Undated'}</span><div>${ts.map(t=>
  `<div><a href="${fileUrl(t.original)}">${esc(t.name)}</a>${t.link?` · <a href="${esc(t.link)}">Drive</a>`:''}${t.script?` <span class="mute">· script ${esc(t.script)}</span>`:''}${t.story?`<div>${esc(t.story)}</div>`:''}
  <div class="mute">${snip(t.text,w)}</div></div>`).join('')}</div><span>${KIND[s.kind]} · ${dur(s)}${s.unassigned?'<br>not assigned':''}</span></li>`;
function list(w){const ss=S.filter(s=>!w.length||hit(s,w)),f=BY[$('by').value];
  if(!f){$('list').innerHTML='<ul>'+ss.map(s=>card(s,s.tracks,w)).join('')+'</ul>';return}
  const G=new Map();  // group -> session -> its tracks in that group, so one session can sit under two people
  for(const s of ss)for(const t of s.tracks)for(const g of f(t)){const m=G.get(g)||G.set(g,new Map()).get(g);m.set(s,[...(m.get(s)||[]),t])}
  $('list').innerHTML=[...G].sort((a,b)=>(a[0]=='Not assigned yet')-(b[0]=='Not assigned yet')||a[0].localeCompare(b[0])).map(([g,m])=>
    `<h2>${esc(g)} <span class="mute">${(n=>n+(n==1?" track":" tracks"))([...m.values()].flat().length)}</span></h2><ul>${[...m].map(([s,ts])=>card(s,ts,w)).join('')}</ul>`).join('')}
const run=()=>{const w=norm($('q').value).split(' ').filter(x=>x&&!STOP.has(x));draw(w);list(w)};
$('q').addEventListener('input',run);$('by').addEventListener('change',run);run();
if(LATEST)$('map').parentNode.scrollLeft=left(LATEST.at.slice(0,10))+DW*1.5-$('map').parentNode.clientWidth;  // opens at the latest recording, like the app
}</script></body></html>
"""

if __name__ == "__main__" and sys.argv[1:2] == ["png"]:
    lang = os.environ.get("AVMAPPER_MAIL_LANG", "en")
    with open(sys.argv[2], encoding="utf-8") as f:
        archive = json.load(f)
    png(archive, sys.argv[4:], sys.argv[3], lang=lang)
elif __name__ == "__main__":  # rebuild the page from the local archive index
    cache = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".cache")
    with open(os.path.join(cache, "archive_index.json"), encoding="utf-8") as f:
        import releases
        from pathlib import Path
        page = html(json.load(f), releases.events(releases.plan(Path(cache), fetch=False)))
    with open(os.path.join(cache, "timeline.html"), "w", encoding="utf-8") as f:
        f.write(page)
    print(os.path.join(cache, "timeline.html"))
