import sys, os, sqlite3, _sqlite3
print("version", sys.version)
print("sqlite_version", sqlite3.sqlite_version)
print("_sqlite3 file", getattr(_sqlite3, "__file__", None))
con = sqlite3.connect(":memory:")
print("compile_options", sorted(r[0] for r in con.execute("pragma compile_options")))
print("threadsafety", sqlite3.threadsafety)
print("dir_count", len(dir(_sqlite3)))
print("has load_ext", hasattr(con, "enable_load_extension"), hasattr(con, "load_extension"))
print("has serialize", hasattr(con, "serialize"), "window", hasattr(con, "create_window_function"))
print("keywords", hasattr(_sqlite3, "SQLITE_KEYWORDS"), "_deprecated_version", hasattr(_sqlite3, "_deprecated_version"))
for name in ("sqlite3.dll", "libsqlite3.so.0"):
    for base in (sys.base_prefix, os.path.join(sys.base_prefix, "DLLs"), os.path.join(sys.base_prefix, "lib")):
        p = os.path.join(base, name)
        if os.path.exists(p):
            print("found", p, os.path.getsize(p))
try:
    import test.test_sqlite3
    print("test pkg", test.test_sqlite3.__file__)
except Exception as e:
    print("no test pkg", type(e).__name__, e)
con.close()
