# show.py LOG...: print the ROW lines of a pty log and whether UTF-8 bytes for e-acute / CJK were written to the terminal.
import sys

for p in sys.argv[1:]:
    d = open(p, "rb").read()
    print("==", p, len(d), "bytes; e-acute(c3a9) in terminal output:", b"\xc3\xa9" in d, "CJK(e4b8ad):", b"\xe4\xb8\xad" in d)
    i = d.find(b"===ROWS===")
    for line in d[i:].decode("utf-8", "replace").splitlines() if i >= 0 else d.decode("utf-8", "replace").splitlines()[-15:]:
        if line.startswith("ROW") or line.startswith("EXC") or i < 0:
            print("  ", line)
