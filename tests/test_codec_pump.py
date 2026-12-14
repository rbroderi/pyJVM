# SPDX-License-Identifier: GPL-3.0-or-later
"""Q2 G2-10: ``CodecPump`` (the push API over a pull decoder used by ``_bz2`` and ``_lzma``) driven by a small harness.

``CodecPump.java`` uses only the JDK and the vendored bzip2 coder uses nothing else, so they are compiled alone with
the harness here (no runtime build, no interpreter start). The harness checks the three things a call waits for (more
input, more output than max_length, the end of the stream), a decoder error (also with max_length 0), ``close``,
max_length 1 over the whole of a 128 KB stream, and that 200 pumps dropped without a close leave no pump thread alive once collected.
"""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
PUMP = ROOT / "runtime" / "pyjvm315" / "runtime" / "CodecPump.java"
VENDOR = ROOT / "runtime" / "pyjvm315" / "vendor" / "bzip2"

HARNESS = r"""
package pyjvm315.runtime;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.util.Arrays;

import pyjvm315.vendor.bzip2.BZip2CompressorInputStream;
import pyjvm315.vendor.bzip2.BZip2CompressorOutputStream;

public final class CodecPumpHarness {
    static byte[] data(int n) {
        byte[] b = new byte[n];
        long x = 12345;
        for (int i = 0; i < n; i++) {
            x = (x * 1103515245 + 12345) & 0x7FFFFFFF;
            b[i] = (byte) ("abcdefgh \n".charAt((int) ((x >> 16) % 10)));
        }
        return b;
    }

    static byte[] bz2(byte[] d, int level) throws IOException {
        ByteArrayOutputStream sink = new ByteArrayOutputStream();
        try (BZip2CompressorOutputStream out = new BZip2CompressorOutputStream(sink, level)) { out.write(d); }
        return sink.toByteArray();
    }

    static CodecPump pump(Object owner) {
        return new CodecPump(owner, in -> new BZip2CompressorInputStream(in, false));
    }

    static void say(String tag, Object... v) {
        StringBuilder sb = new StringBuilder(tag);
        for (Object o : v) sb.append(' ').append(o);
        System.out.println(sb);
    }

    static String state(CodecPump p) { return p.eof() + "/" + p.needsInput(); }

    public static void main(String[] args) throws Exception {
        byte[] plain = data(5000);
        byte[] comp = bz2(plain, 9);
        int base = CodecPump.liveThreads();
        say("BASE", base);

        // (a) the decoder waits for input it is not given: no output yet, needs input
        Object o1 = new Object();
        CodecPump p = pump(o1);
        byte[] first = p.decompress(o1, Arrays.copyOf(comp, comp.length / 2), -1);
        say("NEEDS", first.length, state(p), CodecPump.liveThreads() - base);
        byte[] rest = p.decompress(o1, Arrays.copyOfRange(comp, comp.length / 2, comp.length), -1);
        say("NEEDS_REST", Arrays.equals(rest, plain), state(p), CodecPump.liveThreads() - base);

        // (b) more output than max_length: exactly max_length bytes, the rest buffered, no input needed
        Object o2 = new Object();
        p = pump(o2);
        byte[] ten = p.decompress(o2, comp, 10);
        say("MAX", ten.length, Arrays.equals(ten, Arrays.copyOf(plain, 10)), state(p));
        byte[] zero = p.decompress(o2, new byte[0], 0);
        say("MAX0", zero.length, state(p));
        byte[] tail = p.decompress(o2, new byte[0], -1);
        say("MAX_REST", tail.length == plain.length - 10, state(p), CodecPump.liveThreads() - base);

        // (c) the end of the stream: every byte after it is unused data
        Object o3 = new Object();
        p = pump(o3);
        byte[] withTail = Arrays.copyOf(comp, comp.length + 3);
        withTail[comp.length] = 'x'; withTail[comp.length + 1] = 'y'; withTail[comp.length + 2] = 'z';
        byte[] all = p.decompress(o3, withTail, -1);
        say("EOF", Arrays.equals(all, plain), state(p), new String(p.unusedData(), "ISO-8859-1"), CodecPump.liveThreads() - base);

        // max_length sys.maxsize (DecompressReader.readall): the look-ahead target must not overflow
        Object o8 = new Object();
        p = pump(o8);
        byte[] huge = p.decompress(o8, comp, Long.MAX_VALUE);
        say("HUGE", Arrays.equals(huge, plain), state(p), CodecPump.liveThreads() - base);

        // exactly max_length bytes of output: the look-ahead finds the end in the same call
        Object o4 = new Object();
        p = pump(o4);
        byte[] exact = p.decompress(o4, comp, plain.length);
        say("EXACT", exact.length, state(p), CodecPump.liveThreads() - base);

        // a decoder error is thrown, and its thread ends
        Object o5 = new Object();
        p = pump(o5);
        try {
            p.decompress(o5, "BZh9junkjunk".getBytes("ISO-8859-1"), -1);
            say("ERROR", "none");
        } catch (IOException e) {
            say("ERROR", e.getClass().getSimpleName(), CodecPump.liveThreads() - base);
        }

        // close() of a pump whose thread waits for input
        Object o6 = new Object();
        p = pump(o6);
        p.decompress(o6, Arrays.copyOf(comp, 20), -1);
        int during = CodecPump.liveThreads() - base;
        p.close();
        say("CLOSE", during, CodecPump.liveThreads() - base);

        // max_length 0 with no output waiting: a bad stream fails in that call (it is not held back forever)
        Object o9 = new Object();
        p = pump(o9);
        try {
            p.decompress(o9, "not bz2 data at all".getBytes("ISO-8859-1"), 0);
            say("ZERO_ERROR", "none");
        } catch (IOException e) {
            say("ZERO_ERROR", e.getClass().getSimpleName(), CodecPump.liveThreads() - base);
        }

        // max_length 1 over the whole of a 128 KB stream (two level-1 blocks, so a block end is crossed): one byte per
        // call, in order, the end seen with the last byte. Each call is a thread hand-off (about 50 us), so 1 MB would
        // take about a minute; 128 KB takes a few seconds.
        byte[] big = data(1 << 17);
        byte[] bigComp = bz2(big, 1);
        Object o7 = new Object();
        p = pump(o7);
        boolean ok = true;
        int n = 0;
        while (!p.eof() && n <= big.length) {
            byte[] one = p.decompress(o7, n == 0 ? bigComp : new byte[0], 1);
            ok &= one.length == 1 && one[0] == big[n];
            n++;
        }
        say("ONE", ok, n == big.length, state(p), CodecPump.liveThreads() - base);

        // 200 pumps started (each thread waits for input) and dropped without close: the Cleaner stops them
        for (int i = 0; i < 200; i++) {
            Object owner = new Object() { };
            CodecPump q = pump(owner);
            q.decompress(owner, Arrays.copyOf(comp, 30), -1);
        }
        int started = CodecPump.liveThreads() - base;
        long deadline = System.nanoTime() + 20_000_000_000L;
        while (CodecPump.liveThreads() > base && System.nanoTime() < deadline) {
            System.gc();
            Thread.sleep(50);
        }
        say("LEAK", started, CodecPump.liveThreads() - base);
        // keep the owners of the pumps above reachable until here
        say("OWNERS", o1 != o2 && o3 != o4 && o5 != o6 && o7 != null);
    }
}
"""


