"""Comparison of code objects, Python 3.13. Line numbers are ignored, and so are the two things that
depend only on how statements share lines: NOPs and LOAD/STORE instructions fused in pairs."""
import dis, types
PAIR = {"LOAD_FAST_LOAD_FAST": ("LOAD_FAST", "LOAD_FAST"), "STORE_FAST_LOAD_FAST": ("STORE_FAST", "LOAD_FAST"), "STORE_FAST_STORE_FAST": ("STORE_FAST", "STORE_FAST")}
def tree(c, path=""):
    p = f"{path}.{c.co_name}" if path else c.co_name
    yield p, c
    for k in c.co_consts:
        if isinstance(k, types.CodeType): yield from tree(k, p)
def const(k):
    if isinstance(k, types.CodeType): return ("code", k.co_name)
    if isinstance(k, tuple): return ("tuple", tuple(const(x) for x in k))
    if isinstance(k, frozenset): return ("frozenset", tuple(sorted(repr(const(x)) for x in k)))
    return (type(k).__name__, repr(k))
def norm(c):
    raw = [i for i in dis.get_instructions(c) if i.opname != "EXTENDED_ARG"]
    ext = {i.offset for i in dis.get_instructions(c) if i.opname == "EXTENDED_ARG"}
    out, place, offs = [], {}, []
    for i in raw:
        offs.append(i.offset); place[i.offset] = len(out)
        if i.opname == "NOP": continue
        if i.opname in PAIR:
            for op, v in zip(PAIR[i.opname], i.argval): out.append([op, v])
        elif i.jump_target is not None: out.append([i.opname, ("->", i.jump_target)])
        else:
            v = i.argval
            if isinstance(v, (types.CodeType, tuple, frozenset)) or i.opname in ("LOAD_CONST", "RETURN_CONST"): v = const(v)
            elif i.opname in ("LOAD_GLOBAL", "LOAD_ATTR", "COMPARE_OP", "LOAD_SUPER_ATTR"): v = (v, i.argrepr)
            out.append([i.opname, v])
    import bisect
    def at(o):
        k = bisect.bisect_left(offs, o)
        return place[offs[k]] if k < len(offs) else len(out)
    for x in out:
        if isinstance(x[1], tuple) and x[1] and x[1][0] == "->": x[1] = ("->", at(x[1][1]))
    for k, x in enumerate(out):                      # a class remembers its line: that is layout too
        if x[0] == "LOAD_CONST" and k + 1 < len(out) and out[k + 1] == ["STORE_NAME", "__firstlineno__"]: x[1] = "line"
    tab = []
    for e in dis._parse_exception_table(c):
        s, f, t = at(e.start), at(e.end), at(e.target)
        if s == f: continue
        if tab and tab[-1][1] == s and tab[-1][2:] == [t, e.depth, e.lasti]: tab[-1][1] = f
        else: tab.append([s, f, t, e.depth, e.lasti])
    return out, tab
def same(a, b):
    (ia, ta), (ib, tb) = norm(a), norm(b)
    meta = [n for n in ("co_argcount", "co_posonlyargcount", "co_kwonlyargcount", "co_flags", "co_freevars", "co_cellvars") if getattr(a, n) != getattr(b, n)]
    na = a.co_argcount + a.co_kwonlyargcount
    if a.co_varnames[:na] != b.co_varnames[:na]: meta.append("arg names")
    if ia == ib and ta == tb and not meta: return None
    for n, (x, y) in enumerate(zip(ia, ib)):
        if x != y: return f"at {n}/{len(ia)} original {x[0]} {str(x[1])[:80]} | recovered {y[0]} {str(y[1])[:80]} {meta or ''}"
    return f"length {len(ia)}/{len(ib)} {meta or ''}{' exception table' if ta != tb else ''}"
OPT = 0
def compare(a, b, path=""):
    p = f"{path}.{a.co_name}" if path else a.co_name
    out = [(a.co_firstlineno, p, same(a, b))]
    ka = [k for k in a.co_consts if isinstance(k, types.CodeType)]; kb = [k for k in b.co_consts if isinstance(k, types.CodeType)]
    for n, k in enumerate(ka):
        if n < len(kb) and kb[n].co_name == k.co_name: out += compare(k, kb[n], p)
        else: out += [(x.co_firstlineno, f"{p}.{q}", "missing") for q, x in tree(k)]
    if len(kb) > len(ka): out.append((0, p, "extra code objects"))
    return out
