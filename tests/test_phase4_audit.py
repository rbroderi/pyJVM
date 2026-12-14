# SPDX-License-Identifier: GPL-3.0-or-later
"""Q2 ticket A1: the Phase 4 audit tool (tools/phase4_audit.py, tools/phase4_probe.py, tools/phase4_modules.json) and the
SKIPREASON lines of tools/pyjvm_regrtest.py. Everything here is pure functions on canned data, a fake corpus in a temporary
directory, and a few host-interpreter subprocesses (each with a timeout); no JVM is started."""
from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
TOOLS = ROOT / "tools"


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


audit = _load("phase4_audit", TOOLS / "phase4_audit.py")


@pytest.fixture(autouse=True)
def _no_inherited_exclusive_lock(monkeypatch):
    # The gates run pytest with PYJVM_LOCK_EXCLUSIVE=1; RunLock reads it when `exclusive` is not given, and the slot tests
    # below expect the default (one slot), so a gate run would wait forever on a slot the test itself holds.
    monkeypatch.delenv("PYJVM_LOCK_EXCLUSIVE", raising=False)


def _modules(table, tier, proposed=False):
    return {e["module"] for e in table if e["tier"] == tier and bool(e.get("proposed")) == proposed}


# ---------------------------------------------------------------------------------------------------------- the table

def test_table_matches_the_ticket_name_for_name():
    table = audit.load_table()
    assert _modules(table, "A") == {"_pyio", "_pydatetime", "_pydecimal", "_py_abc", "pickle", "json", "heapq", "bisect",
                                    "operator", "functools", "stat", "warnings", "_strptime", "xml.etree"}
    assert _modules(table, "B") == {"math", "cmath", "time", "zlib", "binascii", "hashlib", "_socket", "select", "_ssl",
                                    "_bz2", "_lzma", "_csv", "array", "_struct", "unicodedata", "_locale"}
    assert _modules(table, "C") == {"_sre", "itertools", "_collections", "_random", "_codecs", "_string", "_contextvars",
                                    "_tokenize", "_opcode", "_json", "_asyncio"}
    assert _modules(table, "D") == {"posix", "fcntl", "termios", "pwd", "grp", "resource", "_posixsubprocess", "_curses",
                                    "mmap", "signal", "_sqlite3", "_ctypes", "nt", "winreg", "_winapi", "msvcrt", "_overlapped"}
    assert _modules(table, "E") == {"_testinternalcapi", "tkinter", "readline", "_testcapi", "os.fork", "os.forkpty"}
    by_name = {e["module"]: e for e in table}
    assert by_name["hashlib"]["imports"] == ["_hashlib", "_md5", "_sha1", "_sha2", "_sha3", "_blake2", "hashlib"]
    assert by_name["nt"]["tests"] == ["test_os.test_os", "test_os.test_windows", "test_ntpath"]
    assert by_name["_curses"]["os"] == "linux" and by_name["_curses"]["pty"] is True
    assert by_name["_json"]["tests"] == [] and by_name["_json"]["note"] == "speedups, later"
    assert by_name["os.fork"]["attrs"] == ["os.fork"] and by_name["os.forkpty"]["attrs"] == ["os.forkpty"]


def test_proposed_entries_have_a_reason_and_the_tier_of_the_ticket():
    table = audit.load_table()
    expected = {
        "A": {"_elementtree", "_datetime", "_decimal", "_pickle", "_bisect", "_heapq", "_functools", "_abc", "_stat",
              "_statistics", "_zoneinfo", "_uuid", "_hmac", "_types", "_suggestions", "_sysconfig"},
        "B": {"pyexpat", "_zstd"},
        "C": {"_lsprof", "_symtable", "faulthandler"},
        "D": {"_multiprocessing", "_posixshmem", "syslog", "_wmi"},
        "E": {"_tracemalloc", "_interpreters", "_remote_debugging", "_dbm", "_gdbm"},
    }
    for tier, names in expected.items():
        assert _modules(table, tier, proposed=True) == names
    for entry in table:
        if entry.get("proposed"):
            assert entry["reason"].strip()
        else:
            assert "reason" not in entry


def test_table_validation_rejects_bad_entries(tmp_path):
    def write(text):
        p = tmp_path / "t.json"
        p.write_text(text, encoding="utf-8")
        return p
    good = '{"module": "m", "tier": "A", "os": "all", "imports": ["m"], "tests": [], "note": ""}'
    audit.load_table(write("[" + good + "]"))
    for bad in ('{"module": "m", "tier": "F", "os": "all", "imports": ["m"], "tests": [], "note": ""}',
                '{"module": "m", "tier": "A", "os": "bsd", "imports": ["m"], "tests": [], "note": ""}',
                '{"module": "m", "tier": "A", "os": "all", "imports": ["m"], "tests": [], "note": "", "extra": 1}',
                '{"module": "m", "tier": "A", "os": "all", "imports": ["m"], "tests": [], "note": "", "proposed": true}',
                '{"module": "m", "tier": "A", "os": "all", "imports": ["m"], "tests": [], "note": "", "proposed": true, '
                '"reason": "  "}',
                '{"module": "m", "tier": "A", "os": "all", "imports": [], "tests": [], "note": ""}'):
        with pytest.raises(audit.AuditError):
            audit.load_table(write("[" + bad + "]"))
    with pytest.raises(audit.AuditError):
        audit.load_table(write("[" + good + "," + good + "]"))


def test_import_jobs_cover_imports_and_attributes():
    table = audit.load_table()
    jobs = audit.import_jobs([e for e in table if e["module"] in ("tkinter", "os.fork")])
    assert [(n, a) for _, n, a in jobs] == [("_tkinter", "_tkinter"), ("tkinter", "tkinter"), ("os.fork", "attr:os.fork")]


# ------------------------------------------------------------------------------------------------- the fake corpus

@pytest.fixture
def fake_test_dir(tmp_path):
    t = tmp_path / "Lib" / "test"
    (t / "test_pkg").mkdir(parents=True)
    (t / "test_pkg" / "__init__.py").write_text("", encoding="utf-8")
    for stem in ("test_b", "test_a", "helper", "utils"):
        (t / "test_pkg" / f"{stem}.py").write_text("", encoding="utf-8")
    (t / "test_warn").mkdir()
    (t / "test_warn" / "__init__.py").write_text("", encoding="utf-8")
    (t / "test_single.py").write_text("", encoding="utf-8")
    (t / "test_poll.py").write_text("", encoding="utf-8")
    return t


def test_star_expands_to_each_test_file_of_the_package_sorted(fake_test_dir):
    assert audit.expand_test_id(fake_test_dir, "test_pkg.*") == ["test_pkg.test_a", "test_pkg.test_b"]
    assert audit.expand_test_id(fake_test_dir, "test_pkg.test_a") == ["test_pkg.test_a"]
    assert audit.expand_test_id(fake_test_dir, "test_single") == ["test_single"]
    assert audit.expand_test_id(fake_test_dir, "test_warn") == ["test_warn"]      # tests in __init__.py: one id


def test_missing_ids_and_empty_packages_are_reported(fake_test_dir):
    for bad in ("test_nothing", "test_pkg.test_zzz", "nopkg.*", "test_warn.*"):
        with pytest.raises(audit.MissingTest):
            audit.expand_test_id(fake_test_dir, bad)


def _entry(module, tests, **extra):
    return {"module": module, "tier": "B", "os": "all", "imports": [module], "tests": tests, "note": "", **extra}


def test_roadmap_modules_with_a_missing_id_are_an_error_and_proposed_ones_are_dropped(fake_test_dir):
    with pytest.raises(audit.AuditError):
        audit.resolve_tests([_entry("m", ["test_single", "test_gone"])], fake_test_dir, "linux")
    entry = _entry("p", ["test_single", "test_gone"], proposed=True, reason="because")
    per_module, dropped = audit.resolve_tests([entry], fake_test_dir, "linux")
    assert per_module == {"p": ["test_single"]}
    assert dropped == [("p", "test_gone")]


def test_os_conditional_test_ids_and_module_os(fake_test_dir):
    entry = _entry("sel", ["test_single", {"id": "test_poll", "os": "posix"}, {"id": "test_epoll", "os": "linux"}])
    assert audit.ids_for_entry(entry, "windows") == ["test_single"]
    assert audit.ids_for_entry(entry, "macos") == ["test_single", "test_poll"]
    assert audit.ids_for_entry(entry, "linux") == ["test_single", "test_poll", "test_epoll"]
    assert audit.ids_for_entry(dict(entry, os="windows"), "linux") == []
    # test_epoll does not exist in the fake corpus, so it must not be expanded on windows (not an error there)
    per_module, _ = audit.resolve_tests([entry], fake_test_dir, "windows")
    assert per_module == {"sel": ["test_single"]}


def test_the_real_table_resolves_against_the_real_corpus_when_there_is_one():
    corpus = audit.default_corpus()
    if corpus is None or not (corpus / "test").is_dir():
        pytest.skip("no CPython corpus on this machine")
    table = audit.load_table()
    for host in ("windows", "linux"):
        per_module, dropped = audit.resolve_tests(table, corpus / "test", host)   # raises for a roadmap id that is missing
        assert per_module["bisect"] == ["test_bisect"]
        assert all(entry_module for entry_module, _ in dropped)
    assert "test_asyncio.test_base_events" in audit.resolve_tests(
        [e for e in table if e["module"] == "_asyncio"], corpus / "test", "linux")[0]["_asyncio"]


# --------------------------------------------------------------------------------- pass rate and status rules (canned)

def _side(outcome="ran", results=None, skipreasons=None):
    return {"outcome": outcome, "results": results or {}, "skipreasons": skipreasons or {}}


def _ids(n, status="ok", prefix="t"):
    return {f"{prefix}{i}": status for i in range(n)}


def test_rate_counts_only_what_cpython_passes():
    cpy = {**_ids(8), "x_fail": "FAIL", "x_skip": "skipped", "x_dsel": "deselected"}
    jvm = {**_ids(6), "t6": "FAIL", "x_fail": "ok", "x_skip": "ok"}     # t7 is missing on the pyJVM side
    stats = audit.pass_rate(cpy, jvm, {})
    assert (stats["D"], stats["N"], stats["impl_detail"]) == (8, 6, 0)
    assert stats["rate"] == 0.75


def test_impl_detail_skips_leave_the_denominator_with_a_case_sensitive_marker_list():
    cpy = _ids(10)
    jvm = {**_ids(7), "t7": "skipped", "t8": "skipped", "t9": "skipped"}
    reasons = {"t7": "requires CPython refcounts", "t8": "implementation detail: gc", "t9": "needs REFCOUNT"}
    stats = audit.pass_rate(cpy, jvm, reasons)
    assert (stats["D"], stats["N"], stats["impl_detail"]) == (8, 7, 2)      # t9: "REFCOUNT" is not in the fixed list
    assert audit.pass_rate(cpy, {**jvm, "t9": "skipped"}, {"t9": "uses refcount"})["impl_detail"] == 1
    assert audit.pass_rate(cpy, {**jvm, "t9": "skipped"}, {"t9": "cpython only"})["impl_detail"] == 1
    # a pyJVM skip with another reason, and a pyJVM skip of something CPython skips too, are not impl-detail
    assert audit.pass_rate({"a": "ok"}, {"a": "skipped"}, {"a": "no network"})["D"] == 1


def test_d_equal_zero_is_no_data_never_a_pass():
    assert audit.pass_rate({"a": "skipped"}, {"a": "ok"}, {})["rate"] is None
    result = {"cpython": _side(results={"a": "skipped"}), "jvm": _side(results={"a": "ok"})}
    assert audit.id_status(result) == "no-data"
    only_impl = {"cpython": _side(results={"a": "ok"}), "jvm": _side(results={"a": "skipped"},
                                                                   skipreasons={"a": "CPython only"})}
    assert audit.id_status(only_impl) == "no-data"
    assert audit.id_status({"cpython": _side(results={}), "jvm": _side(results={})}) == "no-data"


def test_floor_is_95_percent_inclusive():
    cpy = _ids(20)
    at_floor = {"cpython": _side(results=cpy), "jvm": _side(results={**cpy, "t0": "FAIL"})}
    below = {"cpython": _side(results=cpy), "jvm": _side(results={**cpy, "t0": "FAIL", "t1": "ERROR"})}
    assert audit.id_status(at_floor) == "meets-floor"
    assert audit.id_status(below) == "below-floor"
    assert audit.id_status({"cpython": _side(results=cpy), "jvm": _side(results=cpy)}) == "meets-floor"


def test_a_dead_or_stuck_jvm_is_an_outcome_never_an_empty_pass():
    cpy = _side(results=_ids(5))
    for outcome in ("timeout", "crash", "test-import-error"):
        assert audit.id_status({"cpython": cpy, "jvm": _side(outcome=outcome)}) == outcome
    # a reference that itself timed out or crashed is a visible data fault (review round 1); other non-ran outcomes are no-data
    assert audit.id_status({"cpython": _side(outcome="timeout"), "jvm": _side(results=_ids(5))}) == "cpython-error"
    assert audit.id_status({"cpython": _side(outcome="test-import-error"), "jvm": _side(results=_ids(5))}) == "no-data"
    assert audit.id_status(None) == "not-run"


