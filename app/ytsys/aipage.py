import json
import urllib.request

from .llm import CHAT_CTX
from .ui import e, grid, section, tile

OLLAMA = "http://127.0.0.1:11434"
EVENTS_SQL = (
    "SELECT e.created_at, e.task_id, t.agent, t.kind, e.event, e.detail "
    "FROM task_events e JOIN tasks t ON t.id = e.task_id "
    "ORDER BY e.id DESC LIMIT 40"
)


def _get(path):
    with urllib.request.urlopen(OLLAMA + path, timeout=1.5) as r:
        return json.loads(r.read().decode("utf-8"))


def ollama_status():
    try:
        version = _get("/api/version").get("version", "?")
    except Exception:
        return {"running": False, "version": None, "loaded": []}
    try:
        loaded = [{"name": m.get("name", "?"), "gb": round((m.get("size") or 0) / 1e9, 1)}
                  for m in _get("/api/ps").get("models", [])]
    except Exception:
        loaded = []
    return {"running": True, "version": version, "loaded": loaded}


def speed_summary(rows):
    """rows: (model, tokens_per_s) pairs -> {model: (average, count)}"""
    acc = {}
    for model, tps in rows:
        if tps:
            s = acc.setdefault(model, [0.0, 0])
            s[0] += tps
            s[1] += 1
    return {m: (round(s[0] / s[1], 1), s[1]) for m, s in acc.items()}


def activity_html(events):
    rows = "".join(
        "<tr><td>%s</td><td>#%s</td><td>%s / %s</td><td>%s</td><td>%s</td></tr>" % (
            e(ev[0]), e(ev[1]), e(ev[2]), e(ev[3]), e(ev[4]), e((ev[5] or "")[:160]))
        for ev in events)
    hide_table = "" if events else " style='display:none'"
    hide_empty = " style='display:none'" if events else ""
    return ("<div class='tablewrap' id='act'%s><table><thead><tr><th>time (UTC)</th><th>task</th>"
            "<th>agent</th><th>event</th><th>detail</th></tr></thead><tbody id='actbody'>%s</tbody>"
            "</table></div><div class='panel empty' id='actempty'%s>No activity yet. "
            "Task events appear here as agents work.</div>") % (hide_table, rows, hide_empty)


def body(status, speeds, last, events):
    run = status["running"]
    names = ", ".join("%s (%.1f GB)" % (m["name"], m["gb"]) for m in status["loaded"])
    if speeds:
        total_n = sum(n for _, n in speeds.values())
        avg_v = "%.1f tok/s" % (sum(a * n for a, n in speeds.values()) / total_n)
        avg_s = ", ".join("%s %.1f" % (m, a) for m, (a, n) in speeds.items())
    else:
        avg_v, avg_s = "none yet", "Send a message to measure."
    if last:
        pct = round(100 * ((last["prompt_tokens"] or 0) + (last["gen_tokens"] or 0))
                    / (last["num_ctx"] or CHAT_CTX))
        last_v = ("%.1f tok/s" % last["tokens_per_s"]) if last["tokens_per_s"] else "n/a"
        last_s = "%d in, %d out, %d%% of context" % (
            last["prompt_tokens"] or 0, last["gen_tokens"] or 0, pct)
    else:
        last_v, last_s = "none yet", "No reply recorded."
    tiles = grid(
        tile("Local model server", "Running" if run else "Not reachable",
             ("Ollama " + status["version"]) if run else "Start the Ollama app to chat."),
        tile("In memory now", len(status["loaded"]), names or "Nothing loaded"),
        tile("Context window", "%d" % CHAT_CTX, "tokens per chat turn"),
        tile("Last reply speed", last_v, last_s),
        tile("Average speed, last 20", avg_v, avg_s))
    return (tiles + section("Chat") + CHAT_HTML + section("Activity") + activity_html(events)
            + "<style>" + CSS + "</style><script>" + JS + "</script>")


CHAT_HTML = """<div class='panel'>
<div class='ai-bar'><select id='convsel' aria-label='Conversation'><option value=''>New chat</option></select>
<button class='btn' id='delbtn' type='button'>Delete</button></div>
<div id='msgs' class='ai-msgs' aria-live='polite'></div>
<div id='status' class='ai-status'></div>
<div class='ai-input'>
<textarea id='msg' rows='3' maxlength='4000' placeholder="Ask the local model something. It can't see your channels, publish or approve anything."></textarea>
<div class='ai-controls'>
<div class='seg' role='radiogroup' aria-label='Model'>
<label><input type='radio' name='kind' value='fast' checked><span>Fast</span></label>
<label><input type='radio' name='kind' value='deep'><span>Deep</span></label></div>
<button class='btn primary' id='sendbtn' type='button'>Send</button></div>
<div class='ai-hint'>Fast answers quickly. Deep thinks first, so it is slower. Enter sends, Shift+Enter adds a line.</div>
</div></div>"""

