// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
package pyjvm315.runtime;

import java.io.IOException;
import java.io.InputStream;
import java.io.InterruptedIOException;
import java.lang.ref.Cleaner;
import java.util.Arrays;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.concurrent.locks.Condition;
import java.util.concurrent.locks.ReentrantLock;

/**
 * Drives a pull-style decoder (an {@link InputStream} that decodes the stream it is given) as the push API of CPython's
 * decompressor objects ({@code _bz2.BZ2Decompressor}, plan q2g2 G2-10; {@code _lzma.LZMADecompressor}, G2-11).
 *
 * <p>The decoder runs on one virtual thread per pump, reading from an in-memory input that blocks while it is empty.
 * {@link #decompress} hands over the new bytes and waits until the decoder (a) blocks for input with none left,
 * (b) has produced more than {@code max_length} bytes (the rest stays buffered), or (c) reaches the end of its stream ({@link #eof}; {@link #unusedData} is every byte
 * the decoder did not read), or fails (its exception is rethrown by {@code decompress}, never swallowed). The decoder
 * produces one byte past {@code max_length}: that byte tells "more output follows" from "the stream ends here", as
 * libbzip2 and liblzma tell it. Between two calls the thread is idle: it never reads input or produces output that no
 * call asked for, so the state seen after a call is the same on every run. The output buffered is at most
 * {@code max_length + 1} bytes (plus what the decoder itself holds, one block).
 *
 * <p>Decoded bytes are taken one {@code read()} at a time and published before the decoder blocks for input, so
 * everything the decoder could produce from the input given is returned by the call that gave it.
 *
 * <p>The thread is started by the first call and stopped (interrupted and joined, at most 30 s) when the stream ends,
 * when the decoder fails, when {@link #close} is called, and when the owner object passed to the constructor is
 * collected (a {@link Cleaner}; the pump holds no reference to its owner). Calls are not serialised here: the owner
 * holds its own per-object lock around each call, as CPython's decompressors do.
 */
final class CodecPump {
    /** Opens the decoder over the compressed input; runs on the pump thread, so it may read (and block) at once. */
    interface Decoder {
        InputStream open(InputStream compressed) throws IOException;
    }

    private static final AtomicInteger LIVE = new AtomicInteger();
    private static final Cleaner CLEANER = Cleaner.create(r -> {
        Thread t = new Thread(r, "pyjvm-codec-pump-cleaner");
        t.setDaemon(true);
        return t;
    });
    static final long JOIN_MILLIS = 30_000;

    /** The number of pump threads started and not yet finished, in this JVM (for the thread-leak tests). */
    static int liveThreads() { return LIVE.get(); }

    private final Core core;
    private final Cleaner.Cleanable cleanable;

    CodecPump(Object owner, Decoder decoder) {
        core = new Core(decoder);
        cleanable = CLEANER.register(owner, core::stop);
    }

    /**
     * Gives {@code data} to the decoder and returns the bytes decoded, at most {@code maxLength} of them (all when
     * negative). Rethrows the decoder's exception: an {@link IOException} as such, an unchecked one unchanged.
     * Not to be called after {@link #eof} or a failure (the owner reports those with its own error). {@code owner} is
     * the object given to the constructor: it is kept reachable until the call returns, else the Cleaner could stop the
     * pump in the middle of a call on an owner nothing else refers to (as in {@code BZ2Decompressor().decompress(d)}).
     */
    byte[] decompress(Object owner, byte[] data, long maxLength) throws IOException {
        try {
            return decompress(data, maxLength);
        } finally {
            java.lang.ref.Reference.reachabilityFence(owner);
        }
    }

