// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
package pyjvm315.runtime;

import static pyjvm315.runtime.NativeTypes.define;
import static pyjvm315.runtime.NativeTypes.defaults;
import static pyjvm315.runtime.NativeTypes.finish;
import static pyjvm315.runtime.NativeTypes.method;

/**
 * The {@code _socket} module on kernel descriptors (n3_plan 1.1): POSIX only, never loaded on Windows (which has
 * {@link WindowsSocketModule}). Ticket 2 is the skeleton: the module object, the generated integer constants
 * ({@link PosixSocketConsts}), the exception classes ({@code error} is {@code OSError}, {@code timeout} is
 * {@code TimeoutError}, {@code gaierror} and {@code herror} are classes named for module {@code socket} with base
 * {@code OSError}), {@code has_ipv6} and the {@code socket} type, whose {@code __init__} raises until ticket 3 (the socket
 * object: creation, descriptor ownership, timeouts, the call rule) replaces it. The functions and methods of the other
 * classes are installed by their own tickets through the {@code install} calls of {@link #create}; what is not installed
 * is absent.
 */
final class PosixSocketModule {
    private PosixSocketModule() {}

    private static final Class<?> ME = PosixSocketModule.class;
    /** Set by {@link #create}; ticket 7 (resolver) builds {@code gaierror} and {@code herror} instances from these. */
    static PyClass gaierror, herror;

    static synchronized PyModule create() {
        PyModule m = new PyModule("_socket", ME.getName());
        PosixSocketConsts.install(m);
        PyClass sock = define("_socket", "socket", null);
        method(sock, ME, "__init__", "sockInit", "self,family,type,proto,fileno",
            defaults("family", -1L, "type", -1L, "proto", -1L, "fileno", null));
        PosixSocketIo.install(sock);
        PosixSocketOpts.install(sock);
        PosixSocketMsg.install(sock, m);
        finish(sock);
        m.attrs.put("socket", sock);
        m.attrs.put("SocketType", sock);
        m.attrs.put("error", PyRuntime.builtinType("OSError"));
        m.attrs.put("timeout", PyRuntime.builtinType("TimeoutError"));
        for (String n : new String[]{"herror", "gaierror"}) {
            PyClass c = (PyClass) PyRuntime.classCreate(n, "socket");
            PyRuntime.classAddBase(c, PyRuntime.builtinType("OSError"));
            finish(c);
            m.attrs.put(n, c);
            if (n.equals("gaierror")) gaierror = c; else herror = c;
        }
        m.attrs.put("has_ipv6", true);
        PosixSockAddr.install(m);
        PosixNetDb.install(m);
        PosixResolver.install(m);
        return m;
    }

    /** Interim {@code __init__} (ticket 2 only): no socket can be created yet, as in the shell this module replaces. */
    public static Object sockInit(Object self, Object family, Object type, Object proto, Object fileno) {
        throw new PyException("OSError", "sockets are not supported by pyJVM");
    }
}