def test_module_status_is_the_worst_of_its_ids_with_imports_first():
    ok, bad = {"a": "meets-floor"}, {"a": "meets-floor", "b": "below-floor"}
    assert audit.module_status({"x": "ok"}, ok) == "meets-floor"
    assert audit.module_status({"x": "ok"}, bad) == "below-floor"
    assert audit.module_status({}, {"a": "meets-floor", "b": "timeout", "c": "below-floor"}) == "timeout"
    assert audit.module_status({}, {"a": "crash", "b": "timeout"}) == "crash"
    assert audit.module_status({}, {"a": "test-import-error", "b": "crash"}) == "test-import-error"
    assert audit.module_status({}, {"a": "meets-floor", "b": "not-run"}) == "not-run"
    # an id CPython itself passes nothing of has nothing to compare: it counts only when every id of the module is like it
    assert audit.module_status({}, {"a": "meets-floor", "b": "no-data"}) == "meets-floor"
    assert audit.module_status({}, {"a": "below-floor", "b": "no-data"}) == "below-floor"
    assert audit.module_status({}, {"a": "no-data", "b": "no-data"}) == "no-data"
    assert audit.module_status({"x": "ok", "y": "import-fail"}, ok) == "import-fail"
    assert audit.module_status({"x": "absent-ok"}, ok) == "absent-ok"
    assert audit.module_status({"x": "absent-ok", "y": "ok"}, ok) == "absent-ok"      # posix on Windows, nt on Linux
    assert audit.module_status({"x": "ok", "y": "cpython-error"}, ok) == "cpython-error"
    assert audit.module_status({"x": "ok"}, {}) == "no-test"


def test_import_status_rules():
    ok = {"kind": "ok"}
    missing = {"kind": "exc", "exc": "ModuleNotFoundError", "name": "m", "text": "No module named 'm'"}
    other = {"kind": "exc", "exc": "AttributeError", "name": None, "text": "boom"}
    assert audit.import_status(ok, ok) == "ok"
    assert audit.import_status(ok, missing) == "import-fail"
    assert audit.import_status(ok, other) == "import-fail"
    assert audit.import_status(ok, {"kind": "timeout"}) == "import-fail"
    assert audit.import_status(ok, {"kind": "crash"}) == "import-fail"
    assert audit.import_status(missing, missing) == "absent-ok"
    assert audit.import_status(missing, ok) == "extra"
    assert audit.import_status(missing, {"kind": "timeout"}) == "import-fail"
    assert audit.import_status(other, ok) == "cpython-error"
    assert audit.module_import_status({"a": "ok", "b": "absent-ok"}) == "absent-ok"
    assert audit.module_import_status({"a": "absent-ok", "b": "absent-ok"}) == "absent-ok"
    assert audit.module_import_status({"a": "ok", "b": "import-fail"}) == "import-fail"
    assert audit.module_import_status({"a": "ok", "b": "extra"}) == "ok"
    # a failed or hung CPython probe is never read as ok, but a real pyJVM failure still wins
    assert audit.module_import_status({"a": "ok", "b": "cpython-error"}) == "cpython-error"
    assert audit.module_import_status({"a": "cpython-error", "b": "import-fail"}) == "import-fail"


def test_subtest_lines_fold_into_the_parent_test_on_both_sides():
    # Real 3.15 output (checked on a run): a test with a skipped subtest prints NO parent line, only
    # ``RESULT <id> (i=1) skipped`` (unittest marks the test unsuccessful); passing subtests print nothing.
    real = audit.parse_output("RESULT t.A.test_m (i=1) skipped\nRESULT t.A.test_n ok\n"
                              "SKIPREASON t.A.test_m (i=1) needs CPython refcounts\n")
    cpy = real["results"]
    assert cpy == {"t.A.test_m (i=1)": "skipped", "t.A.test_n": "ok"}
    # such a CPython test folds to skipped and leaves D (it is neither a pass nor a fail on either side)
    assert audit.fold_subtests(cpy, {})[0] == {"t.A.test_m": "skipped", "t.A.test_n": "ok"}
    assert audit.pass_rate(cpy, cpy, real["skipreasons"]) == {"D": 1, "N": 1, "impl_detail": 0, "rate": 1.0, "Dc": 0, "Nc": 0}
    # CPython passes test_m (no subtest skipped there) and pyJVM skips a subtest as an implementation detail: the
    # parent folds to skipped on pyJVM, leaves D as impl-detail, and is not a fail
    cpy_ok = {"t.A.test_m": "ok", "t.A.test_n": "ok"}
    stats = audit.pass_rate(cpy_ok, cpy, real["skipreasons"])
    assert (stats["D"], stats["N"], stats["impl_detail"]) == (1, 1, 1)
    # the same skip with another reason: the parent stays in D and counts as not passed
    assert audit.pass_rate(cpy_ok, cpy, {"t.A.test_m (i=1)": "no tty"}) == {"D": 2, "N": 1, "impl_detail": 0, "rate": 0.5, "Dc": 0, "Nc": 0}
    # a failing subtest fails the parent
    bad = {"t.A.test_m (i=0)": "FAIL", "t.A.test_m (i=1)": "skipped", "t.A.test_n": "ok"}
    assert audit.pass_rate(cpy_ok, bad, {})["N"] == 1
    assert audit.fold_subtests({"a (x=1)": "ok", "a (x=2)": "ERROR", "a": "ok"}, {})[0] == {"a": "ERROR"}
    folded = audit.fold_subtests({"a (x=1)": "skipped"}, {"a (x=1)": "one", "a": "two"})
    assert folded == ({"a": "skipped"}, {"a": "one | two"})


def test_cpython_error_probe_gives_a_visible_status_never_ok():
    other = {"kind": "exc", "exc": "AttributeError", "name": None, "text": "boom"}
    timeout = {"kind": "timeout"}
    for broken in (other, timeout):
        status = audit.import_status(broken, {"kind": "ok"})
        assert status == "cpython-error"
        assert audit.module_import_status({"n": status}) == "cpython-error"
        assert audit.module_status({"n": status}, {"t": "meets-floor"}) == "cpython-error"


# ----------------------------------------------------------------------------------------------------- tier E status

def _mnf(name, text, exc="ModuleNotFoundError"):
    return {"kind": "exc", "exc": exc, "name": name, "text": text}


def test_tier_e_status_canned_results():
    names = ["_tkinter", "tkinter"]
    ok = _mnf("_tkinter", "No module named '_tkinter' (not supported on pyJVM: pyJVM has no Tk)")
    assert audit.tier_e_status(ok, names) == "tier-e-ok"
    generic = _mnf("_tkinter", "No module named '_tkinter'")
    assert audit.tier_e_status(generic, names) == "tier-e-generic"      # today's state
    assert audit.tier_e_status(_mnf("_tkinter", "No module named '_tkinter' (not supported on pyJVM: )"), names) == \
        "tier-e-generic"                                                  # an empty reason is no reason
    assert audit.tier_e_status(_mnf("_tkinter", "No module named '_tkinter' (not supported on pyJVM:   )"), names) == \
        "tier-e-generic"
    assert audit.tier_e_status(_mnf("other", ok["text"]), names) == "tier-e-wrong"      # a wrong name attribute
    assert audit.tier_e_status(_mnf(None, ok["text"]), names) == "tier-e-wrong"
    assert audit.tier_e_status(_mnf("_tkinter", ok["text"], exc="ImportError"), names) == "tier-e-wrong"
    assert audit.tier_e_status(_mnf("tkinter", "No module named '_tkinter' (not supported on pyJVM: why)"), names) == \
        "tier-e-generic"                                                  # the text names another module than `name`
    assert audit.tier_e_status({"kind": "ok"}, names) == "tier-e-wrong"                 # the import works: wrong
    assert audit.tier_e_status({"kind": "timeout"}, names) == "tier-e-wrong"
    assert audit.tier_e_status({"kind": "crash"}, names) == "tier-e-wrong"
    assert audit.tier_e_status({"kind": "attr", "value": False}, ["os.fork"]) == "tier-e-ok"
    assert audit.tier_e_status({"kind": "attr", "value": True}, ["os.fork"]) == "tier-e-wrong"
    assert audit.tier_e_module_status({"a": "tier-e-ok", "b": "tier-e-generic"}) == "tier-e-generic"
    assert audit.tier_e_module_status({"a": "tier-e-generic", "b": "tier-e-wrong"}) == "tier-e-wrong"


# ------------------------------------------------------------------------------------------ probe and output parsing

def test_parse_probe_output():
    assert audit.parse_probe_output("IMPORT math OK\n", "math") == {"kind": "ok"}
    line = "IMPORT cmath ModuleNotFoundError name='cmath' No module named 'cmath'\n"
    assert audit.parse_probe_output(line, "cmath") == {"kind": "exc", "exc": "ModuleNotFoundError", "name": "cmath",
                                                       "text": "No module named 'cmath'"}
    assert audit.parse_probe_output("IMPORT x ValueError name=None boom\r\n", "x")["name"] is None
    assert audit.parse_probe_output("ATTR os.fork False\n", "os.fork") == {"kind": "attr", "value": False}
    crash = audit.parse_probe_output("IMPORT other OK\n", "math", returncode=3, stderr="Segmentation fault")
    assert crash["kind"] == "crash" and crash["returncode"] == 3 and "Segmentation" in crash["stderr"]


def test_the_probe_script_prints_the_documented_lines():
    proc = subprocess.run([sys.executable, str(TOOLS / "phase4_probe.py"), "math", "no_such_module_zq", "attr:os.getcwd",
                           "attr:os.no_such_attribute_zq", "attr:no_such_module_zq.attr"],
                          capture_output=True, text=True, timeout=120, stdin=subprocess.DEVNULL)
    lines = proc.stdout.splitlines()
    assert proc.returncode == 0, proc.stderr
    assert lines[0] == "IMPORT math OK"
    assert lines[1] == "IMPORT no_such_module_zq ModuleNotFoundError name='no_such_module_zq' " \
                       "No module named 'no_such_module_zq'"
    assert lines[2] == "ATTR os.getcwd True"
    assert lines[3] == "ATTR os.no_such_attribute_zq False"
    assert lines[4].startswith("IMPORT attr:no_such_module_zq.attr ") or lines[4].startswith("IMPORT no_such_module_zq.attr ")


RUNNER_OUTPUT = """\
RESULT test.test_x.A.test_one ok
RESULT test.test_x.A.test_two skipped
RESULT test.test_x.A.test_three expected failure
RESULT test.test_x.B.test_four FAIL
SKIPREASON test.test_x.A.test_two needs CPython refcounts
SUMMARY test.test_x run=4 failures=1 errors=0 skipped=1 xfail=1 xpass=0
"""


def test_parse_output_reads_results_skip_reasons_and_summaries():
    parsed = audit.parse_output(RUNNER_OUTPUT)
    assert parsed["results"]["test.test_x.A.test_three"] == "expected failure"
    assert parsed["results"]["test.test_x.B.test_four"] == "FAIL"
    assert parsed["skipreasons"] == {"test.test_x.A.test_two": "needs CPython refcounts"}
    assert parsed["summaries"]["test.test_x"].startswith("run=4")
    sub = audit.parse_output("RESULT test.x.T.test_m (i=1) skipped\nRESULT test.x.T.test_m ok\n"
                             "RESULT test.x.T.test_k (a='x y', b=2) FAIL\nRESULT test.x skipped-module needs ok\n"
                             "RESULT test.y import-error ImportError\n"
                             "SKIPREASON test.x.T.test_m (i=1) needs CPython refcounts\nSKIPREASON test.x.T.test_n no tty\n")
    assert sub["results"] == {"test.x.T.test_m (i=1)": "skipped", "test.x.T.test_m": "ok",
                              "test.x.T.test_k (a='x y', b=2)": "FAIL", "test.x": "skipped-module needs ok",
                              "test.y": "import-error ImportError"}
    assert sub["skipreasons"] == {"test.x.T.test_m (i=1)": "needs CPython refcounts", "test.x.T.test_n": "no tty"}
    pty = audit.parse_output("\x1b[0;0Hnoise RESULT test.t.A.m ok\r\nSKIPREASON test.t.A.n no tty\r\n", pty=True)
    assert pty["results"] == {"test.t.A.m": "ok"} and pty["skipreasons"] == {"test.t.A.n": "no tty"}


def test_outcome_classification():
    parsed = audit.parse_output(RUNNER_OUTPUT)
    assert audit.classify_outcome(False, parsed["results"], parsed["summaries"]) == "ran"
    assert audit.classify_outcome(True, parsed["results"], parsed["summaries"]) == "timeout"
    assert audit.classify_outcome(False, {"test.t.A.m": "ok"}, {}) == "crash"      # no SUMMARY line
    assert audit.classify_outcome(False, {}, {}) == "crash"
    assert audit.classify_outcome(False, {"test.t": "import-error AttributeError"}, {}) == "test-import-error"
    assert audit.classify_outcome(False, {"test.t": "skipped-module no gui"}, {}) == "ran"