CSS = """
.ai-bar{display:flex;gap:8px;margin-bottom:10px}
.ai-bar select{flex:1;min-width:0;font:inherit;padding:8px;border-radius:8px;border:1px solid var(--line);background:var(--bg);color:var(--ink);min-height:40px}
.ai-msgs{height:min(52vh,460px);overflow-y:auto;display:flex;flex-direction:column;gap:12px;padding:4px 2px 8px}
.msg{max-width:92%;padding:10px 14px;border-radius:12px;border:1px solid var(--line);background:var(--bg)}
.msg.user{align-self:flex-end;background:var(--accent-soft);border-color:transparent}
.msg.pending{color:var(--muted)}
.msg .body{white-space:pre-wrap;overflow-wrap:anywhere}
.msg .stats{display:flex;flex-wrap:wrap;gap:4px 14px;margin-top:8px;font-size:12px;color:var(--muted)}
.msg .stats .v{color:var(--ink);font-family:var(--font-data);font-variant-numeric:tabular-nums}
.ai-status{min-height:20px;font-size:13px;color:var(--muted);margin:4px 0}
.ai-status.bad{color:var(--bad)}
.ai-input textarea{width:100%;font:inherit;padding:10px;border-radius:8px;border:1px solid var(--line);background:var(--bg);color:var(--ink);resize:vertical}
.ai-controls{display:flex;justify-content:space-between;align-items:center;gap:10px;margin-top:8px}
.seg{display:inline-flex;border:1px solid var(--line);border-radius:8px;overflow:hidden}
.seg label{position:relative}
.seg input{position:absolute;opacity:0;inset:0;cursor:pointer}
.seg span{display:block;padding:9px 16px;min-height:40px;color:var(--muted)}
.seg input:checked+span{background:var(--accent);color:var(--on-accent)}
.seg input:focus-visible+span{outline:2px solid var(--accent);outline-offset:-2px}
.ai-hint{font-size:12px;color:var(--muted);margin-top:8px}
.btn:disabled{opacity:.5;cursor:default}
"""

