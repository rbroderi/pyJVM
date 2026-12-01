# N3 static inventory of CPython's own socket-related tests (nothing from the corpus is executed or imported).
# Usage: python inv.py ~/cpython/Lib
import ast, os, re, sys
lib = sys.argv[1]
HAZ = [("fork", r"\bos\.fork\(|support\.requires_fork|requires_fork\(\)|forkpty|ForkingMixIn|Forking\w+Server"), ("sys.executable", r"sys\.executable|script_helper|assert_python|spawn_python"),
       ("multiprocessing", r"\bmultiprocessing\b"), ("ssl", r"\bssl\b"), ("network", r"requires\('network'\)|requires_resource\('network'\)|transient_internet|support\.requires\(.network"),
       ("_testcapi", r"_testcapi|_testinternalcapi"), ("signal", r"signal\.(alarm|setitimer|pthread_kill|raise_signal)|os\.kill\("), ("threads", r"threading\."),
       ("sethostname", r"sethostname"), ("AF_other", r"AF_CAN|AF_RDS|AF_ALG|AF_TIPC|AF_VSOCK|AF_QIPCRTR|AF_PACKET|AF_BLUETOOTH|AF_NETLINK|AF_HYPERV|UDPLITE|SCTP"),
       ("sendfile", r"os\.sendfile|\.sendfile\("), ("recvmsg", r"recvmsg|sendmsg|SCM_RIGHTS|send_fds|recv_fds"), ("gc/refcount", r"gc_collect|getrefcount|weakref"),
       ("subprocess", r"\bsubprocess\b"), ("mock", r"\bmock\b"), ("hostname", r"gethostname\(\)|HOSTv4|getfqdn"), ("bind_port", r"bind_port|find_unused_port|bind_unix_socket")]
def scan(path, detail):
    src = open(path, encoding="utf-8").read()
    tree = ast.parse(src)
    lines = src.split("\n")
    total = 0; rows = []
    for node in tree.body:
        if isinstance(node, ast.ClassDef):
            tests = [n for n in node.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name.startswith("test")]
            if not tests and not detail: continue
            text = "\n".join(lines[node.lineno - 1:node.end_lineno])
            decos = " ".join(ast.unparse(d) for d in node.decorator_list)
            hz = [h for h, pat in HAZ if re.search(pat, text + decos)]
            bases = ",".join(ast.unparse(b) for b in node.bases)
            rows.append((node.name, len(tests), bases, hz, decos))
            total += len(tests)
    whole = [h for h, pat in HAZ if re.search(pat, src)]
    return total, rows, whole
def report(rel, detail=False):
    path = os.path.join(lib, rel)
    if not os.path.exists(path): print("MISSING", rel); return
    total, rows, whole = scan(path, detail)
    print("FILE %s test-methods-defined=%d classes=%d lines=%d uses=%s" % (rel, total, len(rows), sum(1 for _ in open(path, encoding="utf-8")), ",".join(whole)))
    if detail:
        for name, n, bases, hz, decos in rows:
            print("  CLASS %-42s n=%-3d bases=%-60s haz=%s%s" % (name, n, bases[:60], ",".join(hz), (" deco=" + decos[:80]) if decos else ""))
for rel in ("test/test_socket.py", "test/test_selectors.py", "test/test_socketserver.py", "test/test_httpservers.py"):
    report(rel, True)
for rel in ("test/test_httplib.py", "test/test_select.py", "test/test_poll.py", "test/test_epoll.py", "test/test_timeout.py", "test/test_urllib2_localnet.py", "test/test_wsgiref.py", "test/test_xmlrpc.py",
            "test/test_ftplib.py", "test/test_smtplib.py", "test/test_poplib.py", "test/test_imaplib.py", "test/test_asyncore.py", "test/test_logging.py", "test/test_signal.py", "test/test_eintr.py", "test/_test_eintr.py",
            "test/test_os/test_os.py", "test/test_os.py", "test/test_subprocess.py", "test/test_docxmlrpc.py", "test/test_urllib.py", "test/test_robotparser.py", "test/test_telnetlib.py", "test/test_mmap.py", "test/test_fcntl.py"):
    report(rel)
d = os.path.join(lib, "test", "test_asyncio")
for f in sorted(os.listdir(d)):
    if f.startswith("test_") and f.endswith(".py"): report("test/test_asyncio/" + f)
print("support helpers:", [n for n in ("socket_helper.py", "asyncore.py", "asynchat.py", "smtpd.py") if os.path.exists(os.path.join(lib, "test", "support", n))])
sh = open(os.path.join(lib, "test", "support", "socket_helper.py"), encoding="utf-8").read()
print("socket_helper names:", re.findall(r"^def (\w+)|^(\w+) = ", sh, re.M)[:60])
