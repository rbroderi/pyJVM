# SPDX-License-Identifier: GPL-3.0-or-later
# Run the reference measurements (ref_surface.py and probe_A..H) on CPython interpreters.
# usage: <driver python> run_ref.py <out-dir> <python-313> <python-314> <python-315>
# Writes surface/codes/errors files and probe_X.<os>-<lane>.out; every child runs under a timeout.
import os
import subprocess
import sys

here = os.path.dirname(os.path.abspath(__file__))
out_dir = sys.argv[1]
osname = "win" if os.name == "nt" else "linux"
os.makedirs(out_dir, exist_ok=True)
for exe in sys.argv[2:]:
    lane = subprocess.run([exe, "-c", "import sys;print('%d%d' % sys.version_info[:2])"], capture_output=True, text=True, timeout=60).stdout.strip()
    r = subprocess.run([exe, os.path.join(here, "ref_surface.py"), out_dir], capture_output=True, text=True, timeout=120, stdin=subprocess.DEVNULL)
    print(osname, lane, "ref_surface exit", r.returncode, r.stderr.strip()[-300:])
    for p in "ABCDEFGH":
        script = os.path.join(here, "probe_%s.py" % p)
        try:
            r = subprocess.run([exe, script], capture_output=True, text=True, timeout=120, stdin=subprocess.DEVNULL, encoding="utf-8", errors="replace")
            code, out, err = r.returncode, r.stdout, r.stderr
        except subprocess.TimeoutExpired as e:
            code, out, err = "TIMEOUT", (e.stdout or b"").decode("utf-8", "replace") if isinstance(e.stdout, bytes) else (e.stdout or ""), "timeout"
        with open(os.path.join(out_dir, "probe_%s.%s-%s.out" % (p, osname, lane)), "w", encoding="utf-8", newline="\n") as f:
            f.write(out)
        print(osname, lane, "probe", p, "exit", code, "rows", out.count("\n"), "stderr:", err.strip()[-200:].replace("\n", " | "))