def test_the_missing_imp_function_is_recorded_as_a_cause_and_does_not_crash_the_classifier():
    stderr = ("noise\nimport of test.test_bisect failed: AttributeError: module '_imp' has no attribute "
              "'_override_frozen_modules_for_tests'\nmore noise\n")
    cause = audit.classify_import_error(stderr)
    assert cause == {"module": "test.test_bisect", "exc_type": "AttributeError",
                     "text": "module '_imp' has no attribute '_override_frozen_modules_for_tests'",
                     "cause": "imp-override-frozen-modules"}
    other = audit.classify_import_error("import of test.t failed: ImportError: no thing\n")
    assert other["cause"] == "other" and other["exc_type"] == "ImportError"
    assert audit.classify_import_error("nothing useful") is None
    assert audit.classify_import_error("") is None
    # end to end: such a file is a test-import-error with the cause kept, and its module status says so
    side = audit.side_record(False, subprocess.CompletedProcess([], 1, "RESULT test.test_bisect import-error AttributeError\n",
                                                                stderr), 21.2, False)
    assert side["outcome"] == "test-import-error"
    assert side["import_error"]["cause"] == "imp-override-frozen-modules"
    result = {"cpython": _side(results=_ids(3)), "jvm": side}
    assert audit.id_status(result) == "test-import-error"


def test_a_timed_out_side_keeps_what_it_printed():
    proc = subprocess.CompletedProcess([], None, "RESULT test.t.A.m ok\n", "partial")
    side = audit.side_record(True, proc, 1800.04, False)
    assert side["outcome"] == "timeout" and side["results"] == {"test.t.A.m": "ok"} and side["wall"] == 1800.0
    assert audit.side_record(True, subprocess.CompletedProcess([], None, None, None), 1.0, False)["outcome"] == "timeout"


# ------------------------------------------------------------------------------- deselections, resources, refusals

def test_deselect_lines_need_a_reason_and_the_shipped_file_has_the_standing_rules():
    assert audit.parse_deselect("# c\n\na:b  # why\n") == ["a:b"]
    for bad in ("a:b\n", "a:b #\n", "a,b # why\n", "# only a comment\nx y # why\n"):
        with pytest.raises(audit.AuditError):
            audit.parse_deselect(bad)
    names = audit.parse_deselect(audit.DESELECT_PATH.read_text(encoding="utf-8"))
    assert "test_subprocess:test_preexec_fork_failure" in names
    assert {f"test_windows:Win32KillTests.{m}" for m in
            ("test_kill_sigterm", "test_kill_int", "test_CTRL_C_EVENT", "test_CTRL_BREAK_EVENT")} <= set(names)


def test_resources_are_the_intersection_and_network_cannot_be_enabled(tmp_path):
    lib = tmp_path / "Lib"
    (lib / "test" / "libregrtest").mkdir(parents=True)
    (lib / "test" / "libregrtest" / "utils.py").write_text(
        "ALL_RESOURCES = ('audio', 'curses', 'network', 'decimal', 'cpu', 'subprocess', 'urlfetch', 'walltime')\n"
        "RESOURCE_NAMES = ALL_RESOURCES + ('extralargefile', 'tzdata')\n", encoding="utf-8")
    assert audit.corpus_resources(lib) == ["curses", "decimal", "subprocess", "tzdata"]
    (lib / "test" / "libregrtest" / "utils.py").write_text("ALL_RESOURCES = ('audio', 'network')\n", encoding="utf-8")
    assert audit.corpus_resources(lib) == []                          # an old corpus has fewer resources
    (lib / "test" / "libregrtest" / "utils.py").write_text("X = 1\n", encoding="utf-8")
    with pytest.raises(audit.AuditError):
        audit.corpus_resources(lib)
    assert not set(audit.WANTED_RESOURCES) & set(audit.NEVER_RESOURCES)
    ns = audit.build_parser().parse_args(["tests", "--lane", "315", "--out", "x"])
    assert not hasattr(ns, "use") and not hasattr(ns, "resources")      # no flag can turn a resource on


def test_other_lanes_are_refused_without_a_corpus_naming_the_answer_6_directories(tmp_path, capsys):
    for lane, tag in (("313", "v3.13.18"), ("314", "v3.14.10")):
        assert audit.main(["tests", "--lane", lane, "--out", str(tmp_path)]) == 2
        err = capsys.readouterr().err
        assert tag in err and "pyjvm-work" in err and "corpus" in err and "--corpus" in err
    assert not any(tmp_path.iterdir())                                 # refused before writing anything


def test_a_corpus_without_lib_test_is_refused(tmp_path, capsys):
    assert audit.main(["tests", "--lane", "315", "--out", str(tmp_path / "o"), "--corpus", str(tmp_path / "Lib")]) == 2
    assert "no Lib/test" in capsys.readouterr().err
    assert audit.main(["imports", "--lane", "315", "--out", str(tmp_path / "o"), "--only", "no_such_module"]) == 2
    assert "no module of the table" in capsys.readouterr().err


# ------------------------------------------------------------------------------------------- the lock, the tree kill

def test_run_lock_takes_distinct_slots_and_releases_on_every_path(tmp_path):
    base = tmp_path / "run.lock"
    first = audit.RunLock("a", base=base, slots=3, poll=0.01)
    second = audit.RunLock("b", base=base, slots=3, poll=0.01)
    with first:
        assert first.held == [base] and base.read_text(encoding="utf-8").startswith("a ")
        with second:
            assert second.held == [tmp_path / "run.lock.2"]
        assert not (tmp_path / "run.lock.2").exists()
    assert not base.exists()
    with pytest.raises(RuntimeError):
        with audit.RunLock("c", base=base, slots=3, poll=0.01):
            assert base.exists()
            raise RuntimeError("the body failed")
    assert not base.exists()


def test_run_lock_waits_for_a_free_slot_and_leaves_a_slot_that_someone_else_took(tmp_path):
    base = tmp_path / "run.lock"
    base.write_text("someone else", encoding="utf-8")
    lock = audit.RunLock("a", base=base, slots=2, poll=0.01)
    with lock:
        assert lock.held == [tmp_path / "run.lock.2"]
        started = time.monotonic()
        blocked = audit.RunLock("b", base=base, slots=2, poll=0.01)
        import threading
        t = threading.Thread(target=blocked.acquire)
        t.start()
        t.join(0.3)
        assert t.is_alive() and time.monotonic() - started >= 0.3      # both slots busy: it waits
    t.join(10)
    assert blocked.held == [tmp_path / "run.lock.2"]
    blocked.release()
    assert base.read_text(encoding="utf-8") == "someone else"           # never removes a file that is not its own
    # a slot file whose text changed under us is not removed either
    stolen = audit.RunLock("d", base=tmp_path / "other.lock", slots=1, poll=0.01)
    with stolen:
        (tmp_path / "other.lock").write_text("replaced", encoding="utf-8")
    assert (tmp_path / "other.lock").read_text(encoding="utf-8") == "replaced"


def test_run_lock_permission_error_is_busy_only_when_the_slot_file_exists(tmp_path, monkeypatch):
    base = tmp_path / "run.lock"
    real_open = os.open

    def denied(path, flags, *args, **kwargs):
        raise PermissionError(13, "denied")
    monkeypatch.setattr(os, "open", denied)
    lock = audit.RunLock("a", base=base, slots=1, poll=0.01)
    with pytest.raises(PermissionError):            # no slot file: a real error (read-only directory), not a busy slot
        lock.acquire()
    assert lock.held == []
    base.write_text("someone else", encoding="utf-8")
    assert lock._try(base) is False                 # the file exists: busy
    monkeypatch.setattr(os, "open", real_open)


def test_run_lock_records_the_slot_before_writing_so_an_interrupt_leaves_no_orphan(tmp_path, monkeypatch):
    base = tmp_path / "run.lock"
    lock = audit.RunLock("a", base=base, slots=1, poll=0.01)

    def interrupted(fd, *args, **kwargs):
        os.close(fd)
        raise KeyboardInterrupt
    monkeypatch.setattr(os, "fdopen", interrupted)
    with pytest.raises(KeyboardInterrupt):
        lock.acquire()
    monkeypatch.undo()
    assert lock.held == []              # acquire released what it had taken
    assert not base.exists()            # an empty slot file was ours (text mismatch is only for someone else's file)


@pytest.mark.skipif(os.name != "nt", reason="the junction fallback is Windows only")
def test_link_directory_falls_back_to_a_junction_when_symlinks_are_refused(tmp_path, monkeypatch):
    target = tmp_path / "real"
    target.mkdir()
    (target / "f.txt").write_text("x", encoding="utf-8")

    def refused(self, *args, **kwargs):
        raise OSError(1314, "A required privilege is not held by the client")
    monkeypatch.setattr(Path, "symlink_to", refused)
    audit.link_directory(tmp_path / "link", target)
    assert (tmp_path / "link" / "f.txt").read_text(encoding="utf-8") == "x"
    subprocess.run(["cmd", "/c", "rmdir", str(tmp_path / "link")], check=True, timeout=30)    # removes the junction only
    assert (target / "f.txt").exists()


def test_run_lock_release_leaves_a_slot_it_cannot_read(tmp_path, monkeypatch):
    base = tmp_path / "run.lock"
    lock = audit.RunLock("a", base=base, slots=1, poll=0.01)
    lock.acquire()

    def denied(self, *args, **kwargs):
        raise PermissionError(13, "denied")
    monkeypatch.setattr(Path, "read_text", denied)
    lock.release()                      # must not raise
    monkeypatch.undo()
    assert lock.held == [] and base.exists()


def test_run_lock_exclusive_takes_every_slot(tmp_path):
    base = tmp_path / "run.lock"
    with audit.RunLock("full", base=base, slots=3, exclusive=True, poll=0.01) as lock:
        assert len(lock.held) == 3 and all(p.exists() for p in lock.held)
    assert not any(tmp_path.glob("run.lock*"))


def test_run_lock_needs_a_configured_directory(tmp_path, monkeypatch):
    monkeypatch.delenv("PYJVM_LOCK", raising=False)
    monkeypatch.delenv("PYJVM_WORK", raising=False)
    with pytest.raises(audit.AuditError):
        audit.RunLock("x")
    monkeypatch.setenv("PYJVM_WORK", str(tmp_path / "missing"))
    with pytest.raises(audit.AuditError):
        audit.RunLock("x")
    monkeypatch.setenv("PYJVM_WORK", str(tmp_path))
    assert audit.RunLock("x").base == tmp_path / "run.lock"


def test_run_tree_kills_the_whole_tree_on_timeout():
    code = ("import subprocess, sys, time\n"
            "subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(120)'])\n"
            "time.sleep(120)\n")
    started = time.monotonic()
    with pytest.raises(subprocess.TimeoutExpired):
        audit.run_tree([sys.executable, "-c", code], dict(os.environ), 3)
    assert time.monotonic() - started < 60
    done = audit.run_tree([sys.executable, "-c", "print('hi')"], dict(os.environ), 60)
    assert done.stdout.strip() == "hi" and done.returncode == 0


# ------------------------------------------------------------------------------------------------ SKIPREASON lines

def test_pyjvm_regrtest_prints_one_skipreason_line_per_skipped_test(tmp_path):
    pkg = tmp_path / "test"
    pkg.mkdir()
    (pkg / "__init__.py").write_text("", encoding="utf-8")
    (pkg / "test_skipper.py").write_text(
        "import unittest\n"
        "class T(unittest.TestCase):\n"
        "    @unittest.skip('needs CPython\\nrefcounts   here')\n"
        "    def test_a(self): pass\n"
        "    def test_b(self): pass\n"
        "    def test_c(self): self.skipTest('no ' + 'gui' * 100)\n", encoding="utf-8")
    env = dict(os.environ, PYTHONPATH=str(tmp_path))
    proc = subprocess.run([sys.executable, str(TOOLS / "pyjvm_regrtest.py"), "test_skipper"], env=env, cwd=str(tmp_path),
                          capture_output=True, text=True, timeout=120, stdin=subprocess.DEVNULL)
    lines = proc.stdout.splitlines()
    assert "SKIPREASON test.test_skipper.T.test_a needs CPython refcounts here" in lines
    skip_c = [l for l in lines if l.startswith("SKIPREASON test.test_skipper.T.test_c ")]
    assert len(skip_c) == 1 and len(skip_c[0].split(" ", 2)[2]) == 200
    assert sum(1 for l in lines if l.startswith("SKIPREASON ")) == 2
    assert lines.index("RESULT test.test_skipper.T.test_c skipped") < lines.index(skip_c[0]) < \
        [i for i, l in enumerate(lines) if l.startswith("SUMMARY ")][0]
    parsed = audit.parse_output(proc.stdout)
    assert parsed["results"]["test.test_skipper.T.test_b"] == "ok"
    assert audit.classify_outcome(False, parsed["results"], parsed["summaries"]) == "ran"


# ---------------------------------------------------------------------------------------- A1b: run controls (fake runners)

def _rec(outcome="ran", wall=1.0, results=None, **extra):
    return {"outcome": outcome, "wall": wall, "results": results or {"a": "ok"}, "skipreasons": {}, **extra}


class FakeRunner:
    """run(side, deselect, verbose, timeout) from a script: a function (side, deselect, verbose) -> record. Keeps calls."""
    def __init__(self, fn):
        self.fn, self.calls = fn, []

    def __call__(self, side, deselect, verbose, timeout):
        self.calls.append((side, list(deselect), verbose, timeout))
        return self.fn(side, list(deselect), verbose)


