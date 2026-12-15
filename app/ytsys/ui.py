import html

from fastapi.responses import HTMLResponse

NAV = [("/", "Overview"), ("/channels", "Channels"), ("/videos", "Videos"),
       ("/tasks", "Tasks"), ("/publishing", "Publishing"),
       ("/analytics", "Analytics"), ("/ai", "AI"), ("/system", "System")]

ICONS = {
    "/": '<rect x="3" y="3" width="7" height="7" rx="1.5"/><rect x="14" y="3" width="7" height="7" rx="1.5"/><rect x="3" y="14" width="7" height="7" rx="1.5"/><rect x="14" y="14" width="7" height="7" rx="1.5"/>',
    "/channels": '<rect x="3" y="5" width="18" height="12" rx="2"/><path d="M8 21h8M12 17v4"/>',
    "/videos": '<rect x="3" y="5" width="18" height="14" rx="3"/><path d="M10 9.5v5l4.5-2.5z"/>',
    "/tasks": '<path d="M9 6h12M9 12h12M9 18h12"/><path d="M3.5 6l1 1 2-2M3.5 12l1 1 2-2M3.5 18l1 1 2-2"/>',
    "/publishing": '<path d="M12 16V4M7 9l5-5 5 5"/><path d="M4 16v3a1 1 0 001 1h14a1 1 0 001-1v-3"/>',
    "/analytics": '<path d="M5 20V10M12 20V4M19 20v-7"/>',
    "/ai": '<path d="M12 3l1.8 5.2L19 10l-5.2 1.8L12 17l-1.8-5.2L5 10l5.2-1.8z"/><path d="M19 17v4M17 19h4"/>',
    "/system": '<rect x="6" y="6" width="12" height="12" rx="2"/><path d="M9 2v4M15 2v4M9 18v4M15 18v4M2 9h4M2 15h4M18 9h4M18 15h4"/>',
}
HAMBURGER = '<path d="M4 7h16M4 12h16M4 17h16"/>'

SUBS = {
    "/": "What needs your attention right now.",
    "/channels": "The channels this system runs, each kept separate.",
    "/videos": "Every video and its stage. Open one to review it.",
    "/tasks": "The work queue, newest first.",
    "/publishing": "Approved videos waiting to go out, and what has been published.",
    "/analytics": "Measured results from your channels.",
    "/ai": "Chat with the local model and watch the agents work.",
    "/system": "Health of this computer, the models and the backups.",
}
MOON = '<circle cx="12" cy="12" r="8"/><path d="M12 4a8 8 0 010 16z" fill="currentColor"/>'
LOGOUT = '<path d="M9 21H5a2 2 0 01-2-2V5a2 2 0 012-2h4M16 17l5-5-5-5M21 12H9"/>'

OK = {"done", "published", "active", "up", "approved", "complete"}
WAIT = {"pending", "queued", "running", "uploading", "awaiting_approval", "scheduled",
        "idea", "researched", "scripted", "produced", "degraded", "paused",
        "changes_requested"}
BAD = {"failed", "blocked", "error", "down", "rejected", "limit_reached", "cancelled"}


class Raw(str):
    """Text that is already safe HTML and must not be escaped again."""


def e(x):
    return html.escape("" if x is None else str(x))


def svg(inner):
    return '<svg class="ico" viewBox="0 0 24 24" aria-hidden="true">%s</svg>' % inner


def chip(status):
    s = str(status or "")
    kind = "ok" if s in OK else "bad" if s in BAD else "wait" if s in WAIT else "neutral"
    return Raw("<span class='chip %s'>%s</span>" % (kind, e(s.replace("_", " "))))


def _cell(c):
    return c if isinstance(c, Raw) else e(c)


def table(headers, rows, empty="Nothing here yet."):
    if not rows:
        return "<div class='panel empty'>%s</div>" % e(empty)
    head = "".join("<th>%s</th>" % e(h) for h in headers)
    body = "".join("<tr>%s</tr>" % "".join("<td>%s</td>" % _cell(c) for c in r) for r in rows)
    return "<div class='tablewrap'><table><tr>%s</tr>%s</table></div>" % (head, body)


