"""N6 ticket 14c: one object per constant of a compilation unit, as CPython's co_consts.

CPython merges equal constants of all code objects of one compile() (module, functions, lambdas, comprehensions,
class bodies), so every evaluation of a constant gives the same object, and equal constants of one module are one object.
Code compiled separately (eval of a new string) has its own constants; an exec'd code object keeps its own across runs.
Rows were measured on CPython 3.13, 3.14 and 3.15 (Windows and Linux): the same on every lane."""
import gc
import threading


def lit_b(): return b"abc"
def lit_b2(): return b"abc"
def lit_s(): return "a b!c"
def lit_s2(): return "a b!c"
def lit_big(): return 123456789012345678901234567890
def lit_big2(): return 123456789012345678901234567890
def lit_mid(): return 100000
def lit_neg(): return -100000
def lit_f(): return 1.5
def lit_f2(): return 1.5
def lit_c(): return 2j
def lit_t(): return (1, b"x", "y z", 2.5)
def lit_t2(): return (1, b"x", "y z", 2.5)
def lit_tn(): return ((1, 2), (b"q",), ())
def lit_tneg(): return (-1, -2.5, +3)
def lit_tsing(): return (None, True, False, ..., "s")
def lit_empty(): return ()
def lit_eb(): return b""
def lit_x(): return b"x"


print("== one object per constant")
print("bytes", lit_b() is lit_b())
print("str", lit_s() is lit_s())
print("big int", lit_big() is lit_big())
print("int", lit_mid() is lit_mid())
print("negative int", lit_neg() is lit_neg())
print("float", lit_f() is lit_f())
print("complex", lit_c() is lit_c())
print("tuple", lit_t() is lit_t())
print("nested tuple", lit_tn() is lit_tn(), lit_tn()[0] is lit_tn()[0])
print("tuple of negatives", lit_tneg() is lit_tneg(), lit_tneg())
print("tuple of singletons", lit_tsing() is lit_tsing(), lit_tsing())
empty = ()
print("empty tuple", lit_empty() is lit_empty(), lit_empty() is empty)
print("empty bytes", lit_eb() is lit_eb())

print("== equal constants of one module are one object")
print("bytes across functions", lit_b() is lit_b2())
print("str across functions", lit_s() is lit_s2())
print("big int across functions", lit_big() is lit_big2())
print("float across functions", lit_f() is lit_f2())
print("tuple across functions", lit_t() is lit_t2())
q = b"q"
print("tuple element and constant", lit_t()[1] is lit_x(), lit_tn()[1][0] is q)
a = b"modlevel"
b = b"modlevel"
print("module level", a is b)


def mod_and_func(): return b"modlevel"


print("module and function", a is mod_and_func())

print("== constants of equal value and different type stay apart")


def one_int(): return (1,)
def one_bool(): return (True,)
def one_float(): return (1.0,)
def zeros(): return (0.0, -0.0)


print("tuples", one_int() is one_bool(), one_int() is one_float(), one_int() == one_bool() == one_float())
print("types", type(one_int()[0]).__name__, type(one_bool()[0]).__name__, type(one_float()[0]).__name__)
print("signed zeros", zeros()[0] is zeros()[1], repr(zeros()[1]))

print("== nested code objects, comprehensions, lambdas, class bodies, defaults")


def outer():
    def inner():
        return b"nested"
    return inner


def outer2():
    return b"nested"


print("nested function", outer()() is outer()(), outer()() is outer2())
print("list comprehension", len({id(x) for x in [b"comp" for _ in range(3)]}))
print("comprehension and module", [b"modlevel" for _ in range(1)][0] is a)
print("generator expression", len({id(x) for x in (b"gen" for _ in range(3))}))
print("set and dict comprehensions", len({id(v) for v in {k: b"dv" for k in range(3)}.values()}),
      len({id(x) for x in [next(iter({(b"sv", k)}))[0] for k in range(3)]}))
lam = lambda: b"lam"
print("lambda", lam() is lam(), (lambda: b"abc")() is lit_b())


class C:
    x = b"cls"
    y = b"cls"

    def m(self):
        return b"cls"


print("class body", C.x is C.y, C.x is C().m())


def dflt(p=b"dflt", q=b"dflt"): return p, q
def dflt2(p=b"dflt"): return p, b"dflt"


print("default arguments", dflt()[0] is dflt()[1], dflt2()[0] is dflt2()[1])


def loop():
    return [b"loop" for _ in range(2)] + [(1, 2) for _ in range(2)]


r = loop()
print("loop", r[0] is r[1], r[2] is r[3])

print("== frozenset constants")


def contains(x): return x in {1, 2, (3, b"t")}
def not_contains(x): return x not in {1, True, 1.0, "s"}


print("in", contains(2), contains((3, b"t")), contains(5), not_contains(1), not_contains("t"))
try:
    contains([])
except TypeError as exc:
    print("unhashable", type(exc).__name__)

print("== folded constants (CPython's folding rules and size limits; exceptions stay at run time)")


def f_cplx(): return 1 + 2j
def f_cplx_neg(): return -1 - 2j
def f_cat(): return "ab" + "cd!"
def f_bcat(): return b"ab" + b"cd"
def lit_abcd(): return b"abcd"
def f_ctup(): return (0j, 1 + 0j, -0.0 + 0j)
def f_float(): return 0.1 + 0.2
def f_inf(): return 1e308 * 10
def f_pow_big(): return 2 ** 100        # more than 128 bits: computed on each call
def f_pow_ok(): return 16 ** 25
def f_mul_big(): return 2 ** 64 * 2 ** 64
def f_lshift(): return 1 << 200
def f_lshift_ok(): return 1 << 100
def f_rep(): return "ab" * 3
def f_rep_long(): return "a" * 4097     # longer than 4096: computed on each call
def f_brep(): return b"xy" * 2048
def f_trep(): return (1, 2) * 2
def f_trep_long(): return (1,) * 257    # more than 256 items: computed on each call
def f_slice(): return (1, 2, 3)[1:]     # folded from 3.14 only
def f_index(): return (b"x", b"y")[1]
def lit_y(): return b"y"
def f_div0(): return 7 // 0
def f_neg_t(): return -(1,)
def f_add_str(): return 1 + "a"


