# SPDX-License-Identifier: GPL-3.0-or-later
"""Phase 4 audit tool (Q2 ticket A1): which modules of the roadmap's tier table import on pyJVM, and how much of CPython's
own test files pass there.

usage: phase4_audit.py imports --lane 315 --out DIR [--only m1,m2] [--timeout S] [--python EXE]
       phase4_audit.py tests   --lane 315 --out DIR [--only m1,m2] [--timeout S] [--corpus LIB] [--redo] [--python EXE]
       phase4_audit.py report  --out DIR [--corpus LIB]       (A4: writes DIR/GAPS.md and DIR/gaps.json; no JVM)

``tools/phase4_modules.json`` is the table (module, tier, os, import names, test ids). Both subcommands measure the host
OS only; the run is repeated on the other OS.

imports  One JVM per import name (an earlier import can hide a failure) and one CPython run, each under a timeout (120 s;
         a timeout is repeated once and both attempts are recorded). Writes ``<out>/imports-<os>-<lane>.tsv`` with the
         columns ``module tier name cpython jvm status attempts detail``; a run with ``--only`` replaces only the rows of
         the named modules. ``status`` is ``ok``, ``extra`` (CPython lacks it, pyJVM has it), ``absent-ok`` (neither has it
         on this OS), ``import-fail``, ``cpython-error``, or, for tier E, ``tier-e-ok`` / ``tier-e-generic`` /
         ``tier-e-wrong`` (pyJVM must raise ModuleNotFoundError with the right ``name`` and the text
         ``No module named '<m>' (not supported on pyJVM: <reason>)``).
tests    One process per test id and side: CPython, then pyJVM, through the functions of tools/run_cpython_test.py with
         work/c1/regrtest_guard.py as the runner (the ``network`` and ``urlfetch`` resources stay off, no flag can turn
         them on). Resources: the intersection of curses, decimal, subprocess, tzdata with the corpus's resource names.
         Deselections: work/q2/audit/deselect.txt, on both sides. One JSON per test id under
         ``<out>/tests-<os>-<lane>/`` with every RESULT and SKIPREASON line of both sides, wall times and the outcome
         (ran, timeout, crash = no SUMMARY line, test-import-error). Resumable: an existing JSON is kept unless --redo.
         Every JVM run holds one slot of the shared run lock (PYJVM_WORK, or PYJVM_LOCK under WSL), taken per test id.

The tool writes nothing inside the checkout except under --out. Every child process runs under a timeout and, on expiry, is
killed with its whole tree (Windows: taskkill /T /F; elsewhere the child's own process group). The cold build of the build
cache runs first in a child of the lane's python (timeout 3600 s), because selfhost.cached_build has no timeout of its own;
the in-process calls after it are cache hits.

Run controls of ``tests`` (A1b, plan A3): ``--budget-hours H`` (H is the TOTAL for this OS and lane: the wall time of every
invocation is added up in ``<out>/budget-<os>-<lane>.json``, a resume gets what is left, ``--reset-budget`` starts afresh; ids
not started when it is used up get no JSON; a running id is never cut short). ``<out>/not-run-<os>-<lane>.txt`` is rebuilt
on every exit from the disk state: every id of the whole table on this OS (``--only`` ignored) without a JSON, in run
order; removed only when there is none. ``--order ticket|table``; a pyJVM timeout is rerun once with ``-v`` (900 s), the last started test is appended to
deselect.txt as ``module:Class.method  # hang on pyJVM, <date>`` and the id runs again on both sides (a second timeout is
final; all attempts are in the JSON, ``hang`` says what was found); ``hs_err_pid*.log`` files are moved to
``<out>/crashes/<os>-<lane>-<id>-<n>.log`` (status ``crash``, never retried); one line per id is appended to
``<out>/progress-<os>-<lane>.log`` (start, end, id, status, elapsed).

Pass rate of a test id (owner answer 1): D = tests whose CPython status is ok; tests of D that pyJVM skips with a reason
containing ``cpython``, ``CPython``, ``implementation detail`` or ``refcount`` leave D and count as impl-detail; N = tests
of D that pyJVM passes. Rate N/D, floor 0.95. D == 0 is ``no-data``, never a pass.
Subtests: the runner prints a result per subtest under ``<test> (<params>)``. For the rate these fold into the parent test,
on both sides: any failing/erroring subtest fails it; otherwise its own ``ok`` line passes it; otherwise it is skipped. On 3.15
a test with a skipped subtest prints no parent line (unittest marks it unsuccessful; passing subtests print nothing), only
``RESULT <id> (i=1) skipped``, so it folds to skipped. A CPython test that folds to skipped leaves D; a parent that pyJVM
skips with an impl-detail reason (reasons of the subtests are joined) leaves D as impl-detail. The result JSON keeps the raw lines.
Import status of a module: import-fail, cpython-error (the reference probe failed or hung: no verdict), absent-ok (CPython
lacks a name on this OS: posix on Windows, nt on Linux), else ok.
"""
from __future__ import annotations

import argparse
import ast
import contextlib
import datetime
import importlib.util
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TOOLS = ROOT / "tools"
TABLE_PATH = TOOLS / "phase4_modules.json"
PROBE = TOOLS / "phase4_probe.py"
GUARD = ROOT / "work" / "c1" / "regrtest_guard.py"
DESELECT_PATH = ROOT / "work" / "q2" / "audit" / "deselect.txt"

FLOOR_NUM, FLOOR_DEN = 95, 100          # owner answer 1: 95% of what CPython passes
IMPL_DETAIL_MARKERS = ("cpython", "CPython", "implementation detail", "refcount")   # case-sensitive, fixed
WANTED_RESOURCES = ("curses", "decimal", "subprocess", "tzdata")
NEVER_RESOURCES = ("network", "urlfetch", "all")
IMPORT_ERRORS = ("ModuleNotFoundError", "ImportError")
# worst first; ``not-run`` (no result file yet) sorts between below-floor and no-data
TEST_ORDER = ("test-import-error", "crash", "uncaught-exception", "timeout", "cpython-error", "below-floor", "not-run",
              "no-data", "meets-floor")
# Tests of a C accelerator (A4 review round 1; owner decision of 2026-12-12, G2 plan D1). CPython's test files run most tests
# twice, once on the pure-Python module and once on the C one (``TestHeapPython`` / ``TestHeapC``); pyJVM has no C accelerator
# for most of them, so every C-variant test fails or is skipped ("requires _heapq") whatever the pure-Python module does.
# The owner decided that those tests count against the C module's own row only: a pure-Python module's floor is judged
# without them. A test id ``i`` of module ``M`` is charged to the C module ``T`` exactly when C_ACCEL_MODULES maps ``i``'s
# test file to ``T``, ``T != M`` and ``T`` is a row of the table on that OS with no test id of its own (``c_rows``,
# ``charged_to``). So ``operator`` and ``warnings`` keep their C classes (pyJVM implements ``_operator`` and ``_warnings`` in
# Java and they have no row) and ``_asyncio`` keeps all of its tests (the C tests are its own). The measured numbers with the
# C tests counted stay in the records (``D_all``, ``N_all``, ``rate_all``, ``status_all``). ONE place defines them:
#   C_ACCEL_MODULES: test file (the id up to its first dot) -> the C module that its C-variant classes test;
#   C_ACCEL_CLASS:   class names of a C variant (checked on the class part of the test id, in the files above only);
#   C_ACCEL_SKIP:    skip reasons pyJVM gives for a test of a C module it lacks ("requires _heapq", "requires the C _functools
#                    module", "need _stat extension", "test requires C version").
C_ACCEL_MODULES = {"test_heapq": "_heapq", "test_bisect": "_bisect", "test_pickle": "_pickle", "test_datetime": "_datetime",
                   "test_functools": "_functools", "test_stat": "_stat", "test_decimal": "_decimal",
                   "test_operator": "_operator", "test_warnings": "_warnings", "test_asyncio": "_asyncio",
                   "test_hmac": "_hmac", "test_json": "_json"}
# Every alternative is anchored on the whole class name; no bare trailing-C wildcard (asyncio's ProactorLoopCtrlC is not one).
C_ACCEL_CLASS = re.compile(
    r"C[A-Z]\w*"                    # CPicklerTests, CFutureTests, CIBMTestCases, CWarnTests
    r"|PyC[A-Z]\w*"                 # PyCOperatorPickleTestCase
    r"|\w*_C[A-Z]\w*"               # DumpPickle_CLoadPickle, PyTask_CFuture_Tests
    r"|\w+_Fast"                    # TestDate_Fast
    r"|Test(?:Eager)?C[A-Z]\w*"     # TestCGetEventLoop, TestEagerCFreeThreading
    r"|(?:Non)?EagerC\w+"           # EagerCTaskTests, NonEagerCTaskTests
    r"|Test[A-Z]\w*C"               # TestBisectC, TestHeapC, TestLRUC, TestCallStackC (a class name that starts with Test)
    r"|Test\w*(?:CStat|CSubclass)"  # TestFilemodeCStat, TestPartialCSubclass
    r"|_WarningsTests")             # test_warnings: the C `_warnings` module itself
C_ACCEL_SKIP = re.compile(r"requires (?:the C )?_\w+(?: module)?|need _\w+ extension|requires C version")
TIER_E_ORDER = ("not-run", "tier-e-wrong", "tier-e-generic", "tier-e-ok")
IMPORT_TIMEOUT = 120
TEST_TIMEOUT = 1800
CORPUS_TAGS = {"313": "v3.13.18", "314": "v3.14.10"}
KNOWN_IMPORT_CAUSES = (
    # (text found in the exception message, cause key): a pyJVM gap the audit names instead of lumping into "other"
    ("_override_frozen_modules_for_tests", "imp-override-frozen-modules"),
)
SHIM = (
    "import sys\n"
    "if sys.platform == 'win32' and not hasattr(sys, 'getwindowsversion'):\n"
    "    import types\n"
    "    sys.getwindowsversion = lambda: types.SimpleNamespace(platform=2)\n"
)


class AuditError(Exception):
    """A refusal or a setup problem; the message is printed and the exit status is 2."""


# ---------------------------------------------------------------------------------------------------------------------
# the module table

TABLE_KEYS = {"module", "tier", "os", "imports", "tests", "note"}
OPTIONAL_KEYS = {"proposed", "reason", "attrs", "pty"}
OS_FIELDS = ("all", "posix", "windows", "linux")


def host_os() -> str:
    if sys.platform.startswith("win"):
        return "windows"
    if sys.platform.startswith("linux"):
        return "linux"
    if sys.platform == "darwin":
        return "macos"
    raise AuditError(f"unsupported host platform {sys.platform!r}")


def os_matches(field: str, host: str) -> bool:
    if field == "all":
        return True
    if field == "posix":
        return host in ("linux", "macos")
    return field == host


def load_table(path: Path = TABLE_PATH) -> list[dict]:
    """The tier table as data; every entry is validated (a typo in the file must not turn into a skipped module)."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, list):
        raise AuditError(f"{path}: the table must be a JSON list")
    seen: set[str] = set()
    for entry in data:
        name = entry.get("module") if isinstance(entry, dict) else None
        if not isinstance(name, str) or not name:
            raise AuditError(f"{path}: an entry has no module name: {entry!r}")
        keys = set(entry)
        if not TABLE_KEYS <= keys or not keys <= TABLE_KEYS | OPTIONAL_KEYS:
            raise AuditError(f"{path}: {name}: keys {sorted(keys)} (missing {sorted(TABLE_KEYS - keys)}, "
                             f"unknown {sorted(keys - TABLE_KEYS - OPTIONAL_KEYS)})")
        if name in seen:
            raise AuditError(f"{path}: module {name!r} is listed twice")
        seen.add(name)
        if entry["tier"] not in tuple("ABCDE"):
            raise AuditError(f"{path}: {name}: tier {entry['tier']!r} is not one of A-E")
        if entry["os"] not in OS_FIELDS:
            raise AuditError(f"{path}: {name}: os {entry['os']!r} is not one of {OS_FIELDS}")
        for key in ("imports", "tests", "attrs"):
            if key in entry and not isinstance(entry[key], list):
                raise AuditError(f"{path}: {name}: {key} must be a list")
        if not all(isinstance(n, str) and n for n in entry["imports"] + entry.get("attrs", [])):
            raise AuditError(f"{path}: {name}: import names must be non-empty strings")
        for test in entry["tests"]:
            ok = isinstance(test, str) or (isinstance(test, dict) and set(test) == {"id", "os"}
                                           and test["os"] in OS_FIELDS and isinstance(test["id"], str))
            if not ok:
                raise AuditError(f"{path}: {name}: bad test entry {test!r}")
        if entry.get("proposed"):
            if not isinstance(entry.get("reason"), str) or not entry["reason"].strip():
                raise AuditError(f"{path}: {name}: a proposed-tier entry needs a non-empty reason")
        elif "reason" in entry or entry.get("proposed") is not None:
            raise AuditError(f"{path}: {name}: reason and proposed belong to proposed-tier entries only")
        if not entry["imports"] and not entry.get("attrs"):
            raise AuditError(f"{path}: {name}: nothing to import or probe")
        if entry["tier"] != "E" and entry.get("attrs"):
            raise AuditError(f"{path}: {name}: attribute probes are for tier E only")
    return data


def select_entries(table: list[dict], only: str | None) -> list[dict]:
    if not only:
        return list(table)
    wanted = [n.strip() for n in only.split(",") if n.strip()]
    names = {e["module"] for e in table}
    unknown = [n for n in wanted if n not in names]
    if unknown:
        raise AuditError(f"--only names no module of the table: {', '.join(unknown)}")
    return [e for e in table if e["module"] in wanted]


def ids_for_entry(entry: dict, host: str) -> list[str]:
    """The raw test ids of an entry that apply on this host OS (a trailing ``.*`` is not yet expanded)."""
    if not os_matches(entry["os"], host):
        return []
    out = []
    for test in entry["tests"]:
        if isinstance(test, str):
            out.append(test)
        elif os_matches(test["os"], host):
            out.append(test["id"])
    return out


class MissingTest(Exception):
    pass


def _test_path(test_dir: Path, parts: list[str]) -> Path:
    return test_dir.joinpath(*parts)


def expand_test_id(test_dir: Path, test_id: str) -> list[str]:
    """Test ids under ``Lib/test``. ``pkg.*`` is every ``test_*.py`` of the package ``pkg``, each its own id."""
    if test_id.endswith(".*"):
        package = test_id[:-2]
        pkg_dir = _test_path(test_dir, package.split("."))
        if not (pkg_dir / "__init__.py").is_file():
            raise MissingTest(f"{test_id}: {package} is not a package of the corpus")
        stems = sorted(p.stem for p in pkg_dir.glob("test_*.py"))
        if not stems:
            raise MissingTest(f"{test_id}: the package has no test_*.py file (list it without .*)")
        return [f"{package}.{stem}" for stem in stems]
    base = _test_path(test_dir, test_id.split("."))
    if base.with_name(base.name + ".py").is_file() or (base / "__init__.py").is_file():
        return [test_id]
    raise MissingTest(f"{test_id}: no such test file or package in the corpus")


def resolve_tests(entries: list[dict], test_dir: Path, host: str) -> tuple[dict[str, list[str]], list[tuple[str, str]]]:
    """Per module, its expanded test ids on this host. A proposed-tier entry's id that the corpus lacks is dropped (and
    returned for printing); for the roadmap's own modules a missing id is an error."""
    per_module: dict[str, list[str]] = {}
    dropped: list[tuple[str, str]] = []
    for entry in entries:
        ids: list[str] = []
        for raw in ids_for_entry(entry, host):
            try:
                ids.extend(i for i in expand_test_id(test_dir, raw) if i not in ids)
            except MissingTest as exc:
                if not entry.get("proposed"):
                    raise AuditError(f"{entry['module']}: test id missing from the corpus ({exc})") from None
                dropped.append((entry["module"], raw))
        per_module[entry["module"]] = ids
    return per_module, dropped


# ---------------------------------------------------------------------------------------------------------------------
# import probes: parsing and status rules (pure)