def test_last_started_test_names_only_an_open_test():
    hung = ("test_a (test.test_x.T.test_a) ... ok\ntest_b (test.test_x.T.test_b) ... ok\n"
            "test_c (test.test_x.T.test_c) ... ")
    assert audit.last_started_test(hung) == "test.test_x.T.test_c"
    doc = "test_a (test.test_x.T.test_a)\nA docstring line ... ok\ntest_d (test.test_x.T.test_d)\nDoc of d ... "
    assert audit.last_started_test(doc) == "test.test_x.T.test_d"
    assert audit.last_started_test("test_a (test.test_x.T.test_a) ... ok\n") is None      # hang between tests
    assert audit.last_started_test("test_a (test.test_x.T.test_a) ... skipped 'no'\n") is None
    assert audit.last_started_test("no tests started\n") is None
    assert audit.deselect_entry("test.test_x.T.test_c", "test_x") == "test_x:T.test_c"
    assert audit.deselect_entry("T.m", "test_x") is None
    assert audit.deselect_entry("test.test_y.T.test_c", "test_x") is None          # another module: name nothing
    assert audit.deselect_entry("test.test_x.test_c", "test_x") is None


def test_last_started_test_real_formats_subtests_prints_and_wrong_names():
    start = "test_m (test.test_x.T.test_m) ... "
    # a subtest FAIL / skip (indented) does not finish the parent, but unittest prints no parent line either, so a later hang
    # (in a later subtest, or in the next class's setUpClass, a tearDownClass, tearDownModule) is ambiguous: nothing is named
    sub_fail = "test_a (test.test_x.T.test_a) ... ok\n" + start + "\n  test_m (test.test_x.T.test_m) (i=0) ... FAIL\n"
    sub_skip = start + "\n  test_m (test.test_x.T.test_m) (i=0) ... skipped 'no gui'\n"
    for text in (sub_fail, sub_skip):
        assert audit.last_started_test(text) is None
        assert audit.started_test(text) == (None, True)
    # the same bytes whatever hangs after the test: the three fixture shapes of real verbose output
    for fixture in ("setUpClass of the next class", "tearDownClass", "tearDownModule"):
        assert audit.started_test(sub_fail) == (None, True), fixture
    # a test with no subtest lines is still named
    assert audit.started_test(start) == ("test.test_x.T.test_m", False)
    assert audit.started_test("test_a (test.test_x.T.test_a) ... ok\n" + start) == ("test.test_x.T.test_m", False)
    # ... and the parent's own result (column 0) after its subtests finishes it
    assert audit.last_started_test(sub_fail + "FAIL\n") is None
    assert audit.last_started_test(sub_skip + "skipped 'no gui'\n") is None
    # the test's own output ("ok" in its text, an "ok" line on stdout) is not its result: the parser reads stderr only, and
    # a first line that merely contains the word does not finish the test
    assert audit.last_started_test(start + "prints ok here\n") == "test.test_x.T.test_m"
    assert audit.last_started_test(start + "okay\n") == "test.test_x.T.test_m"
    # only unittest's start format counts: a stray `word (dotted.name)` line, or a method that is not the id's last part
    assert audit.last_started_test("warning (foo.bar) happened\n") is None
    assert audit.last_started_test("test_other (test.test_x.T.test_m) ... \n") is None


def test_deselect_entries_for_submodules_and_nested_classes(tmp_path):
    lib = tmp_path / "test"
    (lib / "test_os").mkdir(parents=True)
    (lib / "test_os" / "__init__.py").write_text("", encoding="utf-8")
    (lib / "test_os" / "test_windows.py").write_text("", encoding="utf-8")
    (lib / "test_x.py").write_text("", encoding="utf-8")
    assert audit.deselect_entry("test.test_os.test_windows.W.test_k", "test_os", lib) == "test_windows:W.test_k"
    assert audit.deselect_entry("test.test_os.test_windows.W.test_k", "test_os.test_windows", lib) == "test_windows:W.test_k"
    assert audit.deselect_entry("test.test_x.Outer.Inner.test_k", "test_x", lib) == "test_x:Outer.Inner.test_k"
    assert audit.deselect_entry("test.test_x.Outer.Inner.test_k", "test_x") == "test_x:Outer.Inner.test_k"
    # the written line really deselects: the guard matches by __qualname__ (run in a subprocess on the host python)
    pkg = tmp_path / "pk" / "test"
    pkg.mkdir(parents=True)
    (pkg / "__init__.py").write_text("", encoding="utf-8")
    (pkg / "support.py").write_text("use_resources = []\ndef is_resource_enabled(resource):\n    return False\n", encoding="utf-8")
    (pkg / "test_nest.py").write_text(
        "import unittest\n"
        "class Outer:\n"
        "    class Inner(unittest.TestCase):\n"
        "        def test_k(self): pass\n"
        "        def test_j(self): pass\n"
        "Alias = Outer.Inner\n", encoding="utf-8")       # the loader only finds top-level names; the id keeps the qualname
    runner = tmp_path / "guard.py"
    runner.write_text(audit.GUARD.read_text(encoding="utf-8"), encoding="utf-8", newline="\n")
    env = dict(os.environ, PYTHONPATH=str(tmp_path / "pk"), C1_TOOLS=str(TOOLS), C1_DESELECT="test_nest:Outer.Inner.test_k",
               PYJVM_CPYTHON_LIB=str(tmp_path))
    proc = subprocess.run([sys.executable, str(runner), "test_nest"], env=env, cwd=str(tmp_path), capture_output=True,
                          text=True, timeout=120, stdin=subprocess.DEVNULL)
    parsed = audit.parse_output(proc.stdout)["results"]
    assert parsed.get("test.test_nest.Outer.Inner.test_k") == "deselected", proc.stdout + proc.stderr
    assert parsed.get("test.test_nest.Outer.Inner.test_j") == "ok"


def test_the_verbose_runner_streams_each_test_start_so_a_hang_can_be_named(tmp_path):
    pkg = tmp_path / "test"
    pkg.mkdir()
    (pkg / "__init__.py").write_text("", encoding="utf-8")
    (pkg / "test_hangs.py").write_text(
        "import time, unittest\n"
        "class T(unittest.TestCase):\n"
        "    def test_a(self): pass\n"
        "    def test_b(self): time.sleep(300)\n", encoding="utf-8")
    env = dict(os.environ, PYTHONPATH=str(tmp_path))
    with pytest.raises(subprocess.TimeoutExpired) as info:
        audit.run_tree([sys.executable, str(TOOLS / "pyjvm_regrtest.py"), "-v", "test_hangs"], env, 15, cwd=tmp_path)
    assert audit.last_started_test(audit._text(info.value.stderr)) == "test.test_hangs.T.test_b"


def test_a_timeout_is_rerun_with_v_the_stuck_test_deselected_and_the_id_rerun_and_passes():
    def script(side, deselect, verbose):
        if verbose:
            return _rec("timeout", 900, last_started="test.test_x.T.test_c")
        if side == "jvm" and "test_x:T.test_c" not in deselect:
            return _rec("timeout", 1800)
        return _rec()
    run, added = FakeRunner(script), []
    result = audit.measure_id(run, "test_x", ["test_s:S.m"], added.append, 1800)
    assert added == ["test_x:T.test_c"]
    assert result["outcome"] == "ran" and result["deselect"] == ["test_s:S.m", "test_x:T.test_c"]
    assert [a["kind"] for a in result["attempts"]] == ["initial", "verbose", "after-deselect"]
    assert result["hang"] == {"stuck_test": "test.test_x.T.test_c", "deselected": "test_x:T.test_c"}
    assert (run.calls[2][0], run.calls[2][2], run.calls[2][3]) == ("jvm", True, 900)          # the -v rerun: 900 s
    # CPython ran again with the new list, as the pyJVM side did
    assert [c for c in run.calls[3:]] == [("cpython", ["test_s:S.m", "test_x:T.test_c"], False, 1800),
                                         ("jvm", ["test_s:S.m", "test_x:T.test_c"], False, 1800)]
    assert audit.id_status({"cpython": result["cpython"], "jvm": result["jvm"]}) == "meets-floor"


def test_an_ambiguous_hang_after_a_subtest_result_deselects_nothing():
    def script(side, deselect, verbose):
        if verbose:
            return _rec("timeout", 900, last_started=None, ambiguous=True)
        return _rec("timeout", 1800) if side == "jvm" else _rec()
    added = []
    result = audit.measure_id(FakeRunner(script), "test_x", [], added.append, 1800)
    assert added == [] and result["outcome"] == "timeout"
    assert result["hang"]["ambiguous"] is True and "ambiguous after a subtest result" in result["hang"]["note"]
    assert [a["kind"] for a in result["attempts"]] == ["initial", "verbose"]


def test_a_second_timeout_after_the_deselect_is_final():
    def script(side, deselect, verbose):
        if side == "jvm":
            return _rec("timeout", 900 if verbose else 1800, last_started="test.test_x.T.test_c" if verbose else None)
        return _rec()
    added = []
    result = audit.measure_id(FakeRunner(script), "test_x", [], added.append, 1800)
    assert added == ["test_x:T.test_c"] and result["outcome"] == "timeout"
    assert len(result["attempts"]) == 3
    assert audit.id_status({"cpython": result["cpython"], "jvm": result["jvm"]}) == "timeout"


@pytest.mark.parametrize("probe", [_rec("timeout", 900, last_started=None), _rec("ran", 50)])
def test_no_stuck_test_found_deselects_nothing_and_keeps_the_timeout(probe):
    def script(side, deselect, verbose):
        if verbose:
            return probe
        return _rec("timeout", 1800) if side == "jvm" else _rec()
    added = []
    run = FakeRunner(script)
    result = audit.measure_id(run, "test_x", [], added.append, 1800)
    assert added == [] and result["outcome"] == "timeout"
    assert result["hang"]["stuck_test"] is None and result["hang"]["deselected"] is None and result["hang"]["note"]
    assert [a["kind"] for a in result["attempts"]] == ["initial", "verbose"]
    assert len(run.calls) == 3


def test_a_stuck_test_that_is_already_deselected_is_not_added_twice():
    def script(side, deselect, verbose):
        return _rec("timeout", 5, last_started="test.test_x.T.test_c") if side == "jvm" else _rec()
    added = []
    result = audit.measure_id(FakeRunner(script), "test_x", ["test_x:T.test_c"], added.append, 10)
    assert added == [] and "already deselected" in result["hang"]["note"]


def test_the_deselect_file_gets_the_line_in_the_existing_format(tmp_path):
    path = tmp_path / "deselect.txt"
    path.write_text("# header\ntest_a:A.m  # why", encoding="utf-8")            # no final newline
    audit.append_deselect_line(path, "test_x:T.test_c", "hang on pyJVM, 2026-12-12")
    assert audit.parse_deselect(path.read_text(encoding="utf-8")) == ["test_a:A.m", "test_x:T.test_c"]
    assert path.read_text(encoding="utf-8").endswith("test_x:T.test_c  # hang on pyJVM, 2026-12-12\n")


def test_crash_logs_are_kept_before_the_cwd_goes_and_the_crash_is_not_retried(tmp_path):
    cwd = tmp_path / "run-1"
    cwd.mkdir()
    (cwd / "hs_err_pid11.log").write_text("fatal error", encoding="utf-8")
    (cwd / "hs_err_pid12.log").write_text("another", encoding="utf-8")
    crashes = tmp_path / "out" / "crashes"
    kept = audit.keep_crash_logs(cwd, crashes, "linux", "315", "test_x")
    assert [Path(p).name for p in kept] == ["linux-315-test_x-1.log", "linux-315-test_x-2.log"]
    assert (crashes / "linux-315-test_x-1.log").read_text(encoding="utf-8") == "fatal error"
    assert not list(cwd.glob("hs_err_pid*.log"))
    (cwd / "hs_err_pid13.log").write_text("third", encoding="utf-8")
    assert [Path(p).name for p in audit.keep_crash_logs(cwd, crashes, "linux", "315", "test_x")] == ["linux-315-test_x-3.log"]
    assert audit.keep_crash_logs(cwd, crashes, "linux", "315", "test_x") == []

    def script(side, deselect, verbose):
        return (_rec("crash", 3, results={}, crash_logs=kept) if side == "jvm" else _rec())
    run = FakeRunner(script)
    result = audit.measure_id(run, "test_x", [], lambda e: None, 1800)
    assert result["outcome"] == "crash" and result["crash_logs"] == kept and len(run.calls) == 2    # one try per side
    assert audit.id_status({"cpython": result["cpython"], "jvm": result["jvm"]}) == "crash"
    assert result["attempts"][0]["jvm"]["crash_logs"] == kept