    private byte[] decompress(byte[] data, long maxLength) throws IOException {
        Throwable failure;
        byte[] out;
        boolean done;
        ReentrantLock lock = core.lock;
        lock.lock();
        try {
            if (core.failureDelivered || core.ended && core.out.size() == 0) throw new IllegalStateException("codec pump has finished");
            if (core.stopped && core.failure == null && !core.ended) throw new IllegalStateException("codec pump is closed");
            if (data.length > 0) {
                core.in.add(data, 0, data.length);
                core.starved = false;
            }
            // the look-ahead byte; sys.maxsize (DecompressReader.readall) must not overflow
            core.target = maxLength < 0 || maxLength == Long.MAX_VALUE ? Long.MAX_VALUE : maxLength + 1;
            if (core.thread == null) core.start();
            core.wanted.signalAll();
            while (core.failure == null && !core.ended && !(maxLength >= 0 && core.out.size() > maxLength)
                   && !(core.starved && core.in.size() == 0)) {
                if (core.stopped) throw new IllegalStateException("codec pump is closed");
                core.progress.awaitUninterruptibly();
            }
            failure = core.failure;
            // a failure behind max_length more bytes waits for the call that would reach it; with no output waiting
            // (max_length 0 included) it is reported now, as libbzip2 reports a bad header before any output
            boolean deliver = failure == null || core.out.size() > 0 && maxLength >= 0 && core.out.size() >= maxLength;
            if (deliver) {
                failure = null;
                int n = maxLength < 0 ? core.out.size() : (int) Math.min(core.out.size(), maxLength);
                out = core.out.take(n);
            } else {
                core.out.clear();
                core.failureDelivered = true;
                out = null;
            }
            core.target = core.out.size();       // the thread idles until the next call
            done = core.failure != null || core.ended;
        } finally {
            lock.unlock();
        }
        if (done) cleanable.clean();             // the thread is at its end: join it now
        if (failure instanceof IOException e) throw e;
        if (failure instanceof RuntimeException e) throw e;
        if (failure instanceof Error e) throw e;
        if (failure != null) throw new IllegalStateException("codec decoder failed", failure);
        return out;
    }

    /** True once the decoder has reached the end of its stream and every decoded byte has been returned. */
    boolean eof() {
        core.lock.lock();
        try { return core.ended && core.out.size() == 0; } finally { core.lock.unlock(); }
    }

    /**
     * True when the decoder has read every byte given so far and the stream has not ended, even with output still
     * buffered: CPython's decompressors set needs_input from "all input consumed" alone (_bz2module.c, avail_in == 0).
     */
    boolean needsInput() {
        core.lock.lock();
        try { return !core.ended && core.failure == null && core.in.size() == 0; }
        finally { core.lock.unlock(); }
    }

    /** The input the decoder did not read (meaningful once {@link #eof} is true). */
    byte[] unusedData() {
        core.lock.lock();
        try { return core.in.take(core.in.size()); } finally { core.lock.unlock(); }
    }

    /** Stops the thread now (also done by the Cleaner, at the end of the stream and after a failure). */
    void close() { cleanable.clean(); }

    /** A growable byte queue. */
    private static final class Bytes {
        private byte[] buf = new byte[0];
        private int start, end;

        int size() { return end - start; }

        void add(byte[] b, int off, int len) {
            if (len == 0) return;
            if (end + len > buf.length) {
                int n = size();
                if (n + len > buf.length) buf = grow(n + len);
                else System.arraycopy(buf, start, buf, 0, n);
                start = 0;
                end = n;
            }
            System.arraycopy(b, off, buf, end, len);
            end += len;
        }

        private byte[] grow(int need) {
            int cap = (int) Math.max(need, Math.min(Integer.MAX_VALUE - 8L, Math.max(64L, buf.length * 2L)));
            byte[] nb = new byte[cap];
            System.arraycopy(buf, start, nb, 0, size());
            return nb;
        }

        int take1() { return buf[start++] & 0xff; }

        byte[] take(int n) {
            byte[] r = Arrays.copyOfRange(buf, start, start + n);
            start += n;
            if (start == end) { start = 0; end = 0; }
            return r;
        }

        int take(byte[] b, int off, int n) {
            System.arraycopy(buf, start, b, off, n);
            start += n;
            if (start == end) { start = 0; end = 0; }
            return n;
        }

        void clear() { buf = new byte[0]; start = 0; end = 0; }
    }