_IMPORT_OK = re.compile(r"IMPORT (\S+) OK")
_IMPORT_EXC = re.compile(r"IMPORT (\S+) (\w+) name=(\S+)(?: (.*))?")
_ATTR = re.compile(r"ATTR (\S+) (True|False)")


def _name_value(text: str):
    try:
        value = ast.literal_eval(text)
    except (ValueError, SyntaxError):
        return text
    return value if isinstance(value, str) or value is None else text


def parse_probe_output(stdout: str, label: str, returncode: int | None = None, stderr: str = "") -> dict:
    """The probe's line for ``label``: ``{"kind": "ok"}``, ``{"kind": "exc", "exc", "name", "text"}``,
    ``{"kind": "attr", "value": bool}``, or ``{"kind": "crash", ...}`` when the process printed no line for it."""
    for line in stdout.splitlines():
        line = line.rstrip("\r")
        m = _IMPORT_OK.fullmatch(line)
        if m and m.group(1) == label:
            return {"kind": "ok"}
        m = _IMPORT_EXC.fullmatch(line)
        if m and m.group(1) == label:
            return {"kind": "exc", "exc": m.group(2), "name": _name_value(m.group(3)), "text": m.group(4) or ""}
        m = _ATTR.fullmatch(line)
        if m and m.group(1) == label:
            return {"kind": "attr", "value": m.group(2) == "True"}
    return {"kind": "crash", "returncode": returncode, "stderr": stderr[-500:]}


_NOT_SUPPORTED = re.compile(r"No module named '(?P<m>[^']*)' \(not supported on pyJVM: (?P<reason>.*)\)")


def tier_e_status(jvm: dict, names: list[str]) -> str:
    """Owner answer 4. ``names`` are the import names of the module (``tkinter`` raises for ``_tkinter``)."""
    if jvm["kind"] == "attr":
        return "tier-e-ok" if jvm["value"] is False else "tier-e-wrong"
    if jvm["kind"] != "exc" or jvm["exc"] != "ModuleNotFoundError":
        return "tier-e-wrong"
    name = jvm.get("name")
    if not isinstance(name, str) or name not in names:
        return "tier-e-wrong"
    m = _NOT_SUPPORTED.fullmatch(jvm.get("text", ""))
    if m and m.group("m") == name and m.group("reason").strip():
        return "tier-e-ok"
    return "tier-e-generic"


def import_status(cpy: dict, jvm: dict) -> str:
    if jvm["kind"] in ("timeout", "crash"):
        return "import-fail"
    jvm_ok = jvm["kind"] == "ok"
    jvm_missing = jvm["kind"] == "exc" and jvm["exc"] in IMPORT_ERRORS
    if cpy["kind"] == "ok":
        return "ok" if jvm_ok else "import-fail"
    if cpy["kind"] == "exc" and cpy["exc"] in IMPORT_ERRORS:
        if jvm_ok:
            return "extra"
        return "absent-ok" if jvm_missing else "import-fail"
    return "cpython-error"


def module_import_status(statuses: dict[str, str]) -> str:
    """One word for a module's import names (not tier E)."""
    values = list(statuses.values())
    if any(v == "import-fail" for v in values):
        return "import-fail"
    if any(v == "not-run" for v in values):
        return "not-run"                # a name with no measurement is never read as ok
    if any(v == "cpython-error" for v in values):
        return "cpython-error"          # the reference side failed or hung: no verdict, and never "ok"
    if any(v == "absent-ok" for v in values):
        return "absent-ok"              # CPython lacks (part of) it on this OS too: posix on Windows, nt on Linux
    return "ok"


def worst(statuses, order) -> str:
    return min(statuses, key=lambda s: order.index(s))


def tier_e_module_status(statuses: dict[str, str]) -> str:
    return worst(list(statuses.values()), TIER_E_ORDER)


# ---------------------------------------------------------------------------------------------------------------------
# test results: pure rules

def parse_output(text: str, pty: bool = False) -> dict:
    """RESULT, SKIPREASON and SUMMARY lines of a runner's stdout. Under --pty the keywords are searched inside each line
    (curses output can precede a line without its own newline) and the last one wins, as run_cpython_test.parse does."""
    results: dict[str, str] = {}
    skipreasons: dict[str, str] = {}
    summaries: dict[str, str] = {}
    keyword = re.compile(r"(RESULT|SKIPREASON|SUMMARY) ")
    for line in text.split("\n"):
        line = line.rstrip("\r")
        if pty:
            m = None
            for m in keyword.finditer(line):
                pass
        else:
            m = keyword.match(line)
        if m is None:
            continue
        rest = line[m.end():]
        if m.group(1) == "RESULT":
            test_id, status = split_result(rest)
            results[test_id] = status
        elif m.group(1) == "SKIPREASON":
            test_id, reason = split_skipreason(rest)
            skipreasons[test_id] = reason
        else:
            name, _, summary = rest.partition(" ")
            summaries[name] = summary
    return {"results": results, "skipreasons": skipreasons, "summaries": summaries}


_MODULE_RESULT = re.compile(r"(\S+) ((?:import-error|skipped-module)\b.*)")
_TEST_RESULT = re.compile(r"(.+?) (ok|FAIL|ERROR|skipped|expected failure|unexpected success|deselected)")
_SKIP_ID = re.compile(r"(\S+(?: \([^()]*\))?)(?: (.*))?")


def split_result(rest: str) -> tuple[str, str]:
    """``<id> <status>`` of a RESULT line. The status is the last token(s) of a fixed vocabulary and the id is everything
    before it, so the id of a skipped subtest (``test.x.T.test_m (i=1)``, which pyjvm_regrtest prints because unittest
    reports the skip of a subtest under the subtest's own id) keeps its parameters. Module-level lines
    (``<module> import-error <Exc>``, ``<module> skipped-module <reason>``) are tried first: their free text could end
    in a word of the vocabulary."""
    m = _MODULE_RESULT.fullmatch(rest) or _TEST_RESULT.fullmatch(rest)
    if m:
        return m.group(1), m.group(2)
    test_id, _, status = rest.partition(" ")
    return test_id, status


def split_skipreason(rest: str) -> tuple[str, str]:
    """``<id> <reason>`` of a SKIPREASON line: the id is one token, plus a trailing ``(params)`` group of a subtest.
    (A reason that itself starts with a parenthesis after a plain id is read as parameters; folding drops them again.)"""
    m = _SKIP_ID.fullmatch(rest)
    return (m.group(1), m.group(2) or "") if m else (rest, "")


_SUBTEST_SUFFIX = re.compile(r"(\S+) \(.*\)")


def parent_test_id(test_id: str) -> str:
    m = _SUBTEST_SUFFIX.fullmatch(test_id)
    return m.group(1) if m else test_id


def fold_statuses(statuses: list[str]) -> str:
    """How the results printed under one test id and its subtests count as one test. A failing or erroring subtest fails
    the test (FAIL before ERROR); otherwise a parent ``ok`` line (printed when every subtest passed) is ok; otherwise it is
    skipped if any line says so (3.15 prints only ``<id> (i=1) skipped`` for a test with a skipped subtest, no parent line);
    otherwise the last line stands."""
    for wanted in ("FAIL", "ERROR", "ok", "skipped"):
        if wanted in statuses:
            return wanted
    return statuses[-1]


def fold_subtests(results: dict, skipreasons: dict) -> tuple[dict, dict]:
    """Fold subtest ids (``<test> (<params>)``) into their parent test, for the pass rate. Skip reasons of a folded test are
    joined with `` | `` (any impl-detail marker in them counts). Ids without parameters pass through unchanged, so folding
    is idempotent. The result JSON keeps the raw lines; only the rate folds them."""
    groups: dict[str, list[str]] = {}
    for test_id, status in results.items():
        groups.setdefault(parent_test_id(test_id), []).append(status)
    reasons: dict[str, list[str]] = {}
    for test_id, reason in skipreasons.items():
        parts = reasons.setdefault(parent_test_id(test_id), [])
        if reason not in parts:
            parts.append(reason)
    return ({k: fold_statuses(v) for k, v in groups.items()}, {k: " | ".join(v) for k, v in reasons.items()})


_IMPORT_FAILED = re.compile(r"^import of (\S+) failed: (\w+): (.*)$", re.M)


def classify_import_error(stderr: str) -> dict | None:
    """The cause of a ``RESULT <id> import-error`` (pyjvm_regrtest writes ``import of <m> failed: <Exc>: <text>`` to stderr).
    Known pyJVM gaps get a stable ``cause`` key (``imp-override-frozen-modules``: ``_imp._override_frozen_modules_for_tests``
    is missing, which every file using ``import_helper.import_fresh_module`` needs); everything else is ``other``."""
    m = _IMPORT_FAILED.search(stderr or "")
    if m is None:
        return None
    text = m.group(3)
    cause = next((key for needle, key in KNOWN_IMPORT_CAUSES if needle in text), "other")
    return {"module": m.group(1), "exc_type": m.group(2), "text": text[:200], "cause": cause}


def classify_outcome(timed_out: bool, results: dict, summaries: dict) -> str:
    if timed_out:
        return "timeout"
    if any(s.startswith("import-error") for s in results.values()):
        return "test-import-error"
    if summaries or any(s.startswith("skipped-module") for s in results.values()):
        return "ran"
    return "crash"


def is_c_variant(file_id: str, test_id: str, reason: str = "") -> bool:
    """True when the test of ``file_id`` (a result id such as ``test_heapq`` or ``test_asyncio.test_futures``) is a C-accelerator
    test (see C_ACCEL_MODULES): its class name matches C_ACCEL_CLASS, or pyJVM skipped it with a C_ACCEL_SKIP reason."""
    if file_id.split(".")[0] not in C_ACCEL_MODULES:
        return False
    parts = test_id.split(".")
    if len(parts) >= 3 and C_ACCEL_CLASS.fullmatch(parts[-2]):
        return True
    found = C_ACCEL_SKIP.search(reason) if reason else None
    # the reason must name this file's own C module (or say "C version"): a skip "requires _decimal" in test_functools is not one
    return found is not None and (C_ACCEL_MODULES[file_id.split(".")[0]] in found.group(0) or "C version" in found.group(0))


def pass_rate(cpy_results: dict, jvm_results: dict, jvm_skipreasons: dict, file_id: str = "") -> dict:
    """D, N and the impl-detail count of one test id (owner answer 1). Subtest lines are folded into their parent test first
    (fold_subtests), on both sides, so a test counts once whatever its subtests did: a parent whose subtests pyJVM skips as
    impl-detail leaves D instead of failing, and a CPython parent with a skipped subtest folds to skipped and leaves D.
    With ``file_id`` the C-variant tests among D and N are counted too (``Dc``, ``Nc``; ``D`` and ``N`` still include them)."""
    cpy_results, _ = fold_subtests(cpy_results, {})
    jvm_results, jvm_skipreasons = fold_subtests(jvm_results, jvm_skipreasons)
    d = n = impl = dc = nc = 0
    for test_id, status in cpy_results.items():
        if status != "ok":
            continue
        jvm_status = jvm_results.get(test_id)
        reason = jvm_skipreasons.get(test_id, "")
        if jvm_status == "skipped" and any(m in reason for m in IMPL_DETAIL_MARKERS):
            impl += 1
            continue
        d += 1
        c = bool(file_id) and is_c_variant(file_id, test_id, reason if jvm_status == "skipped" else "")
        dc += c
        if jvm_status == "ok":
            n += 1
            nc += c
    return {"D": d, "N": n, "impl_detail": impl, "rate": (n / d) if d else None, "Dc": dc, "Nc": nc}


def c_rows(table: list[dict], host: str) -> set[str]:
    """The rows of the table on ``host`` that have no test id of their own: the rows that take C-accelerator tests (D1)."""
    return {e["module"] for e in table if os_matches(e["os"], host) and not ids_for_entry(e, host)}


def charged_to(rows: set[str], module: str, test_id: str) -> str | None:
    """The C module that the C-accelerator tests of ``test_id`` (a test id of ``module``) are charged to, or None when the
    id keeps all its tests (D1): C_ACCEL_MODULES maps the id's test file to ``T``, ``T`` is not ``module`` and ``T`` is in ``rows``
    (``c_rows``)."""
    target = C_ACCEL_MODULES.get(test_id.split(".")[0])
    return target if target is not None and target != module and target in rows else None


def floor_counts(stats: dict, charged: bool) -> tuple[int, int]:
    """``(D, N)`` that the floor is judged on: without the C-accelerator tests when ``charged``, else all of them."""
    return (stats["D"] - stats["Dc"], stats["N"] - stats["Nc"]) if charged else (stats["D"], stats["N"])


def id_charges(per_module: dict[str, list[str]], rows: set[str]) -> dict[str, bool]:
    """Per test id: is it charged (``charged_to`` is not None) as a test id of the modules in ``per_module``? An id that belongs
    to two modules with different charges is an AuditError."""
    out: dict[str, bool] = {}
    for module, ids in per_module.items():
        for i in ids:
            charged = charged_to(rows, module, i) is not None
            if out.setdefault(i, charged) != charged:
                raise AuditError(f"test id {i} belongs to two modules with different C-accelerator charges (seen at {module})")
    return out


_PY_EXC_LINE = re.compile(r"[A-Za-z_][\w.]*(?:Error|Exception|Interrupt|Exit|Warning)(?::.*)?")


def uncaught_exception(jvm: dict) -> dict | None:
    """``{"exception", "text", "frame"}`` when a JVM side that printed no SUMMARY line ended on an uncaught Python exception:
    no JVM crash file, exit status 1 (a JVM that dies has no such status), and the saved stderr ends on a traceback (indented
    ``File`` frames, then an exception line at column 0). ``frame`` is the code line of the last frame. None otherwise."""
    if jvm.get("hs_err") or jvm.get("crash_logs") or jvm.get("returncode") != 1:
        return None
    lines = [ln.rstrip("\r") for ln in (jvm.get("stderr_tail") or "").split("\n")]
    while lines and not lines[-1].strip():
        lines.pop()
    if not lines or not _PY_EXC_LINE.fullmatch(lines[-1]):
        return None
    frames = [i for i, ln in enumerate(lines[:-1]) if ln.lstrip().startswith("File ") and ln.startswith(" ")]
    if not frames:
        return None
    exc, _, text = lines[-1].partition(":")
    code = lines[frames[-1] + 1].strip() if frames[-1] + 1 < len(lines) - 1 else ""
    return {"exception": exc, "text": text.strip(), "frame": code}


def refine_crash(jvm: dict) -> str:
    """``crash`` is a JVM that died (hs_err file, or no recognisable cause); a run that exits 1 on an uncaught Python exception
    before the runner prints its SUMMARY (``test_asyncio.test_runners``: ``_thread.interrupt_main()`` raises KeyboardInterrupt
    out of unittest) is a gap of the runtime, not a crash, and is ``uncaught-exception``."""
    return "uncaught-exception" if uncaught_exception(jvm) else "crash"


def id_status(result: dict | None, file_id: str = "", charged: bool = False) -> str:
    """Status of one test id from its result JSON (None: no file, ``not-run``). With ``charged`` (the id is charged to a C
    module, see ``charged_to``; ``file_id`` is the test id) the floor leaves out the C-accelerator tests (``floor_counts``)."""
    if result is None:
        return "not-run"
    cpy, jvm = result["cpython"], result["jvm"]
    if cpy["outcome"] in ("timeout", "crash"):
        return "cpython-error"             # the reference itself did not finish: a data fault, never silently ignored
    if cpy["outcome"] != "ran":
        return "no-data"
    if jvm["outcome"] == "crash":
        return refine_crash(jvm)
    if jvm["outcome"] != "ran":
        return jvm["outcome"]
    stats = pass_rate(cpy["results"], jvm["results"], jvm["skipreasons"], file_id)
    d, n = floor_counts(stats, charged)
    if d == 0:
        return "no-data"
    return "meets-floor" if n * FLOOR_DEN >= FLOOR_NUM * d else "below-floor"


