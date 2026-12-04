# SPDX-License-Identifier: GPL-3.0-or-later
# C1 planning probe 2: statement kinds with a suspension inside (each compiled by exec, so one failure does not stop the rest).
import asyncio
import sys


def show(label, src, call="asyncio.run(main())"):
    ns = {"asyncio": asyncio}
    try:
        exec(src, ns)
        print(label, "->", eval(call, ns))
    except BaseException as e:
        print(label, "-> EXC", type(e).__name__, str(e)[:160])


PRE = "async def v(x):\n    await asyncio.sleep(0)\n    return x\n"
show("aug name", PRE + "async def main():\n    d = 1\n    d += await v(2)\n    return d\n")
show("aug attr", PRE + "class B: x = 1\nasync def main():\n    b = B()\n    b.x += await v(2)\n    return b.x\n")
show("aug subscript", PRE + "async def main():\n    d = {'k': 1}\n    d['k'] += await v(2)\n    return d\n")
show("aug subscript awaited key", PRE + "async def main():\n    d = {'k': 1}\n    d[await v('k')] += await v(2)\n    return d\n")
show("aug slice", PRE + "async def main():\n    d = [1, 2, 3]\n    d[0:1] += await v([9])\n    return d\n")
show("aug old value loaded first", PRE + "async def bump(h):\n    h['x'] = 100\n    await asyncio.sleep(0)\n    return 1\nasync def main():\n    h = {'x': 1}\n    x = 1\n    h['x'] += await bump(h)\n    return h\n")
show("aug in generator", "def g():\n    t = 0\n    t += yield 1\n    yield t\ndef main():\n    it = g(); next(it); return it.send(5)\n", "main()")
show("aug yield from", "def g():\n    t = 1\n    t += yield from [1, 2]\n    return t\ndef main():\n    return list(g())\n", "main()")
show("aug async gen", PRE + "async def ag():\n    t = 1\n    t += await v(2)\n    yield t\nasync def main():\n    return [x async for x in ag()]\n")
show("raise with await", PRE + "async def main():\n    try:\n        raise ValueError(await v('m'))\n    except ValueError as e:\n        return e.args\n")
show("raise from await", PRE + "async def main():\n    try:\n        raise ValueError('a') from await v(KeyError('c'))\n    except ValueError as e:\n        return type(e.__cause__).__name__\n")
show("assert await", PRE + "async def main():\n    assert await v(1), 'msg'\n    try:\n        assert await v(0), await v('m2')\n    except AssertionError as e:\n        return e.args\n")
show("del subscript await", PRE + "async def main():\n    d = {'k': 1}\n    del d[await v('k')]\n    return d\n")
show("match await subject", PRE + "async def main():\n    match await v(3):\n        case 3:\n            return 'three'\n    return 'no'\n")
show("match with await in body", PRE + "async def main():\n    match 3:\n        case 3:\n            return await v('three')\n    return 'no'\n")
show("annassign await", PRE + "async def main():\n    x: int = await v(3)\n    return x\n")
show("return await in lambda default", PRE + "async def main():\n    f = lambda a=1: a\n    return f(await v(4))\n")
show("with await", PRE + "import contextlib\nasync def main():\n    with contextlib.nullcontext(await v(5)) as c:\n        return c\n")
show("global aug await", PRE + "G = 1\nasync def main():\n    global G\n    G += await v(2)\n    return G\n")
show("nonlocal aug await", PRE + "async def main():\n    n = 1\n    async def inner():\n        nonlocal n\n        n += await v(2)\n    await inner()\n    return n\n")
show("try/finally aug await", PRE + "async def main():\n    n = 1\n    try:\n        n += await v(2)\n    finally:\n        n *= await v(10)\n    return n\n")
show("while aug await", PRE + "async def main():\n    n = 0\n    while n < 5:\n        n += await v(2)\n    return n\n")
show("starred assign await", PRE + "async def main():\n    a, *b = await v([1, 2, 3])\n    return a, b\n")
show("import in async", PRE + "async def main():\n    import os.path as p\n    return (await v(p.basename('a/b')))\n")
show("delete name / pass / global with yield elsewhere", PRE + "async def main():\n    x = await v(1)\n    del x\n    return 'ok'\n")
show("type alias stmt in coroutine", PRE + "async def main():\n    type T = int\n    return (await v(T.__name__))\n")
show("async with + aug", PRE + "class CM:\n    async def __aenter__(self): return 1\n    async def __aexit__(self, *a): return False\nasync def main():\n    t = 0\n    async with CM() as c:\n        t += await v(c)\n    return t\n")
show("async for + aug", PRE + "async def ag():\n    yield 1\n    yield 2\nasync def main():\n    t = 0\n    async for x in ag():\n        t += await v(x)\n    return t\n")
print(sys.version_info[:2])
