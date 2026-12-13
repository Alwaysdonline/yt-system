import pathlib
import sys

target = pathlib.Path(sys.argv[1])
spec = pathlib.Path(sys.argv[2]).read_text(encoding="utf-8").splitlines()
new = pathlib.Path(sys.argv[3]).read_text(encoding="utf-8").rstrip("\n")
if len(spec) < 2:
    sys.exit("spec file needs two lines: a start marker and an end marker (or EOF)")
start, end = spec[0], spec[1]
text = target.read_text(encoding="utf-8")
if text.count(start) != 1:
    sys.exit("start marker found %d times, expected 1. Nothing was changed." % text.count(start))
i = text.index(start)
if end == "EOF":
    out = text[:i] + new + "\n"
else:
    if text.count(end) != 1:
        sys.exit("end marker found %d times, expected 1. Nothing was changed." % text.count(end))
    j = text.index(end)
    if j < i:
        sys.exit("end marker is before the start marker. Nothing was changed.")
    out = text[:i] + new + "\n\n" + text[j:]
target.write_text(out, encoding="utf-8")
print("replaced region in %s" % target)