def module_status(import_statuses: dict[str, str], test_statuses: dict[str, str]) -> str:
    """Status of a module that is not tier E, from its import statuses and the statuses of its test ids (a test id
    without a result file is ``not-run``). ``import-fail`` and ``absent-ok`` settle the module; ``no-test`` when the
    table lists no test id on this OS; otherwise the worst test id."""
    if import_statuses:
        imported = module_import_status(import_statuses)
        if imported in ("import-fail", "not-run", "cpython-error", "absent-ok"):
            return imported
    if not test_statuses:
        return "no-test"
    # A test id with no data (CPython passes no test of it on this OS: skipped as Windows-only, a missing helper module, ...)
    # has nothing to compare; it counts only when every id of the module is like that (A4 fix, see HANDOFF Q2 A4).
    measured = [s for s in test_statuses.values() if s != "no-data"]
    return worst(measured, TEST_ORDER) if measured else "no-data"


# ---------------------------------------------------------------------------------------------------------------------
# deselections, resources, lanes, corpus

def parse_deselect(text: str) -> list[str]:
    """Lines of ``name  # reason``; a line without a reason is an error (each deselection must say why)."""
    names = []
    for number, line in enumerate(text.splitlines(), 1):
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        name, hash_, reason = stripped.partition("#")
        if not hash_ or not reason.strip() or not name.strip():
            raise AuditError(f"deselect line {number} has no '# reason': {stripped!r}")
        if "," in name or " " in name.strip():
            raise AuditError(f"deselect line {number}: the name {name.strip()!r} may not hold a comma or a space")
        names.append(name.strip())
    return names


def corpus_resource_names(lib: Path) -> list[str]:
    """The corpus's own resource names: the strings assigned to ALL_RESOURCES and RESOURCE_NAMES in libregrtest."""
    for rel in ("libregrtest/utils.py", "libregrtest/cmdline.py"):
        path = lib / "test" / rel
        if not path.is_file():
            continue
        names: list[str] = []
        for node in ast.parse(path.read_text(encoding="utf-8")).body:
            if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id in ("ALL_RESOURCES", "RESOURCE_NAMES")
                                                    for t in node.targets):
                names.extend(c.value for c in ast.walk(node.value)
                             if isinstance(c, ast.Constant) and isinstance(c.value, str))
        if names:
            return names
    raise AuditError(f"{lib}: Lib/test/libregrtest names no ALL_RESOURCES or RESOURCE_NAMES: not a CPython Lib directory")


def corpus_resources(lib: Path) -> list[str]:
    known = set(corpus_resource_names(lib))
    chosen = [r for r in WANTED_RESOURCES if r in known]
    assert not set(chosen) & set(NEVER_RESOURCES)
    return chosen


def default_corpus() -> Path | None:
    env = os.environ.get("PYJVM_CPYTHON_LIB")
    if env:
        return Path(env)
    for cand in (Path("E:/cpython/Lib"), Path.home() / "cpython" / "Lib"):
        if cand.is_dir():
            return cand
    return None


def lane_python(lane: str, override: str | None = None) -> Path:
    if override:
        return Path(override)
    sub = Path("Scripts", "python.exe") if os.name == "nt" else Path("bin", "python")
    roots = [ROOT]
    if os.environ.get("PYJVM_MAIN"):
        roots.append(Path(os.environ["PYJVM_MAIN"]))
    try:
        r = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "--path-format=absolute", "--git-common-dir"],
                           capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL)
        if r.returncode == 0 and r.stdout.strip():
            roots.append(Path(r.stdout.strip()).parent)
    except (OSError, subprocess.SubprocessError):
        pass
    for root in roots:
        cand = root / f".venv{lane}" / sub
        if cand.is_file():
            return cand
    raise AuditError(f"no .venv{lane} interpreter found under {', '.join(str(r) for r in roots)}; pass --python")


# ---------------------------------------------------------------------------------------------------------------------
# child processes and the run lock

def kill_tree(proc: subprocess.Popen) -> None:
    """Kill a child and everything below it. Only our own child: its pid (Windows, taskkill /T) or its own session's
    process group (elsewhere; run_tree starts the child in a new session)."""
    if os.name == "nt":
        try:
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)], capture_output=True, timeout=60,
                           stdin=subprocess.DEVNULL)
        except (OSError, subprocess.SubprocessError):
            pass
    else:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except (ProcessLookupError, PermissionError):
            pass
    try:
        proc.kill()
    except OSError:
        pass


def _text(value) -> str:
    if value is None:
        return ""
    return value.decode("utf-8", "replace") if isinstance(value, bytes) else value


def run_tree(argv, env, timeout, cwd=None) -> subprocess.CompletedProcess:
    """subprocess.run with a timeout that kills the whole process tree; raises TimeoutExpired (with what was printed)."""
    extra = {} if os.name == "nt" else {"start_new_session": True}
    proc = subprocess.Popen(argv, env=env, cwd=cwd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            text=True, encoding="utf-8", errors="replace", **extra)
    try:
        out, err = proc.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        kill_tree(proc)
        try:
            out, err = proc.communicate(timeout=60)
        except subprocess.TimeoutExpired:
            for pipe in (proc.stdout, proc.stderr):
                with contextlib.suppress(OSError, ValueError):
                    pipe.close()
            out = err = ""
        raise subprocess.TimeoutExpired(argv, timeout, output=out, stderr=err) from None
    except BaseException:
        kill_tree(proc)
        proc.wait()
        raise
    return subprocess.CompletedProcess(argv, proc.returncode, out, err)


class RunLock:
    """The shared run lock (work/n0/RunLock.ps1 and run_lock.sh): up to PYJVM_LOCK_SLOTS (default 3) concurrent JVM runs.
    Slot files ``run.lock``, ``run.lock.2``, ``run.lock.3`` are created exclusively with the text ``<who> <pid> <time>`` and
    removed on exit only while they still hold that text. PYJVM_LOCK_EXCLUSIVE=1 takes every slot. Use as a context manager
    around one JVM run (build, probe, test file): the slot is released on every path."""

    def __init__(self, who: str, base: Path | None = None, slots: int | None = None, exclusive: bool | None = None,
                 poll: float | None = None):
        self.base = Path(base) if base is not None else default_lock_base()
        if not self.base.parent.is_dir():
            raise AuditError(f"run lock directory {self.base.parent} does not exist")
        self.slots = slots if slots is not None else int(os.environ.get("PYJVM_LOCK_SLOTS", "3"))
        self.exclusive = exclusive if exclusive is not None else os.environ.get("PYJVM_LOCK_EXCLUSIVE") == "1"
        self.poll = 10.0 if poll is None else poll
        self.text = f"{who} {os.getpid()} {datetime.datetime.now().astimezone().isoformat(timespec='seconds')}"
        self.held: list[Path] = []

    def slot_file(self, i: int) -> Path:
        return self.base if i == 1 else self.base.with_name(f"{self.base.name}.{i}")

    def _try(self, path: Path) -> bool:
        """Create the slot file; True when this run now owns it. Added to ``held`` before the text is written, so an interrupt
        between creation and the append cannot leave an orphan slot file (release removes only a file holding our text)."""
        try:
            fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            return False
        except PermissionError:
            if path.exists():       # Windows reports a slot file that is being deleted or held open this way
                return False
            raise                   # anything else (a read-only directory) is an error, not a busy slot
        self.held.append(path)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(self.text)
        return True

    def acquire(self) -> None:
        try:
            if self.exclusive:
                for i in range(1, self.slots + 1):
                    path = self.slot_file(i)
                    while not self._try(path):
                        time.sleep(self.poll)
                return
            while True:
                for i in range(1, self.slots + 1):
                    if self._try(self.slot_file(i)):
                        return
                time.sleep(self.poll)
        except BaseException:
            self.release()
            raise

    def release(self) -> None:
        for path in self.held:
            try:
                if path.read_text(encoding="utf-8") in (self.text, ""):     # "": created by us, interrupted before the write
                    path.unlink()
            except (FileNotFoundError, PermissionError):     # gone, or held open by another process: not ours, leave it
                pass
        self.held = []

    def __enter__(self):
        self.acquire()
        return self

    def __exit__(self, *exc):
        self.release()
        return False


def default_lock_base() -> Path:
    if os.environ.get("PYJVM_LOCK"):
        return Path(os.environ["PYJVM_LOCK"])
    if os.environ.get("PYJVM_WORK"):
        return Path(os.environ["PYJVM_WORK"]) / "run.lock"
    raise AuditError("no run lock: set PYJVM_WORK (Windows: the pyjvm-work folder) or PYJVM_LOCK (WSL: the path of run.lock)")


# ---------------------------------------------------------------------------------------------------------------------
# running things

_RCT = None


def run_cpython_test_module():
    """tools/run_cpython_test.py, loaded once (it imports the compiler; the pure functions above do not need it)."""
    global _RCT
    if _RCT is None:
        sys.path.insert(0, str(ROOT))
        spec = importlib.util.spec_from_file_location("run_cpython_test", TOOLS / "run_cpython_test.py")
        _RCT = importlib.util.module_from_spec(spec)
        sys.modules["run_cpython_test"] = _RCT
        spec.loader.exec_module(_RCT)
    return _RCT


def build_cache_root() -> Path:
    return Path(os.environ.get("PYJVM_BUILD_CACHE") or Path.home() / ".cache" / "pyjvm-build")


def clean_env(**extra) -> dict:
    env = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"}
    env["PYTHONIOENCODING"] = "utf-8"
    env.update(extra)
    return env


def timestamp() -> str:
    return datetime.datetime.now().astimezone().isoformat(timespec="seconds")


def write_json(path: Path, data) -> None:
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(data, indent=1), encoding="utf-8")
    os.replace(tmp, path)


def side_record(timed_out: bool, proc, wall: float, pty: bool, stderr_extra: str = "", hs_err: str = "") -> dict:
    stdout = _text(proc.stdout if proc is not None else None)
    stderr = _text(proc.stderr if proc is not None else None) + stderr_extra
    parsed = parse_output(stdout, pty)
    outcome = classify_outcome(timed_out, parsed["results"], parsed["summaries"])
    record = {
        "outcome": outcome,
        "wall": round(wall, 1),
        "returncode": proc.returncode if proc is not None else None,
        "results": parsed["results"],
        "skipreasons": parsed["skipreasons"],
        "summary": parsed["summaries"],
        "import_error": classify_import_error(stderr) if outcome == "test-import-error" else None,
        "stderr_tail": stderr[-3000:],
    }
    if hs_err:
        record["hs_err"] = hs_err
    return record


def hs_err_text(cwd: Path) -> str:
    for path in sorted(cwd.glob("hs_err_pid*.log")):
        try:
            return "\n".join(path.read_text(encoding="utf-8", errors="replace").splitlines()[:40])
        except OSError:
            return path.name
    return ""


# unittest's verbose start of a test: ``<method> (<dotted id>)`` (a docstring adds its first line after a newline), then
# `` ... ``; the line starts at column 0 (subtest lines are indented and never start a test)
_STARTED = re.compile(r"^(\S+) \(([A-Za-z_][\w.]*)\)(?:\n[^\n]*?)? \.\.\.(?= |\n|$)", re.M)
_STATUS = r"(?:ok|FAIL|ERROR|skipped|expected failure|unexpected success)"
_OWN_RESULT = re.compile(r" ?" + _STATUS + r"\b")                      # right after `` ... `` on the same line
_LATER_RESULT = re.compile(r"^(?:ok|FAIL|ERROR|skipped\b.*|expected failure|unexpected success)$", re.M)   # column 0
VERBOSE_TIMEOUT = 900


def last_started_test(text: str) -> str | None:
    """The id of the last test a ``-v`` run started (``test_m (test.test_x.T.test_m) ... ``) when that test has no result
    yet, i.e. the one that hung. ``text`` is the runner's stderr (the unittest stream), not stdout. A test is finished only by
    its own result right after `` ... `` on the same line, or by a later line at column 0 that is a bare result word; the
    indented lines of its subtests (``  test_m (...) (i=0) ... FAIL``) never finish it. None when no test started, when the
    last one finished (the hang was in a fixture between tests), or when the method name is not the id's last part."""
    return started_test(text)[0]


_SUBTEST_RESULT = re.compile(r"^[ \t]+\S.*\.\.\. ?" + _STATUS + r"\b", re.M)


def started_test(text: str) -> tuple[str | None, bool]:
    """``(id, ambiguous)``: see last_started_test. ``ambiguous`` is True when the open test's output already holds indented
    subtest result lines: unittest prints no parent line for a test with a failed or skipped subtest, so "hung in a later
    subtest" and "finished, then a fixture hung" (the next class's setUpClass, tearDownClass, tearDownModule) look the same;
    nothing is named then."""
    last = None
    for last in _STARTED.finditer(text):
        pass
    if last is None or last.group(1) != last.group(2).rsplit(".", 1)[-1]:
        return None, False
    rest = text[last.end():]
    first, _, later = rest.partition("\n")
    if _OWN_RESULT.match(first) or _LATER_RESULT.search(later):
        return None, False
    if _SUBTEST_RESULT.search(later):
        return None, True
    return last.group(2), False


def split_test_id(stuck_id: str, test_id: str, test_dir: Path | None = None) -> tuple[str, str] | None:
    """``(module, qualname)`` of ``test.<test_id>...<module>.<Class>[.<Inner>].<method>``: the module is the id's own module
    or a submodule of it (a file or package of the corpus under it, when ``test_dir`` is given), otherwise None."""
    name = stuck_id.split(" (")[0]
    id_parts = test_id.split(".")
    parts = name.split(".")
    if parts[:1 + len(id_parts)] != ["test", *id_parts]:
        return None
    module, rest = parts[:1 + len(id_parts)], parts[1 + len(id_parts):]
    while test_dir is not None and len(rest) > 2:
        base = test_dir.joinpath(*module[1:], rest[0])
        if base.with_suffix(".py").is_file() or (base / "__init__.py").is_file():
            module.append(rest.pop(0))
        else:
            break
    if len(rest) < 2:
        return None
    return module[-1], ".".join(rest)


def deselect_entry(stuck_id: str, test_id: str, test_dir: Path | None = None) -> str | None:
    """The guard's ``module:Class.method`` form (``module:Outer.Inner.method`` for nested classes: the guard matches
    ``__qualname__``), module being the last component of the test module's name; a subtest suffix ``(i=1)`` is dropped."""
    split = split_test_id(stuck_id, test_id, test_dir)
    return f"{split[0]}:{split[1]}" if split else None


def keep_crash_logs(cwd: Path, crashes: Path, host: str, lane: str, test_id: str) -> list[str]:
    """Move every ``hs_err_pid*.log`` of a per-id working directory to ``<crashes>/<os>-<lane>-<id>-<n>.log`` (n counts
    from 1 over the files already kept for that id) and return the new paths."""
    found = sorted(cwd.glob("hs_err_pid*.log"))
    if not found:
        return []
    crashes.mkdir(parents=True, exist_ok=True)
    kept = []
    for path in found:
        n = 1
        while (target := crashes / f"{host}-{lane}-{test_id}-{n}.log").exists():
            n += 1
        shutil.copyfile(path, target)
        path.unlink()
        kept.append(str(target))
    return kept


def run_side(fn, python, env, args, timeout: int, pty: bool, cwd: Path, verbose: bool = False) -> dict:
    """One runner process on one side: never raises for a hang or a dying JVM, which are outcomes."""
    start = time.monotonic()
    timed_out, proc = False, None
    try:
        proc = fn(str(python), env, args, timeout)
    except subprocess.TimeoutExpired as exc:
        timed_out = True
        proc = subprocess.CompletedProcess(exc.cmd, None, exc.output, exc.stderr)
    record = side_record(timed_out, proc, time.monotonic() - start, pty, hs_err=hs_err_text(cwd))
    if verbose:
        # the unittest stream is stderr (stdout carries a test's own prints); a pty merges both into stdout
        text = (_text(proc.stdout) + "\n" + _text(proc.stderr)) if pty else _text(proc.stderr)
        record["last_started"], ambiguous = started_test(text.replace("\r", ""))
        if ambiguous:
            record["ambiguous"] = True
    return record