def tile(label, value, sub="", extra=""):
    return ("<div class='tile'><div class='k'>%s</div><div class='v'>%s</div>"
            "<div class='s'>%s</div>%s</div>") % (e(label), e(value), e(sub), extra)


def grid(*tiles):
    return "<div class='grid'>%s</div>" % "".join(tiles)


def panel(inner):
    return "<div class='panel'>%s</div>" % inner


def section(title):
    return "<h2 class='sect'>%s</h2>" % e(title)


CSS = """
:root{--bg:#fafafc;--surface:#ffffff;--ink:#1b1b25;--muted:#6b6b7b;--line:#e6e6ee;
--accent:#6c47ff;--on-accent:#ffffff;--accent-soft:#efeaff;
--ok:#17734f;--ok-soft:#e1f4ea;--wait:#8a5a00;--wait-soft:#fcefd0;
--bad:#b83232;--bad-soft:#fde6e6;--neutral-soft:#eeeef4;--radius:10px;
--font:system-ui,"Segoe UI",Roboto,Helvetica,Arial,sans-serif;
--font-head:var(--font);--font-data:var(--font)}
@media (prefers-color-scheme:dark){:root:not([data-theme="light"]){
--bg:#121218;--surface:#1a1a23;--ink:#ececf3;--muted:#9a9aae;--line:#2b2b38;
--accent:#a591ff;--on-accent:#15122a;--accent-soft:#2a2442;
--ok:#59d19b;--ok-soft:#173326;--wait:#f0c15a;--wait-soft:#38300f;
--bad:#ff8585;--bad-soft:#401d1d;--neutral-soft:#262633}}
:root[data-theme="dark"]{
--bg:#121218;--surface:#1a1a23;--ink:#ececf3;--muted:#9a9aae;--line:#2b2b38;
--accent:#a591ff;--on-accent:#15122a;--accent-soft:#2a2442;
--ok:#59d19b;--ok-soft:#173326;--wait:#f0c15a;--wait-soft:#38300f;
--bad:#ff8585;--bad-soft:#401d1d;--neutral-soft:#262633}
:root[data-font="rounded"]{--font:"Nunito","Varela Round","Trebuchet MS",ui-rounded,system-ui,sans-serif}
:root[data-font="serif"]{--font-head:Georgia,"Times New Roman",serif}
:root[data-font="technical"]{--font-data:ui-monospace,"Cascadia Mono",Consolas,monospace}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.5 var(--font)}
h1,h2,h3,.brand{font-family:var(--font-head)}
a{color:var(--accent)}
:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
.ico{width:22px;height:22px;flex:none;fill:none;stroke:currentColor;stroke-width:1.8;stroke-linecap:round;stroke-linejoin:round}
.icon-btn{display:inline-flex;align-items:center;justify-content:center;width:40px;height:40px;padding:0;
border-radius:8px;border:1px solid transparent;background:none;color:var(--ink);cursor:pointer}
.icon-btn:hover{background:var(--accent-soft)}
.shell{display:flex;min-height:100vh}
.side{width:220px;flex:none;padding:14px 10px 16px;border-right:1px solid var(--line);background:var(--surface);
position:sticky;top:0;height:100vh;height:100dvh;display:flex;flex-direction:column;gap:2px;
overflow-y:auto;overflow-x:hidden;transition:width .15s}
.side-head{display:flex;align-items:center;gap:8px;padding:0 0 14px 2px}
.brand{font-size:17px;font-weight:650}
.side a{display:flex;align-items:center;gap:12px;padding:10px 12px;border-radius:8px;color:var(--muted);
text-decoration:none;white-space:nowrap}
.side a:hover{background:var(--accent-soft);color:var(--ink)}
.side a.on{background:var(--accent-soft);color:var(--accent);font-weight:600}
.tools{margin-top:auto;padding-top:12px;display:flex;flex-direction:column;gap:8px;font-size:13px;color:var(--muted)}
.tool-btn{display:flex;align-items:center;gap:12px;width:100%;font:inherit;padding:9px 12px;min-height:40px;
border-radius:8px;border:1px solid var(--line);background:var(--bg);color:var(--ink);cursor:pointer}
.fontctl{display:flex;flex-direction:column;gap:4px}
.fontctl select{font:inherit;padding:8px;border-radius:8px;border:1px solid var(--line);
background:var(--bg);color:var(--ink);min-height:40px}
.main{flex:1;min-width:0;max-width:1000px;padding:24px clamp(16px,4vw,40px) 48px}
.page-title{font-size:24px;font-weight:650;margin:0 0 18px}
.top,.scrim{display:none}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:12px}
.tile{background:var(--surface);border:1px solid var(--line);border-radius:var(--radius);padding:14px 16px}
.tile .k{color:var(--muted);font-size:13px}
.tile .v{font-size:28px;font-weight:650;line-height:1.2;font-variant-numeric:tabular-nums;font-family:var(--font-data)}
.tile .s{color:var(--muted);font-size:13px;margin-bottom:6px}
.panel{background:var(--surface);border:1px solid var(--line);border-radius:var(--radius);padding:14px 16px;margin:12px 0}
.empty{color:var(--muted);text-align:center;padding:22px}
.sect{font-size:15px;font-weight:650;margin:28px 0 10px}
.tablewrap{overflow-x:auto;border:1px solid var(--line);border-radius:var(--radius);background:var(--surface)}
table{width:100%;border-collapse:collapse;font-size:14px}
th{color:var(--muted);font-weight:600;text-align:left;padding:10px 12px;border-bottom:1px solid var(--line);white-space:nowrap}
td{padding:10px 12px;border-bottom:1px solid var(--line);font-family:var(--font-data);vertical-align:top}
tr:last-child td{border-bottom:0}
.chip{display:inline-block;padding:2px 10px;border-radius:99px;font-size:12px;font-weight:600;font-family:var(--font)}
.chip.ok{background:var(--ok-soft);color:var(--ok)}
.chip.wait{background:var(--wait-soft);color:var(--wait)}
.chip.bad{background:var(--bad-soft);color:var(--bad)}
.chip.neutral{background:var(--neutral-soft);color:var(--muted)}
.btn{font:inherit;padding:8px 16px;min-height:40px;border-radius:8px;border:1px solid var(--line);
background:var(--surface);color:var(--ink);cursor:pointer}
.btn.primary{background:var(--accent);border-color:var(--accent);color:var(--on-accent)}
@media (min-width:861px){
html[data-nav="rail"] .side{width:64px;padding-left:8px;padding-right:8px}
html[data-nav="rail"] .side .brand,html[data-nav="rail"] .side .lbl,html[data-nav="rail"] .fontctl{display:none}
html[data-nav="rail"] .side-head{justify-content:center;padding-left:0}
html[data-nav="rail"] .side a,html[data-nav="rail"] .tool-btn{justify-content:center;padding-left:0;padding-right:0}
}
@media (max-width:860px){
.top{display:flex;align-items:center;gap:8px;padding:6px 12px;background:var(--surface);
border-bottom:1px solid var(--line);position:sticky;top:0;z-index:5}
.side{position:fixed;left:0;top:0;bottom:0;height:auto;width:min(280px,85vw);z-index:10;
transform:translateX(-100%);transition:transform .2s}
html[data-drawer="open"] .side{transform:none;box-shadow:0 0 40px rgba(0,0,0,.35)}
html[data-drawer="open"] .scrim{display:block;position:fixed;inset:0;background:rgba(0,0,0,.4);z-index:9}
html[data-drawer="open"] body{overflow:hidden}
}
.page-head{padding:18px 20px;margin:0 0 20px;border-radius:14px;border:1px solid var(--line);background:linear-gradient(135deg,var(--accent-soft),var(--surface) 75%)}
.page-head .page-title{margin:0}
.page-sub{margin:4px 0 0;color:var(--muted)}
.tile,.panel,.tablewrap{box-shadow:0 1px 2px rgba(20,16,40,.06)}
.tile{border-top:3px solid var(--accent-soft);transition:border-color .15s}
.tile:hover{border-top-color:var(--accent)}
.side a.on{box-shadow:inset 3px 0 0 var(--accent)}
tr:hover td{background:var(--accent-soft)}
th{font-size:12px;text-transform:uppercase;letter-spacing:.04em}
.chip::before{content:"";display:inline-block;width:6px;height:6px;border-radius:50%;background:currentColor;margin-right:6px;vertical-align:middle}
.btn{transition:border-color .15s,filter .15s}
.btn:hover{border-color:var(--accent)}
.btn.primary:hover{filter:brightness(1.1)}
.btn:active{transform:translateY(1px)}
.panel.empty{border-style:dashed;padding:28px}
@media (prefers-reduced-motion:reduce){*{transition:none !important}}
"""


