import json

from .ui import Raw, chip, e, grid, panel, section, table, tile

CSS = """
.rv label{display:block;font-size:13px;color:var(--muted);margin:12px 0 4px}
.rv input,.rv textarea{width:100%;max-width:420px;font:inherit;padding:10px;border-radius:8px;border:1px solid var(--line);background:var(--bg);color:var(--ink);min-height:44px}
.rv textarea{max-width:100%}
.rv .btn[disabled]{opacity:.5;cursor:not-allowed}
.rv .btn+.btn{margin-left:8px}
.rv ul{margin:6px 0;padding-left:20px}
.media{display:flex;flex-wrap:wrap;gap:12px;align-items:flex-start}
.media video{width:100%;max-width:560px;border-radius:var(--radius);background:#000}
.media img{width:100%;max-width:280px;border-radius:var(--radius);border:1px solid var(--line)}
.script{white-space:pre-wrap;max-height:420px;overflow:auto;font-family:var(--font-data);font-size:13px}
.banner{padding:10px 14px;border-radius:var(--radius);margin:12px 0}
.banner.bad{background:var(--bad-soft);color:var(--bad)}
.banner.wait{background:var(--wait-soft);color:var(--wait)}
.banner.ok{background:var(--ok-soft);color:var(--ok)}
.kv{margin:10px 0}
.kv .k{color:var(--muted);font-size:13px}
.hint{font-size:12px;color:var(--muted);margin-top:4px}
.bar{display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:12px;padding:14px 16px;background:var(--surface);border:1px solid var(--line);border-radius:var(--radius);margin:12px 0;box-shadow:0 1px 2px rgba(20,16,40,.06)}
.bar-title{font-weight:650;font-size:16px}
.bar-meta{color:var(--muted);font-size:13px;margin-top:4px}
.tabs{display:flex;gap:2px;border-bottom:1px solid var(--line);overflow-x:auto;margin:18px 0 14px}
.tab{font:inherit;background:none;border:0;border-bottom:2px solid transparent;margin-bottom:-1px;padding:10px 14px;min-height:44px;color:var(--muted);cursor:pointer;white-space:nowrap;display:inline-flex;align-items:center;gap:6px}
.tab:hover{color:var(--ink)}
.tab[aria-selected="true"]{color:var(--accent);border-bottom-color:var(--accent);font-weight:600}
.badge{font-size:11px;min-width:20px;padding:1px 6px;border-radius:99px;background:var(--neutral-soft);color:var(--muted);text-align:center}
.badge.warn{background:var(--wait-soft);color:var(--wait)}
.tabpanel[hidden]{display:none}
ul.checks{list-style:none;padding:0;margin:0}
.chk{display:flex;gap:10px;align-items:flex-start;padding:9px 0;border-bottom:1px solid var(--line)}
.chk:last-child{border-bottom:0}
.chk .sym{width:22px;height:22px;border-radius:50%;display:inline-flex;align-items:center;justify-content:center;font-size:12px;font-weight:700;flex:none}
.chk.ok .sym{background:var(--ok-soft);color:var(--ok)}
.chk.wait .sym{background:var(--wait-soft);color:var(--wait)}
.chk.bad .sym{background:var(--bad-soft);color:var(--bad)}
"""

APPROVE_JS = '''(function(){
var f=document.getElementById("approveform");if(!f){return}
var w=document.getElementById("when"),u=document.getElementById("whenutc"),c=document.getElementById("confirm"),b=document.getElementById("approvebtn"),s=document.getElementById("whenshow");
function p(n){return (n<10?"0":"")+n}
var d=new Date(Date.now()+864e5);d.setMinutes(0,0,0);
w.value=d.getFullYear()+"-"+p(d.getMonth()+1)+"-"+p(d.getDate())+"T"+p(d.getHours())+":"+p(d.getMinutes());
function show(){var x=new Date(w.value);s.textContent=isNaN(x)?"":"That is "+x.toUTCString()+"."}
w.addEventListener("input",show);show();
c.addEventListener("input",function(){b.disabled=c.value!=="APPROVE"});
f.addEventListener("submit",function(ev){var x=new Date(w.value);if(isNaN(x)||c.value!=="APPROVE"){ev.preventDefault();return}u.value=x.toISOString()});
})();'''