def attempt_summary(kind: str, deselect: list[str], **sides) -> dict:
    out = {"kind": kind, "deselect": len(deselect)}
    for name, rec in sides.items():
        out[name] = {"outcome": rec["outcome"], "wall": rec["wall"]}
        for key in ("last_started", "crash_logs"):
            if rec.get(key):
                out[name][key] = rec[key]
    return out


def measure_id(run, test_id: str, deselect: list[str], add_deselect, timeout: int,
               verbose_timeout: int = VERBOSE_TIMEOUT, test_dir: Path | None = None) -> dict:
    """Both sides of one test id, with the hang rule of plan section A3. ``run(side, deselect, verbose, timeout)`` returns a
    side record (side is ``cpython`` or ``jvm``); ``add_deselect(entry)`` appends a line to deselect.txt.

    A pyJVM timeout is rerun once with ``-v`` and ``verbose_timeout``; the last test it started is the stuck test, which is
    deselected (on both sides, as the list is shared) and the id runs once more on both sides: a second timeout is final.
    No stuck test can be named (the -v rerun finished, or no test was open) -> nothing is deselected and the timeout stands.
    Every attempt is kept in ``attempts``; ``hang`` says what was found. A crash is never retried."""
    deselect = list(deselect)
    attempts = []

    def both(kind):
        cpy = run("cpython", deselect, False, timeout)
        jvm = run("jvm", deselect, False, timeout)
        attempts.append(attempt_summary(kind, deselect, cpython=cpy, jvm=jvm))
        return cpy, jvm

    cpython, jvm = both("initial")
    hang = None
    if jvm["outcome"] == "timeout":
        probe = run("jvm", deselect, True, verbose_timeout)
        attempts.append(attempt_summary("verbose", deselect, jvm=probe))
        stuck = probe.get("last_started")
        hang = {"stuck_test": stuck, "deselected": None}
        if probe.get("ambiguous"):
            hang["ambiguous"] = True
        if probe["outcome"] != "timeout":
            hang["note"] = f"the -v rerun did not time out (outcome {probe['outcome']}): no stuck test named, nothing deselected"
        elif probe.get("ambiguous"):
            hang["note"] = ("the stuck test is ambiguous after a subtest result (no parent line is printed, so a hang in a later "
                            "subtest and in a fixture look the same): nothing deselected, the timeout stands")
        elif not stuck:
            hang["note"] = "no stuck test could be named from the -v output (no test was open): nothing deselected"
        else:
            entry = deselect_entry(stuck, test_id, test_dir)
            if entry is None:
                hang["note"] = (f"the started test {stuck!r} is not a module:Class.method of the id test.{test_id} "
                                f"(or a submodule): nothing deselected")
            elif entry in deselect:
                hang["note"] = f"{entry} is already deselected and the id still hangs: nothing added"
            else:
                add_deselect(entry)
                deselect.append(entry)
                hang["deselected"] = entry
                cpython, jvm = both("after-deselect")
    result = {"outcome": jvm["outcome"], "cpython": cpython, "jvm": jvm, "attempts": attempts, "deselect": deselect}
    if hang:
        result["hang"] = hang
    crash = [p for rec in (cpython, jvm) for p in rec.get("crash_logs", [])]
    if crash:
        result["crash_logs"] = crash
    return result


def ticket_order(entries: list[dict], per_module: dict[str, list[str]], order: str = "ticket") -> list[str]:
    """The test ids in run order. ``table``: the entries as given. ``ticket`` (plan A3): tiers B, C, D, A (then E), inside a
    tier the table's order with proposed-tier entries after the roadmap's own; then test_asyncio.*, test_socket,
    test_subprocess, test_signal and test_os.* last, in that order, whatever their tier."""
    if order == "ticket":
        rank = {tier: i for i, tier in enumerate("BCDAE")}
        entries = sorted(entries, key=lambda e: (rank.get(e["tier"], len(rank)), bool(e.get("proposed"))))   # stable: table order
    ids: list[str] = []
    for entry in entries:
        ids.extend(i for i in per_module[entry["module"]] if i not in ids)
    if order != "ticket":
        return ids
    tail = [lambda i: i.startswith("test_asyncio"), lambda i: i == "test_socket", lambda i: i == "test_subprocess",
            lambda i: i == "test_signal", lambda i: i == "test_os" or i.startswith("test_os.")]
    last = [i for match in tail for i in ids if match(i)]
    return [i for i in ids if i not in last] + last


def append_progress(path: Path, test_id: str, start: str, end: str, status: str, elapsed: float) -> None:
    with open(path, "a", encoding="utf-8", newline="\n") as f:
        f.write(f"{start} {end} {test_id} {status} {elapsed:.0f}s\n")


def write_not_run(path: Path, ids: list[str]) -> None:
    """``not-run-<os>-<lane>.txt`` in the out directory: the ids the budget cut off, in run order, one per line. Removed when
    nothing is left (a resumed run runs them: an id without a result JSON is not run)."""
    if ids:
        path.write_text("\n".join(ids) + "\n", encoding="utf-8", newline="\n")
    elif path.exists():
        path.unlink()


def append_deselect_line(path: Path, entry: str, reason: str) -> None:
    text = path.read_text(encoding="utf-8")
    prefix = "" if text.endswith("\n") or not text else "\n"
    with open(path, "a", encoding="utf-8", newline="\n") as f:
        f.write(f"{prefix}{entry}  # {reason}\n")


def probe_run(argv, env, timeout, label, lock_who=None) -> tuple[dict, int]:
    """One probe process: a timeout is repeated once; both attempts are counted."""
    attempts = 0
    while True:
        attempts += 1
        try:
            if lock_who:
                with RunLock(lock_who):
                    proc = run_tree(argv, env, timeout)
            else:
                proc = run_tree(argv, env, timeout)
        except subprocess.TimeoutExpired:
            if attempts >= 2:
                return {"kind": "timeout"}, attempts
            continue
        return parse_probe_output(proc.stdout, label, proc.returncode, proc.stderr), attempts


BUILD_TIMEOUT = 3600
_WARM_CODE = ("import sys; from pathlib import Path; sys.path.insert(0, sys.argv[1]); "
              "from pyjvm315.selfhost import cached_build; cached_build(Path(sys.argv[2]), selfhosted=True)")


def warm_build(python: Path, lane: str, timeout: int = BUILD_TIMEOUT) -> None:
    """Fill the build cache in a child process (the lane's python, under a run-lock slot) so that the cold build, whose
    java launch has no timeout of its own (pyjvm315.selfhost.cached_build), is bounded here: on expiry the child's whole
    tree is killed and the audit stops. Later cached_build calls in this process are cache hits."""
    with RunLock(f"A1 build {lane}"):
        try:
            proc = run_tree([str(python), "-c", _WARM_CODE, str(ROOT), str(build_cache_root())], clean_env(), timeout)
        except subprocess.TimeoutExpired:
            raise AuditError(f"the build of the lane {lane} cache did not finish in {timeout} s (child tree killed)") from None
    if proc.returncode != 0:
        raise AuditError(f"the build of the lane {lane} cache failed (exit {proc.returncode}): {(proc.stderr or '')[-1500:]}")


def link_directory(link: Path, target: Path) -> None:
    """``link`` -> ``target`` as a directory symlink; on Windows without the symlink privilege, a directory junction
    (``mklink /J``, which needs no privilege), as the plan's S4 fallback."""
    try:
        link.symlink_to(target, target_is_directory=True)
    except OSError:
        if os.name != "nt":
            raise
        proc = subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(target)], capture_output=True, text=True,
                              timeout=30)
        if proc.returncode != 0:
            raise AuditError(f"cannot link {link} to {target}: symlink refused and mklink /J failed: "
                             f"{(proc.stdout + proc.stderr).strip()}") from None


def pty_run_in(rct, argv, env, timeout, cwd: Path):
    """The pty branch of run_cpython_test._run, which has no cwd parameter, with the per-id working directory."""
    require_posix()
    spec = importlib.util.spec_from_file_location("pty_run", rct.PTY_RUN)
    pty_run = importlib.util.module_from_spec(spec)
    sys.modules.setdefault("pty_run", pty_run)
    spec.loader.exec_module(pty_run)
    res = pty_run.run(argv, timeout=timeout, env=dict(env, TERM="xterm"), cwd=str(cwd))
    text = res.output.decode("utf-8", "replace")
    if res.timed_out:
        raise subprocess.TimeoutExpired(argv, timeout, output=text)     # what the pty drained: the -v rerun names the hang from it
    return subprocess.CompletedProcess(argv, res.returncode, text, "")


def require_posix() -> None:
    if os.name != "posix":
        raise AuditError("--pty needs a POSIX system")


def jvm_argv(python: Path, runtime_dir: Path, stage1: Path, classes: Path, class_name: str, args: list[str]):
    """The java command line of tools/run_cpython_test.py: run_jvm."""
    from pyjvm315.hostver import reference_stdlib, reference_version
    classpath = os.pathsep.join([str(classes), str(runtime_dir), str(stage1)])
    env = clean_env(PYJVM_LANG_VERSION="%d.%d" % reference_version(str(python)),
                    PYJVM_STDLIB=os.environ.get("PYJVM_STDLIB") or reference_stdlib(str(python)))
    argv = ["java", "--enable-native-access=ALL-UNNAMED", "-Xss64m", "-Dstdout.encoding=UTF-8", "-Dstderr.encoding=UTF-8",
            "-cp", classpath, "pyjvm315.runtime.Launcher", class_name, *args]
    return argv, env


# ---------------------------------------------------------------------------------------------------------------------
# subcommand: imports

TSV_COLUMNS = ("module", "tier", "name", "cpython", "jvm", "status", "attempts", "detail")


def cell(result: dict) -> str:
    kind = result["kind"]
    if kind == "ok":
        return "OK"
    if kind == "exc":
        return result["exc"]
    if kind == "attr":
        return str(result["value"])
    return kind


def detail_of(result: dict) -> str:
    if result["kind"] == "exc":
        return f"name={result['name']!r} {result['text']}"
    if result["kind"] == "crash":
        return f"returncode={result.get('returncode')} {result.get('stderr', '')}"
    return ""


def tsv_line(values) -> str:
    return "\t".join(" ".join(str(v).split()) for v in values)


def read_tsv_rows(path: Path) -> list[list[str]]:
    if not path.is_file():
        return []
    lines = path.read_text(encoding="utf-8").splitlines()
    return [line.split("\t") for line in lines[1:] if line]


def import_jobs(entries: list[dict]) -> list[tuple[dict, str, str]]:
    jobs = []
    for entry in entries:
        for name in entry["imports"]:
            jobs.append((entry, name, name))
        for name in entry.get("attrs", []):
            jobs.append((entry, name, "attr:" + name))
    return jobs


def cmd_imports(ns) -> int:
    host = host_os()
    entries = select_entries(load_table(), ns.only)
    python = lane_python(ns.lane, ns.python)
    timeout = ns.timeout or IMPORT_TIMEOUT
    out = Path(ns.out)
    out.mkdir(parents=True, exist_ok=True)
    rct = run_cpython_test_module()
    from pyjvm315.classfile import DEFAULT_TARGET
    from pyjvm315.driver import compile_file
    from pyjvm315.selfhost import cached_build
    rows: dict[tuple[str, str], list[str]] = {}
    by_module: dict[str, dict[str, str]] = {}
    with tempfile.TemporaryDirectory(prefix="phase4-probe-") as td:
        classes = Path(td) / "classes"
        compile_file(PROBE, classes, "RunProbe", target=DEFAULT_TARGET)
        warm_build(python, ns.lane)
        with RunLock(f"A1 imports {ns.lane} build"):
            runtime_dir, stage1 = cached_build(build_cache_root(), selfhosted=True)     # a cache hit after the warm-up
        for entry, name, arg in import_jobs(entries):
            label = arg[5:] if arg.startswith("attr:") else arg
            cpy, c_attempts = probe_run([str(python), str(PROBE), arg], clean_env(), timeout, label)
            argv, jenv = jvm_argv(python, runtime_dir, stage1, classes, "RunProbe", [arg])
            jvm, j_attempts = probe_run(argv, jenv, timeout, label, lock_who=f"A1 imports {ns.lane} {name}")
            if entry["tier"] == "E":
                status = tier_e_status(jvm, entry["imports"] + entry.get("attrs", []))
            else:
                status = import_status(cpy, jvm)
            by_module.setdefault(entry["module"], {})[name] = status
            rows[(entry["module"], name)] = [entry["module"], entry["tier"], name, cell(cpy), cell(jvm), status,
                                             f"{c_attempts}/{j_attempts}", detail_of(jvm)]
            print(f"{entry['tier']} {entry['module']} {name}: cpython {cell(cpy)} jvm {cell(jvm)} -> {status}", flush=True)
    path = out / f"imports-{host}-{ns.lane}.tsv"
    old = {(r[0], r[2]): r for r in read_tsv_rows(path) if len(r) >= 3}
    old.update({k: [str(c) for c in v] for k, v in rows.items()})
    order = {(e["module"], n): i for i, (e, n, _) in enumerate(import_jobs(load_table()))}
    merged = sorted(old.values(), key=lambda r: order.get((r[0], r[2]), len(order)))
    path.write_text("\n".join([tsv_line(TSV_COLUMNS)] + [tsv_line(r) for r in merged]) + "\n", encoding="utf-8", newline="\n")
    print(f"wrote {path} ({len(rows)} rows measured, {len(merged)} in the file)")
    for entry in entries:
        statuses = by_module.get(entry["module"], {})
        summary = tier_e_module_status(statuses) if entry["tier"] == "E" else module_import_status(statuses)
        print(f"MODULE {entry['module']} tier {entry['tier']}: {summary}")
    return 0


# ---------------------------------------------------------------------------------------------------------------------
# subcommand: tests

def refuse_default_corpus(lane: str) -> AuditError:
    tag = CORPUS_TAGS.get(lane, f"<tag of lane {lane}>")
    return AuditError(
        f"lane {lane} needs the Lib/test tree of its own CPython version: the default corpus is the 3.15 checkout. "
        f"Fetch the tag {tag} (a dev-time download, kept outside the repository, owner answer 6) into "
        rf"E:\pyjvm-work\corpus\{tag}\Lib (Windows) or ~/pyjvm-work/corpus/{tag}/Lib (WSL) and pass it with --corpus.")


def load_results(rdir: Path) -> dict[str, dict]:
    out = {}
    if rdir.is_dir():
        for path in sorted(rdir.glob("*.json")):
            out[path.stem] = json.loads(path.read_text(encoding="utf-8"))
    return out


def module_lines(entries: list[dict], per_module: dict[str, list[str]], results: dict, table: list[dict], host: str) -> list[str]:
    """The ``MODULE <m> tier <t>: <status> (<id>=<status>, ...)`` lines of the ``tests`` subcommand. ``results`` maps a test id to
    its result JSON (None or absent: ``not-run``); the statuses apply the C-accelerator charge of D1."""
    rows = c_rows(table, host)
    lines = []
    for entry in entries:
        statuses = {i: id_status(results.get(i), i, charged_to(rows, entry["module"], i) is not None)
                    for i in per_module[entry["module"]]}
        lines.append(f"MODULE {entry['module']} tier {entry['tier']}: {module_status({}, statuses)} "
                     f"({', '.join(f'{k}={v}' for k, v in statuses.items())})")
    return lines


def load_json_or_none(path: Path):
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None


class BudgetClock:
    """Wall time spent on one (os, lane) over all invocations: ``<out>/budget-<os>-<lane>.json`` holds the seconds of the
    earlier runs; ``--budget-hours`` is the total, so a resume gets what is left. ``--reset-budget`` starts from zero."""

    def __init__(self, path: Path, reset: bool = False):
        self.path = path
        self.before = 0.0
        self.active = False         # set once the arguments are accepted
        if not reset and path.is_file():
            self.before = float(json.loads(path.read_text(encoding="utf-8")).get("spent_seconds", 0.0))
        self.start = time.monotonic()

    def elapsed(self) -> float:
        return self.before + (time.monotonic() - self.start)

    def save(self) -> None:
        if self.active and self.path.parent.is_dir():       # a run refused before it started writes nothing
            write_json(self.path, {"spent_seconds": round(self.elapsed(), 1), "updated": timestamp()})