print("complex", f_cplx() is f_cplx(), f_cplx(), f_cplx_neg() is f_cplx_neg(), f_cplx_neg())
print("str concat", f_cat() is f_cat(), f_cat())
print("bytes concat", f_bcat() is f_bcat(), f_bcat() is lit_abcd())
print("tuple of complex", f_ctup() is f_ctup(), f_ctup())
print("float", f_float() is f_float(), f_float(), f_inf() is f_inf(), f_inf())
print("power", f_pow_big() is f_pow_big(), f_pow_big() == 2 ** 100, f_pow_ok() is f_pow_ok(), f_pow_ok())
print("multiply", f_mul_big() is f_mul_big(), f_mul_big())
print("shift", f_lshift() is f_lshift(), f_lshift() == 2 ** 200, f_lshift_ok() is f_lshift_ok())
print("repeat", f_rep() is f_rep(), f_rep(), f_rep_long() is f_rep_long(), len(f_rep_long()),
      f_brep() is f_brep(), len(f_brep()))
print("tuple repeat", f_trep() is f_trep(), f_trep(), f_trep_long() is f_trep_long(), len(f_trep_long()))
print("slice", f_slice() is f_slice(), f_slice())
print("index", f_index() is f_index(), f_index() is lit_y())
for fn in (f_div0, f_neg_t, f_add_str):
    try:
        fn()
    except Exception as exc:
        print("raises at run time", fn.__name__, type(exc).__name__)
print("== empty tuple and bytes are singletons")
print("tuple()", tuple() is empty, tuple([]) is empty, tuple(x for x in ()) is lit_empty())
print("bytes()", bytes() is lit_eb(), bytes([]) is lit_eb(), bytes(0) is lit_eb())

print("== large constants (longer than one class-file constant)")
big_src = ("def big_b(): return b'" + "\\xff" * 40000 + "'\n"
           "def big_b2(): return b'" + "\\xff" * 40000 + "'\n"
           "def big_a(): return b'" + "a" * 70000 + "'\n"
           "def big_t(): return (1, '" + "s" * 70000 + "')\n"
           "def big_s(): return '" + "€" * 100000 + "'\n"
           "def big_ts(): return '" + "s" * 70000 + "'\n"
           "def emoji_s(): return '" + "\U0001F600" * 15000 + "'\n"
           "def emoji_t(): return ('" + "\U0001F600" * 15000 + "', 1)\n")
big = {}
exec(big_src, big)
print("bytes 40000 x ff", big["big_b"]() is big["big_b"](), big["big_b"]() is big["big_b2"](), len(big["big_b"]()),
      big["big_b"]()[:2], big["big_b"]() == b"\xff" * 40000)
print("bytes 70000 ascii", big["big_a"]() is big["big_a"](), len(big["big_a"]()), big["big_a"]() == b"a" * 70000)
print("tuple with 70000-char str", big["big_t"]() is big["big_t"](), len(big["big_t"]()[1]),
      big["big_t"]()[1] is big["big_ts"]())
print("str of 15000 emoji", big["emoji_s"]() is big["emoji_s"](), len(big["emoji_s"]()),
      big["emoji_s"]() == "\U0001F600" * 15000)
print("tuple with 15000 emoji", big["emoji_t"]() is big["emoji_t"](), len(big["emoji_t"]()[0]),
      big["emoji_t"]()[0] is big["emoji_s"](), big["emoji_t"]()[1])
print("str 100000 euro signs", big["big_s"]() is big["big_s"](), len(big["big_s"]()), big["big_s"]() == "€" * 100000)

print("== mutable values are never shared")


def lst(): return [1, 2]
def lst_t(): return [(1, 2)]
def dct(): return {"k": (1,)}
def st(): return {1, 2}


x = lst()
x.append(3)
print("list", lst() is lst(), lst())
print("list element", lst_t()[0] is lst_t()[0], lst_t() is lst_t())
d = dct()
d["k"] = None
print("dict", dct() is dct(), dct())
s = st()
s.add(9)
print("set", st() is st(), sorted(st()))

print("== separate compilations")
print("eval and module", eval("b'modlevel'") is a)
print("eval twice", eval("b'evq'") is eval("b'evq'"))
code = compile("x = b'cq'\nt = (1, b'cq')", "<c>", "exec")
d1, d2 = {}, {}
exec(code, d1)
exec(code, d2)
print("exec of one code object", d1["x"] is d2["x"], d1["t"] is d2["t"], d1["t"][1] is d1["x"])

print("== threads")
seen = []
lock = threading.Lock()


def worker():
    got = [lit_b(), lit_t(), lit_big(), lit_f()]
    with lock:
        seen.append(got)


threads = [threading.Thread(target=worker) for _ in range(8)]
for t in threads:
    t.start()
for t in threads:
    t.join()
print("threads", len(seen), all(all(g is w for g, w in zip(got, seen[0])) for got in seen))

print("== after gc and allocation")
first = lit_b()
first_id = id(first)
del first
junk = [bytes(1000) for _ in range(2000)]
del junk
gc.collect()
print("after gc", id(lit_b()) == first_id)
