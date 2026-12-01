# SPDX-License-Identifier: GPL-3.0-or-later
"""Split c1_probe.py into one file per section (a module-level failure then costs one section only)."""
import pathlib
import re

here = pathlib.Path(__file__).parent
src = (here / "c1_probe.py").read_text(encoding="utf-8")
out = here / "p2"
out.mkdir(exist_ok=True)
marks = [(m.start(), m.group(1)) for m in re.finditer(r"^# (\d+|extras)\b.*$", src, re.M)]
head = src[:marks[0][0]]
sec = {}
for i, (pos, name) in enumerate(marks):
    end = marks[i + 1][0] if i + 1 < len(marks) else len(src)
    sec[name] = src[pos:end]
# shared definitions: the functions and class C of section 2, HEX of section 15, MetaA of section 20
s2 = sec["2"]
defs = s2[s2.index("def f0"):s2.index("def flags")]
hexdef = "import re\nHEX = re.compile(r\"0x[0-9a-fA-F]+\")\n"
meta = "class MetaA(type):\n    pass\n\n\n"
for name in ("19", "20", "22", "23", "24", "extras"):
    body = sec[name]
    if name == "20":
        body = body.replace(meta, "")
    text = head + defs + hexdef + meta + body + "\nsys.stdout.flush()\n"
    (out / ("s%s.py" % name)).write_text(text, encoding="utf-8", newline="\n")
(out / "stmt.py").write_text((here / "c1_probe2.py").read_text(encoding="utf-8"), encoding="utf-8", newline="\n")
print(sorted(p.name for p in out.iterdir()))