def refresh_not_run(ns, host: str) -> None:
    """Rebuild ``not-run-<os>-<lane>.txt`` from disk: every id of the whole table on this OS (ignoring --only) without a result
    JSON, in run order; the file goes away only when there is none. Runs on every exit path of ``tests``."""
    if not Path(ns.out).is_dir():
        return
    try:
        corpus = Path(ns.corpus) if ns.corpus else default_corpus()
        entries = load_table()
        per_module, _ = resolve_tests(entries, corpus / "test", host)
        ids = ticket_order(entries, per_module, ns.order)
    except (AuditError, OSError, TypeError):
        return          # nothing to rebuild from (no corpus): leave the file as it is
    rdir = Path(ns.out) / f"tests-{host}-{ns.lane}"
    write_not_run(Path(ns.out) / f"not-run-{host}-{ns.lane}.txt", [i for i in ids if not (rdir / f"{i}.json").is_file()])


def cmd_tests(ns) -> int:
    host = host_os()
    out = Path(ns.out)
    clock = BudgetClock(out / f"budget-{host}-{ns.lane}.json", reset=ns.reset_budget)
    try:
        return _cmd_tests(ns, host, clock)
    finally:
        clock.save()
        if clock.active:
            refresh_not_run(ns, host)


def _cmd_tests(ns, host: str, clock: BudgetClock) -> int:
    corpus_given = bool(ns.corpus)
    if ns.lane != "315" and (not corpus_given):
        raise refuse_default_corpus(ns.lane)
    corpus = Path(ns.corpus) if corpus_given else default_corpus()
    if corpus is None:
        raise AuditError("no corpus: pass --corpus (the Lib directory of a CPython checkout) or set PYJVM_CPYTHON_LIB")
    test_dir = corpus / "test"
    if not test_dir.is_dir():
        raise AuditError(f"{corpus} has no Lib/test: not a CPython Lib directory")
    table = load_table()
    entries = select_entries(table, ns.only)
    per_module, dropped = resolve_tests(entries, test_dir, host)
    charge = id_charges(per_module, c_rows(table, host))
    for module, test_id in dropped:
        print(f"dropped: proposed-tier module {module}: test id {test_id!r} is not in the corpus {corpus}", flush=True)
    deselect = parse_deselect(DESELECT_PATH.read_text(encoding="utf-8"))
    resources = corpus_resources(corpus)
    python = lane_python(ns.lane, ns.python)
    timeout = ns.timeout or TEST_TIMEOUT
    rdir = Path(ns.out) / f"tests-{host}-{ns.lane}"
    rdir.mkdir(parents=True, exist_ok=True)
    clock.active = True
    cwd_root = Path(ns.out) / f"cwd-{host}-{ns.lane}"      # per-id working directories (hs_err logs land here), removed per id
    cwd_root.mkdir(parents=True, exist_ok=True)
    crashes_dir = Path(ns.out) / "crashes"
    progress = Path(ns.out) / f"progress-{host}-{ns.lane}.log"
    budget = ns.budget_hours * 3600 if ns.budget_hours else None
    pty_ids = {i for e in entries if e.get("pty") for i in per_module[e["module"]]}
    ids = ticket_order(entries, per_module, ns.order)
    rct = run_cpython_test_module()
    with tempfile.TemporaryDirectory(prefix="phase4-tests-") as td:
        work = Path(td)
        path_dir = work / "path"
        path_dir.mkdir()
        link_directory(path_dir / "test", test_dir)
        warm_build(python, ns.lane)
        runner = work / "regrtest_guard.py"
        runner.write_text(SHIM + GUARD.read_text(encoding="utf-8"), encoding="utf-8", newline="\n")
        rct.RUNNER = runner
        base_env = clean_env(PYTHONPATH=str(path_dir), PYJVM_CPYTHON_LIB=str(corpus), C1_TOOLS=str(TOOLS),
                             C1_RESOURCES=",".join(resources), C1_DESELECT=",".join(deselect))
        for name in ("C1_ALLOW", "C1_DESELECT_FILE"):
            base_env.pop(name, None)
        orig_run = rct._run

        def make_run(cwd: Path):
            def run(argv, env, run_timeout):
                if rct.PTY:
                    return pty_run_in(rct, argv, env, run_timeout, cwd)
                return run_tree(argv, env, run_timeout, cwd=cwd)
            return run
        def add_deselect(entry: str) -> None:
            append_deselect_line(DESELECT_PATH, entry, f"hang on pyJVM, {datetime.date.today().isoformat()}")
            deselect.append(entry)

        try:
            for index, test_id in enumerate(ids, 1):
                path = rdir / f"{test_id}.json"
                if path.is_file() and not ns.redo:
                    print(f"[{index}/{len(ids)}] {test_id}: kept ({id_status(load_json_or_none(path), test_id, charge[test_id])})", flush=True)
                    continue
                if budget is not None and clock.elapsed() >= budget:
                    continue                        # never started: no result file, so it is in not-run-<os>-<lane>.txt
                cwd = Path(tempfile.mkdtemp(prefix="run-", dir=cwd_root))
                rct._run = make_run(cwd)
                pty = test_id in pty_ids
                started, t0 = timestamp(), time.monotonic()

                def run(side, current, verbose, side_timeout, test_id=test_id, cwd=cwd, pty=pty):
                    rct.PTY = pty
                    env = dict(base_env, C1_DESELECT=",".join(current))
                    args = (["-v"] if verbose else []) + [f"test.{test_id}"]
                    if side == "cpython":
                        rec = run_side(rct.run_cpython, python, env, args, side_timeout, pty, cwd, verbose)
                    else:
                        def locked_jvm(py, jenv, jargs, jtimeout):
                            with RunLock(f"A1 tests {ns.lane} {test_id}"):
                                return rct.run_jvm(py, jenv, jargs, jtimeout)
                        rec = run_side(locked_jvm, python, env, args, side_timeout, pty, cwd, verbose)
                        logs = keep_crash_logs(cwd, crashes_dir, host, ns.lane, test_id)
                        if logs:
                            rec["crash_logs"] = logs
                    return rec

                result = {"id": test_id, "host_os": host, "lane": ns.lane, "timeout": timeout, "pty": pty}
                result.update(measure_id(run, test_id, deselect, add_deselect, timeout, test_dir=test_dir))
                result["finished"] = timestamp()
                result["resources"] = resources
                write_json(path, result)
                shutil.rmtree(cwd, ignore_errors=True)
                status = id_status(result, test_id, charge[test_id])
                append_progress(progress, test_id, started, result["finished"], status, time.monotonic() - t0)
                clock.save()
                print(f"[{index}/{len(ids)}] {test_id}: {status} (cpython {result['cpython']['outcome']} "
                      f"{result['cpython']['wall']}s, jvm {result['jvm']['outcome']} {result['jvm']['wall']}s, "
                      f"{len(result['attempts'])} attempts)", flush=True)
        finally:
            rct._run = orig_run
    if budget is not None and clock.elapsed() >= budget:
        print(f"budget of {ns.budget_hours} h used up ({clock.elapsed() / 3600:.2f} h spent over all runs); "
              f"the ids without a result are listed in not-run-{host}-{ns.lane}.txt", flush=True)
    results = {i: load_json_or_none(rdir / f"{i}.json") for ids_of in per_module.values() for i in ids_of}
    for line in module_lines(entries, per_module, results, table, host):
        print(line)
    return 0


# ---------------------------------------------------------------------------------------------------------------------
# subcommand: report (Q2 A4). Pure data processing: reads <out>/tests-<os>-315/*.json, <out>/imports-<os>-<lane>.tsv and
# <out>/deselect.txt, writes <out>/GAPS.md and <out>/gaps.json. No JVM, no network, no clock: the same inputs give the same bytes.

REPORT_HOSTS = ("windows", "linux")
REPORT_LANES = ("313", "314", "315")
TEST_LANE = "315"
TIER_ORDER = "BCDAE"                                   # ticket order of plan section 6 rule 3 (tier B, C, D, A, then E)
CLUSTER_TEXT = 60
GAP_CLASSES = ("import", "test-import", "crash", "uncaught-exception", "timeout", "below-floor", "tier-e", "not-run",
               "no-data", "cpython-error")
GAP_CLASS_OF = {"import-fail": "import", "test-import-error": "test-import", "crash": "crash",
                "uncaught-exception": "uncaught-exception", "timeout": "timeout", "below-floor": "below-floor",
                "tier-e-generic": "tier-e", "tier-e-wrong": "tier-e", "not-run": "not-run", "no-data": "no-data",
                "cpython-error": "cpython-error"}
NOT_GAPS = ("meets-floor", "absent-ok", "no-test", "tier-e-ok", "n/a")
TIER_TITLES = {"A": "A: no work (CPython's Python fallback)", "B": "B: JDK-backed Java", "C": "C: written from scratch",
               "D": "D: OS through Panama FFM", "E": "E: explicitly unsupported"}
ROADMAP_DONE = {"_curses": "done, N6", "_sqlite3": "done, N6", "_ctypes": "done, N6"}      # ROADMAP.md, tier D row


def import_rows(path: Path) -> dict | None:
    """``{(module, name): row}`` of an imports TSV, or None when the file does not exist (every name is then ``not-run``)."""
    if not path.is_file():
        return None
    rows = {}
    for raw in read_tsv_rows(path):
        raw = raw + [""] * (len(TSV_COLUMNS) - len(raw))
        rows[(raw[0], raw[2])] = dict(zip(TSV_COLUMNS, raw))
    return rows


# test files that cannot be imported without a module pyJVM lacks (read from the corpus: test_json/__init__.py line 14 assigns
# ``cjson.JSONDecodeError`` and ``cjson`` is None when ``import_fresh_module('json', fresh=['_json'])`` has no ``_json``)
TEST_NEEDS = {"test_json": "`_json` (test_json/__init__.py:14)"}
MOVED_TESTS = {"test_cprofile": "moved to test_profiling in CPython 3.15"}      # ids the corpus no longer has, with where they went


def report_ids(entry: dict, host: str, test_dir: Path | None, have) -> tuple[list[str], list[tuple[str, str]]]:
    """``(ids, dropped)``: the test ids of an entry on this OS and the ids dropped, each with its reason. With a corpus: exactly
    the ids the run used (``.*`` expanded; a proposed entry's id that the corpus lacks is dropped and listed). Without one
    nothing can be dropped: ``pkg.*`` is the result files named ``pkg.<stem>`` (the id itself, hence ``not-run``, when there are
    none) and a plain id with no result file is ``not-run``."""
    ids: list[str] = []
    dropped: list[tuple[str, str]] = []
    for raw in ids_for_entry(entry, host):
        if test_dir is not None:
            try:
                got = expand_test_id(test_dir, raw)
            except MissingTest as exc:
                if entry.get("proposed"):
                    dropped.append((raw, MOVED_TESTS.get(raw.split(".")[0], "not in the corpus") + f" ({exc})"))
                    continue
                raise AuditError(f"{entry['module']}: test id missing from the corpus ({exc})") from None
        elif raw.endswith(".*"):
            prefix = raw[:-1]
            got = sorted(n for n in have if n.startswith(prefix) and "." not in n[len(prefix):]) or [raw]
        else:
            got = [raw]
        ids.extend(i for i in got if i not in ids)
    return ids, dropped


def failing_tests(cpy_results: dict, jvm_results: dict, jvm_skipreasons: dict) -> list[tuple[str, str, str]]:
    """The tests of D that pyJVM does not pass: ``(parent id, pyJVM status, skip reason)``, sorted by id (same folding and
    impl-detail rule as pass_rate)."""
    cpy, _ = fold_subtests(cpy_results, {})
    jvm, reasons = fold_subtests(jvm_results, jvm_skipreasons)
    out = []
    for test_id in sorted(cpy):
        if cpy[test_id] != "ok":
            continue
        status = jvm.get(test_id, "no-result")
        reason = reasons.get(test_id, "")
        if status == "ok" or (status == "skipped" and any(m in reason for m in IMPL_DETAIL_MARKERS)):
            continue
        out.append((test_id, status, reason))
    return out


def collapsed_ids(results: dict) -> list[tuple[str, int, int]]:
    """``(id, tests CPython ran, distinct test ids it recorded)`` for result files whose ids collapsed: fewer than 97% as many
    ids as tests run (``test_abc``: 74 run, 37 ids, because the classes of the file inherit one set of test methods)."""
    out = []
    for i, r in sorted(results.items()):
        cpy = r["cpython"]
        run = sum(int(m.group(1)) for s in cpy["summary"].values() for m in [re.search(r"run=(\d+)", s)] if m)
        distinct = len(fold_subtests(cpy["results"], {})[0])
        if cpy["outcome"] == "ran" and run and distinct < run * 0.97:
            out.append((i, run, distinct))
    return out


_FAIL_HEADER =re.compile(r"^(?:ERROR|FAIL|UNEXPECTED SUCCESS): (\S+) \(([A-Za-z_][\w.]*)\)")


def squash(text: str) -> str:
    return " ".join(text.split())


def exception_of(block: list[str]) -> tuple[str, str] | None:
    """``(exception type, message)`` of a failure block of unittest's report: the first line at column 0 after the last
    indented line (the final frame or its source line) of the block."""
    last_indented = -1
    for i, ln in enumerate(block):
        if ln[:1] in (" ", "\t"):
            last_indented = i
    for ln in block[last_indented + 1:]:
        if not ln.strip() or ln.startswith(("=", "-", "Traceback", "During handling", "The above exception")):
            continue
        exc, sep, text = ln.partition(": ")
        if not re.fullmatch(r"[A-Za-z_][\w.]*", exc):
            return "?", squash(ln)
        return exc, squash(text if sep else "")
    return None


def tail_failures(stderr_tail: str) -> dict[str, tuple[str, str]]:
    """``{dotted test id: (exception, message)}`` read from the saved stderr tail (the last 3000 characters of the run:
    only the last failures are in it; a block cut off at its start has no header and is ignored)."""
    found: dict[str, tuple[str, str]] = {}
    current, block = None, []

    def close():
        if current is not None:
            parsed = exception_of(block)
            if parsed:
                found[current] = parsed

    for ln in (stderr_tail or "").replace("\r", "").split("\n"):
        m = _FAIL_HEADER.match(ln)
        if m:
            close()
            current, block = m.group(2), []
        elif ln.startswith("=" * 20):
            close()
            current, block = None, []
        elif current is not None:
            block.append(ln)
    close()
    return found


def add_cluster(clusters: dict, exc: str, text: str, count: int = 1, limit: int = CLUSTER_TEXT) -> None:
    key = (exc, squash(text)[:limit])
    clusters[key] = clusters.get(key, 0) + count


