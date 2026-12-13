# SPDX-License-Identifier: GPL-3.0-or-later
"""In-process runner for CPython's Lib/test modules (compiled and run by pyJVM, or run by CPython for comparison).

usage: pyjvm_regrtest.py [-v] [-k PATTERN]... test_name [test_name ...]

Loads ``test.<name>`` for each name, runs its unittest suite and prints one ``RESULT <id> <status>`` line per test
(ok, FAIL, ERROR, skipped, expected failure, unexpected success) followed by a summary line. tools/run_cpython_test.py
drives it on both lanes and compares the per-test statuses. After a module's RESULT lines it prints one
``SKIPREASON <id> <reason>`` line per skipped test (reason on one line, 200 characters at most), which
tools/phase4_audit.py reads; tools/run_cpython_test.py ignores line kinds it does not know.
"""
import importlib
import io
import sys
import unittest


def _safe_str(obj):
    """str(obj), falling back to repr() and then object.__repr__() when those raise."""
    for fmt in (str, repr, object.__repr__):
        try:
            return fmt(obj)
        except Exception:
            pass
    return "<unprintable>"


class _Result(unittest.TextTestResult):
    def __init__(self, stream, descriptions, verbosity, **kwargs):
        super().__init__(stream, descriptions, verbosity, **kwargs)
        self.statuses = []

    def _note(self, test, status):
        self.statuses.append((test.id(), status))

    def _exc_info_to_string(self, err, test):
        # a traceback that cannot be formatted must not abort the whole module run
        try:
            return super()._exc_info_to_string(err, test)
        except Exception as exc:
            return "%s: %s\n(traceback not formatted: %s: %s)\n" % (
                getattr(err[0], "__name__", "?"), _safe_str(err[1]), type(exc).__name__, _safe_str(exc))

    def addSuccess(self, test):
        super().addSuccess(test)
        self._note(test, "ok")

    def addFailure(self, test, err):
        super().addFailure(test, err)
        self._note(test, "FAIL")

    def addError(self, test, err):
        super().addError(test, err)
        self._note(test, "ERROR")

    def addSkip(self, test, reason):
        super().addSkip(test, reason)
        self._note(test, "skipped")

    def addExpectedFailure(self, test, err):
        super().addExpectedFailure(test, err)
        self._note(test, "expected failure")

    def addUnexpectedSuccess(self, test):
        super().addUnexpectedSuccess(test)
        self._note(test, "unexpected success")

    def addSubTest(self, test, subtest, err):
        super().addSubTest(test, subtest, err)
        if err is not None:
            self._note(test, "FAIL" if issubclass(err[0], test.failureException) else "ERROR")


def main(argv):
    verbose = False
    patterns = []
    names = []
    i = 0
    while i < len(argv):
        arg = argv[i]
        if arg == "-v":
            verbose = True
        elif arg == "-k":
            i += 1
            patterns.append(argv[i])
        else:
            names.append(arg)
        i += 1
    failed = False
    for name in names:
        modname = name if name.startswith("test.") else "test." + name
        try:
            module = importlib.import_module(modname)
        except unittest.SkipTest as exc:
            print("RESULT %s skipped-module %s" % (modname, exc))
            continue
        except Exception as exc:   # a module that cannot be imported must not hide the other modules
            print("RESULT %s import-error %s" % (modname, type(exc).__name__))
            sys.stderr.write("import of %s failed: %s: %s\n" % (modname, type(exc).__name__, str(exc)[:200]))
            failed = True
            continue
        loader = unittest.TestLoader()
        if patterns:
            loader.testNamePatterns = ["*%s*" % p for p in patterns]
        suite = loader.loadTestsFromModule(module)
        # -v streams each test's name to stderr as it starts (tools/phase4_audit.py names a hung test from the last one);
        # without -v the report is kept and written only for a failing module
        stream = sys.stderr if verbose else io.StringIO()
        runner = unittest.TextTestRunner(stream=stream, verbosity=2 if verbose else 1, resultclass=_Result)
        result = runner.run(suite)
        for test_id, status in sorted(result.statuses):
            print("RESULT %s %s" % (test_id, status))
        for skipped_test, reason in sorted(result.skipped, key=lambda item: item[0].id()):
            print("SKIPREASON %s %s" % (skipped_test.id(), " ".join(_safe_str(reason).split())[:200]))
        print("SUMMARY %s run=%d failures=%d errors=%d skipped=%d xfail=%d xpass=%d" % (
            modname, result.testsRun, len(result.failures), len(result.errors), len(result.skipped),
            len(result.expectedFailures), len(result.unexpectedSuccesses)))
        if not verbose and not result.wasSuccessful():
            sys.stderr.write(stream.getvalue())
        failed = failed or not result.wasSuccessful()
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