TABS_JS = '''(function(){
var tabs=[].slice.call(document.querySelectorAll(".tab")),panels=[].slice.call(document.querySelectorAll(".tabpanel"));
if(!tabs.length){return}
var ids=tabs.map(function(t){return t.getAttribute("data-tab")});
function show(id,focus){
  tabs.forEach(function(t){var on=t.getAttribute("data-tab")===id;t.setAttribute("aria-selected",on?"true":"false");t.tabIndex=on?0:-1;if(on&&focus){t.focus()}});
  panels.forEach(function(p){p.hidden=p.id!=="panel-"+id});
  try{history.replaceState(null,"","#"+id)}catch(e){}}
tabs.forEach(function(t,i){
  t.addEventListener("click",function(){show(t.getAttribute("data-tab"))});
  t.addEventListener("keydown",function(ev){var j=-1;
    if(ev.key==="ArrowRight"){j=(i+1)%tabs.length}else if(ev.key==="ArrowLeft"){j=(i-1+tabs.length)%tabs.length}
    if(j>=0){ev.preventDefault();show(ids[j],true)}})});
var go=document.getElementById("gotodecision");
if(go){go.addEventListener("click",function(){show("decision");window.scrollTo(0,0)})}
var h=(location.hash||"").slice(1);
show(document.querySelector("[data-error]")?"decision":(ids.indexOf(h)>=0?h:"preview"));
})();'''

APPROVE_FORM = """<form id="approveform" class="panel" method="post" action="/videos/@VID@/decide">
<input type="hidden" name="csrf" value="__CSRF__"><input type="hidden" name="version_id" value="@VER@">
<input type="hidden" name="decision" value="approved"><input type="hidden" name="publish_at" id="whenutc">
<b>Approve and schedule</b>
<div class="hint">This approval covers exactly this version. If anything changes, a new version is made and you must approve again.</div>
<label for="when">Publish at (your local time)</label><input type="datetime-local" id="when" required>
<div class="hint" id="whenshow"></div>
<label for="confirm">Type APPROVE to confirm</label><input id="confirm" name="confirm" autocomplete="off" required>
<p><button id="approvebtn" class="btn primary" type="submit" disabled>Approve and schedule</button></p></form>"""

REJECT_FORM = """<form class="panel" method="post" action="/videos/@VID@/decide">
<input type="hidden" name="csrf" value="__CSRF__"><input type="hidden" name="version_id" value="@VER@">
<b>Reject or request changes</b>
<label for="note">Note (required)</label><textarea id="note" name="note" rows="3" maxlength="2000" required></textarea>
<p><button class="btn" type="submit" name="decision" value="changes_requested">Request changes</button>
<button class="btn" type="submit" name="decision" value="rejected">Reject</button></p></form>"""


def _list(items, empty):
    items = [str(i) for i in (items or [])]
    if not items:
        return '<div style="color:var(--muted)">%s</div>' % e(empty)
    return "<ul>%s</ul>" % "".join("<li>%s</li>" % e(i) for i in items)


def _kv(label, inner):
    return '<div class="kv"><div class="k">%s</div><div>%s</div></div>' % (e(label), inner)


def _link(url):
    url = str(url or "")
    if url.startswith(("http://", "https://")):
        return Raw('<a href="%s" target="_blank" rel="noopener noreferrer">%s</a>' % (e(url), e(url)))
    return url


def _check(kind, label, detail=""):
    sym = {"ok": "&#10003;", "wait": "!", "bad": "&#10007;"}[kind]
    more = (' <span class="hint">%s</span>' % e(detail)) if detail else ""
    return ('<li class="chk %s"><span class="sym" aria-hidden="true">%s</span>'
            '<span><b>%s</b>%s</span></li>') % (kind, sym, e(label), more)


def _badge(n, warn=False):
    return '<span class="badge%s">%d</span>' % (" warn" if warn else "", n) if n else ""


def _panel(key, inner):
    return ('<div class="tabpanel" role="tabpanel" id="panel-%s" aria-labelledby="tab-%s">%s</div>'
            % (key, key, inner))


