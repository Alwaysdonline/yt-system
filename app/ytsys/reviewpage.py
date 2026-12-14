import json

from .ui import chip, e, grid, panel, section, table, tile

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
.script{white-space:pre-wrap;max-height:320px;overflow:auto;font-family:var(--font-data);font-size:13px}
.banner{padding:10px 14px;border-radius:var(--radius);margin:12px 0}
.banner.bad{background:var(--bad-soft);color:var(--bad)}
.banner.wait{background:var(--wait-soft);color:var(--wait)}
.banner.ok{background:var(--ok-soft);color:var(--ok)}
.kv{margin:10px 0}
.kv .k{color:var(--muted);font-size:13px}
.hint{font-size:12px;color:var(--muted);margin-top:4px}
"""

JS = '''(function(){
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


def _rows(items, keys):
    return [tuple(str(it.get(k, "")) for k in keys) for it in (items or []) if isinstance(it, dict)]


def render(video, ver, history, verified, queued, error=None):
    """history rows: (decided_at, decision, version, note, publish_at, method)."""
    out = ["<style>" + CSS + "</style><div class=\"rv\">"]
    if error:
        out.append('<div class="banner bad" role="alert">%s</div>' % e(error))
    if ver is None:
        out.append(panel("This video has no version to review yet."))
        out.append("</div>")
        return "".join(out)
    meta = json.loads(ver["metadata_json"] or "{}")
    ok, why = verified
    status = video["status"]
    if meta.get("demo"):
        out.append('<div class="banner wait"><b>DEMO video.</b> Test content for trying the approval flow. '
                   "It can never be published.</div>")
    if ok:
        out.append('<div class="banner ok">Files checked just now: they match the fingerprint.</div>')
    else:
        out.append('<div class="banner bad">Files do not match the fingerprint (%s). Approval is blocked.</div>'
                   % e(why))
    out.append(grid(
        tile("Channel", video["channel"]),
        tile("Stage", status.replace("_", " ")),
        tile("Version", ver["version"], ver["created_at"] + " UTC"),
        tile("Fingerprint", ver["content_hash"][:12], "SHA-256 over video, thumbnail and details")))
    files = meta.get("files") or {}
    media = []
    if "video" in files:
        media.append('<video controls preload="metadata" src="/media/%d/video"></video>' % ver["id"])
    if "thumbnail" in files:
        media.append('<img src="/media/%d/thumbnail" alt="Thumbnail">' % ver["id"])
    if media:
        out.append(section("Preview") + '<div class="media">' + "".join(media) + "</div>")
    ai = meta.get("ai_disclosure") or {}
    ai_text = "yes" if ai.get("synthetic_media") else "no"
    if ai.get("note"):
        ai_text += " - " + str(ai["note"])
    out.append(section("Details"))
    out.append(panel(
        _kv("Title", e(meta.get("title", "")))
        + _kv("Description", '<div class="script">%s</div>' % e(meta.get("description", "")))
        + _kv("Tags", e(", ".join(meta.get("tags") or [])) or "none")
        + _kv("AI-generated or altered content to disclose", e(ai_text))))
    out.append(section("Needs your attention"))
    out.append(panel(_list(meta.get("claims_flagged"), "Nothing was flagged.")))
    out.append(section("Script"))
    out.append('<div class="panel script">%s</div>' % e(meta.get("script", "")))
    out.append(section("Sources"))
    out.append(table(["title", "link", "note"], _rows(meta.get("sources"), ["title", "url", "note"]),
                     "No sources listed."))
    out.append(section("Asset licences"))
    out.append(table(["asset", "source", "licence", "attribution", "commercial use"],
                     _rows(meta.get("licences"), ["asset", "source_url", "licence", "attribution", "commercial_use"]),
                     "No external assets listed."))
    out.append(section("Your decision"))
    last_ok = next((h for h in history if h[1] == "approved"), None)
    vid, vver = str(video["id"]), str(ver["id"])
    if queued:
        out.append(panel("This video is already in the publishing queue and can no longer be changed here."))
    elif status == "awaiting_approval":
        if ok:
            out.append(APPROVE_FORM.replace("@VID@", vid).replace("@VER@", vver))
        out.append(REJECT_FORM.replace("@VID@", vid).replace("@VER@", vver))
    elif status == "approved":
        when = e(last_ok[4]) if last_ok else "?"
        out.append('<div class="banner ok">Approved for publishing at %s UTC. Nothing is published until the '
                   "publisher runs. You can still reject or request changes until it enters the queue.</div>" % when)
        out.append(REJECT_FORM.replace("@VID@", vid).replace("@VER@", vver))
    else:
        note = history[0][3] if history and history[0][3] else ""
        out.append(panel("No decision is needed right now (stage: %s)." % e(status.replace("_", " "))
                         + ('<div class="hint">Your last note: %s</div>' % e(note) if note else "")))
    out.append(section("Decision history"))
    out.append(table(["time (UTC)", "decision", "version", "publish at (UTC)", "note"],
                     [(h[0], chip(h[1]), h[2], h[4] or "", h[3] or "") for h in history], "No decisions yet."))
    out.append("</div><script>" + JS + "</script>")
    return "".join(out)
