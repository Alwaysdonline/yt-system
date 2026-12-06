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