JS = '''(function(){
var cid=null,lastRole=null,sending=false,waitBase=0,waitAt=0;
function $(id){return document.getElementById(id)}
function el(tag,cls,text){var n=document.createElement(tag);if(cls){n.className=cls}if(text!==undefined&&text!==null){n.textContent=text}return n}
function api(method,url,body){
  var o={method:method,headers:{"Content-Type":"application/json","X-YT":"1","X-CSRF":(document.querySelector('meta[name=csrf]')||{}).content||""}};
  if(body){o.body=JSON.stringify(body)}
  return fetch(url,o).then(function(r){
    return r.json().catch(function(){return {}}).then(function(j){
      if(!r.ok){throw new Error((typeof j.detail==="string"&&j.detail)||("Request failed ("+r.status+")"))}
      return j})})}
function stat(label,value){var s=el("span","st");s.appendChild(el("span","k",label+" "));s.appendChild(el("span","v",String(value)));return s}
function addMsg(m){
  lastRole=m.role;
  var box=el("div","msg "+m.role);
  box.appendChild(el("div","body",m.content));
  if(m.role==="assistant"&&m.model){
    var st=el("div","stats");
    st.appendChild(stat("Model",m.model));
    st.appendChild(stat("In",m.prompt_tokens+" tokens"));
    st.appendChild(stat("Out",m.gen_tokens+" tokens"));
    if(m.tokens_per_s){st.appendChild(stat("Speed",m.tokens_per_s+" tok/s"))}
    st.appendChild(stat("Time",m.total_s+" s"));
    var pct=Math.round(100*((m.prompt_tokens||0)+(m.gen_tokens||0))/(m.num_ctx||4096));
    st.appendChild(stat("Context",pct+"%"));
    box.appendChild(st)}
  $("msgs").appendChild(box);$("msgs").scrollTop=$("msgs").scrollHeight;return box}
function setStatus(t,bad){var s=$("status");s.textContent=t||"";s.className="ai-status"+(bad?" bad":"")}
function remember(){try{if(cid){localStorage.setItem("yt-conv",String(cid))}else{localStorage.removeItem("yt-conv")}}catch(e){}}
function setBusy(b){$("sendbtn").disabled=b||sending}
function renderWait(){var w=$("waitbox");if(w){w.firstChild.textContent="Thinking... "+Math.round(waitBase+(Date.now()-waitAt)/1000)+" s"}}
function showWait(elapsed){
  waitBase=elapsed;waitAt=Date.now();
  if(!$("waitbox")){var w=el("div","msg assistant pending");w.id="waitbox";w.appendChild(el("div","body",""));$("msgs").appendChild(w);$("msgs").scrollTop=$("msgs").scrollHeight}
  renderWait()}
function hideWait(){var w=$("waitbox");if(w){w.remove()}}
function loadList(sel){
  return api("GET","/api/chat/conversations").then(function(j){
    var s=$("convsel");while(s.options.length>1){s.remove(1)}
    j.conversations.forEach(function(c){var o=document.createElement("option");o.value=c.id;o.textContent=c.title+" ("+c.updated_at.slice(0,16)+" UTC)";s.appendChild(o)});
    s.value=sel?String(sel):"";return j.conversations})}
function showMessages(id){
  return api("GET","/api/chat/"+id).then(function(j){$("msgs").textContent="";lastRole=null;j.messages.forEach(addMsg)})}
function poll(){
  if(!cid||document.hidden){return Promise.resolve()}
  var asked=cid;
  return api("GET","/api/chat/"+asked+"/status").then(function(j){
    if(asked!==cid){return}
    var jb=j.job;
    if(jb&&jb.status==="running"){setBusy(true);showWait(jb.elapsed);return}
    var wasWaiting=!!$("waitbox");
    hideWait();setBusy(false);
    var after=wasWaiting?showMessages(asked):Promise.resolve();
    return after.then(function(){
      if(jb&&jb.status!=="done"&&lastRole==="user"){setStatus(jb.error||"The reply did not finish.",true)}
      else if(wasWaiting){setStatus("")}})
  }).catch(function(){})}
function openConv(id){
  hideWait();setStatus("");cid=id||null;remember();
  if(!cid){$("msgs").textContent="";lastRole=null;setBusy(false);return Promise.resolve()}
  return showMessages(cid).then(poll)}
function send(){
  if(sending){return}
  var t=$("msg").value.trim();if(!t){return}
  var kind=document.querySelector('input[name="kind"]:checked').value;
  sending=true;$("sendbtn").disabled=true;setStatus("");
  api("POST","/api/chat",{conversation_id:cid,message:t,model:kind}).then(function(j){
    addMsg({role:"user",content:t});$("msg").value="";
    cid=j.conversation_id;remember();showWait(0);setBusy(true);
    return loadList(cid)
  }).catch(function(err){setStatus(err.message,true)}).then(function(){sending=false;return poll()})}
$("delbtn").onclick=function(){
  if(!cid){return}
  if(!confirm("Delete this conversation? This cannot be undone.")){return}
  api("DELETE","/api/chat/"+cid).then(function(){cid=null;remember();$("msgs").textContent="";hideWait();setBusy(false);return loadList(null)}).catch(function(err){setStatus(err.message,true)})};
$("convsel").onchange=function(){var v=$("convsel").value;openConv(v?parseInt(v,10):null).catch(function(err){setStatus(err.message,true)})};
$("sendbtn").onclick=send;
$("msg").addEventListener("keydown",function(ev){if(ev.key==="Enter"&&!ev.shiftKey){ev.preventDefault();send()}});
function renderAct(rows){
  var b=$("actbody");b.textContent="";
  rows.forEach(function(r){var tr=document.createElement("tr");
    [r.created_at,"#"+r.task_id,r.agent+" / "+r.kind,r.event,r.detail||""].forEach(function(v){var td=document.createElement("td");td.textContent=String(v).slice(0,160);tr.appendChild(td)});
    b.appendChild(tr)});
  $("actempty").style.display=rows.length?"none":"block";$("act").style.display=rows.length?"":"none"}
function pollAct(){if(document.hidden){return}api("GET","/api/activity").then(function(j){renderAct(j.events)}).catch(function(){})}
setInterval(renderWait,1000);
setInterval(poll,2000);
setInterval(pollAct,10000);
loadList(null).then(function(list){
  var saved=null;try{saved=parseInt(localStorage.getItem("yt-conv"),10)}catch(e){}
  if(saved&&list.some(function(c){return c.id===saved})){$("convsel").value=String(saved);return openConv(saved)}
}).catch(function(err){setStatus(err.message,true)});
})();'''