def result_clusters(test_id: str, result: dict, status: str, clusters: dict, skip_c: str = "") -> None:
    """Add the clusters of one test id (its status decides what is clustered) to ``clusters``. With ``skip_c`` (the test file id of an id
    that is charged to a C row, D1) the C-accelerator tests are left out: they are failing tests of the C module's own gap."""
    jvm = result["jvm"]
    if status == "below-floor":
        tail = tail_failures(jvm.get("stderr_tail", ""))
        module_skip = next((s for s in jvm["results"].values() if s.startswith("skipped-module")), None)
        for tid, jstatus, reason in failing_tests(result["cpython"]["results"], jvm["results"], jvm["skipreasons"]):
            if skip_c and is_c_variant(skip_c, tid, reason if jstatus == "skipped" else ""):
                continue
            if tid in tail:
                add_cluster(clusters, *tail[tid])
            elif jstatus == "skipped":
                add_cluster(clusters, "skipped", reason or "no reason")
            elif jstatus == "no-result" and module_skip:
                add_cluster(clusters, "skipped-module", module_skip[len("skipped-module"):].strip() or "no reason")
            elif jstatus == "no-result":
                add_cluster(clusters, "no-result", "pyJVM printed no result for the test")
            else:
                add_cluster(clusters, "unknown", "not in the saved stderr tail (last 3000 characters)")
    elif status == "test-import-error":
        cause = jvm.get("import_error")
        if test_id.split(".")[0] in TEST_NEEDS and cause:
            add_cluster(clusters, cause["exc_type"], f"needs {TEST_NEEDS[test_id.split('.')[0]]}: {cause['text']}", limit=200)
        elif cause:
            add_cluster(clusters, cause["exc_type"], cause["text"])
        else:
            add_cluster(clusters, "test-import-error", "no cause recorded")
    elif status == "timeout":
        hang = result.get("hang") or {}
        what = hang.get("deselected") or hang.get("note") or "no stuck test named"
        add_cluster(clusters, "timeout", f"final after {len(result.get('attempts', []))} attempts; first stuck test: {what}",
                    limit=200)
    elif status == "crash":
        first = next((ln for ln in (jvm.get("hs_err") or "").splitlines() if ln.strip().strip("#").strip()), "")
        add_cluster(clusters, "jvm-crash", first.strip("# ") or f"exit status {jvm.get('returncode')}, no recognised cause",
                    limit=200)
    elif status == "uncaught-exception":
        info = uncaught_exception(jvm)
        add_cluster(clusters, info["exception"],
                    f"uncaught: exit status {jvm.get('returncode')}, no hs_err, no SUMMARY line; last frame: {info['frame']}",
                    limit=200)
    elif status == "cpython-error":
        add_cluster(clusters, "cpython-error", f"the CPython reference run ended as {result['cpython']['outcome']}", limit=200)
    elif status == "no-data":
        skipped =[s for s in result["cpython"]["results"].values() if s.startswith("skipped-module")]
        reason = skipped[0] if skipped else ("CPython did not run" if result["cpython"]["outcome"] != "ran"
                                              else "no test CPython passes and pyJVM is measured on")
        add_cluster(clusters, "no-data", reason, limit=200)
    elif status == "not-run":
        add_cluster(clusters, "not-run", "no result file")


def sorted_clusters(clusters: dict) -> list[dict]:
    items = sorted(clusters.items(), key=lambda kv: (-kv[1], kv[0]))
    return [{"count": n, "exception": exc, "text": text} for (exc, text), n in items]


def import_detail(row: dict) -> tuple[str, str]:
    """``(name attribute, text)`` out of an imports TSV row's ``detail`` (``name='x' <text>``)."""
    m = re.fullmatch(r"name=(\S+)(?: (.*))?", row.get("detail", ""))
    return (m.group(1), m.group(2) or "") if m else ("", row.get("detail", ""))


def entry_import(entry: dict, rows: dict | None) -> tuple[str, list[dict]]:
    names = entry["imports"] + entry.get("attrs", [])
    per_name, statuses = [], {}
    for name in names:
        row = rows.get((entry["module"], name)) if rows is not None else None
        statuses[name] = row["status"] if row else "not-run"
        per_name.append({"name": name, "cpython": row["cpython"] if row else "", "jvm": row["jvm"] if row else "",
                         "status": statuses[name], "detail": row["detail"] if row else ""})
    if entry["tier"] == "E":
        return tier_e_module_status(statuses), per_name
    return module_import_status(statuses), per_name


def build_records(table: list[dict], host: str, results: dict, imports: dict, test_dir: Path | None,
                  planned: dict | None = None) -> list[dict]:
    """One record per (module, OS): its import results per lane, its test ids with their numbers, its status and clusters.
    A module whose ``os`` excludes this host gets status ``n/a`` (it is listed, not counted). ``planned`` (``{os: ids}``) are
    ids the run recorded as planned or run (progress log, not-run file); they complete a ``pkg.*`` set without a corpus."""
    records = []
    rows = c_rows(table, host)                                  # rows that take C tests
    for entry in table:
        rec = {"module": entry["module"], "tier": entry["tier"], "os": host, "proposed": bool(entry.get("proposed")),
               "reason": entry.get("reason", ""), "note": entry.get("note", ""), "table_os": entry["os"]}
        if not os_matches(entry["os"], host):
            rec.update(status="n/a", status_all="n/a", import_by_lane={}, import_names=[], tests=[], D=0, N=0, D_all=0, N_all=0,
                       Dc=0, Nc=0, Dc_charged=0, Nc_charged=0, impl_detail=0, rate=None, rate_all=None, clusters=[], failing=0, ids=[], dropped=[],
                       c_from=[], c_accel_in=[])
            records.append(rec)
            continue
        by_lane, names = {}, []
        for lane in REPORT_LANES:
            status, per_name = entry_import(entry, imports[host].get(lane))
            by_lane[lane] = status
            if lane == TEST_LANE:
                names = per_name
        ids, dropped = report_ids(entry, host, test_dir, set(results[host]) | set((planned or {}).get(host, ())))
        charge = id_charges({entry["module"]: ids}, rows)           # D1: is the id's C-accelerator part charged away?
        statuses = {i: id_status(results[host].get(i), i, charge[i]) for i in ids}
        statuses_all = {i: id_status(results[host].get(i)) for i in ids}      # measured with the C-accelerator tests counted
        tests, clusters, d_sum, n_sum, impl_sum, failing, dc_sum, nc_sum, d_all, n_all = [], {}, 0, 0, 0, 0, 0, 0, 0, 0
        dcc_sum = ncc_sum = 0
        charges: dict[str, dict] = {}                     # C module -> its C-variant tests found in this module's ids
        for i in ids:
            result = results[host].get(i)
            rec_i = {"id": i, "status": statuses[i], "cpython_ok": None, "jvm_ok": None, "impl_detail": None,
                     "rate": None, "seconds": None}
            if result is not None:
                rec_i["seconds"] = result["jvm"]["wall"]
                if result["cpython"]["outcome"] == "ran" and result["jvm"]["outcome"] == "ran":
                    stats = pass_rate(result["cpython"]["results"], result["jvm"]["results"], result["jvm"]["skipreasons"], i)
                    d_i, n_i = floor_counts(stats, charge[i])
                    rec_i.update(cpython_ok=d_i, jvm_ok=n_i, impl_detail=stats["impl_detail"],
                                 rate=None if not d_i else round(n_i / d_i, 4))
                    d_sum, n_sum, impl_sum = d_sum + d_i, n_sum + n_i, impl_sum + stats["impl_detail"]
                    d_all, n_all = d_all + stats["D"], n_all + stats["N"]
                    failing += d_i - n_i
                    dc_sum, nc_sum = dc_sum + stats["Dc"], nc_sum + stats["Nc"]      # every C-accelerator test of the file
                    if charge[i]:
                        dcc_sum, ncc_sum = dcc_sum + stats["Dc"], ncc_sum + stats["Nc"]    # the ones charged to a C row
                    if charge[i] and stats["Dc"]:
                        target = charged_to(rows, entry["module"], i)
                        ch = charges.setdefault(target, {"D": 0, "N": 0, "from": [], "clusters": {}})
                        ch["D"], ch["N"] = ch["D"] + stats["Dc"], ch["N"] + stats["Nc"]
                        ch["from"].append(i)
                        cpy_r, jvm_r, why_r = result["cpython"]["results"], result["jvm"]["results"], result["jvm"]["skipreasons"]
                        for tid, jstatus, reason in failing_tests(cpy_r, jvm_r, why_r):
                            if is_c_variant(i, tid, reason if jstatus == "skipped" else ""):
                                if jstatus == "skipped":
                                    add_cluster(ch["clusters"], "skipped", reason or "no reason")
                                else:
                                    add_cluster(ch["clusters"], "unknown", "not in the saved stderr tail (last 3000 characters)")
                if statuses[i] not in NOT_GAPS and statuses[i] != "meets-floor":
                    result_clusters(i, result, statuses[i], clusters, i if charge[i] else "")
            elif statuses[i] == "not-run":
                add_cluster(clusters, "not-run", f"{i}: no result file", limit=200)
            tests.append(rec_i)
        if entry["tier"] == "E":
            status = status_all = by_lane[TEST_LANE]
        else:
            imp = {n["name"]: n["status"] for n in names}
            status = module_status(imp, statuses)
            status_all = module_status(imp, statuses_all)
        if status == "import-fail":
            for n in names:
                if n["status"] == "import-fail":
                    _, text = import_detail(n)
                    add_cluster(clusters, n["jvm"] or "import-fail", text or n["detail"])
        elif status in ("tier-e-generic", "tier-e-wrong"):
            for n in names:
                if n["status"] in ("tier-e-generic", "tier-e-wrong"):
                    _, text = import_detail(n)
                    add_cluster(clusters, n["jvm"] or "?", text or n["detail"], limit=200)
        elif status == "not-run" and not any(t["status"] == "not-run" for t in tests):
            for n in names:
                if n["status"] == "not-run":
                    add_cluster(clusters, "not-run", f"{n['name']}: no import measurement", limit=200)
        rec.update(status=status, status_all=status_all, import_by_lane=by_lane, import_names=names, tests=tests, ids=ids,
                   D=d_sum, N=n_sum, D_all=d_all, N_all=n_all, Dc=dc_sum, Nc=nc_sum, Dc_charged=dcc_sum, Nc_charged=ncc_sum,
                   impl_detail=impl_sum,
                   rate=None if not d_sum else round(n_sum / d_sum, 4),
                   rate_all=None if not d_all else round(n_all / d_all, 4),
                   failing=failing, clusters=sorted_clusters(clusters), dropped=dropped, c_from=[], c_accel_in=[],
                   _charges=charges)
        records.append(rec)
    charge_c_modules(records)
    for rec in records:
        rec.pop("_charges", None)
    return records


def charge_c_modules(records: list[dict]) -> None:
    """Charge the C-variant tests found in other modules' test files to the C module they test (C_ACCEL_MODULES) as that row's
    test evidence, when the row has no test id of its own. A row whose import settles its status (import-fail, ...) keeps
    it; otherwise the status is the floor applied to the charged tests. The row's ``c_from`` lists the test files. The
    owner's gap carries no line for them: they are no longer among its failing tests (D1)."""
    by_module = {r["module"]: r for r in records}
    for owner in records:
        for target, ch in sorted(owner.get("_charges", {}).items()):
            rec = by_module.get(target)
            if rec is None or rec is owner or rec["status"] == "n/a" or rec["ids"]:
                continue
            rec.setdefault("_agg", {"D": 0, "N": 0, "clusters": {}})
            agg = rec["_agg"]
            agg["D"], agg["N"] = agg["D"] + ch["D"], agg["N"] + ch["N"]
            for (exc, text), n in ch["clusters"].items():
                add_cluster(agg["clusters"], exc, text, n)
            rec["c_from"].append(owner["module"] + " (" + ", ".join(ch["from"]) + ")")
            gap_id = f"GAP-{rec['tier']}-{target}-{rec['os']}"
            owner["c_accel_in"].append(gap_id)
            rec["tests"].append({"id": f"{', '.join(ch['from'])} (C-variant tests)", "status": "", "cpython_ok": ch["D"],
                                 "jvm_ok": ch["N"], "impl_detail": None,
                                 "rate": round(ch["N"] / ch["D"], 4) if ch["D"] else None, "seconds": None})
    for rec in records:
        agg = rec.pop("_agg", None)
        if agg is None:
            continue
        floor_ok = agg["N"] * FLOOR_DEN >= FLOOR_NUM * agg["D"]
        for t in rec["tests"]:
            t["status"] = "meets-floor" if t["cpython_ok"] and t["jvm_ok"] * FLOOR_DEN >= FLOOR_NUM * t["cpython_ok"] else "below-floor"
        if rec["status"] == "no-test":
            rec["status"] = rec["status_all"] = "meets-floor" if floor_ok else "below-floor"
        rate = round(agg["N"] / agg["D"], 4) if agg["D"] else None
        rec.update(D=agg["D"], N=agg["N"], D_all=agg["D"], N_all=agg["N"], rate=rate, rate_all=rate,
                   failing=agg["D"] - agg["N"], ids=[])
        if rec["status"] == "below-floor":
            rec["clusters"] = sorted_clusters(agg["clusters"])


def make_gaps(records: list[dict]) -> list[dict]:
    gaps = []
    for rec in records:
        if rec["status"] in NOT_GAPS:
            continue
        lanes = [TEST_LANE]
        if rec["status"] == "import-fail":
            lanes = [lane for lane in REPORT_LANES if rec["import_by_lane"].get(lane) == "import-fail"]
        gaps.append({
            "id": f"GAP-{rec['tier']}-{rec['module']}-{rec['os']}",
            "module": rec["module"], "tier": rec["tier"], "os": rec["os"], "proposed": rec["proposed"],
            "status": rec["status"], "lanes": lanes,
            "tests": [{k: t[k] for k in ("id", "cpython_ok", "jvm_ok", "impl_detail", "rate", "seconds")} for t in rec["tests"]],
            "clusters": rec["clusters"], "class": GAP_CLASS_OF[rec["status"]],
            "c_accel_tests": {"cpython_ok": rec["Dc"], "jvm_ok": rec["Nc"], "rate_including": rec["rate_all"],
                              "status_including": rec["status_all"]},
            "c_accel_evidence_from": rec["c_from"],
            "c_accel_in": rec["c_accel_in"],
        })
    return gaps


def read_hang_lines(path: Path) -> list[tuple[str, str]]:
    """``(name, reason)`` of every deselect line."""
    out = []
    if path.is_file():
        for line in path.read_text(encoding="utf-8").splitlines():
            stripped = line.strip()
            if stripped and not stripped.startswith("#"):
                name, _, reason = stripped.partition("#")
                out.append((name.strip(), reason.strip()))
    return out


def planned_ids(out: Path, host: str) -> set[str]:
    """Test ids the run itself recorded for this OS: the ids in ``progress-<os>-315.log`` (one line per finished id, the third
    field) and in ``not-run-<os>-315.txt`` (ids the budget cut off). Without a corpus they complete a ``pkg.*`` set whose result
    file was deleted: the id is then ``not-run`` instead of silently missing."""
    ids: set[str] = set()
    log = out / f"progress-{host}-{TEST_LANE}.log"
    if log.is_file():
        for line in log.read_text(encoding="utf-8").splitlines():
            fields = line.split()
            if len(fields) >= 3:
                ids.add(fields[2])
    cut = out / f"not-run-{host}-{TEST_LANE}.txt"
    if cut.is_file():
        ids.update(cut.read_text(encoding="utf-8").split())
    return ids


def load_report_data(out: Path, corpus: Path | None) -> dict:
    table = load_table()
    results = {h: load_results(out / f"tests-{h}-{TEST_LANE}") for h in REPORT_HOSTS}
    imports = {h: {lane: import_rows(out / f"imports-{h}-{lane}.tsv") for lane in REPORT_LANES} for h in REPORT_HOSTS}
    test_dir = corpus / "test" if corpus is not None and (corpus / "test").is_dir() else None
    planned = {h: planned_ids(out, h) for h in REPORT_HOSTS}
    records = {h: build_records(table, h, results, imports, test_dir, planned) for h in REPORT_HOSTS}
    gaps = [g for h in REPORT_HOSTS for g in make_gaps(records[h])]
    order = {e["module"]: i for i, e in enumerate(table)}
    gaps.sort(key=lambda g: (order[g["module"]], REPORT_HOSTS.index(g["os"])))
    builtin = {}
    for h in REPORT_HOSTS:
        path = out.parent / f"builtin_names_{h}.txt"
        builtin[h] = set(path.read_text(encoding="utf-8").split()) if path.is_file() else None
    return {"table": table, "results": results, "imports": imports, "records": records, "gaps": gaps,
            "deselect": read_hang_lines(out / "deselect.txt"), "builtin": builtin, "with_corpus": test_dir is not None,
            "corpus": corpus.as_posix() if test_dir is not None else None}