@pytest.fixture(scope="module")
def output(tmp_path_factory) -> list[str]:
    javac, java = shutil.which("javac"), shutil.which("java")
    if not javac or not java:
        pytest.skip("javac and java are required")
    work = tmp_path_factory.mktemp("codecpump")
    harness = work / "CodecPumpHarness.java"
    harness.write_text(HARNESS, encoding="utf-8")
    classes = work / "classes"
    sources = [str(PUMP), str(harness)] + [str(p) for p in sorted(VENDOR.rglob("*.java"))]
    subprocess.run([javac, "--release", "25", "-nowarn", "-d", str(classes)] + sources, check=True,
                   capture_output=True, text=True, timeout=300)
    proc = subprocess.run([java, "-Xmx256m", "-cp", str(classes), "pyjvm315.runtime.CodecPumpHarness"],
                          capture_output=True, text=True, timeout=120, stdin=subprocess.DEVNULL)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    return proc.stdout.splitlines()


def line(output: list[str], tag: str) -> str:
    found = [x[len(tag) + 1:] for x in output if x.startswith(tag + " ")]
    assert len(found) == 1, output
    return found[0]


def test_waits_for_input_then_decodes_the_rest(output):
    assert line(output, "BASE") == "0"
    assert line(output, "NEEDS") == "0 false/true 1"          # no output before the block is complete; thread alive
    assert line(output, "NEEDS_REST") == "true true/false 0"  # the end: eof, and the thread is joined


def test_stops_at_max_length_with_the_rest_buffered(output):
    assert line(output, "MAX") == "10 true false/false"
    assert line(output, "MAX0") == "0 false/false"
    assert line(output, "MAX_REST") == "true true/false 0"


def test_end_of_stream_leaves_the_unused_data(output):
    assert line(output, "EOF") == "true true/false xyz 0"
    assert line(output, "HUGE") == "true true/false 0"
    # the look-ahead byte finds the end, so eof is known after exactly max_length bytes (as libbzip2 reports it)
    assert line(output, "EXACT") == "5000 true/false 0"


def test_decoder_error_is_thrown_and_ends_the_thread(output):
    assert line(output, "ERROR") == "IOException 0"


def test_close_stops_a_waiting_thread(output):
    assert line(output, "CLOSE") == "1 0"


def test_max_length_zero_still_reports_an_error(output):
    assert line(output, "ZERO_ERROR") == "IOException 0"


def test_max_length_one_over_a_whole_stream(output):
    assert line(output, "ONE") == "true true true/false 0"


def test_dropped_pumps_leave_no_thread(output):
    started, left = line(output, "LEAK").split()
    assert int(started) > 0
    assert left == "0"
    assert line(output, "OWNERS") == "true"
