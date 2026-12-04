# showd.py LOG...: the TSTP and WINCH dispositions of each ROW in the d-* logs
import re
import sys

for p in sys.argv[1:]:
    d = open(p, "rb").read().decode("utf-8", "replace")
    print("==", p)
    for line in d.splitlines():
        if line.startswith("ROW") and "TSTP" in line:
            lab = line[4:line.find("HUP")].strip()
            hs = re.findall(r"(HUP|INT|QUIT|TERM)=(handler@\w+|DFL|IGN)", line)
            tw = re.findall(r"(TSTP|WINCH)=(\S+)", line)
            print("  ", lab, "| one HotSpot handler for HUP/INT/QUIT/TERM:", len(set(h[1] for h in hs)) == 1, "|", tw)
        elif line.startswith("ROW") and ("changed" in line or "python handler" in line or "EXC" in line):
            print("  ", line[4:])
