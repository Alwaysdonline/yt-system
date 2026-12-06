import json, sys, time, urllib.request

TASKS = [
    ("titles", "Give 3 short, honest YouTube titles for a video explaining how stars form. One per line, no extra text."),
    ("description", "Write a 2-sentence YouTube description for a video about how stars form. Plain text only."),
    ("tags", "Return 8 YouTube tags for a video about how stars form, as a JSON list of strings and nothing else."),
    ("reword", "Reword this sentence to be clearer and friendlier, same meaning: 'Stellar nurseries constitute regions wherein gravitational collapse of molecular clouds initiates protostellar formation.'"),
    ("extract", "From this text, list the three planets mentioned as a JSON list and nothing else: 'The probe flew past Mars, then used Jupiter for a gravity boost before reaching Saturn.'"),
]

def ask(model, prompt):
    body = json.dumps({"model": model, "messages": [{"role": "user", "content": prompt}], "stream": False}).encode()
    req = urllib.request.Request("http://localhost:11434/api/chat", data=body, headers={"Content-Type": "application/json"})
    start = time.time()
    d = json.loads(urllib.request.urlopen(req, timeout=900).read())
    return d["message"]["content"].strip(), round(time.time() - start, 1), d.get("eval_count")

for model in sys.argv[1:]:
    print("=" * 20, model)
    for name, prompt in TASKS:
        text, secs, toks = ask(model, prompt)
        print("--", name, "|", secs, "s |", toks, "tokens")
        print(text)