def test_ticket_order_and_table_order_on_a_small_table():
    def entry(module, tier, proposed=False):
        return {"module": module, "tier": tier, **({"proposed": True, "reason": "r"} if proposed else {})}
    entries = [entry("a1", "A"), entry("d1", "D"), entry("b_prop", "B", True), entry("b1", "B"), entry("c1", "C"),
               entry("asyncio", "B"), entry("sock", "D"), entry("os", "D"), entry("d2", "D"), entry("sub", "C"),
               entry("sig", "D")]
    per = {"a1": ["test_a1"], "d1": ["test_d1"], "b_prop": ["test_bp"], "b1": ["test_b1"], "c1": ["test_c1"],
           "asyncio": ["test_asyncio.test_tasks", "test_asyncio.test_locks"], "sock": ["test_socket"],
           "os": ["test_os.test_posix", "test_os.test_windows"], "d2": ["test_d2"], "sub": ["test_subprocess"],
           "sig": ["test_signal"]}
    assert audit.ticket_order(entries, per, "ticket") == [
        "test_b1", "test_bp",                       # tier B: the roadmap's own, then the proposed
        "test_c1", "test_d1", "test_d2", "test_a1",
        "test_asyncio.test_tasks", "test_asyncio.test_locks", "test_socket", "test_subprocess", "test_signal",
        "test_os.test_posix", "test_os.test_windows"]
    assert audit.ticket_order(entries, per, "table")[:4] == ["test_a1", "test_d1", "test_bp", "test_b1"]
    assert len(audit.ticket_order(entries, per, "table")) == 13


def _fake_corpus_and_args(tmp_path, monkeypatch, ids, budget, clock, redo=False):
    """cmd_tests with fake pieces: no JVM, no process. Returns (namespace, calls)."""
    test_dir = tmp_path / "Lib" / "test"
    test_dir.mkdir(parents=True, exist_ok=True)
    entries = [{"module": i, "tier": "A", "os": "all", "imports": [i], "tests": [i]} for i in ids]
    monkeypatch.setattr(audit, "select_entries", lambda table, only: entries)
    monkeypatch.setattr(audit, "load_table", lambda: entries)
    monkeypatch.setattr(audit, "resolve_tests", lambda e, d, h: ({x["module"]: [x["module"]] for x in e}, []))
    monkeypatch.setattr(audit, "corpus_resources", lambda c: [])
    monkeypatch.setattr(audit, "lane_python", lambda lane, py: Path(sys.executable))
    monkeypatch.setattr(audit, "warm_build", lambda *a, **k: None)
    monkeypatch.setattr(audit, "link_directory", lambda link, target: link.mkdir())
    monkeypatch.setattr(audit, "run_cpython_test_module", lambda: type("R", (), {"_run": None, "PTY": False, "run_cpython": None, "run_jvm": None})())
    monkeypatch.setattr(audit.time, "monotonic", clock)
    deselect = tmp_path / "deselect.txt"
    deselect.write_text("t:T.m  # r\n", encoding="utf-8")
    monkeypatch.setattr(audit, "DESELECT_PATH", deselect)
    calls = []

    def fake_run_side(fn, python, env, args, timeout, pty, cwd, verbose=False):
        calls.append(args[-1])
        clock.now += 100                         # each side run takes 100 s of the fake clock
        return {"outcome": "ran", "wall": 100.0, "results": {"x": "ok"}, "skipreasons": {}}
    monkeypatch.setattr(audit, "run_side", fake_run_side)
    return audit.build_parser().parse_args(
        ["tests", "--lane", "315", "--out", str(tmp_path / "out"), "--corpus", str(tmp_path / "Lib"),
         *(["--budget-hours", str(budget)] if budget else []), *(["--redo"] if redo else [])]), calls


class FakeClock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


def test_a_pty_timeout_keeps_what_the_pty_drained_so_the_hang_can_be_named(tmp_path, monkeypatch):
    fake = tmp_path / "fake_pty.py"
    fake.write_text(
        "import types\n"
        "def run(argv, timeout=60.0, env=None, cwd=None, **kw):\n"
        "    out = b'test_a (test.test_x.T.test_a) ... ok\\r\\ntest_b (test.test_x.T.test_b) ... '\n"
        "    return types.SimpleNamespace(timed_out=True, returncode=None, output=out, cwd=cwd)\n", encoding="utf-8")
    monkeypatch.setattr(audit, "require_posix", lambda: None)
    rct = types_namespace = type("R", (), {"PTY_RUN": fake})()
    with pytest.raises(subprocess.TimeoutExpired) as info:
        audit.pty_run_in(rct, ["x"], {}, 5, tmp_path)
    assert "test_b" in audit._text(info.value.output)
    rec = audit.run_side(lambda py, env, args, t: audit.pty_run_in(rct, args, env, t, tmp_path), "py", {}, ["x"], 5, True,
                         tmp_path, verbose=True)
    assert rec["outcome"] == "timeout" and rec["last_started"] == "test.test_x.T.test_b"


def test_the_budget_stops_starting_ids_lists_them_and_a_resume_runs_them(tmp_path, monkeypatch):
    clock = FakeClock()
    ids = ["test_one", "test_two", "test_three", "test_four"]
    # 400 s budget; an id costs 200 s (cpython + jvm): two ids start, the others are not run
    ns, calls = _fake_corpus_and_args(tmp_path, monkeypatch, ids, 400 / 3600, clock)
    assert audit.cmd_tests(ns) == 0
    out = tmp_path / "out"
    host, rdir = audit.host_os(), None
    rdir = out / f"tests-{host}-315"
    assert sorted(p.stem for p in rdir.glob("*.json")) == ["test_one", "test_two"]
    assert (out / f"not-run-{host}-315.txt").read_text(encoding="utf-8").split() == ["test_three", "test_four"]
    lines = (out / f"progress-{host}-315.log").read_text(encoding="utf-8").splitlines()
    assert len(lines) == 2 and lines[0].split()[2:4] == ["test_one", "meets-floor"] and lines[0].endswith("s")
    # the id that was running when the budget ran out is not cut short: both of its sides ran
    assert calls == ["test.test_one"] * 2 + ["test.test_two"] * 2
    assert json.loads((out / f"budget-{host}-315.json").read_text(encoding="utf-8"))["spent_seconds"] == 400
    # the budget is cumulative: a second invocation with the same 400 s total has nothing left, every id stays not-run
    ns1, calls1 = _fake_corpus_and_args(tmp_path, monkeypatch, ids, 400 / 3600, clock)
    assert audit.cmd_tests(ns1) == 0 and calls1 == []
    assert (out / f"not-run-{host}-315.txt").read_text(encoding="utf-8").split() == ["test_three", "test_four"]
    # 450 s in total leaves 50 s: one more id starts (and runs to its end), then the budget is spent again
    ns1b, calls1b = _fake_corpus_and_args(tmp_path, monkeypatch, ids, 450 / 3600, clock)
    assert audit.cmd_tests(ns1b) == 0 and calls1b == ["test.test_three"] * 2
    assert (out / f"not-run-{host}-315.txt").read_text(encoding="utf-8").split() == ["test_four"]
    # --reset-budget forgets the spent time (here a stale list with a different scope is also rebuilt, not trusted)
    (out / f"not-run-{host}-315.txt").write_text("stale\n", encoding="utf-8")
    ns1c, calls1c = _fake_corpus_and_args(tmp_path, monkeypatch, ids, 100 / 3600, clock)
    ns1c.reset_budget = True
    assert audit.cmd_tests(ns1c) == 0 and calls1c == ["test.test_four"] * 2
    assert not (out / f"not-run-{host}-315.txt").exists()
    # an --only run still lists the whole scope's ids that have no result, and a crash mid-run still refreshes the file
    (rdir / "test_four.json").unlink()
    ns1d, _ = _fake_corpus_and_args(tmp_path, monkeypatch, ids, None, clock)
    ns1d.only = "test_one"
    monkeypatch.setattr(audit, "select_entries", lambda table, only: [e for e in table if e["module"] == only])
    assert audit.cmd_tests(ns1d) == 0
    assert (out / f"not-run-{host}-315.txt").read_text(encoding="utf-8").split() == ["test_four"]
    (rdir / "test_four.json").write_text("{}", encoding="utf-8")
    (out / f"not-run-{host}-315.txt").unlink()
    # resume with no budget: kept ids are skipped, the not-run ones run, the list file goes away
    for stale in ("test_three", "test_four"):
        (rdir / f"{stale}.json").unlink()
    ns2, calls2 = _fake_corpus_and_args(tmp_path, monkeypatch, ids, None, clock)
    assert audit.cmd_tests(ns2) == 0
    assert calls2 == ["test.test_three"] * 2 + ["test.test_four"] * 2
    assert not (out / f"not-run-{host}-315.txt").exists()
    assert len(list(rdir.glob("*.json"))) == 4
    assert len((out / f"progress-{host}-315.log").read_text(encoding="utf-8").splitlines()) == 6     # appended, never rewritten


# ------------------------------------------------------------------------------------------ A4: the report (canned and committed)

AUDIT_DIR = ROOT / "work" / "q2" / "audit"
HOSTS = ("windows", "linux")
UNCAUGHT_TAIL = ('  File "x/case.py", line 718, in run\n    if stopTestRun is not None:\n'
                 '  File "x/test_runners.py", line 19, in interrupt_self\n    _thread.interrupt_main()\nKeyboardInterrupt\n')


def test_a_run_that_exits_on_an_uncaught_exception_is_not_a_crash():
    cpy = _side(results=_ids(3))
    died = {**_side(outcome="crash"), "returncode": 1, "stderr_tail": UNCAUGHT_TAIL}
    assert audit.id_status({"cpython": cpy, "jvm": died}) == "uncaught-exception"
    info = audit.uncaught_exception(died)
    assert info == {"exception": "KeyboardInterrupt", "text": "", "frame": "_thread.interrupt_main()"}
    # an hs_err file, kept crash logs, another exit status, or no traceback keep it a crash
    for changed in ({"hs_err": "# fatal error"}, {"crash_logs": ["x.log"]}, {"returncode": 134}, {"returncode": None},
                    {"stderr_tail": "regrtest_guard: use_resources=\n"}, {"stderr_tail": ""}):
        assert audit.id_status({"cpython": cpy, "jvm": {**died, **changed}}) == "crash", changed
    assert audit.id_status({"cpython": cpy, "jvm": _side(outcome="crash")}) == "crash"
    assert audit.worst(["crash", "uncaught-exception", "timeout"], audit.TEST_ORDER) == "crash"


def test_failures_are_clustered_by_exception_and_the_first_sixty_characters_of_the_message():
    tail = ("ERROR: test_a (test.test_x.T.test_a)\n" + "-" * 70 + "\nTraceback (most recent call last):\n"
            '  File "f.py", line 3, in test_a\n    f()\nTypeError: bad operand ' + "z" * 80 + "\n\n" + "=" * 70 + "\n"
            "FAIL: test_b (test.test_x.T.test_b) (i=1)\n" + "-" * 70 + "\nTraceback (most recent call last):\n"
            '  File "f.py", line 9, in test_b\n    g()\nAssertionError: 1 != 2\nsecond line\n' + "=" * 70 + "\n"
            "ERROR: test_c (test.test_x.T.test_c)\n" + "-" * 70 + "\nTraceback (most recent call last):\n"
            '  File "f.py", line 3, in test_c\n    f()\nTypeError: bad operand ' + "z" * 80 + "\n")
    found = audit.tail_failures(tail)
    assert found["test.test_x.T.test_a"][0] == "TypeError" and found["test.test_x.T.test_b"] == ("AssertionError", "1 != 2")
    cpy = {f"test.test_x.T.test_{c}": "ok" for c in "abcdef"}
    jvm = {**cpy, "test.test_x.T.test_a": "ERROR", "test.test_x.T.test_b (i=1)": "FAIL", "test.test_x.T.test_c": "ERROR",
           "test.test_x.T.test_d": "ERROR"}
    del jvm["test.test_x.T.test_e"]
    jvm["test.test_x.T.test_f"] = "skipped"
    result = {"cpython": _side(results=cpy), "jvm": {**_side(results=jvm, skipreasons={"test.test_x.T.test_f": "need X"}),
                                                    "stderr_tail": tail, "import_error": None}}
    clusters: dict = {}
    audit.result_clusters("test_x", result, "below-floor", clusters)
    got = audit.sorted_clusters(clusters)
    assert got[0] == {"count": 2, "exception": "TypeError", "text": ("bad operand " + "z" * 80)[:60]}
    assert {(c["exception"], c["text"]) for c in got[1:]} == {
        ("AssertionError", "1 != 2"), ("skipped", "need X"), ("no-result", "pyJVM printed no result for the test"),
        ("unknown", "not in the saved stderr tail (last 3000 characters)")}
    assert sum(c["count"] for c in got) == 6        # every failing test is in exactly one cluster


def _canned(results=None, rows=None, lanes=("313", "314", "315")):
    """A one-OS-pair data set: the same results and import rows for both OSes."""
    imports = {h: {lane: (rows if lane in lanes else None) for lane in audit.REPORT_LANES} for h in HOSTS}
    return {h: dict(results or {}) for h in HOSTS}, imports


def _row(module, name, status, jvm="OK", cpython="OK", detail=""):
    return {"module": module, "tier": "x", "name": name, "cpython": cpython, "jvm": jvm, "status": status,
            "attempts": "1/1", "detail": detail}


def _result(cpy, jvm, jvm_outcome="ran", **jextra):
    return {"cpython": _side(results=cpy), "jvm": {**_side(jvm_outcome, jvm), "wall": 2.5, "stderr_tail": "", **jextra},
            "attempts": [{}], "id": "x"}


