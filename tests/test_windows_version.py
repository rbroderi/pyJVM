# SPDX-License-Identifier: GPL-3.0-or-later
"""Q2 G2-1: the pure parts of ``WindowsVersion`` (``sys.getwindowsversion()``), and its live values against CPython's.

``WindowsVersion.java`` uses only ``java.lang.foreign``, so it is compiled alone with a small harness here; no runtime
build is needed. Windows only: Linux never loads a ``Windows*`` class.
"""
from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "runtime" / "pyjvm315" / "runtime" / "WindowsVersion.java"

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="WindowsVersion is a Windows-only class")

HARNESS = r"""
package pyjvm315.runtime;

import static java.lang.foreign.ValueLayout.JAVA_BYTE;
import static java.lang.foreign.ValueLayout.JAVA_CHAR;
import static java.lang.foreign.ValueLayout.JAVA_INT;
import static java.lang.foreign.ValueLayout.JAVA_SHORT;

import java.lang.foreign.Arena;
import java.lang.foreign.MemorySegment;
import java.util.Arrays;

public final class WindowsVersionHarness {
    static String show(Object[] v) {
        StringBuilder sb = new StringBuilder();
        for (Object o : v) sb.append(o instanceof long[] l ? Arrays.toString(l) : String.valueOf(o)).append('|');
        return sb.toString();
    }

    public static void main(String[] args) {
        try (Arena a = Arena.ofConfined()) {
            // the fallback: no VS_FIXEDFILEINFO -> (major, minor, build)
            System.out.println("FALLBACK " + Arrays.toString(WindowsVersion.platformVersion(null, 10, 0, 26300)));
            // a VS_FIXEDFILEINFO whose product version is 10.0.26100.1234 and whose file version differs
            MemorySegment ffi = a.allocate(WindowsVersion.VS_FIXEDFILEINFO_SIZE, 4);
            ffi.set(JAVA_INT, 0, 0xFEEF04BD);
            ffi.set(JAVA_INT, 8, (6 << 16) | 2);
            ffi.set(JAVA_INT, 12, (9200 << 16) | 7);
            ffi.set(JAVA_INT, 16, (10 << 16) | 0);
            ffi.set(JAVA_INT, 20, (26100 << 16) | 1234);
            System.out.println("PRODUCT " + Arrays.toString(WindowsVersion.platformVersion(ffi, 10, 0, 26300)));
            ffi.set(JAVA_INT, 16, (0xFFFF << 16) | 0xFFFE);
            ffi.set(JAVA_INT, 20, 0xFFFD << 16);
            System.out.println("UNSIGNED " + Arrays.toString(WindowsVersion.platformVersion(ffi, 0, 0, 0)));
            // an OSVERSIONINFOEXW with every field set at the SDK header's offset
            MemorySegment ver = a.allocate(WindowsVersion.OSVERSIONINFOEXW_SIZE, 4);
            ver.set(JAVA_INT, 0, WindowsVersion.OSVERSIONINFOEXW_SIZE);
            ver.set(JAVA_INT, 4, 6);
            ver.set(JAVA_INT, 8, 1);
            ver.set(JAVA_INT, 12, 7601);
            ver.set(JAVA_INT, 16, 2);
            String sp = "Service Pack 1";
            for (int i = 0; i < sp.length(); i++) ver.set(JAVA_CHAR, 20 + 2L * i, sp.charAt(i));
            ver.set(JAVA_SHORT, 276, (short) 1);
            ver.set(JAVA_SHORT, 278, (short) 2);
            ver.set(JAVA_SHORT, 280, (short) 0x8100);
            ver.set(JAVA_BYTE, 282, (byte) 3);
            ver.set(JAVA_BYTE, 283, (byte) 0x7F);
            System.out.println("DECODE " + show(WindowsVersion.decode(ver)));
            // szCSDVersion with no terminator: all 128 characters
            for (int i = 0; i < 128; i++) ver.set(JAVA_CHAR, 20 + 2L * i, 'x');
            System.out.println("FULLCSD " + ((String) WindowsVersion.decode(ver)[4]).length());
        }
        WindowsVersion.Result r = WindowsVersion.query();
        System.out.println("LIVE " + r.status() + " " + show(r.values()));
    }
}
"""


@pytest.fixture(scope="module")
def output(tmp_path_factory) -> list[str]:
    javac, java = shutil.which("javac"), shutil.which("java")
    if not javac or not java:
        pytest.skip("javac and java are required")
    work = tmp_path_factory.mktemp("winver")
    harness = work / "WindowsVersionHarness.java"
    harness.write_text(HARNESS, encoding="utf-8")
    classes = work / "classes"
    subprocess.run([javac, "--release", "25", "-nowarn", "-d", str(classes), str(SOURCE), str(harness)], check=True,
                   capture_output=True, text=True, timeout=300)
    proc = subprocess.run([java, "--enable-native-access=ALL-UNNAMED", "-Xverify:all", "-cp", str(classes),
                           "pyjvm315.runtime.WindowsVersionHarness"], capture_output=True, text=True, timeout=120,
                          stdin=subprocess.DEVNULL)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    return proc.stdout.splitlines()


def line(output: list[str], tag: str) -> str:
    found = [x[len(tag) + 1:] for x in output if x.startswith(tag + " ")]
    assert len(found) == 1, output
    return found[0]


def test_platform_version_falls_back_to_major_minor_build_only_without_the_file_info(output):
    assert line(output, "FALLBACK") == "[10, 0, 26300]"
    assert line(output, "PRODUCT") == "[10, 0, 26100]"       # the product version, not the file version or `build`
    assert line(output, "UNSIGNED") == "[65535, 65534, 65533]"


def test_decode_reads_every_field_at_the_sdk_offsets(output):
    assert line(output, "DECODE") == "6|1|7601|2|Service Pack 1|1|2|33024|3|"
    assert line(output, "FULLCSD") == "128"


def test_live_values_equal_the_host_interpreters(output):
    w = sys.getwindowsversion()
    expected = [w.major, w.minor, w.build, w.platform, w.service_pack, w.service_pack_major, w.service_pack_minor,
                w.suite_mask, w.product_type, list(w.platform_version)]
    shown = "|".join(str(v) for v in expected) + "|"
    assert line(output, "LIVE") == "0 " + shown
