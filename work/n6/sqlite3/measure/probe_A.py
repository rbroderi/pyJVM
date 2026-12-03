# N6 sqlite3 probe section A (split from probe1.py); runnable alone: python probe_A.py
from probe_util import *

# ---------------------------------------------------------------- A surface
section("A surface")
kinds = {}
for n in sorted(dir(_sqlite3)):
    v = getattr(_sqlite3, n)
    k = type(v).__name__
    if isinstance(v, int) and not isinstance(v, bool):
        k = "int=%d" % v
    kinds[n] = k
print("names", len(kinds))
for n, k in kinds.items():
    if not k.startswith("int="):
        print("  ", n, k)
import hashlib
print("int-table sha", hashlib.sha256(repr(sorted((n, k) for n, k in kinds.items() if k.startswith("int="))).encode()).hexdigest()[:16],
      sum(1 for k in kinds.values() if k.startswith("int=")))
for T in (sqlite3.Connection, sqlite3.Cursor, sqlite3.Row, sqlite3.Blob, sqlite3.PrepareProtocol):
    print(T.__name__, T.__module__, T.__qualname__, repr(T), [b.__name__ for b in T.__mro__],
          "basetype", bool(T.__flags__ & (1 << 10)), "immutable", bool(T.__flags__ & (1 << 8)), "heap", bool(T.__flags__ & (1 << 9)))
    print("   ", [n for n in sorted(T.__dict__)])
for E in ("Warning", "Error", "InterfaceError", "DatabaseError", "DataError", "OperationalError", "IntegrityError",
          "InternalError", "ProgrammingError", "NotSupportedError"):
    c = getattr(sqlite3, E)
    print(E, c.__module__, c.__qualname__, [b.__name__ for b in c.__mro__], sorted(n for n in c.__dict__))
row("exc pickle", lambda: pickle.loads(pickle.dumps(sqlite3.OperationalError("x"))).args)
row("exc class attr set", lambda: setattr(sqlite3.Error, "zzz", 1))
row("Connection attr set", lambda: setattr(sqlite3.Connection, "zzz", 1))
row("Blob()", lambda: sqlite3.Blob())
row("Row()", lambda: sqlite3.Row())
row("PrepareProtocol()", lambda: type(sqlite3.PrepareProtocol()).__name__)
row("Cursor()", lambda: sqlite3.Cursor())
row("Cursor(1)", lambda: sqlite3.Cursor(1))
row("Connection()", lambda: sqlite3.Connection())
row("connect(1)", lambda: sqlite3.connect(1))
row("connect(None)", lambda: sqlite3.connect(None))
row("connect nul", lambda: sqlite3.connect("a\0b"))
row("connect bytes", lambda: sqlite3.connect(b":memory:").close())
row("connect baddir", lambda: sqlite3.connect(os.path.join(tempfile.gettempdir(), "n6-no-such-dir", "x.db")))
row("connect 2 pos", lambda: sqlite3.connect(":memory:", 5.0).close())
row("connect timeout str", lambda: sqlite3.connect(":memory:", timeout="x"))
row("connect detect str", lambda: sqlite3.connect(":memory:", detect_types="x"))
row("connect iso bad", lambda: sqlite3.connect(":memory:", isolation_level="X"))
row("connect iso int", lambda: sqlite3.connect(":memory:", isolation_level=1))
row("connect iso nul", lambda: sqlite3.connect(":memory:", isolation_level="DEFERRED\0"))
row("connect autocommit 2", lambda: sqlite3.connect(":memory:", autocommit=2))
row("connect cached -1", lambda: sqlite3.connect(":memory:", cached_statements=-1))
row("connect cached 0", lambda: sqlite3.connect(":memory:", cached_statements=0).execute("select 1").fetchone())
row("connect bad kw", lambda: sqlite3.connect(":memory:", nope=1))
row("connect factory", lambda: type(sqlite3.connect(":memory:", factory=type("F", (sqlite3.Connection,), {}))).__name__)
row("connect uri", lambda: sqlite3.connect("file:n6mem?mode=memory", uri=True).execute("select 1").fetchone())
row("module repr", lambda: (_sqlite3.__name__, type(_sqlite3.connect).__name__, _sqlite3.connect.__module__, _sqlite3.adapt.__name__))
row("adapters/converters", lambda: (type(_sqlite3.adapters).__name__, type(_sqlite3.converters).__name__))
row("sqlite3 py names", lambda: sorted(set(dir(sqlite3)) - set(dir(_sqlite3)) - {"__builtins__", "__cached__", "__path__", "__file__"}))
row("sqlite3.version", lambda: sqlite3.version)
row("sqlite3.version_info", lambda: sqlite3.version_info)
row("dbapi2 conv keys", lambda: sorted(sqlite3.converters))
row("dbapi2 adapters", lambda: sorted((k[0].__name__, k[1].__name__) for k in sqlite3.adapters))
row("keywords", lambda: (len(_sqlite3.SQLITE_KEYWORDS), type(_sqlite3.SQLITE_KEYWORDS).__name__, _sqlite3.SQLITE_KEYWORDS[:3]))