def test_build_records_keeps_every_module_and_marks_what_was_not_run(tmp_path):
    table = [
        {"module": "mod_ok", "tier": "A", "os": "all", "imports": ["mod_ok"], "tests": ["test_ok"], "note": ""},
        {"module": "mod_missing", "tier": "B", "os": "all", "imports": ["mod_missing"], "tests": ["test_missing"], "note": ""},
        {"module": "mod_posix", "tier": "D", "os": "posix", "imports": ["mod_posix"], "tests": ["test_posix"], "note": ""},
        {"module": "mod_tier_e", "tier": "E", "os": "all", "imports": ["mod_tier_e"], "tests": [], "note": ""},
        {"module": "mod_e_ok", "tier": "E", "os": "all", "imports": ["mod_e_ok"], "tests": [], "note": ""},
        {"module": "mod_prop", "tier": "C", "os": "all", "imports": ["mod_prop"], "tests": ["test_gone"], "note": "",
         "proposed": True, "reason": "because"},
    ]
    rows = {("mod_ok", "mod_ok"): _row("mod_ok", "mod_ok", "ok"),
            ("mod_tier_e", "mod_tier_e"): _row("mod_tier_e", "mod_tier_e", "tier-e-generic", jvm="ModuleNotFoundError",
                                               detail="name='mod_tier_e' No module named 'mod_tier_e'"),
            ("mod_e_ok", "mod_e_ok"): _row("mod_e_ok", "mod_e_ok", "tier-e-ok", jvm="ModuleNotFoundError"),
            ("mod_prop", "mod_prop"): _row("mod_prop", "mod_prop", "ok")}
    cpy = _ids(100, prefix="a")
    results = {"test_ok": _result(cpy, cpy)}
    res, imp = _canned(results, rows, lanes=("315",))
    recs = {r["module"]: r for r in audit.build_records(table, "windows", res, imp, None)}
    assert [r["module"] for r in audit.build_records(table, "windows", res, imp, None)] == [e["module"] for e in table]
    assert recs["mod_ok"]["status"] == "meets-floor" and recs["mod_ok"]["rate"] == 1.0
    assert recs["mod_missing"]["status"] == "not-run"                    # no import row and no result file: never left out
    assert recs["mod_missing"]["tests"][0]["status"] == "not-run"
    assert recs["mod_posix"]["status"] == "n/a"                          # listed, with its OS restriction
    assert recs["mod_tier_e"]["status"] == "tier-e-generic" and recs["mod_e_ok"]["status"] == "tier-e-ok"
    # no corpus: a proposed entry's plain id with no result file is not-run, never dropped and never no-test (review round 1)
    assert recs["mod_prop"]["status"] == "not-run" and recs["mod_prop"]["tests"][0]["status"] == "not-run"
    assert recs["mod_prop"]["dropped"] == []
    assert recs["mod_ok"]["import_by_lane"] == {"313": "not-run", "314": "not-run", "315": "ok"}
    gaps = audit.make_gaps(list(recs.values()))
    by = {g["module"]: g for g in gaps}
    assert set(by) == {"mod_missing", "mod_tier_e", "mod_prop"}
    assert by["mod_missing"]["class"] == "not-run" and by["mod_tier_e"]["class"] == "tier-e"
    assert by["mod_tier_e"]["clusters"] == [{"count": 1, "exception": "ModuleNotFoundError",
                                             "text": "No module named 'mod_tier_e'"}]
    assert all(set(g) == {"id", "module", "tier", "os", "proposed", "status", "lanes", "tests", "clusters", "class",
                          "c_accel_tests", "c_accel_evidence_from", "c_accel_in"} for g in gaps)
    assert by["mod_missing"]["id"] == "GAP-B-mod_missing-windows"


def test_a_generic_tier_e_text_is_a_gap_and_an_import_failure_settles_the_module():
    table = [{"module": "t", "tier": "E", "os": "all", "imports": ["t"], "tests": [], "note": ""},
             {"module": "m", "tier": "B", "os": "all", "imports": ["m"], "tests": ["test_m"], "note": ""}]
    rows = {("t", "t"): _row("t", "t", "tier-e-generic", jvm="ModuleNotFoundError", detail="name='t' No module named 't'"),
            ("m", "m"): _row("m", "m", "import-fail", jvm="ModuleNotFoundError", detail="name='m' No module named 'm'")}
    cpy = _ids(10)
    res, imp = _canned({"test_m": _result(cpy, cpy)}, rows)
    recs = audit.build_records(table, "linux", res, imp, None)
    assert [(r["module"], r["status"]) for r in recs] == [("t", "tier-e-generic"), ("m", "import-fail")]
    gaps = audit.make_gaps(recs)
    assert [g["class"] for g in gaps] == ["tier-e", "import"] and gaps[1]["lanes"] == ["313", "314", "315"]
    assert audit.NOT_GAPS == ("meets-floor", "absent-ok", "no-test", "tier-e-ok", "n/a")


def _report_corpus(md_text: str) -> Path | None:
    """The corpus GAPS.md says it was built with (the report is rebuilt with that one, not with this host's default)."""
    marker = "Corpus used to expand `pkg.*` test ids: `"
    if marker not in md_text:
        return None
    return Path(md_text.split(marker, 1)[1].split("`", 1)[0])


def test_report_is_deterministic_and_every_gap_has_one_class():
    out = AUDIT_DIR
    assert (out / "GAPS.md").is_file() and (out / "gaps.json").is_file(), "run phase4_audit.py report --out work/q2/audit"
    corpus = _report_corpus((out / "GAPS.md").read_text(encoding="utf-8"))
    if corpus is not None and not corpus.is_dir():
        pytest.skip(f"the committed report was built with the corpus {corpus.as_posix()}, which this host does not have")
    data1, data2 = audit.load_report_data(out, corpus), audit.load_report_data(out, corpus)
    md1, md2 = audit.render_report(data1), audit.render_report(data2)
    assert md1 == md2 and audit.gaps_json_text(data1["gaps"]) == audit.gaps_json_text(data2["gaps"])
    # the committed files are what the tool writes now (a stale file means `report` was not rerun after new measurements)
    assert (out / "GAPS.md").read_bytes() == (md1 + ("" if md1.endswith("\n") else "\n")).encode("utf-8")
    assert (out / "gaps.json").read_bytes() == audit.gaps_json_text(data1["gaps"]).encode("utf-8")
    gaps = json.loads((out / "gaps.json").read_text(encoding="utf-8"))
    assert len({g["id"] for g in gaps}) == len(gaps)
    assert all(g["class"] in audit.GAP_CLASSES and isinstance(g["class"], str) for g in gaps)
    assert all(g["status"] not in audit.NOT_GAPS for g in gaps)
    assert all(g["class"] == audit.GAP_CLASS_OF[g["status"]] for g in gaps)
    assert all(set(t) == {"id", "cpython_ok", "jvm_ok", "impl_detail", "rate", "seconds"} for g in gaps for t in g["tests"])


def _recount(out: Path, charged_out: dict | None = None) -> dict:
    """GAPS.md's numbers recomputed from the JSON and TSV files, with the tool's low-level rules (id_status, module_status)
    and its own bookkeeping: {(os, kind): {status: n}}. D1 (which test ids are charged to a C row) is written out again here,
    not taken from ``charged_to``. ``charged_out`` (a dict) receives, per OS, the set of charged test ids."""
    table = audit.load_table()
    corpus = audit.default_corpus()
    test_dir = corpus / "test" if corpus is not None and (corpus / "test").is_dir() else None
    counts: dict = {}
    for host in HOSTS:
        rdir = out / f"tests-{host}-315"
        files = {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in rdir.glob("*.json")}
        rows = {}
        for lane in ("315",):
            for raw in audit.read_tsv_rows(out / f"imports-{host}-{lane}.tsv"):
                rows[(raw[0], raw[2])] = raw[5]
        module_counts, gap_counts, expected, tiers, done = {}, {}, set(), {}, []
        rows_c = {e["module"] for e in table if audit.os_matches(e["os"], host) and not audit.ids_for_entry(e, host)}
        charged_ids: set = set()

        def is_charged(module, test_id):
            target = audit.C_ACCEL_MODULES.get(test_id.split(".")[0])
            return target is not None and target != module and target in rows_c

        for entry in table:
            if not audit.os_matches(entry["os"], host):
                continue
            ids = []
            for raw in audit.ids_for_entry(entry, host):
                if test_dir is not None:
                    try:
                        found = audit.expand_test_id(test_dir, raw)
                    except audit.MissingTest:
                        assert entry.get("proposed"), raw
                        continue
                elif raw.endswith(".*"):
                    found = sorted(n for n in files if n.startswith(raw[:-1]) and "." not in n[len(raw) - 1:])
                else:
                    found = [raw]
                ids += [i for i in found if i not in ids]
            expected.update(ids)
            names = entry["imports"] + entry.get("attrs", [])
            imports = {n: rows.get((entry["module"], n), "not-run") for n in names}
            if entry["tier"] == "E":
                status = audit.tier_e_module_status(imports)
            else:
                status = audit.module_status(imports, {i: audit.id_status(files.get(i), i, is_charged(entry["module"], i))
                                                       for i in ids})
            charged_ids.update(i for i in ids if is_charged(entry["module"], i))
            done.append([entry, ids, status])
        # C-accelerator rows without a test file of their own take the floor on the C-variant tests of the test files that
        # name them (C_ACCEL_MODULES); an import problem keeps its status
        charged: dict = {}
        for entry, ids, _ in done:
            for i in ids:
                result = files.get(i)
                if result is not None and result["cpython"]["outcome"] == "ran" and result["jvm"]["outcome"] == "ran":
                    target = audit.C_ACCEL_MODULES.get(i.split(".")[0])
                    stats = audit.pass_rate(result["cpython"]["results"], result["jvm"]["results"],
                                            result["jvm"]["skipreasons"], i)
                    if is_charged(entry["module"], i) and stats["Dc"]:
                        d_n = charged.setdefault(target, [0, 0])
                        d_n[0] += stats["Dc"]
                        d_n[1] += stats["Nc"]
        for row in done:
            if row[2] == "no-test" and not row[1] and row[0]["module"] in charged:
                d, n = charged[row[0]["module"]]
                row[2] = "meets-floor" if n * 100 >= 95 * d else "below-floor"
        for entry, ids, status in done:
            module_counts[status] = module_counts.get(status, 0) + 1
            gap = status not in ("meets-floor", "absent-ok", "no-test", "tier-e-ok")
            if gap:
                cls = {"import-fail": "import", "test-import-error": "test-import", "tier-e-generic": "tier-e",
                       "tier-e-wrong": "tier-e"}.get(status, status)
                gap_counts[cls] = gap_counts.get(cls, 0) + 1
            t = tiers.setdefault(entry["tier"], {"modules": 0, "meets": 0, "gaps": 0, "other": 0})
            t["modules"] += 1
            t["meets" if status in ("meets-floor", "tier-e-ok") else "gaps" if gap else "other"] += 1
        test_counts = {}
        for i in expected:
            s = audit.id_status(files.get(i), i, i in charged_ids)
            test_counts[s] = test_counts.get(s, 0) + 1
        if charged_out is not None:
            charged_out[host] = charged_ids
        counts[(host, "module")], counts[(host, "gap")], counts[(host, "test id")] = module_counts, gap_counts, test_counts
        for tier in "ABCDE":
            counts[(host, f"tier {tier}")] = tiers[tier]
    return counts


def _parse_counts(md_text: str) -> dict:
    import re
    counts: dict = {}
    for line in md_text.splitlines():
        m = re.fullmatch(r"\| (windows|linux) \| (module|test id|gap) \| (\S+) \| (\d+) \|", line)
        if m:
            counts.setdefault((m.group(1), m.group(2)), {})[m.group(3)] = int(m.group(4))
        m = re.fullmatch(r"\| (windows|linux) \| tier ([A-E]) \| (\d+) \| (\d+) \| (\d+) \| (\d+) \| (\d+) \|", line)
        if m:       # the "meeting it with C-accelerator tests counted" column (m.group(5)) is checked by its own test
            counts[(m.group(1), f"tier {m.group(2)}")] = dict(zip(("modules", "meets", "gaps", "other"),
                                                              map(int, m.group(3, 4, 6, 7))))
    return counts


def test_gaps_md_counts_equal_the_counts_recomputed_from_the_json_files():
    md_text = (AUDIT_DIR / "GAPS.md").read_text(encoding="utf-8")
    charged_ids: dict = {}
    assert _parse_counts(md_text) == _recount(AUDIT_DIR, charged_ids)
    # the test-id rows also equal a plain recount of the result files, with D1's charge for the ids it applies to
    for host in HOSTS:
        files = [json.loads(p.read_text(encoding="utf-8")) for p in (AUDIT_DIR / f"tests-{host}-315").glob("*.json")]
        plain: dict = {}
        for result in files:
            s = audit.id_status(result, result["id"], result["id"] in charged_ids[host])
            plain[s] = plain.get(s, 0) + 1
        assert _parse_counts(md_text)[(host, "test id")] == plain