def report_counts(data: dict) -> dict:
    """The numbers of GAPS.md's Counts section: ``{(os, kind): {status: n}}`` with kinds ``module``, ``test id``, ``gap``
    and, per tier, ``tier A`` ... as ``{"modules", "meets-floor", "gaps", "other"}``."""
    counts: dict = {}
    for host in REPORT_HOSTS:
        recs = [r for r in data["records"][host] if r["status"] != "n/a"]
        mod: dict[str, int] = {}
        for r in recs:
            mod[r["status"]] = mod.get(r["status"], 0) + 1
        counts[(host, "module")] = mod
        ids = sorted({i for r in recs for i in r["ids"]})
        tst: dict[str, int] = {}
        charge = id_charges({r["module"]: r["ids"] for r in recs}, c_rows(data["table"], host))
        for i in ids:
            s = id_status(data["results"][host].get(i), i, charge[i])
            tst[s] = tst.get(s, 0) + 1
        counts[(host, "test id")] = tst
        gap: dict[str, int] = {}
        for g in data["gaps"]:
            if g["os"] == host:
                gap[g["class"]] = gap.get(g["class"], 0) + 1
        counts[(host, "gap")] = gap
        for tier in "ABCDE":
            sel = [r for r in recs if r["tier"] == tier]
            meets = sum(1 for r in sel if r["status"] in ("meets-floor", "tier-e-ok"))
            meets_all = sum(1 for r in sel if r["status_all"] in ("meets-floor", "tier-e-ok"))
            gaps_n = sum(1 for r in sel if r["status"] not in NOT_GAPS)
            counts[(host, f"tier {tier}")] = {"modules": len(sel), "meets": meets, "meets_all": meets_all, "gaps": gaps_n,
                                              "other": len(sel) - meets - gaps_n,
                                              "Dc": sum(r["Dc"] for r in sel), "Nc": sum(r["Nc"] for r in sel),
                                              "Dc_charged": sum(r["Dc_charged"] for r in sel),
                                              "Nc_charged": sum(r["Nc_charged"] for r in sel),
                                              "D": sum(r["D"] for r in sel), "N": sum(r["N"] for r in sel)}
    return counts


def md(text) -> str:
    return str(text).replace("|", "\\|").replace("\n", " ")


def pct(rate) -> str:
    return "-" if rate is None else f"{rate * 100:.1f}%"


def nd(rec: dict) -> str:
    return f"{rec['N']}/{rec['D']}" if rec["D"] else "-"


def cluster_cell(clusters: list[dict], top: int = 3) -> str:
    """The largest ``top`` clusters; the ``unknown`` ones (failures that are not in the saved stderr tail) are left to a
    trailing count so that they do not push the named causes out of the cell."""
    named = [c for c in clusters if c["exception"] != "unknown"]
    parts = [md(f"{c['count']} x {c['exception']}: {c['text']}") for c in named[:top]]
    return "; ".join(parts) or "-"


def unknown_count(clusters: list[dict]) -> int:
    """Failing tests whose cause is not in the saved stderr tail (the ``unknown`` cluster): shown beside the named clusters,
    so that a 1-test top cluster is not mistaken for the main cause."""
    return sum(c["count"] for c in clusters if c["exception"] == "unknown")


def nd_all(rec: dict) -> str:
    """N/D and rate with the C-accelerator tests counted, ``-`` for a module that has none charged to a C row."""
    if not rec["Dc_charged"]:
        return "-"
    return f"{rec['N_all']}/{rec['D_all']} = {pct(rec['rate_all'])}"


def module_label(rec: dict) -> str:
    return rec["module"] + (" (proposed)" if rec["proposed"] else "")


def roadmap_corrections(data: dict) -> list[str]:
    recs = {(r["module"], r["os"]): r for h in REPORT_HOSTS for r in data["records"][h]}
    table = data["table"]
    lines = []

    def state(module):
        parts = [f"{h} {recs[(module, h)]['status']}" for h in REPORT_HOSTS if recs[(module, h)]["status"] != "n/a"]
        return ", ".join(parts)

    proposed = [e for e in table if e.get("proposed")]
    by_tier = {t: [e["module"] for e in proposed if e["tier"] == t] for t in "ABCDE"}
    lines.append(f"The tier table puts {len(proposed)} C modules that CPython has in no tier (plan section 0.1); the audit "
                 "measured them under a proposed tier: "
                 + "; ".join(f"tier {t}: {', '.join(f'`{m}`' for m in ms)}" for t, ms in by_tier.items() if ms)
                 + ". Add each to its tier once the owner confirms (section \"Proposed tiers\"); `pyexpat` in particular is "
                 "needed by `xml.etree`, `plistlib` and `xmlrpc`.")
    tier_a = [e["module"] for e in table if e["tier"] == "A" and not e.get("proposed")]
    bad = [m for m in tier_a if any(recs[(m, h)]["status"] not in NOT_GAPS for h in REPORT_HOSTS)]
    bad_all = [m for m in tier_a if any(recs[(m, h)]["status_all"] not in NOT_GAPS for h in REPORT_HOSTS)]
    if bad or bad_all:
        closed = [m for m in bad_all if m not in bad]

        def state_all(m):
            return ", ".join(f"{h} {recs[(m, h)]['status_all']}" for h in REPORT_HOSTS if recs[(m, h)]["status_all"] != "n/a")

        lead = (f"{len(bad)} of its {len(tier_a)} modules are not at the floor on some OS as decided" if bad else
                f"all {len(tier_a)} of its modules are at the floor on every OS as decided")
        lines.append("Tier A is \"no work: use CPython's Python fallback\"; " + lead +
                     " (the C-accelerator test classes count for the C module's row alone, owner decision of 2026-12-12)"
                     + (": " + "; ".join(f"`{m}` ({state(m)})" for m in bad) if bad else "")
                     + ". Counting those classes against the pure-Python module as well, " + str(len(bad_all))
                     + " would not be (`status_all`): "
                     + ("; ".join(f"`{m}` ({state_all(m)})" for m in bad_all) if bad_all else "none")
                     + (f"; the decision closes {len(closed)} of them: " + ", ".join(f"`{m}`" for m in closed) if closed else "")
                     + ". The C classes are the evidence of the C rows (`_heapq`, `_bisect`, `_pickle`, `_datetime`, `_functools`, "
                     "`_stat`, `_decimal`, `_hmac`, `_json`), which is where their gaps are planned. Tier A needs gap tickets "
                     "for the modules that stay below the floor; the fallback being present is not the same as the module's "
                     "test file passing.")
    io_note = next((e for e in table if e["module"] == "_pyio"), None)
    builtin = data["builtin"]
    if io_note and any(builtin.get(h) and "_io" in builtin[h] and "_pyio" not in builtin[h] for h in REPORT_HOSTS):
        lines.append("Tier A names `_pyio` for `io`, but pyJVM's `io` runs on the Java module `_io` (it is in `sys.builtin_module_names`"
                     " on both OSes; `_pyio` is the unfrozen Lib file). `test_io` exercises both: the C-flavoured classes of "
                     "`test_io` measure `_io`, the Python ones `_pyio`. Rename the tier A entry to `io` (Java `_io`) with `_pyio` "
                     "as its fallback check; the gap rows of `_pyio` in `gaps.json` are `test_io.*`.")
    done = [m for m in ROADMAP_DONE if (m, "windows") in recs]
    done_gaps = [m for m in done if any(recs[(m, h)]["status"] not in NOT_GAPS and recs[(m, h)]["status"] != "n/a" for h in REPORT_HOSTS)]
    if done_gaps:
        lines.append("The tier D row marks " + ", ".join(f"`{m}`" for m in done) + " as done (N6); the audit finds "
                     + "; ".join(f"`{m}`: {state(m)}" for m in done_gaps) + ". \"Done\" there means the module imports and its "
                     "own tests ran in N6; it does not mean the 95% floor, which is what this audit measures.")
    later = [e["module"] for e in table if "later" in e["note"] and not e.get("proposed")
             and any(recs[(e['module'], h)]["status"] not in NOT_GAPS for h in REPORT_HOSTS)]
    for m in later:
        note = next(e["note"] for e in table if e["module"] == m)
        needs = [k for k in TEST_NEEDS if TEST_NEEDS[k].startswith(f"`{m}`")]
        if needs:
            lines.append(f"`{m}` is listed as \"{note}\", but it is not optional: every one of the `{needs[0]}.*` test ids fails to import "
                         f"(the corpus's {TEST_NEEDS[needs[0]].split('(')[1].rstrip(')')} assigns `cjson.JSONDecodeError` "
                         f"unconditionally and `cjson` is None without `{m}`), so tier A `{needs[0][5:]}` cannot reach the floor on any OS until `{m}` can be imported. State: `{m}` {state(m)}; `{needs[0][5:]}` {state(needs[0][5:])}. Move `{m}` out of \"later\".")
            continue
        lines.append(f"`{m}` is listed as \"{note}\" with no test file of its own; the audit counts its import ({state(m)}) as a gap. "
                     "Either move it out of tier C until its speedups are wanted, or keep it as an import gap.")
    names_in_table = {e["module"]: e for e in table}
    seen = set()
    for e in table:
        for h in REPORT_HOSTS:
            rec = recs[(e["module"], h)]
            if rec["status"] != "import-fail":
                continue
            for c in rec["clusters"]:
                m = re.search(r"No module named '([^']+)'", c["text"])
                other = names_in_table.get(m.group(1)) if m else None
                if (other and other["module"] != e["module"] and m.group(1) not in e["imports"]
                        and m.group(1) not in other["imports"] and (e["module"], m.group(1)) not in seen):
                    seen.add((e["module"], m.group(1)))
                    probes = other["imports"]
                    lines.append(f"`{e['module']}` ({h}) fails with \"No module named '{m.group(1)}'\": importing `{', '.join(e['imports'])}` "
                                 f"pulls in the C module `{m.group(1)}`. The row of `{m.group(1)}` probes only `{', '.join(probes)}` "
                                 f"(its Python fallback), so its own state is `{state(m.group(1))}` and hides this. Make that row probe "
                                 f"`{m.group(1)}` itself, or make `{e['module']}` depend on it in the tier table.")
    renamed, absent = [], []
    for e in table:
        if e["tier"] != "E":
            continue
        for h in REPORT_HOSTS:
            for n in recs[(e["module"], h)]["import_names"]:
                nm, _ = import_detail({"detail": n["detail"]})
                if nm and nm.strip("'") != n["name"] and (n["name"], nm) not in renamed:
                    renamed.append((n["name"], nm))
                if n["cpython"] == "ModuleNotFoundError":
                    absent.append((n["name"], h))
    if renamed:
        lines.append("Tier E names `tkinter`; the exception pyJVM raises for `import " + ", ".join(a for a, _ in renamed)
                     + "` carries `name=" + ", ".join(b for _, b in renamed) + "` (the C module behind it), as CPython's does. The "
                     "tier E status accepts `tkinter` raising for `_tkinter`; the roadmap should list `_tkinter` beside it.")
    if absent:
        lines.append("CPython itself lacks these tier E names on the OS shown (the audit counts them as tier E results all the "
                     "same, since the reference run is a ModuleNotFoundError too): "
                     + ", ".join(f"`{n}` ({h})" for n, h in sorted(set(absent))) + ".")
    lines.append("The Phase 4 exit gate says tier E modules \"raise `ImportError` with a clear message\". Owner answer 4 settles "
                 "the form: `ModuleNotFoundError` (CPython's type, `name` set) with the text `No module named 'x' (not supported on "
                 "pyJVM: <reason>)`. Reword the gate to that.")
    return lines


