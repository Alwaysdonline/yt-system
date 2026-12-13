import json
import re
import time
import urllib.error
import urllib.request

OLLAMA_URL = "http://localhost:11434/api/chat"
FAST_MODEL = "qwen3:4b-instruct"
DEEP_MODEL = "qwen3:4b"
DEFAULT_MODEL = FAST_MODEL
KEEP_ALIVE = "30m"


class LLMUnavailable(Exception):
    """Raised when the local model server cannot be reached or fails."""


def clean(text):
    """Remove the model's reasoning block if it leaked into the reply."""
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.S)
    if "</think>" in text:
        text = text.split("</think>", 1)[1]
    return text.strip()


def generate(prompt, system=None, model=DEFAULT_MODEL, temperature=0.7,
             think=False, timeout=600, max_tokens=None):
    """Send one prompt to the local Ollama server and return the reply text."""
    if not think and model == DEEP_MODEL:
        prompt = prompt + " /no_think"
    messages = []
    if system:
        messages.append({"role": "system", "content": system})
    messages.append({"role": "user", "content": prompt})
    options = {"temperature": temperature}
    if max_tokens:
        options["num_predict"] = max_tokens
    body = json.dumps({
        "model": model,
        "messages": messages,
        "stream": False,
        "think": think,
        "keep_alive": KEEP_ALIVE,
        "options": options,
    }).encode("utf-8")
    req = urllib.request.Request(
        OLLAMA_URL, data=body, headers={"Content-Type": "application/json"}
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        raise LLMUnavailable("local model not reachable: %s" % e) from e
    return clean(data["message"]["content"])


def is_json_list(text):
    """Validator: reply must be a JSON list."""
    try:
        return isinstance(json.loads(text), list)
    except ValueError:
        return False


def ask(prompt, kind="fast", validate=None, **kw):
    """Run on the fast model; retry once on the deep model if validation fails.
    kind='deep' goes straight to the thinking model. Returns (text, model_used)."""
    if kind == "deep":
        return generate(prompt, model=DEEP_MODEL, think=True, **kw), DEEP_MODEL
    try:
        text = generate(prompt, model=FAST_MODEL, **kw)
        if validate is None or validate(text):
            return text, FAST_MODEL
    except LLMUnavailable:
        raise
    except Exception:
        pass
    return generate(prompt, model=DEEP_MODEL, think=True, **kw), DEEP_MODEL


def timed(prompt, **kw):
    start = time.time()
    text = generate(prompt, **kw)
    return text, round(time.time() - start, 1)


CHAT_CTX = 4096
CHAT_LIMITS = {"fast": 800, "deep": 1800}
HISTORY_CHARS = 6000


def trim_history(messages, max_chars=HISTORY_CHARS):
    """Keep the newest messages that fit the budget (always at least one)."""
    kept, total = [], 0
    for m in reversed(messages):
        total += len(m["content"])
        if kept and total > max_chars:
            break
        kept.append(m)
    return list(reversed(kept))


def chat_stats(messages, kind="fast", timeout=900):
    """One chat turn with timing numbers. kind is 'fast' or 'deep'. Returns a dict."""
    deep = kind == "deep"
    model = DEEP_MODEL if deep else FAST_MODEL
    body = json.dumps({
        "model": model,
        "messages": trim_history(messages),
        "stream": False,
        "think": deep,
        "keep_alive": KEEP_ALIVE,
        "options": {"num_ctx": CHAT_CTX, "num_predict": CHAT_LIMITS[kind]},
    }).encode("utf-8")
    req = urllib.request.Request(
        OLLAMA_URL, data=body, headers={"Content-Type": "application/json"}
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            d = json.loads(resp.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, OSError) as err:
        raise LLMUnavailable("local model not reachable: %s" % err) from err
    ns = 1e9
    gen = d.get("eval_count") or 0
    secs = (d.get("eval_duration") or 0) / ns
    text = clean(d["message"]["content"])
    if not text:
        text = "(No answer: the model used its whole token limit before replying. Try again or use the fast model.)"
    return {
        "text": text,
        "model": model,
        "prompt_tokens": d.get("prompt_eval_count") or 0,
        "gen_tokens": gen,
        "tokens_per_s": round(gen / secs, 1) if secs else None,
        "load_s": round((d.get("load_duration") or 0) / ns, 1),
        "total_s": round((d.get("total_duration") or 0) / ns, 1),
        "num_ctx": CHAT_CTX,
    }