def test_gaps_md_lists_every_module_every_proposed_tier_and_the_tier_e_results():
    md_text = (AUDIT_DIR / "GAPS.md").read_text(encoding="utf-8")
    table = audit.load_table()
    gaps = json.loads((AUDIT_DIR / "gaps.json").read_text(encoding="utf-8"))
    tiers_part = md_text.split("## Gap list in ticket order")[0]
    for entry in table:
        for host in HOSTS:
            label = entry["module"] + (" (proposed)" if entry.get("proposed") else "")
            if audit.os_matches(entry["os"], host):
                line = [ln for ln in tiers_part.splitlines() if ln.startswith(f"| `{label}` | {host} | ")]
                assert len(line) == 1 and "n/a" not in line[0].split("|")[3], (entry["module"], host)
            else:
                assert f"| `{label}` | {host} | n/a" in tiers_part
    section = md_text.split("## Proposed tiers")[1].split("## Tier E results")[0]
    for entry in table:
        if entry.get("proposed"):
            assert f"| `{entry['module']}` | {entry['tier']} | {entry['reason'].replace('|', chr(92) + '|')} |" in section
    assert sum(1 for e in table if e.get("proposed")) == 30
    # tier E: every name and OS with its measured exception, name attribute and text
    e_section = md_text.split("## Tier E results")[1].split("## Proposed corrections")[0]
    for host in HOSTS:
        rows = {tuple(r[:3]): r for r in audit.read_tsv_rows(AUDIT_DIR / f"imports-{host}-315.tsv")}
        for entry in table:
            if entry["tier"] != "E":
                continue
            for name in entry["imports"] + entry.get("attrs", []):
                row = rows[(entry["module"], entry["tier"], name)]
                line = [ln for ln in e_section.splitlines() if f"| `{name}` | {host} |" in ln and ln.startswith(f"| `{entry['module']}")]
                assert len(line) == 1 and line[0].rstrip().endswith(f"| {row[5]} |")
    # a generic CPython text is a gap, never a pass
    assert not any(g["status"] == "tier-e-ok" for g in gaps)
    assert any(g["status"] == "tier-e-generic" and g["class"] == "tier-e" for g in gaps)
    # the hang deselects and final timeouts of A3 are listed
    hang = md_text.split("## Hang deselects and final timeouts")[1].split("## Proposed tiers")[0]
    for name in ("test_itertools:TestBasicOps.test_tee_concurrent", "test_general:CMiscIOTest.test_nonblock_pipe_write_bigbuf",
                 "test_textio:CTextIOWrapperTest.test_read_non_blocking", "test_signals:CSignalsTest.test_interrupted_write_buffered",
                 "test_sendfile:ProactorEventLoopTests.test_sendfile_fallback_close_peer_in_the_middle_of_receiving"):
        assert name in hang
    for host, test_id in (("windows", "test_io.test_general"), ("windows", "test_asyncio.test_sendfile"), ("linux", "test_io.test_signals")):
        assert f"| {host} | `{test_id}` |" in hang


def test_test_runners_is_reported_as_the_uncaught_exception_it_is():
    md_text = (AUDIT_DIR / "GAPS.md").read_text(encoding="utf-8")
    assert md_text.count("`test_asyncio.test_runners`") >= 2 and "not a JVM crash" in md_text
    gaps = {g["id"]: g for g in json.loads((AUDIT_DIR / "gaps.json").read_text(encoding="utf-8"))}
    for host in HOSTS:
        clusters = gaps[f"GAP-C-_asyncio-{host}"]["clusters"]
        mine = [c for c in clusters if c["exception"] == "KeyboardInterrupt"]
        assert len(mine) == 1 and "interrupt_main" in mine[0]["text"] and "no hs_err" in mine[0]["text"]
        result = json.loads((AUDIT_DIR / f"tests-{host}-315" / "test_asyncio.test_runners.json").read_text(encoding="utf-8"))
        assert audit.id_status(result) == "uncaught-exception" and result["jvm"]["outcome"] == "crash"


# ---- A4 review round 1 ---------------------------------------------------------------------------------------------

def test_c_variant_rule_names_classes_and_skip_reasons_of_the_files_in_the_constant():
    v = audit.is_c_variant
    assert v("test_heapq", "test.test_heapq.TestHeapC.test_x") and not v("test_heapq", "test.test_heapq.TestHeapPython.test_x")
    assert v("test_datetime", "test.test_datetime.TestDate_Fast.test_x") and not v("test_datetime", "test.test_datetime.TestDate_Pure.t")
    assert v("test_pickle", "test.test_pickle.CPicklerTests.t") and v("test_pickle", "test.test_pickle.DumpPickle_CLoadPickle.t")
    assert not v("test_pickle", "test.test_pickle.CommandLineTest.t") and not v("test_pickle", "test.test_pickle.CompatPickleTests.t")
    assert v("test_functools", "test.test_functools.TestPartialCSubclass.t") and v("test_decimal", "test.test_decimal.CIBMTestCases.t")
    assert v("test_stat", "test.test_stat.TestFilemodeCStat.t") and v("test_asyncio.test_tasks", "test.test_asyncio.test_tasks.CTask_Future_Tests.t")
    # a skip reason that names the file's own C module (or "C version") counts, another module's does not
    assert v("test_functools", "test.test_functools.TestX.t", "requires the C _functools module")
    assert not v("test_functools", "test.test_functools.TestSingleDispatch.t", "requires _decimal")
    assert v("test_decimal", "test.test_decimal.Whatever.t", "test requires C version")
    # round 2: no trailing-C wildcard; the asyncio eager C task classes and test_warnings' _WarningsTests are C variants
    assert not v("test_asyncio.test_unix_events", "test.test_asyncio.test_unix_events.ProactorLoopCtrlC.t")
    assert v("test_asyncio.test_tasks", "test.test_asyncio.test_tasks.EagerCTaskTests.t")
    assert v("test_asyncio.test_tasks", "test.test_asyncio.test_tasks.NonEagerCTaskTests.t")
    assert v("test_warnings", "test.test_warnings._WarningsTests.t") and not v("test_warnings", "test.test_warnings.PyWarnTests.t")
    # files outside the constant are never C variants (ctypes has a class CFunctions that tests C functions, not an accelerator)
    assert not v("test_ctypes.test_cfuncs", "test.test_ctypes.test_cfuncs.CFunctions.t")


_HEAPQ_TABLE = [
    {"module": "heapq", "tier": "A", "os": "all", "imports": ["heapq"], "tests": ["test_heapq"], "note": ""},
    {"module": "_heapq", "tier": "A", "os": "all", "imports": ["_heapq"], "tests": [], "note": "", "proposed": True, "reason": "r"},
    {"module": "_bisect", "tier": "A", "os": "all", "imports": ["_bisect"], "tests": [], "note": "", "proposed": True, "reason": "r"}]


def _heapq_records(result, table=None):
    rows = {(m, m): _row(m, m, "ok") for m in ("heapq", "_heapq", "_bisect", "operator", "_asyncio")}
    res, imp = _canned({"test_heapq": result}, rows, lanes=("315",))
    return {r["module"]: r for r in audit.build_records(table or _HEAPQ_TABLE, "windows", res, imp, None)}


def test_the_floor_leaves_out_the_c_variant_tests_that_are_charged_to_a_c_row():
    cpy = {**_ids(100, prefix="test.test_heapq.TestHeapPython.t"), **_ids(30, prefix="test.test_heapq.TestHeapC.t")}
    jvm = {**_ids(100, prefix="test.test_heapq.TestHeapPython.t"), **_ids(30, status="skipped", prefix="test.test_heapq.TestHeapC.t")}
    stats = audit.pass_rate(cpy, jvm, {}, "test_heapq")
    assert (stats["D"], stats["N"], stats["Dc"], stats["Nc"]) == (130, 100, 30, 0)     # pass_rate still reports all tests
    assert audit.floor_counts(stats, True) == (100, 100) and audit.floor_counts(stats, False) == (130, 100)
    result = _result(cpy, jvm)
    assert audit.id_status(result) == "below-floor"                        # all tests counted: 100/130
    assert audit.id_status(result, "test_heapq", False) == "below-floor"
    assert audit.id_status(result, "test_heapq", True) == "meets-floor"    # charged to the C row: 100/100
    recs = _heapq_records(result)
    heapq, c_row = recs["heapq"], recs["_heapq"]
    assert heapq["status"] == "meets-floor" and heapq["status_all"] == "below-floor"
    assert (heapq["D"], heapq["N"], heapq["D_all"], heapq["N_all"], heapq["Dc"], heapq["Nc"]) == (100, 100, 130, 100, 30, 0)
    assert (heapq["Dc_charged"], heapq["Nc_charged"]) == (30, 0)
    assert (heapq["rate"], heapq["rate_all"], heapq["failing"]) == (1.0, round(100 / 130, 4), 0)
    assert heapq["tests"][0]["cpython_ok"] == 100 and heapq["tests"][0]["status"] == "meets-floor"
    assert "rate_ex" not in heapq and "status_ex" not in heapq and "only_c" not in heapq
    # the C module's row has the C-variant tests as its test evidence instead of being no-test; Dc of the pure row is its D
    assert c_row["status"] == "below-floor" and (c_row["D"], c_row["N"]) == (30, 0) and c_row["c_from"] == ["heapq (test_heapq)"]
    assert c_row["D"] == heapq["Dc_charged"] and c_row["N"] == heapq["Nc_charged"]
    assert recs["_bisect"]["status"] == "no-test"                           # no test file names it
    assert {g["module"] for g in audit.make_gaps(list(recs.values()))} == {"_heapq"}    # heapq is no gap any more
    # a pure module that stays below the floor on its own tests keeps a gap that names the C gap, with no line for the C tests
    jvm2 = {**_ids(50, prefix="test.test_heapq.TestHeapPython.t"), **_ids(30, status="skipped", prefix="test.test_heapq.TestHeapC.t")}
    recs2 = _heapq_records(_result(cpy, jvm2))
    gaps = {g["module"]: g for g in audit.make_gaps(list(recs2.values()))}
    assert set(gaps) == {"heapq", "_heapq"} and recs2["heapq"]["status"] == "below-floor"
    assert gaps["heapq"]["c_accel_tests"] == {"cpython_ok": 30, "jvm_ok": 0, "rate_including": round(50 / 130, 4),
                                              "status_including": "below-floor"}
    assert gaps["_heapq"]["c_accel_evidence_from"] == ["heapq (test_heapq)"]
    assert gaps["heapq"]["c_accel_in"] == ["GAP-A-_heapq-windows"]
    assert all(c["exception"] != "C-accelerator tests" for c in gaps["heapq"]["clusters"])
    assert sum(c["count"] for c in gaps["heapq"]["clusters"]) == 50 == recs2["heapq"]["failing"]


def test_an_id_whose_every_passing_test_is_a_c_variant_is_no_data_for_the_pure_row():
    cpy = _ids(20, prefix="test.test_bisect.TestBisectC.t")
    result = _result(cpy, {})
    assert audit.id_status(result, "test_bisect", True) == "no-data"
    assert audit.id_status(result, "test_bisect", False) == "below-floor"
    table = [{"module": "bisect", "tier": "A", "os": "all", "imports": ["bisect"], "tests": ["test_bisect"], "note": ""},
             {"module": "_bisect", "tier": "A", "os": "all", "imports": ["_bisect"], "tests": [], "note": "", "proposed": True,
              "reason": "r"}]
    rows = {(m, m): _row(m, m, "ok") for m in ("bisect", "_bisect")}
    res, imp = _canned({"test_bisect": result}, rows, lanes=("315",))
    recs = {r["module"]: r for r in audit.build_records(table, "linux", res, imp, None)}
    assert recs["bisect"]["status"] == "no-data" and recs["bisect"]["D"] == 0 and recs["bisect"]["D_all"] == 20
    assert recs["_bisect"]["status"] == "below-floor" and (recs["_bisect"]["D"], recs["_bisect"]["N"]) == (20, 0)


def test_operator_and_a_row_that_tests_its_own_c_tests_keep_their_c_classes():
    # no `_operator` row: `operator` keeps its C classes in the count
    assert audit.charged_to(set(), "operator", "test_operator") is None
    assert audit.charged_to({"_operator"}, "operator", "test_operator") == "_operator"
    assert audit.charged_to({"_heapq"}, "heapq", "test_heapq") == "_heapq"
    assert audit.charged_to({"_heapq"}, "heapq", "test_unrelated") is None
    cpy = {**_ids(100, prefix="test.test_operator.PyOperatorTestCase.t"), **_ids(20, prefix="test.test_operator.COperatorTestCase.t")}
    jvm = _ids(100, prefix="test.test_operator.PyOperatorTestCase.t")
    table = [{"module": "operator", "tier": "A", "os": "all", "imports": ["operator"], "tests": ["test_operator"], "note": ""}]
    rows = {("operator", "operator"): _row("operator", "operator", "ok")}
    res, imp = _canned({"test_operator": _result(cpy, jvm)}, rows, lanes=("315",))
    rec, = audit.build_records(table, "windows", res, imp, None)
    assert rec["status"] == "below-floor" and (rec["D"], rec["N"], rec["Dc"], rec["Dc_charged"]) == (120, 100, 20, 0)     # 100/120 = 83%
    # a row whose own tests hold the C classes (target == module, like `_asyncio`) keeps them as well
    assert audit.charged_to({"_asyncio"}, "_asyncio", "test_asyncio.test_tasks") is None
    assert audit.charged_to({"_asyncio"}, "asyncio", "test_asyncio.test_tasks") == "_asyncio"
    cpy = {**_ids(100, prefix="test.test_asyncio.test_tasks.PyTaskTests.t"), **_ids(20, prefix="test.test_asyncio.test_tasks.CTaskTests.t")}
    jvm = _ids(100, prefix="test.test_asyncio.test_tasks.PyTaskTests.t")
    table = [{"module": "_asyncio", "tier": "C", "os": "all", "imports": ["_asyncio"], "tests": ["test_asyncio.test_tasks"],
              "note": ""}]
    rows = {("_asyncio", "_asyncio"): _row("_asyncio", "_asyncio", "ok")}
    res, imp = _canned({"test_asyncio.test_tasks": _result(cpy, jvm)}, rows, lanes=("315",))
    rec, = audit.build_records(table, "linux", res, imp, None)
    assert rec["status"] == "below-floor" and (rec["D"], rec["N"], rec["Dc"], rec["Dc_charged"]) == (120, 100, 20, 0)
    # an id of two modules with different charges is an error, never a guess
    with pytest.raises(audit.AuditError):
        audit.id_charges({"heapq": ["test_heapq"], "_heapq": ["test_heapq"]}, {"_heapq"})
    assert audit.id_charges({"heapq": ["test_heapq"], "x": ["test_heapq"]}, {"_heapq"}) == {"test_heapq": True}