    /** The state shared by the caller and the pump thread; every field is guarded by {@link #lock}. */
    private static final class Core implements Runnable {
        final ReentrantLock lock = new ReentrantLock();
        /** Signalled by the pump: output was published, it waits for input, it ended or failed. */
        final Condition progress = lock.newCondition();
        /** Signalled by the caller: input arrived, the target was raised, or the pump is stopped. */
        final Condition wanted = lock.newCondition();
        final Decoder decoder;
        final Bytes in = new Bytes();
        final Bytes out = new Bytes();
        long target;
        boolean starved, ended, stopped, failureDelivered;
        Throwable failure;
        Thread thread;
        /** Decoded bytes not yet published; touched by the pump thread only (published under the lock). */
        private final byte[] batch = new byte[8192];
        private int batchLen;

        Core(Decoder decoder) { this.decoder = decoder; }

        void start() {
            thread = Thread.ofVirtual().name("pyjvm-codec-pump").unstarted(this);
            LIVE.incrementAndGet();
            try {
                thread.start();
            } catch (Throwable t) {
                LIVE.decrementAndGet();
                thread = null;
                throw t;
            }
        }

        /** Under the lock: moves the batch to the output queue and wakes the caller. */
        private void publish() {
            out.add(batch, 0, batchLen);
            batchLen = 0;
            progress.signalAll();
        }

        @Override
        public void run() {
            try {
                InputStream decoded = decoder.open(new Feed());
                while (true) {
                    long room;
                    lock.lock();
                    try {
                        while (!stopped && out.size() >= target) wanted.awaitUninterruptibly();
                        if (stopped) return;
                        room = target - out.size();
                    } finally {
                        lock.unlock();
                    }
                    int limit = (int) Math.min(room, batch.length);
                    while (batchLen < limit) {
                        int b = decoded.read();
                        if (b < 0) {
                            lock.lock();
                            try { publish(); ended = true; progress.signalAll(); } finally { lock.unlock(); }
                            return;
                        }
                        batch[batchLen++] = (byte) b;
                    }
                    lock.lock();
                    try { publish(); } finally { lock.unlock(); }
                }
            } catch (Throwable t) {
                lock.lock();
                try {
                    // after stop() the decoder fails on purpose (its input refuses to read); nobody waits for that
                    if (!stopped) failure = t;
                    batchLen = 0;
                    progress.signalAll();
                } finally {
                    lock.unlock();
                }
            } finally {
                LIVE.decrementAndGet();
            }
        }

        /** The Cleaner action (also run by close and at the end): stop the thread and join it, at most 30 s. */
        void stop() {
            Thread t;
            lock.lock();
            try {
                stopped = true;
                wanted.signalAll();
                progress.signalAll();
                t = thread;
            } finally {
                lock.unlock();
            }
            if (t == null || t == Thread.currentThread()) return;
            t.interrupt();
            try {
                t.join(JOIN_MILLIS);
            } catch (InterruptedException e) {
                Thread.currentThread().interrupt();
            }
        }

        /** The decoder's input: the bytes handed over so far; blocks (after publishing the batch) while there are none. */
        private final class Feed extends InputStream {
            private void await() throws InterruptedIOException {
                while (in.size() == 0) {
                    if (stopped) throw new InterruptedIOException("codec pump stopped");
                    publish();
                    starved = true;
                    progress.signalAll();
                    try {
                        wanted.await();
                    } catch (InterruptedException e) {
                        if (stopped) throw new InterruptedIOException("codec pump stopped");
                        Thread.currentThread().interrupt();
                        throw new InterruptedIOException("codec pump interrupted");
                    }
                }
                starved = false;
            }

            @Override
            public int read() throws IOException {
                lock.lock();
                try {
                    await();
                    return in.take1();
                } finally {
                    lock.unlock();
                }
            }

            @Override
            public int read(byte[] b, int off, int len) throws IOException {
                java.util.Objects.checkFromIndexSize(off, len, b.length);
                if (len == 0) return 0;
                lock.lock();
                try {
                    await();
                    return in.take(b, off, Math.min(len, in.size()));
                } finally {
                    lock.unlock();
                }
            }

            @Override
            public int available() {
                lock.lock();
                try { return in.size(); } finally { lock.unlock(); }
            }
        }
    }
}
