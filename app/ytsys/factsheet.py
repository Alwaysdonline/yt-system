import pathlib
import re
import sys

MIN_FACTS, MAX_FACTS = 3, 12
MIN_FACT_CHARS, MAX_FACT_CHARS = 15, 300
WORDS_PER_SECOND = 2.5
OPINION = {"best", "worst", "most", "greatest", "amazing", "incredible", "remarkably", "remarkable",
           "enormous", "fascinating", "interesting", "beautiful", "stunning", "unbelievable", "massive"}
ABSOLUTE = {"never", "always", "every", "only", "all", "nobody", "everyone", "impossible"}
URL_RE = re.compile(r"^https?://\S+$")


class FactSheetError(Exception):
    """The fact sheet has problems the person must fix; the message lists them all."""


def _words(text):
    return re.findall(r"[A-Za-z']+", text.lower())


def parse(text):
    """Returns {'title', 'tone', 'facts': [{'id','text','source'}], 'warnings': [...], 'spoken_seconds'}."""
    errors, warnings = [], []
    parts = re.split(r"(?m)^---\s*$", text.lstrip("\ufeff"))
    header = {}
    for line in parts[0].splitlines():
        line = line.strip()
        if not line:
            continue
        if ":" not in line:
            errors.append("header line needs 'key: value': %s" % line[:60])
            continue
        k, v = line.split(":", 1)
        header[k.strip().lower()] = v.strip()
    title = header.get("title", "")
    if not 3 <= len(title) <= 100:
        errors.append("title is missing or not between 3 and 100 characters")
    unknown = set(header) - {"title", "tone"}
    if unknown:
        errors.append("unknown header key(s): %s" % ", ".join(sorted(unknown)))
    facts, seen = [], set()
    for n, block in enumerate(parts[1:], 1):
        fields = {}
        for line in block.splitlines():
            line = line.strip()
            if not line:
                continue
            if ":" not in line:
                errors.append("entry %d: a line without 'fact:' or 'source:': %s" % (n, line[:60]))
                continue
            k, v = line.split(":", 1)
            k = k.strip().lower()
            if k not in ("fact", "source"):
                errors.append("entry %d: unknown key '%s'" % (n, k))
            elif k in fields:
                errors.append("entry %d: '%s' appears twice" % (n, k))
            else:
                fields[k] = v.strip()
        if not fields:
            continue
        text_, src = fields.get("fact", ""), fields.get("source", "")
        if not text_:
            errors.append("entry %d: missing 'fact:'" % n)
        if not src:
            errors.append("entry %d: missing 'source:'" % n)
        elif not URL_RE.match(src):
            errors.append("entry %d: the source must be a link starting with http:// or https://" % n)
        if "<" in text_ + src + title or ">" in text_ + src + title:
            errors.append("entry %d: still has a placeholder in angle brackets" % n)
        if text_:
            if not MIN_FACT_CHARS <= len(text_) <= MAX_FACT_CHARS:
                errors.append("entry %d: a fact should be %d to %d characters" % (n, MIN_FACT_CHARS, MAX_FACT_CHARS))
            if text_.lower() in seen:
                errors.append("entry %d: duplicates an earlier fact" % n)
            seen.add(text_.lower())
            if not text_.rstrip().endswith((".", "!", "?")):
                warnings.append("fact %d does not end with a full stop" % n)
            w = set(_words(text_))
            if w & OPINION:
                warnings.append("fact %d uses opinion wording (%s): check that the source says this, "
                                "or state the measurable fact instead" % (n, ", ".join(sorted(w & OPINION))))
            if w & ABSOLUTE:
                warnings.append("fact %d makes an absolute claim (%s): check the source says exactly this"
                                % (n, ", ".join(sorted(w & ABSOLUTE))))
            facts.append({"id": len(facts) + 1, "text": text_, "source": src})
    if len(facts) < MIN_FACTS:
        errors.append("at least %d facts are needed (found %d)" % (MIN_FACTS, len(facts)))
    if len(facts) > MAX_FACTS:
        errors.append("at most %d facts are allowed (found %d)" % (MAX_FACTS, len(facts)))
    if errors:
        raise FactSheetError("; ".join(errors))
    total = sum(len(_words(f["text"])) for f in facts)
    return {"title": title, "tone": header.get("tone") or "friendly and clear", "facts": facts,
            "warnings": warnings, "total_words": total, "spoken_seconds": round(total / WORDS_PER_SECOND)}


def load(path):
    return parse(pathlib.Path(path).read_text(encoding="utf-8-sig"))


def main():
    if len(sys.argv) < 2:
        sys.exit("usage: python -m ytsys.factsheet FILE")
    try:
        sheet = load(sys.argv[1])
    except FactSheetError as err:
        sys.exit("Problems found: " + str(err))
    print("Title:", sheet["title"])
    print("Facts: %d, %d words, about %d seconds if every fact were read out"
          % (len(sheet["facts"]), sheet["total_words"], sheet["spoken_seconds"]))
    for f in sheet["facts"]:
        print("  %d. %s" % (f["id"], f["text"]))
        print("     source: %s" % f["source"])
    for w in sheet["warnings"]:
        print("WARNING:", w)
    if sheet["spoken_seconds"] > 55:
        print("NOTE: this is too long for a video under a minute. The script step will choose the strongest facts.")


if __name__ == "__main__":
    main()