def render(video, ver, history, verified, queued, error=None):
    """history rows: (decided_at, decision, version, note, publish_at, method)."""
    out = ["<style>" + CSS + '</style><div class="rv">']
    if error:
        out.append('<div class="banner bad" role="alert" data-error="1">%s</div>' % e(error))
    if ver is None:
        out.append(panel("This video has no version to review yet.") + "</div>")
        return "".join(out)
    meta = json.loads(ver["metadata_json"] or "{}")
    ok, why = verified
    status = video["status"]
    sources = meta.get("sources") or []
    licences = meta.get("licences") or []
    flagged = meta.get("claims_flagged") or []
    ai = meta.get("ai_disclosure") or {}
    files = meta.get("files") or {}
    vid, vver = str(video["id"]), str(ver["id"])
    last_ok = next((h for h in history if h[1] == "approved"), None)
    can_decide = status == "awaiting_approval" and not queued
    if meta.get("demo"):
        out.append('<div class="banner wait"><b>DEMO video.</b> Test content for trying the approval flow. '
                   "It can never be published.</div>")
    if not ok:
        out.append('<div class="banner bad">Files do not match the fingerprint (%s). Approval is blocked.</div>'
                   % e(why))
    goto = ('<button type="button" id="gotodecision" class="btn primary">Go to decision</button>'
            if can_decide else "")
    out.append('<div class="bar"><div><div class="bar-title">%s</div><div class="bar-meta">%s &nbsp; '
               "Channel: %s &nbsp; Version %s &nbsp; Fingerprint %s</div></div>%s</div>" % (
                   e(meta.get("title") or video["title"]), chip(status), e(video["channel"]),
                   e(ver["version"]), e(ver["content_hash"][:12]), goto))
    labels = [("preview", "Preview", ""), ("script", "Script", _badge(len(flagged), True)),
              ("sources", "Sources", _badge(len(sources))), ("licences", "Licences", _badge(len(licences))),
              ("decision", "Decision", "")]
    out.append('<div class="tabs" role="tablist" aria-label="Review sections">' + "".join(
        '<button type="button" class="tab" role="tab" id="tab-%s" data-tab="%s" aria-controls="panel-%s" '
        'aria-selected="false">%s%s</button>' % (k, k, k, l, b) for k, l, b in labels) + "</div>")

    media = []
    if "video" in files:
        media.append('<video controls preload="metadata" src="/media/%d/video"></video>' % ver["id"])
    if "thumbnail" in files:
        media.append('<img src="/media/%d/thumbnail" alt="Thumbnail">' % ver["id"])
    ai_text = "yes" if ai.get("synthetic_media") else "no"
    if ai.get("note"):
        ai_text += " - " + str(ai["note"])
    prev = ('<div class="media">' + "".join(media) + "</div>") if media else panel("No preview files.")
    prev += panel(
        _kv("Title", e(meta.get("title", "")))
        + _kv("Description", '<div class="script">%s</div>' % e(meta.get("description", "")))
        + _kv("Tags", e(", ".join(meta.get("tags") or [])) or "none")
        + _kv("AI-generated or altered content to disclose", e(ai_text)))
    out.append(_panel("preview", prev))

    scr = section("Needs your attention") + panel(_list(flagged, "Nothing was flagged."))
    scr += section("Script") + '<div class="panel script">%s</div>' % e(meta.get("script", ""))
    out.append(_panel("script", scr))

    src_rows = [(s.get("title", ""), _link(s.get("url", "")), s.get("note", ""))
                for s in sources if isinstance(s, dict)]
    out.append(_panel("sources", table(["title", "link", "note"], src_rows, "No sources listed.")))

    lic_rows = [tuple(str(l.get(k, "")) for k in ("asset", "source_url", "licence", "attribution", "commercial_use"))
                for l in licences if isinstance(l, dict)]
    out.append(_panel("licences", table(
        ["asset", "source", "licence", "attribution", "commercial use"], lic_rows,
        "No external assets listed.")))

    checks = [
        _check("ok" if ok else "bad", "Files match the fingerprint", "" if ok else why),
        _check("ok" if sources else "wait", "Sources listed: %d" % len(sources),
               "" if sources else "No sources were provided."),
        _check("ok" if licences else "wait", "Asset licences listed: %d" % len(licences),
               "" if licences else "No external assets are listed."),
        _check("wait" if flagged else "ok", "Claims flagged for review: %d" % len(flagged),
               "See the Script tab." if flagged else ""),
        _check("wait" if ai.get("synthetic_media") else "ok",
               "AI-generated or altered content to disclose: " + ("yes" if ai.get("synthetic_media") else "no"),
               str(ai.get("note") or "")),
    ]
    dec = panel('<ul class="checks">%s</ul>' % "".join(checks))
    if queued:
        dec += panel("This video is already in the publishing queue and can no longer be changed here.")
    elif status == "awaiting_approval":
        if ok:
            dec += APPROVE_FORM.replace("@VID@", vid).replace("@VER@", vver)
        dec += REJECT_FORM.replace("@VID@", vid).replace("@VER@", vver)
    elif status == "approved":
        when = e(last_ok[4]) if last_ok else "?"
        dec += ('<div class="banner ok">Approved for publishing at %s UTC. Nothing is published until the '
                "publisher runs. You can still reject or request changes until it enters the queue.</div>" % when)
        dec += REJECT_FORM.replace("@VID@", vid).replace("@VER@", vver)
    else:
        note = history[0][3] if history and history[0][3] else ""
        dec += panel("No decision is needed right now (stage: %s)." % e(status.replace("_", " "))
                     + ('<div class="hint">Your last note: %s</div>' % e(note) if note else ""))
    dec += section("Decision history") + table(
        ["time (UTC)", "decision", "version", "publish at (UTC)", "note"],
        [(h[0], chip(h[1]), h[2], h[4] or "", h[3] or "") for h in history], "No decisions yet.")
    out.append(_panel("decision", dec))
    out.append("</div><script>" + APPROVE_JS + TABS_JS + "</script>")
    return "".join(out)