HEAD_JS = '''try{var d=document.documentElement,t=localStorage.getItem("yt-theme"),f=localStorage.getItem("yt-font"),n=localStorage.getItem("yt-nav");if(t){d.setAttribute("data-theme",t)}if(f){d.setAttribute("data-font",f)}if(n==="rail"||n==="collapsed"){d.setAttribute("data-nav","rail")}}catch(e){}'''

TAIL_JS = '''(function(){
var d=document.documentElement;
function $(id){return document.getElementById(id)}
var mq=matchMedia("(max-width:860px)");
function phone(){return mq.matches}
function isOpen(){return d.getAttribute("data-drawer")==="open"}
function setDrawer(open){
  if(open){d.setAttribute("data-drawer","open")}else{d.removeAttribute("data-drawer")}
  $("menubtn").setAttribute("aria-expanded",open?"true":"false")}
function toggleRail(){
  var r=d.getAttribute("data-nav")==="rail";
  if(r){d.removeAttribute("data-nav")}else{d.setAttribute("data-nav","rail")}
  try{localStorage.setItem("yt-nav",r?"open":"rail")}catch(e){}}
$("menubtn").onclick=function(){setDrawer(!isOpen())};
$("railbtn").onclick=function(){if(phone()){setDrawer(false)}else{toggleRail()}};
$("scrim").onclick=function(){setDrawer(false)};
document.addEventListener("keydown",function(ev){if(ev.key==="Escape"){setDrawer(false)}});
if(mq.addEventListener){mq.addEventListener("change",function(){setDrawer(false)})}
function curTheme(){var t=d.getAttribute("data-theme");if(t){return t}
  return matchMedia("(prefers-color-scheme: dark)").matches?"dark":"light"}
$("themebtn").onclick=function(){var n=curTheme()==="dark"?"light":"dark";
  d.setAttribute("data-theme",n);try{localStorage.setItem("yt-theme",n)}catch(e){}};
var s=$("fontsel");
try{s.value=localStorage.getItem("yt-font")||"modern"}catch(e){}
s.onchange=function(){d.setAttribute("data-font",s.value);try{localStorage.setItem("yt-font",s.value)}catch(e){}};
var sx=0,sy=0,mode=null;
document.addEventListener("touchstart",function(ev){
  if(!phone()||ev.touches.length!==1){mode=null;return}
  var t=ev.touches[0];sx=t.clientX;sy=t.clientY;
  mode=isOpen()?"close":(sx<=30?"open":null)},{passive:true});
document.addEventListener("touchend",function(ev){
  if(!mode){return}
  var t=ev.changedTouches[0],dx=t.clientX-sx,dy=t.clientY-sy;
  if(Math.abs(dx)>60&&Math.abs(dx)>Math.abs(dy)*1.5){
    if(mode==="open"&&dx>0){setDrawer(true)}
    if(mode==="close"&&dx<0){setDrawer(false)}}
  mode=null},{passive:true});
})();'''

