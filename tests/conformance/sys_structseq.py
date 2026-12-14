# The sys structseq types: read-only fields, which types can be created, __reduce__, the index error (measured on 3.13-3.15).
# Values that pyJVM reports differently (sys.flags, thread_info, version_info.micro) are compared, not printed.
import copy
import sys

objs = [("flags", sys.flags), ("float_info", sys.float_info), ("int_info", sys.int_info), ("hash_info", sys.hash_info),
        ("thread_info", sys.thread_info), ("version_info", sys.version_info), ("asyncgen_hooks", sys.get_asyncgen_hooks())]


# CPython's dir() of every sys structseq less its fields, the same on 3.13/3.14/3.15 (pyJVM's dir(tuple) is shorter,
# so the expected set is written out rather than built from it)
SEQ_DIR = {"__add__", "__class__", "__class_getitem__", "__contains__", "__delattr__", "__dir__", "__doc__", "__eq__",
           "__format__", "__ge__", "__getattribute__", "__getitem__", "__getnewargs__", "__getstate__", "__gt__", "__hash__",
           "__init__", "__init_subclass__", "__iter__", "__le__", "__len__", "__lt__", "__match_args__", "__mul__", "__ne__",
           "__new__", "__reduce__", "__reduce_ex__", "__replace__", "__repr__", "__rmul__", "__setattr__", "__sizeof__",
           "__str__", "__subclasshook__", "count", "index", "n_fields", "n_sequence_fields", "n_unnamed_fields"}


def show(label, f):
    try:
        print(" ", label, "->", f())
    except Exception as e:
        print(" ", label, "!", type(e).__name__, e)


for label, w in objs:
    tp = type(w)
    print(label, tp.__name__, len(w), tp.n_sequence_fields)
    first = tp.__match_args__[0]
    show("set field", lambda: setattr(w, first, 5))
    show("del field", lambda: delattr(w, first))
    show("set new", lambda: setattr(w, "zz_new", 5))
    show("set n_fields", lambda: setattr(w, "n_fields", 5))
    show("getattr after", lambda: getattr(w, first) == tuple(w)[0])
    show("create", lambda: tp(tuple(w)) == w)
    show("create type", lambda: type(tp(tuple(w))) is tp)
    show("create empty", lambda: tp())
    show("create short", lambda: tp(tuple(w)[:-1]))
    show("create dict", lambda: tp(tuple(w), {"zz": 1}))
    show("copy", lambda: copy.copy(w) == w)
    show("deepcopy", lambda: copy.deepcopy(w) == w)
    r = w.__reduce__()
    show("reduce type", lambda: r[0] is tp)
    show("reduce tuple", lambda: r[1][0] == tuple(w) and type(r[1][0]) is tuple)
    show("reduce dict", lambda: type(r[1][1]) is dict and all(getattr(w, k) == v for k, v in r[1][1].items()))
    show("index len", lambda: w[len(w)])
    show("index neg", lambda: w[-len(w) - 1])
    show("index last", lambda: w[-1] == tuple(w)[-1])
    show("slice", lambda: w[:2] == tuple(w)[:2])
    if tp.__module__ == "sys":   # pyJVM names the builtins type 'builtins.asyncgen_hooks' in this text (shared NativeTypes)
        show("subclass", lambda: type("S", (tp,), {}))

    # dir(): tuple's names, the structseq names and every field (hidden ones too); CPython lists the same set on each lane
    expected = SEQ_DIR | set(tp.__match_args__)
    names = set(dir(w))
    print("  dir", sorted(expected - names), sorted(n for n in names - expected if n.startswith("_") or n.startswith("n_")),
          "count" in names, "index" in names, names >= set(tp.__match_args__))
    show("replace same", lambda: w.__replace__() == w and type(w.__replace__()) is tp)
    show("replace field", lambda: w.__replace__(**{first: 7})[0])
    show("replace bad", lambda: w.__replace__(zz=1))
    show("replace pos", lambda: w.__replace__(1))

if sys.platform == "win32":
    objs.append(("getwindowsversion", sys.getwindowsversion()))
for label, w in objs:
    if label in ("float_info", "getwindowsversion"):   # the full dir() list
        print(label, "dir", dir(w))
    elif label == "flags":   # pyJVM's 3.15 flags lacks lazy_imports: the full list less the field names
        fields = set(w.__match_args__) | {n for n in dir(w) if n in ("gil", "context_aware_warnings", "thread_inherit_context",
                                                                      "lazy_imports")}
        print(label, "dir less fields", [n for n in dir(w) if n not in fields])

hidden = [n for n in ("gil",) if n in dir(sys.flags)]
print("flags hidden in dir", hidden)
for n in hidden:
    show("set hidden " + n, lambda: setattr(sys.flags, n, 5))
    show("reduce has " + n, lambda: n in sys.flags.__reduce__()[1][1])
print(repr(sys.get_asyncgen_hooks()), type(sys.get_asyncgen_hooks()).__module__)
