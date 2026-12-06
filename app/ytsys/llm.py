import json
import re
import time
import urllib.error
import urllib.request

OLLAMA_URL = "http://localhost:11434/api/chat"
DEFAULT_MODEL = "qwen3:4b"


class LLMUnavailable(Exception):
    """Raised when the local model server cannot be reached or fails."""


def clean(text):
    """Remove the model's reasoning block if it leaked into the reply."""
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.S)
    if "</think>" in text:
        text = text.split("</think>", 1)[1]
    return text.strip()


def generate(prompt, system=None, model=DEFAULT_MODEL, temperature=0.7,
             think=False, timeout=300):
    """Send one prompt to the local Ollama server and return the reply text."""
    if not think and model.startswith("qwen3"):
        prompt = prompt + " /no_think"
    messages = []
    if system:
        messages.append({"role": "system", "content": system})
    messages.append({"role": "user", "content": prompt})
    body = json.dumps({
        "model": model,
        "messages": messages,
        "stream": False,
        "think": think,
        "options": {"temperature": temperature},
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


def timed(prompt, **kw):
    start = time.time()
    text = generate(prompt, **kw)
    return text, round(time.time() - start, 1)