def test_test_hmac_charges_its_requires_hmac_skips_to_the_hmac_row():
    assert audit.C_ACCEL_MODULES["test_hmac"] == "_hmac" and audit.C_ACCEL_MODULES["test_json"] == "_json"
    cpy = {**_ids(100, prefix="test.test_hmac.A.a"), **_ids(28, prefix="test.test_hmac.A.b")}
    jvm = {**_ids(100, prefix="test.test_hmac.A.a"), **_ids(28, status="skipped", prefix="test.test_hmac.A.b")}
    why = {k: "requires _hmac" for k in jvm if ".A.b" in k}
    result = {"cpython": _side(results=cpy), "jvm": {**_side("ran", jvm, why), "wall": 2.5, "stderr_tail": ""}, "id": "x"}
    assert audit.id_status(result) == "below-floor" and audit.id_status(result, "test_hmac", True) == "meets-floor"
    table = [{"module": "hashlib", "tier": "B", "os": "all", "imports": ["hashlib"], "tests": ["test_hmac"], "note": ""},
             {"module": "_hmac", "tier": "A", "os": "all", "imports": ["_hmac"], "tests": [], "note": "", "proposed": True,
              "reason": "r"}]
    rows = {(m, m): _row(m, m, "ok") for m in ("hashlib", "_hmac")}
    res, imp = _canned({"test_hmac": result}, rows, lanes=("315",))
    recs = {r["module"]: r for r in audit.build_records(table, "windows", res, imp, None)}
    assert recs["hashlib"]["status"] == "meets-floor" and recs["hashlib"]["status_all"] == "below-floor"
    assert recs["_hmac"]["status"] == "below-floor" and (recs["_hmac"]["D"], recs["_hmac"]["N"]) == (28, 0)
    assert recs["_hmac"]["c_from"] == ["hashlib (test_hmac)"]


def test_module_lines_apply_the_charge_and_print_the_status_of_the_pure_module():
    cpy = {**_ids(100, prefix="test.test_heapq.TestHeapPython.t"), **_ids(30, prefix="test.test_heapq.TestHeapC.t")}
    jvm = {**_ids(100, prefix="test.test_heapq.TestHeapPython.t"), **_ids(30, status="skipped", prefix="test.test_heapq.TestHeapC.t")}
    result = _result(cpy, jvm)
    args = ([_HEAPQ_TABLE[0]], {"heapq": ["test_heapq"]}, {"test_heapq": result})
    assert audit.module_lines(*args, _HEAPQ_TABLE, "windows") == ["MODULE heapq tier A: meets-floor (test_heapq=meets-floor)"]
    # without the C row in the table nothing is charged
    assert audit.module_lines(*args, _HEAPQ_TABLE[:1], "windows") == ["MODULE heapq tier A: below-floor (test_heapq=below-floor)"]
    assert audit.module_lines([_HEAPQ_TABLE[0]], {"heapq": ["test_heapq"]}, {}, _HEAPQ_TABLE, "windows") == [
        "MODULE heapq tier A: not-run (test_heapq=not-run)"]


def test_every_test_json_class_that_the_class_rule_matches_derives_from_ctest():
    corpus = audit.default_corpus()
    if corpus is None or not (corpus / "test" / "test_json").is_dir():
        pytest.skip("no CPython corpus with Lib/test/test_json on this host")
    import ast
    matched = []
    for path in sorted((corpus / "test" / "test_json").glob("*.py")):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.ClassDef) and audit.C_ACCEL_CLASS.fullmatch(node.name):
                matched.append(node.name)
                # `CTest` itself (test_json/__init__.py, the mixin with no test method) matches the rule and is the base
                assert node.name == "CTest" or any(isinstance(b, ast.Name) and b.id == "CTest" for b in node.bases), (path.name, node.name)
    assert len(matched) >= 14 and "TestCDecode" in matched


def test_a_c_row_whose_import_fails_keeps_its_import_status():
    cpy = {**_ids(10, prefix="test.test_stat.TestPy.t"), **_ids(5, prefix="test.test_stat.TestFilemodeCStat.t")}
    table = [{"module": "stat", "tier": "A", "os": "all", "imports": ["stat"], "tests": ["test_stat"], "note": ""},
             {"module": "_stat", "tier": "A", "os": "all", "imports": ["_stat"], "tests": [], "note": "", "proposed": True,
              "reason": "r"}]
    rows = {("stat", "stat"): _row("stat", "stat", "ok"),
            ("_stat", "_stat"): _row("_stat", "_stat", "import-fail", jvm="ModuleNotFoundError",
                                     detail="name='_stat' No module named '_stat'")}
    res, imp = _canned({"test_stat": _result(cpy, {**_ids(10, prefix="test.test_stat.TestPy.t")})}, rows, lanes=("315",))
    recs = {r["module"]: r for r in audit.build_records(table, "linux", res, imp, None)}
    assert recs["_stat"]["status"] == "import-fail" and recs["stat"]["status"] == "meets-floor"
    assert recs["stat"]["status_all"] == "below-floor"


def test_without_a_corpus_nothing_is_dropped_and_with_one_a_missing_proposed_id_is_listed(fake_test_dir):
    entry = _entry("mod", ["test_a", "pkg.*"], proposed=True, reason="r")
    ids, dropped = audit.report_ids(entry, "windows", None, {})
    assert ids == ["test_a", "pkg.*"] and dropped == []                 # no result files: both stay, as not-run ids
    ids, dropped = audit.report_ids(_entry("mod", ["test_cprofile"], proposed=True, reason="r"), "windows", fake_test_dir, {})
    assert ids == [] and len(dropped) == 1 and dropped[0][0] == "test_cprofile" and "test_profiling" in dropped[0][1]


def test_a_deleted_pkg_member_is_not_run_when_the_log_recorded_it(tmp_path):
    out = tmp_path
    (out / "progress-windows-315.log").write_text(
        "s e pkg.test_a ok 1s\ns e pkg.test_b ok 1s\ns e pkg.test_c ok 1s\n", encoding="utf-8")
    (out / "not-run-windows-315.txt").write_text("pkg.test_d\n", encoding="utf-8")
    planned = audit.planned_ids(out, "windows")
    assert planned == {"pkg.test_a", "pkg.test_b", "pkg.test_c", "pkg.test_d"} and audit.planned_ids(out, "linux") == set()
    table = [{"module": "pk", "tier": "A", "os": "all", "imports": ["pk"], "tests": ["pkg.*"], "note": ""}]
    cpy = _ids(10)
    res, imp = _canned({"pkg.test_a": _result(cpy, cpy), "pkg.test_c": _result(cpy, cpy)}, {("pk", "pk"): _row("pk", "pk", "ok")},
                       lanes=("315",))
    rec, = audit.build_records(table, "windows", res, imp, None, {"windows": planned})
    assert rec["ids"] == ["pkg.test_a", "pkg.test_b", "pkg.test_c", "pkg.test_d"]
    assert [t["status"] for t in rec["tests"]] == ["meets-floor", "not-run", "meets-floor", "not-run"]
    assert rec["status"] == "not-run"                                  # the deleted member is visible, not silently absent
    rec, = audit.build_records(table, "windows", res, imp, None)       # nothing recorded: only the result files are known
    assert rec["ids"] == ["pkg.test_a", "pkg.test_c"]


def test_gaps_md_prints_the_corpus_the_dropped_ids_and_the_data_notes():
    md_text = (AUDIT_DIR / "GAPS.md").read_text(encoding="utf-8")
    assert "Corpus used to expand `pkg.*` test ids: " in md_text.split("## Owner decision")[0]
    recorded = _report_corpus(md_text)
    corpus = audit.default_corpus()
    if recorded is not None and corpus is not None and corpus.is_dir() and recorded.is_dir():
        assert recorded == corpus
    assert "`test_cprofile` was dropped when the table was loaded: moved to test_profiling in CPython 3.15" in md_text
    assert "`test_asyncio.test_tools` (windows) fails to import with \"No module named '_remote_debugging'\", a tier E module" in md_text
    assert "counted in GAP-A-_heapq-windows" not in md_text and "below floor only through" not in md_text
    assert "**Decided by the owner on 2026-12-12" in md_text and "`_hmac` and `_json`" in md_text
    assert "N/D with C-accelerator tests counted" in md_text and "rate excluding C-accelerator tests" not in md_text
    assert "last 3000 characters" in md_text and "failing, cause not in saved stderr" in md_text
    assert "CPython ran 74 tests but the result file holds 37 distinct test ids" in md_text
    assert "## Owner decision: C-accelerator tests" in md_text.split("## Counts")[0]
    corrections = md_text.split("## Proposed corrections")[1]
    # Since G2-4 (`_json`) the row meets the floor, so the committed report no longer proposes moving `_json` out of "later"
    # (the canned-data test below keeps the correction's text covered).
    assert "every one of the `test_json.*` test ids fails to import" not in corrections
    assert "`_zoneinfo` (windows) fails with \"No module named '_sysconfig'\"" in corrections


def test_the_json_correction_is_written_while_the_json_row_is_a_gap_listed_as_later():
    def rec(module, status):
        return {"module": module, "os": "x", "status": status, "status_all": status, "clusters": [], "import_names": []}

    table = [{"module": "_json", "tier": "C", "note": "later", "imports": ["_json"]},
             {"module": "json", "tier": "A", "note": "", "imports": ["json"]}]
    def data(status):
        return {"table": table, "builtin": {}, "records": {h: [{**rec(m, status), "os": h} for m in ("_json", "json")]
                                                          for h in audit.REPORT_HOSTS}}
    text = "\n".join(audit.roadmap_corrections(data("import-fail")))
    assert "every one of the `test_json.*` test ids fails to import" in text and "Move `_json` out of \"later\"" in text
    # a row at the floor is no gap: nothing about `_json` is proposed
    assert "`_json` is listed as" not in "\n".join(audit.roadmap_corrections(data("meets-floor")))


def test_a_cpython_reference_that_timed_out_is_cpython_error_never_no_data():
    result = _result(_ids(5), _ids(5))
    result["cpython"]["outcome"] = "timeout"
    assert audit.id_status(result) == "cpython-error"
    assert audit.module_status({"m": "ok"}, {"a": "meets-floor", "b": "cpython-error"}) == "cpython-error"
    assert audit.module_status({"m": "ok"}, {"a": "meets-floor", "b": "no-data"}) == "meets-floor"
    assert audit.GAP_CLASS_OF["cpython-error"] == "cpython-error" and "cpython-error" in audit.NOT_GAPS + audit.GAP_CLASSES
    clusters: dict = {}
    audit.result_clusters("x", result, "cpython-error", clusters)
    assert list(clusters) == [("cpython-error", "the CPython reference run ended as timeout")]


def test_the_counts_with_c_variants_counted_are_recomputed_from_the_json_files():
    md_text = (AUDIT_DIR / "GAPS.md").read_text(encoding="utf-8")
    import re
    rows = {(m.group(1), m.group(2)): int(m.group(3)) for m in re.finditer(
        r"^\| (windows|linux) \| tier ([A-D]) \| \d+ \| \d+ \| (\d+) \|", md_text, re.M)}
    data = audit.load_report_data(AUDIT_DIR, audit.default_corpus())
    for host in HOSTS:
        for tier in "ABCD":
            counted = sum(1 for r in data["records"][host] if r["tier"] == tier and r["status_all"] == "meets-floor")
            assert rows[(host, tier)] == counted
    # the reviewer's cases: heapq, bisect and stat reach the floor once the C classes are charged to the C rows
    for host in HOSTS:
        by = {r["module"]: r for r in data["records"][host]}
        for m in ("heapq", "bisect", "stat", "_pydecimal"):
            assert by[m]["status"] == "meets-floor", (host, m)
        for m in ("heapq", "bisect", "stat"):
            assert by[m]["status_all"] == "below-floor", (host, m)
        assert by["pickle"]["status"] == "below-floor" and by["pickle"]["Dc"] > 400
        assert by["_hmac"]["status"] == "below-floor" and (by["_hmac"]["D"], by["_hmac"]["N"]) == (28, 0)
        for c in ("_heapq", "_bisect", "_pickle", "_datetime", "_functools", "_stat", "_decimal", "_hmac"):
            assert by[c]["status"] not in ("no-test", "not-run") and by[c]["c_from"], (host, c)