ICON = ("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 16 16'%3E"
        "%3Ccircle cx='8' cy='8' r='7' fill='%236c47ff'/%3E%3C/svg%3E")

PAGE = """<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="csrf" content="__CSRF__">
@@REFRESH@@<title>@@TITLE@@ - YT System</title>
<link rel="icon" href="@@ICON@@">
<script>@@HEADJS@@</script>
<style>@@CSS@@</style></head><body>
<header class="top"><button type="button" id="menubtn" class="icon-btn" aria-label="Open menu" aria-expanded="false">@@HAMB@@</button><span class="brand">YT System</span></header>
<div class="shell"><div class="scrim" id="scrim"></div>
<nav class="side" id="side" aria-label="Main">
<div class="side-head"><button type="button" id="railbtn" class="icon-btn" aria-label="Expand or collapse the menu">@@HAMB@@</button><span class="brand">YT System</span></div>
@@NAV@@
<div class="tools"><button id="themebtn" type="button" class="tool-btn" aria-label="Switch theme" title="Switch theme">@@MOON@@<span class="lbl">Switch theme</span></button>
<label class="fontctl">Type style<select id="fontsel"><option value="modern">Modern</option>
<option value="rounded">Rounded</option><option value="serif">Serif headings</option>
<option value="technical">Technical</option></select></label>
<form method="post" action="/logout"><input type="hidden" name="csrf" value="__CSRF__"><button type="submit" class="tool-btn" aria-label="Log out" title="Log out">@@LOGOUT@@<span class="lbl">Log out</span></button></form></div></nav>
<main class="main"><div class="page-head"><h1 class="page-title">@@TITLE@@</h1><p class="page-sub">@@SUB@@</p></div>@@BODY@@</main></div>
<script>@@TAILJS@@</script></body></html>"""


