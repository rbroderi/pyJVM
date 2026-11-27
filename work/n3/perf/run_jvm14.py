# Run one Python script under pyJVM (3.15 lane, kernel descriptors): run_jvm14.py SCRIPT [ARGS...]
# Environment: PYJVM_BUILD_CACHE (runtime build cache), PYJVM_CACHE (class cache), T14_TIMEOUT (seconds, default 900).
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from pyjvm315.driver import compile_file
from pyjvm315.hostver import reference_stdlib, reference_version
from pyjvm315.selfhost import cached_build

runtime, stage1 = cached_build(Path(os.environ["PYJVM_BUILD_CACHE"]), selfhosted=True)
with tempfile.TemporaryDirectory(prefix="t14run-") as td:
    compile_file(Path(sys.argv[1]), Path(td), "DiagMain")
    py = sys.executable
    env = dict(os.environ, PYJVM_LANG_VERSION="%d.%d" % reference_version(py), PYJVM_STDLIB=reference_stdlib(py))
    p = subprocess.run(["java", "--enable-native-access=ALL-UNNAMED", "-Xss64m", "-cp", os.pathsep.join([td, str(runtime), str(stage1)]),
                        "pyjvm315.runtime.Launcher", "DiagMain", *sys.argv[2:]], env=env, timeout=int(os.environ.get("T14_TIMEOUT", "840")))
    sys.exit(p.returncode)
