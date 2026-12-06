import json, urllib.request
body = json.dumps({
    "model": "qwen3:4b",
    "messages": [{"role": "user", "content": "Suggest 3 short titles for a video about how stars form. /no_think"}],
    "stream": False,
    "think": False,
}).encode()
req = urllib.request.Request("http://localhost:11434/api/chat", data=body, headers={"Content-Type": "application/json"})
d = json.loads(urllib.request.urlopen(req, timeout=600).read())
print("tokens generated:", d.get("eval_count"))
print("load seconds:", round(d.get("load_duration", 0) / 1e9, 1))
print("generation seconds:", round(d.get("eval_duration", 0) / 1e9, 1))
print("total seconds:", round(d.get("total_duration", 0) / 1e9, 1))
print("has think tag in raw reply:", "</think>" in d["message"]["content"])
print("separate thinking field present:", bool(d["message"].get("thinking")))
