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
    assert audit.id_status({"cpython": _side(outcome="timeout"), "jvm": _side(results=_ids(5))}) == "no-data"
    assert audit.id_status(None) == "not-run"


def test_module_status_is_the_worst_of_its_ids_with_imports_first():
    ok, bad = {"a": "meets-floor"}, {"a": "meets-floor", "b": "below-floor"}
    assert audit.module_status({"x": "ok"}, ok) == "meets-floor"
    assert audit.module_status({"x": "ok"}, bad) == "below-floor"
    assert audit.module_status({}, {"a": "meets-floor", "b": "timeout", "c": "below-floor"}) == "timeout"
    assert audit.module_status({}, {"a": "crash", "b": "timeout"}) == "crash"
    assert audit.module_status({}, {"a": "test-import-error", "b": "crash"}) == "test-import-error"
    assert audit.module_status({}, {"a": "meets-floor", "b": "not-run"}) == "not-run"
    assert audit.module_status({}, {"a": "meets-floor", "b": "no-data"}) == "no-data"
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
    assert audit.pass_rate(cpy, cpy, real["skipreasons"]) == {"D": 1, "N": 1, "impl_detail": 0, "rate": 1.0}
    # CPython passes test_m (no subtest skipped there) and pyJVM skips a subtest as an implementation detail: the
    # parent folds to skipped on pyJVM, leaves D as impl-detail, and is not a fail
    cpy_ok = {"t.A.test_m": "ok", "t.A.test_n": "ok"}
    stats = audit.pass_rate(cpy_ok, cpy, real["skipreasons"])
    assert (stats["D"], stats["N"], stats["impl_detail"]) == (1, 1, 1)
    # the same skip with another reason: the parent stays in D and counts as not passed
    assert audit.pass_rate(cpy_ok, cpy, {"t.A.test_m (i=1)": "no tty"}) == {"D": 2, "N": 1, "impl_detail": 0, "rate": 0.5}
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
    runner.write_text(audit.SHIM + audit.GUARD.read_text(encoding="utf-8"), encoding="utf-8", newline="\n")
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