def render_report(data: dict) -> str:
    out: list[str] = []
    w = out.append
    counts = report_counts(data)
    recs_all = {h: data["records"][h] for h in REPORT_HOSTS}
    w("# Phase 4 audit: gap list")
    w("")
    w("Written by `tools/phase4_audit.py report` from the measurements in this directory (`tests-<os>-315/*.json`, "
      "`imports-<os>-<lane>.tsv`, `deselect.txt`); do not edit it, fix the tool. `gaps.json` has the same gaps as data. "
      "Rerunning one module: see `README.md`.")
    w("")
    w("Floor: a test file meets the floor when pyJVM passes at least 95% of the tests CPython passes in the same run; tests "
      "pyJVM skips as CPython-only or implementation detail leave the count. The tests of a C accelerator leave a "
      "pure-Python module's count when the C module has a row of its own with no test file (owner decision, section "
      "Owner decision below): they count for the C module's row. Test results are lane 3.15; imports are measured "
      "for lanes 3.13, 3.14 and 3.15. A module with no result is `not-run`; `n/a` marks a module the table limits to the other OS.")
    w("")
    w("Corpus used to expand `pkg.*` test ids: " + (f"`{data['corpus']}`" if data["corpus"] else
      "none. Without one a `pkg.*` set is rebuilt from the result files plus the ids that the run itself recorded (the "
      "progress log and the not-run file of each OS); a member with a recorded id and no result file is `not-run`. A member "
      "that left no trace in either place cannot be detected, so completeness of these sets is checked only against the log: "
      + ", ".join(f"`{t}`" for t in sorted({t for e in data["table"] for t in e["tests"]
                                             if isinstance(t, str) and t.endswith(".*")})) + ". A plain id with no result file is `not-run`") + ".")
    w("")
    w("## Owner decision: C-accelerator tests")
    w("")
    ca = {h: {t: counts[(h, f"tier {t}")] for t in "ABCD"} for h in REPORT_HOSTS}
    dc = {h: sum(ca[h][t]["Dc_charged"] for t in "ABCD") for h in REPORT_HOSTS}
    nc = {h: sum(ca[h][t]["Nc_charged"] for t in "ABCD") for h in REPORT_HOSTS}
    w("CPython's test files run many tests twice, on the pure-Python module and on its C accelerator (`TestHeapPython` and "
      "`TestHeapC`, `TestDate_Pure` and `TestDate_Fast`, `CIBMTestCases`, ...). pyJVM has none of these C modules yet, so "
      "the C variants fail or skip (\"requires _heapq\") whatever the pure-Python module does.")
    w("")
    w("**Decided by the owner on 2026-12-12 (G2 plan, answer 6, decision D1):** the C-accelerator test classes count against "
      "the C module's own row only, not against the pure-Python module's floor. A test id of module `M` is charged to the C "
      "module `T` exactly when `C_ACCEL_MODULES` maps its test file to `T`, `T` is not `M`, and `T` is a row of the table on "
      "that OS with no test id of its own. Modules meeting the floor / modules, tiers A to D:")
    w("")
    w("| OS | as decided (C variants charged to the C module only) | with C-accelerator tests counted | "
      "C-variant tests charged to C rows (pyJVM passes / CPython passes) |")
    w("| --- | --- | --- | --- |")
    for h in REPORT_HOSTS:
        w(f"| {h} | " + ", ".join(f"{t} {ca[h][t]['meets']}/{ca[h][t]['modules']}" for t in "ABCD") + " | "
          + ", ".join(f"{t} {ca[h][t]['meets_all']}/{ca[h][t]['modules']}" for t in "ABCD") + f" | {nc[h]} / {dc[h]} |")
    w("")
    w("The C rows that take tests are `_heapq`, `_bisect`, `_pickle`, `_datetime`, `_functools`, `_stat`, `_decimal`, `_hmac` "
      "and `_json` (a C module row with its own import failure keeps `import-fail`). The C classes stay counted in `operator` "
      "and `warnings` (pyJVM implements `_operator` and `_warnings` in Java, so they have no row, and their C classes mostly "
      "pass) and in `_asyncio` (the C tests are its own). The classes are found by a name rule and a skip-reason rule kept in "
      "one place in the tool (`C_ACCEL_MODULES`, `C_ACCEL_CLASS`, `C_ACCEL_SKIP`). The tier tables show N/D with the "
      "C-accelerator tests counted for every module that has some charged away.")
    w("")
    w("## Counts")
    w("")
    w("`module` rows count the (module, OS) pairs by status; `test id` rows count the table's test ids by status (a test id "
      "with no result file is `not-run`); `gap` rows count `gaps.json` by class (one class per gap).")
    w("")
    w("| OS | kind | status | n |")
    w("| --- | --- | --- | --- |")
    for host in REPORT_HOSTS:
        for kind in ("module", "test id", "gap"):
            for status, n in sorted(counts[(host, kind)].items(), key=lambda kv: (-kv[1], kv[0])):
                w(f"| {host} | {kind} | {status} | {n} |")
    w("")
    w("Modules meeting the floor per tier (`tier-e-ok` counts as meeting it for tier E; `other` is `absent-ok` or `no-test`):")
    w("")
    w("| OS | tier | modules | meeting the floor | meeting it with C-accelerator tests counted | gaps | other |")
    w("| --- | --- | --- | --- | --- | --- | --- |")
    for host in REPORT_HOSTS:
        for tier in "ABCDE":
            c = counts[(host, f"tier {tier}")]
            w(f"| {host} | tier {tier} | {c['modules']} | {c['meets']} | {c['meets_all']} | {c['gaps']} | {c['other']} |")
    w("")
    ids_total = {h: len({i for r in recs_all[h] for i in r["ids"]}) for h in REPORT_HOSTS}
    orphan = {h: sorted(set(data["results"][h]) - {i for r in recs_all[h] for i in r["ids"]}) for h in REPORT_HOSTS}
    w("Inputs: " + "; ".join(f"{h}: {len(data['results'][h])} test result files for {ids_total[h]} test ids" for h in REPORT_HOSTS)
      + "; imports files " + ", ".join(f"{h}-{lane}: " + ("missing" if data['imports'][h][lane] is None
                                                       else f"{len(data['imports'][h][lane])} rows")
                                       for h in REPORT_HOSTS for lane in REPORT_LANES) + "."
      + (" Result files that belong to no module: " + ", ".join(f"{h} {', '.join(orphan[h])}" for h in REPORT_HOSTS if orphan[h]) + "."
         if any(orphan.values()) else ""))
    w("")
    # classification notes
    unc = [(h, i) for h in REPORT_HOSTS for i in sorted(data["results"][h]) if id_status(data["results"][h][i]) == "uncaught-exception"]
    if unc:
        w("## Classification notes")
        w("")
        for h, i in unc:
            info = uncaught_exception(data["results"][h][i]["jvm"])
            owner = next(r for r in recs_all[h] if i in r["ids"])
            where = (f"It is counted in the gap `GAP-{owner['tier']}-{owner['module']}-{h}` (class `{GAP_CLASS_OF[owner['status']]}`"
                     + ("" if owner["status"] == "uncaught-exception" else
                        f": the module's status is `{owner['status']}`, which settles it before its test ids are read") +
                     "), whose clusters carry it as the `" + info["exception"] + "` cluster.") if owner["status"] in GAP_CLASS_OF else ""
            w(f"- `{i}` ({h}): the run recorded `crash` (no SUMMARY line). It is not a JVM crash: there is no `hs_err` file, the JVM "
              f"exits {data['results'][h][i]['jvm']['returncode']} on an uncaught `{info['exception']}` (last frame `{info['frame']}`) "
              "that escapes the unittest runner. The report reads the test id as `uncaught-exception` (the result JSON keeps A3's "
              "`crash`): a runtime gap (the exception raised in the main thread by `_thread.interrupt_main()` is not delivered "
              "the way CPython delivers it), to be planned like a `crash` cause ticket but diagnosed as an interrupt-delivery "
              f"problem. {where}")
        w("")
    # tier tables
    for tier in "ABCDE":
        w(f"## Tier {TIER_TITLES[tier]}")
        w("")
        w("| module | OS | status | N/D | rate | N/D with C-accelerator tests counted | failing, cause not in saved stderr | "
          "top clusters |")
        w("| --- | --- | --- | --- | --- | --- | --- | --- |")
        for e in data["table"]:
            if e["tier"] != tier:
                continue
            for host in REPORT_HOSTS:
                rec = next(r for r in recs_all[host] if r["module"] == e["module"])
                if rec["status"] == "n/a":
                    w(f"| `{md(module_label(rec))}` | {host} | n/a ({rec['table_os']} only) | - | - | - | - | - |")
                else:
                    ev = (f" (tests of {', '.join(rec['c_from'])})" if rec["c_from"] else "")
                    w(f"| `{md(module_label(rec))}` | {host} | {rec['status']} | {nd(rec)}{md(ev)} | {pct(rec['rate'])} | "
                      f"{nd_all(rec)} | {unknown_count(rec['clusters']) or '-'} | {cluster_cell(rec['clusters'])} |")
        w("")
    # ranked gap list
    w("## Gap list in ticket order")
    w("")
    w("Plan section 6 rule 3: `import`, `test-import` and `crash` gaps first (they hide the real rate), then the other classes; "
      "inside a class by tier B, C, D, A, E and by the number of failing tests, largest first. Failing tests are the tests CPython "
      "passes that pyJVM does not.")
    w("")
    by_id = {(r["module"], r["os"]): r for h in REPORT_HOSTS for r in recs_all[h]}
    for cls in GAP_CLASSES:
        sel = [g for g in data["gaps"] if g["class"] == cls]
        if not sel:
            continue
        sel.sort(key=lambda g: (TIER_ORDER.index(g["tier"]), -by_id[(g["module"], g["os"])]["failing"], g["id"]))
        w(f"### Class `{cls}`: {len(sel)} gaps")
        w("")
        w("| gap | status | N/D | failing tests | failing, cause not in saved stderr | top cluster |")
        w("| --- | --- | --- | --- | --- | --- |")
        for g in sel:
            rec = by_id[(g["module"], g["os"])]
            w(f"| `{md(g['id'])}`{' (proposed)' if g['proposed'] else ''} | {g['status']} | {nd(rec)} | {rec['failing']} | "
              f"{unknown_count(g['clusters']) or '-'} | {cluster_cell(g['clusters'], 1)} |")
        w("")
    # data notes
    w("## Data notes")
    w("")
    w("- Clusters come from the result JSON's `stderr_tail`, which keeps only the last 3000 characters of the run. Most failing "
      "tests of a big file are not named there and fall in `unknown` (column \"failing, cause not in saved stderr\"); a cluster "
      "shown as \"top\" can be a handful of tests. G2 planners need a verbose rerun of the module (`README.md`) to cluster its "
      "failures before planning.")
    for h in REPORT_HOSTS:
        for i, run, distinct in collapsed_ids(data["results"][h]):
            w(f"- `{i}` ({h}): CPython ran {run} tests but the result file holds {distinct} distinct test ids (test method ids "
              "collide across the classes of a file that builds its classes by inheritance), so its rate is computed on "
              "collapsed data: each id counts once, whatever the number of tests behind it.")
    for h in REPORT_HOSTS:
        for rec in recs_all[h]:
            for raw, why in rec["dropped"]:
                w(f"- `{rec['module']}` ({h}): test id `{raw}` was dropped when the table was loaded: {why}. The module has no test "
                  "id, so its status comes from its import alone.")
    tier_e_names = {e["module"]: e for e in data["table"] if e["tier"] == "E"}
    for h in REPORT_HOSTS:
        for i, r in sorted(data["results"][h].items()):
            cause = r["jvm"].get("import_error") if id_status(r) == "test-import-error" else None
            m = re.search(r"No module named '([^']+)'", cause["text"]) if cause else None
            if m and m.group(1) in tier_e_names:
                w(f"- `{i}` ({h}) fails to import with \"No module named '{m.group(1)}'\", a tier E module"
                  f"{' (proposed)' if tier_e_names[m.group(1)].get('proposed') else ''}: pyJVM will not provide it, so the test file "
                  "can never pass as it stands.")
    cp = [(h, i) for h in REPORT_HOSTS for i in sorted(data["results"][h]) if id_status(data["results"][h][i]) == "cpython-error"]
    for h, i in cp:
        w(f"- `{i}` ({h}): the CPython reference run itself ended as `{data['results'][h][i]['cpython']['outcome']}`; the id is "
          "`cpython-error` (a gap of the data) and is not read as `no-data`.")
    w("")
    # hangs and timeouts
    w("## Hang deselects and final timeouts")
    w("")
    hang_at: dict[str, list[str]] = {}
    for h in REPORT_HOSTS:
        for i, r in sorted(data["results"][h].items()):
            name = (r.get("hang") or {}).get("deselected")
            if name:
                hang_at.setdefault(name, []).append(f"{h} ({i})")
    w("Deselections that came from a hang (added by the tool during the run, reason `hang on pyJVM, <date>`); the OS is the one "
      "whose result file records the hang:")
    w("")
    w("| deselected test | reason | found on |")
    w("| --- | --- | --- |")
    for name, reason in data["deselect"]:
        if reason.startswith("hang on pyJVM"):
            w(f"| `{md(name)}` | {md(reason)} | {md(', '.join(hang_at.get(name, ['(no result file records it)'])))} |")
    w("")
    w("Standing deselections (safety rules, applied on both sides on every OS they exist on):")
    w("")
    w("| deselected test | reason |")
    w("| --- | --- |")
    for name, reason in data["deselect"]:
        if not reason.startswith("hang on pyJVM"):
            w(f"| `{md(name)}` | {md(reason)} |")
    w("")
    w("Test ids that ended as `timeout` after the hang rerun (a second timeout is final):")
    w("")
    w("| OS | test id | attempts | stuck test of the verbose rerun (now deselected) |")
    w("| --- | --- | --- | --- |")
    for h in REPORT_HOSTS:
        for i, r in sorted(data["results"][h].items()):
            if id_status(r) == "timeout":
                hang = r.get("hang") or {}
                w(f"| {h} | `{i}` | {len(r.get('attempts', []))} | `{md(hang.get('stuck_test') or hang.get('note') or 'none named')}` |")
    w("")
    # proposed tiers
    w("## Proposed tiers")
    w("")
    w("For the owner to confirm (plan section 8, answer 3): C modules that CPython has and the roadmap puts in no tier. The audit "
      "measures each under the tier shown. Import results are per OS and lane (module status; `not-run` when the lane's file lacks "
      "a name); test results are lane 3.15.")
    w("")
    w("| module | proposed tier | reason | imports (windows 313 / 314 / 315; linux 313 / 314 / 315) | tests (windows; linux) |")
    w("| --- | --- | --- | --- | --- |")
    for e in data["table"]:
        if not e.get("proposed"):
            continue
        imp, tst = [], []
        for host in REPORT_HOSTS:
            rec = next(r for r in recs_all[host] if r["module"] == e["module"])
            if rec["status"] == "n/a":
                imp.append("n/a")
                tst.append("n/a")
                continue
            imp.append(" / ".join(rec["import_by_lane"][lane] for lane in REPORT_LANES))
            tst.append((f"{rec['status']} {nd(rec)}" + (f" (C-variant tests of {', '.join(rec['c_from'])})" if rec["c_from"] else ""))
                       if rec["tests"] else f"{rec['status']} (no test id)")
        w(f"| `{e['module']}` | {e['tier']} | {md(e['reason'])} | {md('; '.join(imp))} | {md('; '.join(tst))} |")
    w("")
    # tier E
    w("## Tier E results")
    w("")
    w("What pyJVM raised for each tier E name, as measured (lane 3.15). `tier-e-ok` needs `ModuleNotFoundError`, the right `name` "
      "and the text `No module named 'x' (not supported on pyJVM: <reason>)`; a CPython-style text with no reason is "
      "`tier-e-generic` (a gap); anything else is `tier-e-wrong`. The `os.fork` and `os.forkpty` attributes are `tier-e-ok` when absent.")
    w("")
    w("| module | name | OS | CPython | pyJVM exception (or attribute) | `name` attribute | text | status |")
    w("| --- | --- | --- | --- | --- | --- | --- | --- |")
    for e in data["table"]:
        if e["tier"] != "E":
            continue
        for host in REPORT_HOSTS:
            rec = next(r for r in recs_all[host] if r["module"] == e["module"])
            for n in rec["import_names"]:
                attr = n["jvm"] in ("True", "False")
                nm, text = import_detail({"detail": n["detail"]})
                jvm = ("present" if n["jvm"] == "True" else "absent") if attr else n["jvm"]
                cpy = (("present" if n["cpython"] == "True" else "absent") if attr else n["cpython"])
                w(f"| `{module_label(rec)}` | `{n['name']}` | {host} | {md(cpy)} | {md(jvm)} | {md(nm or '-')} | {md(text or '-')} | {n['status']} |")
    w("")
    # corrections
    w("## Proposed corrections to the roadmap's tier table")
    w("")
    w("`ROADMAP.md` is not edited by the audit; these are the differences between its tier table and the measurements.")
    w("")
    for i, line in enumerate(roadmap_corrections(data), 1):
        w(f"{i}. {line}")
    w("")
    return "\n".join(out)


def gaps_json_text(gaps: list[dict]) -> str:
    return json.dumps(gaps, indent=1, ensure_ascii=False) + "\n"


def cmd_report(ns) -> int:
    out = Path(ns.out)
    if not out.is_dir():
        raise AuditError(f"--out {out} is not a directory")
    corpus = Path(ns.corpus) if ns.corpus else default_corpus()
    data = load_report_data(out, corpus)
    for name, text in (("GAPS.md", render_report(data)), ("gaps.json", gaps_json_text(data["gaps"]))):
        tmp = out / (name + ".tmp")
        tmp.write_text(text if text.endswith("\n") else text + "\n", encoding="utf-8", newline="\n")
        os.replace(tmp, out / name)
    counts = report_counts(data)
    for host in REPORT_HOSTS:
        print(f"{host}: modules {counts[(host, 'module')]}; gaps {counts[(host, 'gap')]}")
    print(f"wrote {out / 'GAPS.md'} and {out / 'gaps.json'} ({len(data['gaps'])} gaps)")
    return 0


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="command", required=True)
    for name, helptext in (("imports", "import every name of the table on CPython and on pyJVM"),
                           ("tests", "run the CPython test files of the table on both sides")):
        p = sub.add_parser(name, help=helptext)
        p.add_argument("--lane", choices=("313", "314", "315"), required=True)
        p.add_argument("--out", required=True, help="output directory (the only place the tool writes)")
        p.add_argument("--only", help="comma list of module names of the table")
        p.add_argument("--timeout", type=int, help=f"seconds per process (imports {IMPORT_TIMEOUT}, tests {TEST_TIMEOUT})")
        p.add_argument("--python", help="the lane's interpreter (default: .venv<lane> of this checkout or the main one)")
        if name == "tests":
            p.add_argument("--corpus", help="the Lib directory whose test package is run (default PYJVM_CPYTHON_LIB, "
                                            "else E:/cpython/Lib or ~/cpython/Lib; 3.15 only)")
            p.add_argument("--redo", action="store_true", help="run again test ids that already have a result file")
            p.add_argument("--budget-hours", type=float, help="TOTAL wall-time budget for this OS and lane over all invocations "
                           "(the spent time is kept in budget-<os>-<lane>.json; a resume gets what is left): ids not started when "
                           "it is used up are listed in not-run-<os>-<lane>.txt (a running id is never cut short)")
            p.add_argument("--reset-budget", action="store_true", help="forget the time spent by earlier invocations")
            p.add_argument("--order", choices=("ticket", "table"), default="ticket",
                           help="run order: ticket (plan A3: tiers B C D A, proposed entries after the roadmap's own, "
                                "asyncio/socket/subprocess/signal/os last; default) or table")
    p = sub.add_parser("report", help="write GAPS.md and gaps.json from the measurements in --out (no JVM)")
    p.add_argument("--out", required=True, help="the audit directory: tests-<os>-315/, imports-<os>-<lane>.tsv, deselect.txt; "
                                                "GAPS.md and gaps.json are written here")
    p.add_argument("--corpus", help="the Lib directory used to expand `pkg.*` test ids (default as for `tests`; without one the "
                                    "result file names are used)")
    return ap


def main(argv=None) -> int:
    ns = build_parser().parse_args(argv)
    try:
        if ns.command == "report":
            return cmd_report(ns)
        return cmd_imports(ns) if ns.command == "imports" else cmd_tests(ns)
    except AuditError as exc:
        print(f"phase4_audit: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