def layout(title, body, active, refresh=False, sub=None):
    links = "".join(
        '<a href="%s"%s aria-label="%s" title="%s">%s<span class="lbl">%s</span></a>'
        % (u, ' class="on" aria-current="page"' if u == active else "", n, n,
           svg(ICONS.get(u, "")), n)
        for u, n in NAV)
    page = (PAGE.replace("@@REFRESH@@", '<meta http-equiv="refresh" content="10">' if refresh else "")
            .replace("@@TITLE@@", e(title)).replace("@@ICON@@", ICON)
            .replace("@@HEADJS@@", HEAD_JS).replace("@@CSS@@", CSS)
            .replace("@@HAMB@@", svg(HAMBURGER)).replace("@@MOON@@", svg(MOON))
            .replace("@@SUB@@", e(SUBS.get(active, "") if sub is None else sub))
            .replace("@@LOGOUT@@", svg(LOGOUT))
            .replace("@@NAV@@", links).replace("@@TAILJS@@", TAIL_JS)
            .replace("@@BODY@@", body))
    return HTMLResponse(page)


BARE_CSS = """
body.bare{display:flex;min-height:100vh;align-items:center;justify-content:center;padding:16px}
.login{width:100%;max-width:360px;background:var(--surface);border:1px solid var(--line);border-radius:var(--radius);padding:24px}
.login h1{font-size:22px;margin:0 0 4px}
.login p{color:var(--muted);margin:0 0 18px;font-size:14px}
.login label{display:block;font-size:13px;color:var(--muted);margin:12px 0 4px}
.login input{width:100%;font:inherit;padding:10px;border-radius:8px;border:1px solid var(--line);background:var(--bg);color:var(--ink);min-height:44px}
.login .btn{width:100%;margin-top:18px}
.login .err{background:var(--bad-soft);color:var(--bad);padding:8px 10px;border-radius:8px;margin-bottom:8px;font-size:14px}
"""

BARE = """<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>@@TITLE@@ - YT System</title><link rel="icon" href="@@ICON@@">
<script>@@HEADJS@@</script><style>@@CSS@@</style></head><body class="bare">@@BODY@@</body></html>"""


def bare(title, body, status=200):
    page = (BARE.replace("@@TITLE@@", e(title)).replace("@@ICON@@", ICON)
            .replace("@@HEADJS@@", HEAD_JS).replace("@@CSS@@", CSS + BARE_CSS)
            .replace("@@BODY@@", body))
    return HTMLResponse(page, status_code=status)


def login_form(error="", status=200):
    err = ('<div class="err" role="alert">%s</div>' % e(error)) if error else ""
    body = ('<form class="login" method="post" action="/login"><h1>YT System</h1>'
            '<p>Sign in to continue.</p>' + err +
            '<label for="u">Username</label><input id="u" name="username" autocomplete="username" '
            'autocapitalize="none" autocorrect="off" spellcheck="false" required autofocus>'
            '<label for="p">Password</label><input id="p" name="password" type="password" '
            'autocomplete="current-password" required>'
            '<button class="btn primary" type="submit">Sign in</button></form>')
    return bare("Sign in", body, status)
