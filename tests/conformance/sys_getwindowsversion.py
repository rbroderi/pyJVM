# sys.getwindowsversion() (Windows only; on other systems this prints only "not windows", and sys has no such function).
import sys

if sys.platform == "win32":
    import platform

    w = sys.getwindowsversion()
    print(type(w).__name__, len(w))
    print(repr(w))
    print([c.__name__ for c in type(w).__mro__])
    print(w.n_fields, w.n_sequence_fields, w.n_unnamed_fields, w.__match_args__)
    for name in ("major", "minor", "build", "platform", "service_pack", "service_pack_major", "service_pack_minor",
                 "suite_mask", "product_type", "platform_version"):
        print(name, repr(getattr(w, name)))
    print(w[:2], w[:3], tuple(w))
    print(w is sys.getwindowsversion(), sys._cached_windows_version is w)
    for args, kwargs in (((1,), {}), ((), {"x": 1}), ((1,), {"x": 2})):
        try:
            sys.getwindowsversion(*args, **kwargs)
        except TypeError as e:
            print("TypeError", e)
    f = sys.getwindowsversion
    print(f.__module__, f.__text_signature__, f.__self__ is sys, repr(f))
    # a structseq: read-only (visible and hidden fields), not creatable, reduced to (type, (tuple, {hidden fields}))
    import copy
    for label, action in (("set major", lambda: setattr(w, "major", 5)), ("set hidden", lambda: setattr(w, "suite_mask", 5)),
                          ("del major", lambda: delattr(w, "major")), ("set new", lambda: setattr(w, "zz", 1)),
                          ("create", lambda: type(w)(tuple(w))), ("create empty", lambda: type(w)()),
                          ("copy", lambda: copy.copy(w)), ("index 5", lambda: w[5]), ("index -6", lambda: w[-6])):
        try:
            print(label, action())
        except (AttributeError, TypeError, IndexError) as e:
            print(label, type(e).__name__, e)
    r = w.__reduce__()
    print(r[0] is type(w), r[1][0] == tuple(w), r[1][1])
    print(w.major, w.suite_mask, sorted(n for n in dir(w) if not n.startswith("_")))
    print(platform.win32_ver())
    print(platform.machine())
else:
    print("not windows")
    print(hasattr(sys, "getwindowsversion"))
