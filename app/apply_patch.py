import pathlib
import re
import sys

target = pathlib.Path(sys.argv[1])
patch = pathlib.Path(sys.argv[2]).read_text(encoding="utf-8")
text = target.read_text(encoding="utf-8")
blocks = re.findall(r"<<<<\n(.*?)\n====\n(.*?)\n>>>>", patch, flags=re.S)
if not blocks:
    sys.exit("no edits found in the patch file")
for i, (old, new) in enumerate(blocks, 1):
    n = text.count(old)
    if n != 1:
        sys.exit("edit %d: expected exactly 1 match, found %d. Nothing was changed." % (i, n))
    text = text.replace(old, new)
target.write_text(text, encoding="utf-8")
print("applied %d edits to %s" % (len(blocks), target))
