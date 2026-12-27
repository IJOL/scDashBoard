"""Position-guided decompiler for CPython 3.13 bytecode.

Expressions come from a symbolic run of the stack (nothing is executed); the
nesting of statements comes from the source columns that 3.11+ keeps for every
instruction. The caller proves each function by compiling the result and
comparing it with the original code object.
"""
import ast
import bisect
import dis
import types

BIN = {0: ast.Add, 1: ast.BitAnd, 2: ast.FloorDiv, 3: ast.LShift, 4: ast.MatMult, 5: ast.Mult, 6: ast.Mod,
       7: ast.BitOr, 8: ast.Pow, 9: ast.RShift, 10: ast.Sub, 11: ast.Div, 12: ast.BitXor}
CMP = {"<": ast.Lt, "<=": ast.LtE, "==": ast.Eq, "!=": ast.NotEq, ">": ast.Gt, ">=": ast.GtE}
JUMPS = {"JUMP_FORWARD", "JUMP_BACKWARD", "JUMP_BACKWARD_NO_INTERRUPT"}
CONDS = {"POP_JUMP_IF_FALSE", "POP_JUMP_IF_TRUE", "POP_JUMP_IF_NONE", "POP_JUMP_IF_NOT_NONE"}
STORES = {"STORE_FAST", "STORE_NAME", "STORE_GLOBAL", "STORE_DEREF"}
INF = (10 ** 9, 0)


class Fail(Exception):
    pass


class Ph(ast.expr):
    """Something on the stack that is not source text."""
    _fields = ()

    def __init__(self, tag, **kw):
        super().__init__()
        self.tag = tag
        self.__dict__.update(kw)


class In:
    __slots__ = ("op", "arg", "val", "rep", "off", "pos", "tgt")

    def __init__(self, op, arg, val, rep, off, pos, tgt=None):
        self.op, self.arg, self.val, self.rep, self.off, self.pos, self.tgt = op, arg, val, rep, off, pos, tgt

    def key(self):
        return (self.op, self.val if not isinstance(self.val, types.CodeType) else self.val.co_name, self.pos)


def expand(code):
    """Instructions without EXTENDED_ARG, with the paired LOAD/STORE ones split in two."""
    out = []
    for i in dis.get_instructions(code):
        if i.opname in ("EXTENDED_ARG", "CACHE"):
            continue
        p = i.positions
        pos = (p.lineno, p.col_offset, p.end_lineno, p.end_col_offset) if p and p.lineno and p.col_offset is not None and p.end_lineno else None
        if i.opname in ("LOAD_FAST_LOAD_FAST", "STORE_FAST_LOAD_FAST", "STORE_FAST_STORE_FAST"):
            a, b = i.argval
            first, second = {"LOAD_FAST_LOAD_FAST": ("LOAD_FAST", "LOAD_FAST"), "STORE_FAST_LOAD_FAST": ("STORE_FAST", "LOAD_FAST"),
                             "STORE_FAST_STORE_FAST": ("STORE_FAST", "STORE_FAST")}[i.opname]
            out.append(In(first, None, a, a, i.offset, pos))
            out.append(In(second, None, b, b, i.offset + 1, None))
            continue
        out.append(In(i.opname, i.arg, i.argval, i.argrepr, i.offset, pos, i.jump_target))
    offs = [x.off for x in out]
    for x in out:
        if x.tgt is not None:
            x.tgt = bisect.bisect_left(offs, x.tgt)
    return out


def start(n):
    return getattr(n, "_s", INF)


def end(n):
    return getattr(n, "_e", (0, 0))


def mk(node, pos, *kids):
    s = [start(k) for k in kids if k is not None]
    e = [end(k) for k in kids if k is not None]
    if pos:
        s.append(pos[:2])
        e.append(pos[2:])
    node._s = min(s, default=INF)
    node._e = max(e, default=(0, 0))
    node._pos = pos
    return node


def name(id_, ctx=None):
    return ast.Name(id_, ctx or ast.Load())


def const(v):
    if isinstance(v, tuple):
        return ast.Tuple([const(x) for x in v], ast.Load())
    if isinstance(v, frozenset):
        return ast.Set([const(x) for x in sorted(v, key=repr)])
    if v is Ellipsis or not isinstance(v, slice):
        return ast.Constant(v)
    return ast.Slice(const(v.start) if v.start is not None else None, const(v.stop) if v.stop is not None else None, const(v.step) if v.step is not None else None)


def store(n):
    """The same expression as an assignment target."""
    if isinstance(n, (ast.Name, ast.Attribute, ast.Subscript, ast.Starred)):
        n.ctx = ast.Store()
    elif isinstance(n, (ast.Tuple, ast.List)):
        n.ctx = ast.Store()
        for x in n.elts:
            store(x)
    return n


def negate(e):
    if isinstance(e, ast.UnaryOp) and isinstance(e.op, ast.Not):
        return e.operand
    if isinstance(e, ast.Compare) and len(e.ops) == 1:
        flip = {ast.Is: ast.IsNot, ast.IsNot: ast.Is, ast.In: ast.NotIn, ast.NotIn: ast.In}.get(type(e.ops[0]))
        if flip:
            n = mk(ast.Compare(e.left, [flip()], e.comparators), None, e)
            n.flex = getattr(e, "flex", False)
            return n
    n = mk(ast.UnaryOp(ast.Not(), e), None, e)
    return n


def hard(e):
    return isinstance(e, ast.Compare) and len(e.ops) == 1 and isinstance(e.ops[0], (ast.In, ast.NotIn, ast.Is, ast.IsNot)) and not getattr(e, "flex", False)


def boolop(op, a, b):
    vals = []
    for x in (a, b):
        vals += x.values if isinstance(x, ast.BoolOp) and isinstance(x.op, op) else [x]
    return mk(ast.BoolOp(op(), vals), None, a, b)


class Cond:
    def __init__(self, expr, jump_if, tgt, nxt, begin):
        self.expr, self.jump_if, self.tgt, self.nxt, self.begin = expr, jump_if, tgt, nxt, begin


class Ev:
    """A statement, or the header of a compound one, with its place in the source."""

    def __init__(self, kind, pos, at, **kw):
        self.kind, self.line, self.col, self.el, self.ec = kind, *pos
        self.starts = [at]
        self.depth = None
        self.__dict__.update(kw)

    def key(self):
        return (self.kind, self.line, self.col, self.el, self.ec, getattr(self, "extra", None))

    def __repr__(self):
        return f"<{self.kind} {self.line}:{self.col} d{self.depth} at {self.starts}>"


class Fn:
    def __init__(self, code):
        self.code = code
        self.I = expand(code)
        self.n = len(self.I)
        self.evs, self.seen = [], {}
        self.stack, self.conds = [], []
        self.begin = 0            # where the statement or test being built started
        self.fresh = True
        self.ret_at = self.ret_stmt = None
        self.multi = []           # targets of a = b = value
        self.comp = None          # place of the target of the comprehension being read
        self.lims = [self.n]
        self.skip = {}
        self.final_starts = set()
        self.loop_ends = {}
        self.stored_global, self.stored_free = [], []
        self.exprs = {i.pos for i in self.I if i.pos and i.op not in JUMPS and i.op not in ("NOP", "POP_TOP", "RETURN_CONST", "RETURN_VALUE", "POP_EXCEPT")}
        for k in range(self.n - 2):                         # dropping e after an except does not count as code
            a, b, c = self.I[k:k + 3]
            if self.is_drop(k):
                later = {i.pos for m, i in enumerate(self.I) if m not in (k, k + 1, k + 2) and not self.is_drop(m) and not self.is_drop(m - 1) and not self.is_drop(m - 2)
                         and i.pos and i.op not in JUMPS and i.op not in ("NOP", "POP_TOP", "RETURN_CONST", "RETURN_VALUE", "POP_EXCEPT")}
                if a.pos not in later:
                    self.exprs.discard(a.pos)
        self.back = [(k, i.tgt) for k, i in enumerate(self.I) if i.op.startswith("JUMP_BACKWARD")]
        self.imports = {}
        self.is_class = "__qualname__" in code.co_names and not (code.co_flags & 0x2)

    # ---- helpers
    def is_drop(self, k):
        if k < 0 or k + 2 >= self.n:
            return False
        a, b, c = self.I[k:k + 3]
        return a.op == "LOAD_CONST" and a.val is None and b.op in STORES and c.op.startswith("DELETE_") and b.val == c.val and a.pos == b.pos == c.pos

    def pop(self):
        return self.stack.pop() if self.stack else Ph("UNDER")

    def push(self, n):
        self.stack.append(n)

    def canon(self, i):
        for _ in range(50):
            if i >= self.n:
                return i
            x = self.I[i]
            if x.op == "NOP":
                i += 1
            elif x.op in JUMPS:
                i = x.tgt
            elif x.op == "RETURN_CONST" and x.val is None and (x.pos is None or x.pos in self.exprs):
                return self.n + 1                           # falling off the end: every copy is the same place
            else:
                return i
        return i

    def event(self, ev):
        self.flush(ev.starts[0])
        old = self.seen.get(ev.key())
        if old:
            old.starts += ev.starts
        else:
            self.seen[ev.key()] = ev
            self.evs.append(ev)
        self.fresh = True
        self.ret_stmt = None
        return old or ev

    def stmt(self, node, pos, i, **kw):
        if pos is None:
            raise Fail(f"statement without a place: {type(node).__name__} at {self.I[i].off}")
        ev = self.event(Ev("stmt", pos, self.begin, node=node, **kw))
        self.multi = []
        return ev

    # ---- conditions
    def reduce(self, nodes, body):
        """Join short-circuit jumps into one test; returns it with the place it jumps to when false."""
        xs = []
        b = self.canon(body)
        last = nodes[-1]
        other = self.canon(last.tgt) if self.canon(last.nxt) == b else self.canon(last.nxt)
        for c in nodes:
            nxt, tgt = self.canon(c.nxt), self.canon(c.tgt)
            e, jump_if = c.expr, c.jump_if
            if (tgt == b and not jump_if or tgt == other and jump_if) and not hard(e):
                e, jump_if = negate(e), not jump_if         # say it the way it was written: true leads to the body
            t, f = (tgt, nxt) if jump_if else (nxt, tgt)
            xs.append([e, t, f, self.canon(c.begin), c.tgt])
        out = xs[-1][1] if xs[-1][2] == b else xs[-1][2]
        while len(xs) > 1:
            for k in range(len(xs) - 1):
                (x, xt, xf, xb, xg), (y, yt, yf, yb, yg) = xs[k], xs[k + 1]
                if any(z[1] == yb or z[2] == yb for z in xs[:k]):
                    continue
                if xf == yf and xt == yb:
                    new = [boolop(ast.And, x, y), yt, yf]
                elif xt == yt and xf == yb:
                    new = [boolop(ast.Or, x, y), yt, yf]
                elif xt == yf and xf == yb:                 # not x and y, or: x or not y
                    if hard(x) or not hard(y) and (yf == b or (yt != b and yt == out)):
                        new = [boolop(ast.Or, x, negate(y)), yf, yt]
                    else:
                        new = [boolop(ast.And, negate(x), y), yt, yf]
                elif xf == yt and xt == yb:                 # x and not y, or: not x or y
                    if hard(x) or not hard(y) and (yf == b or (yt != b and yt == out)):
                        new = [boolop(ast.And, x, negate(y)), yf, yt]
                    else:
                        new = [boolop(ast.Or, negate(x), y), yt, yf]
                else:
                    continue
                xs[k:k + 2] = [new + [xb, yg]]
                break
            else:
                raise Fail(f"condition not understood: {[(ast.unparse(z[0]), z[1], z[2], z[3]) for z in xs]} body {b}")
        e, t, f, _, tgt = xs[0]
        if t == b:
            return e, tgt
        if f == b:
            return negate(e), tgt
        raise Fail(f"condition with no way to its body: {ast.unparse(e)} true {t} false {f} body {b}")

    def flush(self, body):
        """The pending conditions were the header of an if or a while."""
        if not self.conds:
            return
        nodes, self.conds = self.conds, []
        test, tgt = self.reduce(nodes, body)
        s, e = min(start(c.expr) for c in nodes), max(end(c.expr) for c in nodes)
        ev = Ev("if", (*s, *e), nodes[0].begin, node=test, false=tgt, body=body, lead_not=self.leads_not(test))
        old = self.seen.get(ev.key())
        if old:
            old.starts += ev.starts
        else:
            self.seen[ev.key()] = ev
            self.evs.append(ev)

    @staticmethod
    def leads_not(e):
        n = 0
        while True:
            if isinstance(e, ast.BoolOp):
                e = e.values[0]
            elif isinstance(e, ast.UnaryOp) and isinstance(e.op, ast.Not) and getattr(e, "_pos", None) is None:
                n += 1
                e = e.operand
            else:
                return n

    # ---- running
    def run(self, i, j):
        self.lims.append(j)
        while i < j:
            i = self.step(i)
        self.lims.pop()
        if i != j:
            raise Fail(f"region overran: {i} past {j}")

    def value(self, i, j):
        """Run i..j, which must leave one more value, and take it."""
        depth, keep, begin = len(self.stack), self.conds, self.begin
        self.conds = []
        self.run(i, j)
        if self.conds:
            raise Fail("open condition inside an expression")
        self.conds, self.begin, self.fresh = keep, begin, False
        if len(self.stack) != depth + 1:
            raise Fail(f"expected one value, got {len(self.stack) - depth} at {self.I[min(i, self.n - 1)].off}")
        return self.stack.pop()

    def ternary(self, i, nodes):
        test, els = self.reduce(nodes, i)
        last = self.I[els - 1]
        if last.op in JUMPS and last.tgt > els:
            stop, out = els - 1, last.tgt
            lim = self.lims[-1]
            out = min(out, lim)
        else:                                       # the end was copied into both branches
            for t in range(i, els):
                k = self.I[t].key()
                u = next((u for u in range(min(self.n - 1, els + 400, self.lims[-1]), els - 1, -1) if self.I[u].key() == k), None)
                if u is not None and all(u + d < self.n and self.I[t + d].key() == self.I[u + d].key() for d in range(els - t)):
                    stop, out = t, u
                    break
            else:
                raise Fail(f"conditional expression without an end at {self.I[i].off}")
        a = self.value(i, stop)
        b = self.value(els, out)
        self.push(mk(ast.IfExp(test, a, b), None, a, test, b))
        self.begin, self.fresh = nodes[0].begin, False
        return out

    def target(self, i):
        """Read an assignment target from the instructions that store into it."""
        x = self.I[i]
        if x.op in STORES:
            self.note_store(x)
            return mk(name(x.val, ast.Store()), x.pos), i + 1
        if x.op == "POP_TOP":                               # a, _, _ = ...: only the last _ is really stored
            nxt = next((y for y in self.I[i + 1:i + 6] if y.op in STORES), None)
            if nxt is None:
                raise Fail("unused target")
            return mk(name(nxt.val, ast.Store()), x.pos), i + 1
        if x.op in ("UNPACK_SEQUENCE", "UNPACK_EX"):
            n = x.arg if x.op == "UNPACK_SEQUENCE" else (x.arg & 255) + 1 + (x.arg >> 8)
            elts, j = [], i + 1
            for k in range(n):
                t, j = self.target(j)
                if x.op == "UNPACK_EX" and k == (x.arg & 255):
                    t = mk(ast.Starred(t, ast.Store()), None, t)
                elts.append(t)
            return mk(ast.Tuple(elts, ast.Store()), x.pos, *elts), j
        keep, self.stack = self.stack, [Ph("VALUE")]
        j = i
        while self.I[j].op not in ("STORE_SUBSCR", "STORE_ATTR", "STORE_SLICE"):
            j = self.step(j)
            if j - i > 60:
                raise Fail("target not understood")
        t = self.store_place(self.I[j])
        self.pop()
        self.stack = keep
        return t, j + 1

    def store_place(self, x):
        if x.op == "STORE_ATTR":
            o = self.pop()
            return mk(ast.Attribute(o, x.val, ast.Store()), x.pos, o)
        if x.op == "STORE_SLICE":
            hi, lo, o = self.pop(), self.pop(), self.pop()
            return mk(ast.Subscript(o, self.slice(lo, hi), ast.Store()), x.pos, o)
        k, o = self.pop(), self.pop()
        return mk(ast.Subscript(o, k, ast.Store()), x.pos, o, k)

    @staticmethod
    def slice(lo, hi, step=None):
        none = lambda v: None if isinstance(v, ast.Constant) and v.value is None else v
        return ast.Slice(none(lo), none(hi), none(step) if step is not None else None)

    def note_store(self, x):
        if x.op == "STORE_GLOBAL" and x.val not in self.stored_global:
            self.stored_global.append(x.val)
        if x.op == "STORE_DEREF" and x.val in self.code.co_freevars and x.val not in self.stored_free:
            self.stored_free.append(x.val)

    def step(self, i):
        if i in self.skip:
            return self.skip.pop(i)
        x = self.I[i]
        # an expression starts: does it stand to the left of the test before it?
        if self.conds and i == self.conds[-1].nxt and x.op not in ("NOP",) and x.op not in JUMPS:
            p = next((self.I[k].pos for k in range(i, min(i + 6, self.n)) if self.I[k].pos), None)
            if p:
                p = p[:2]
                if self.comp and p < self.comp and start(self.conds[0].expr) > self.comp:
                    raise CompIf()
                mine = []
                while self.conds and start(self.conds[-1].expr) > p and x.pos:
                    mine.insert(0, self.conds.pop())
                if mine:
                    return self.ternary(i, mine)
        if self.fresh and x.op not in ("END_FOR", "RESUME", "POP_EXCEPT", "PUSH_EXC_INFO", "RERAISE") \
                and not (x.op in STORES and self.stack and isinstance(self.stack[-1], Ph) and self.stack[-1].tag == "SAVED"):
            self.begin, self.fresh = i, False
        f = getattr(self, "op_" + x.op, None)
        if f is None:
            raise Fail(f"instruction not handled: {x.op} at {x.off}")
        r = f(x, i)
        if self.stack and not hasattr(self.stack[-1], "_i"):
            self.stack[-1]._i = i                           # the order in which values were worked out
        return i + 1 if r is None else r

    # ---- nothing to say
    def op_RESUME(self, x, i): pass
    def op_COPY_FREE_VARS(self, x, i): pass
    def op_MAKE_CELL(self, x, i): pass
    def op_TO_BOOL(self, x, i):
        if self.stack and start(self.stack[-1]) == INF and x.pos and isinstance(self.stack[-1], ast.Name):
            mk(self.stack[-1], x.pos)

    def op_POP_EXCEPT(self, x, i):
        p = x.pos
        if p and p not in self.exprs and p[0] == p[2] and p[3] - p[1] == 4 and p[1] % 4 != 3:
            self.begin = i
            self.stmt(ast.Pass(), p, i)
        elif p and p not in self.exprs and p[3] - p[1] not in (5, 8) and p[1] % 4 == 0:
            k = i + 1
            while k < self.n and (self.is_drop(k) or self.is_drop(k - 1) or self.is_drop(k - 2) or self.I[k].op in ("POP_TOP", "SWAP", "CALL")
                                  or self.I[k].op == "LOAD_CONST" and self.I[k].val is None):
                k += 1
            if k < self.n and self.I[k].op == "RETURN_CONST":
                self.ret_stmt = p
        if self.stack and isinstance(self.stack[-1], Ph) and self.stack[-1].tag == "UNDER":
            self.stack.pop()

    def op_SETUP_ANNOTATIONS(self, x, i): pass

    def op_RETURN_GENERATOR(self, x, i): return i + 2

    def op_NOP(self, x, i):
        if not x.pos or x.pos in self.exprs:
            return
        l, c, el, ec = x.pos
        w = ec - c
        if l != el:
            if c % 4 == 3:
                self.ret_at = x.pos                         # return of a long constant, inside a with
                self.begin, self.fresh = i, False
                return
            self.begin = i
            self.event(Ev("try", x.pos, i))
        elif any(t in (i, i + 1) for _, t in self.back) and w in (1, 4) and c % 4 == 2:
            self.begin = i
            self.event(Ev("whiletrue", x.pos, i))
        elif c % 4 == 3 or w == 6:
            self.ret_at = x.pos                             # the return comes after leaving the with
            self.begin, self.fresh = i, False
        elif w in (4, 8, 5):
            self.begin = i
            self.stmt({4: ast.Pass, 8: ast.Continue, 5: ast.Break}[w](), x.pos, i)
        else:
            raise Fail(f"NOP not understood at {x.pos}")

    def jump(self, x, i):
        if x.op == "JUMP_FORWARD" and any(not isinstance(z, Ph) for z in self.stack):
            return x.tgt                                    # over the clean-up of a comprehension
        if x.pos and x.pos not in self.exprs and x.pos[0] == x.pos[2]:
            w = x.pos[3] - x.pos[1]
            self.begin = i
            if w == 8:
                self.stmt(ast.Continue(), x.pos, i)
            elif w == 5:
                self.stmt(ast.Break(), x.pos, i)
        self.stack.clear()
        self.fresh = True

    op_JUMP_FORWARD = op_JUMP_BACKWARD = op_JUMP_BACKWARD_NO_INTERRUPT = jump

    # ---- values
    def op_LOAD_CONST(self, x, i):
        if x.val is None and all(self.I[k].op == "LOAD_CONST" and self.I[k].val is None for k in (i + 1, i + 2) if k < self.n) \
                and i + 4 < self.n and self.I[i + 3].op == "CALL" and self.I[i + 3].arg == 2 and self.I[i + 4].op == "POP_TOP":
            if self.stack and isinstance(self.stack[-1], Ph) and self.stack[-1].tag == "UNDER":
                self.stack.pop()
            if not self.stack and not self.ret_at:
                self.fresh = True
            return i + 5                                    # leaving a with block
        if x.val is None and i + 2 < self.n and self.I[i + 1].op in STORES and self.I[i + 2].op.startswith("DELETE_") and self.I[i + 1].val == self.I[i + 2].val:
            return i + 3                                    # except ... as e: e is dropped
        if isinstance(x.val, types.CodeType):
            self.push(Ph("CODE", code=x.val))
        else:
            self.push(mk(const(x.val), x.pos))

    def op_LOAD_FAST(self, x, i): self.push(mk(name(x.val), x.pos))
    op_LOAD_NAME = op_LOAD_DEREF = op_LOAD_FAST_CHECK = op_LOAD_FAST

    def op_LOAD_FROM_DICT_OR_DEREF(self, x, i):
        self.pop()
        self.push(mk(name(x.val), x.pos))

    op_LOAD_FROM_DICT_OR_GLOBALS = op_LOAD_FROM_DICT_OR_DEREF

    def op_LOAD_GLOBAL(self, x, i):
        self.push(mk(name(x.val), x.pos))
        if x.arg & 1:
            self.push(Ph("NULL"))

    def op_PUSH_NULL(self, x, i): self.push(Ph("NULL"))
    def op_LOAD_FAST_AND_CLEAR(self, x, i): self.push(Ph("SAVED", var=x.val))
    def op_LOAD_LOCALS(self, x, i): self.push(Ph("LOCALS"))
    def op_LOAD_BUILD_CLASS(self, x, i): self.push(Ph("BUILD_CLASS"))

    def op_LOAD_ATTR(self, x, i):
        o = self.pop()
        self.push(mk(ast.Attribute(o, x.val, ast.Load()), x.pos, o))
        if x.arg & 1:
            self.push(Ph("NULL"))

    def op_LOAD_SUPER_ATTR(self, x, i):
        self.pop(), self.pop()
        f = self.pop()
        self.push(mk(ast.Attribute(ast.Call(f, [], []), x.val if isinstance(x.val, str) else x.val[-1], ast.Load()), x.pos, f))
        if x.arg & 1:
            self.push(Ph("NULL"))

    def op_COPY(self, x, i):
        I = self.I
        if x.arg == 1:
            k = i + 1
            if I[k].op == "TO_BOOL":
                k += 1
            if I[k].op in ("POP_JUMP_IF_FALSE", "POP_JUMP_IF_TRUE") and I[k + 1].op == "POP_TOP":
                a = self.pop()
                stop = min(I[k].tgt, self.lims[-1])
                b = self.value(k + 2, stop)
                self.push(boolop(ast.And if I[k].op == "POP_JUMP_IF_FALSE" else ast.Or, a, b))
                return stop
        while len(self.stack) < x.arg:
            self.stack.insert(0, Ph("UNDER"))
        self.push(self.stack[-x.arg])

    def op_SWAP(self, x, i):
        I = self.I
        if x.arg == 2 and i + 2 < self.n and I[i + 1].op == "COPY" and I[i + 1].arg == 2 and I[i + 2].op in ("COMPARE_OP", "IS_OP", "CONTAINS_OP"):
            right, left = self.pop(), self.pop()
            part = self.compare(I[i + 2], left, right)
            k = i + 3
            in_value = I[k].op == "COPY"
            k += in_value
            if I[k].op == "TO_BOOL":
                k += 1
            if I[k].op != "POP_JUMP_IF_FALSE":
                raise Fail("chained comparison not understood")
            self.push(Ph("CHAIN", part=part, clean=I[k].tgt, in_value=in_value))
            return k + 1 + in_value
        while len(self.stack) < x.arg:
            self.stack.insert(0, Ph("UNDER"))
        s = self.stack
        s[-1], s[-x.arg] = s[-x.arg], s[-1]

    def compare(self, x, left, right):
        if x.op == "COMPARE_OP":
            op = CMP[x.val]()
        elif x.op == "IS_OP":
            op = ast.IsNot() if x.arg else ast.Is()
        else:
            op = ast.NotIn() if x.arg else ast.In()
        if isinstance(left, Ph) and left.tag == "CHAIN":
            p = left.part
            return mk(ast.Compare(p.left, p.ops + [op], p.comparators + [right]), x.pos, p, right)
        return mk(ast.Compare(left, [op], [right]), x.pos, left, right)

    def op_COMPARE_OP(self, x, i):
        right, left = self.pop(), self.pop()
        self.push(self.compare(x, left, right))
        if isinstance(left, Ph) and left.tag == "CHAIN":
            k = i + 1
            if left.in_value:
                if self.I[k].op in JUMPS and self.I[k].tgt > left.clean:
                    return self.I[k].tgt
                return left.clean + 2                       # what follows was copied after the clean-up too
            else:
                self.stack[-1].clean = left.clean

    op_IS_OP = op_CONTAINS_OP = op_COMPARE_OP

    def op_UNARY_NOT(self, x, i):
        v = self.pop()
        self.push(mk(ast.UnaryOp(ast.Not(), v), x.pos, v))

    def op_UNARY_NEGATIVE(self, x, i):
        v = self.pop()
        self.push(mk(ast.UnaryOp(ast.USub(), v), x.pos, v))

    def op_UNARY_INVERT(self, x, i):
        v = self.pop()
        self.push(mk(ast.UnaryOp(ast.Invert(), v), x.pos, v))

    def op_CALL_INTRINSIC_1(self, x, i):
        if x.arg == 5:
            v = self.pop()
            self.push(mk(ast.UnaryOp(ast.UAdd(), v), x.pos, v))
        elif x.arg == 6:
            v = self.pop()
            self.push(mk(ast.Tuple(v.elts, ast.Load()), x.pos, v))
        elif x.arg != 3:
            raise Fail(f"intrinsic {x.arg}")

    def op_BINARY_OP(self, x, i):
        b, a = self.pop(), self.pop()
        n = mk(ast.BinOp(a, BIN[x.arg % 13](), b), x.pos, a, b)
        n.aug = x.arg >= 13
        self.push(n)

    def op_BINARY_SUBSCR(self, x, i):
        k, o = self.pop(), self.pop()
        self.push(mk(ast.Subscript(o, k, ast.Load()), x.pos, o, k))

    def op_BINARY_SLICE(self, x, i):
        hi, lo, o = self.pop(), self.pop(), self.pop()
        self.push(mk(ast.Subscript(o, self.slice(lo, hi), ast.Load()), x.pos, o))

    def op_BUILD_SLICE(self, x, i):
        st = self.pop() if x.arg == 3 else None
        hi, lo = self.pop(), self.pop()
        self.push(mk(self.slice(lo, hi, st), x.pos, lo, hi))

    def popn(self, n):
        out = [self.pop() for _ in range(n)]
        return out[::-1]

    def op_BUILD_TUPLE(self, x, i):
        v = self.popn(x.arg)
        self.push(mk(ast.Tuple(v, ast.Load()), x.pos, *v))

    def op_BUILD_LIST(self, x, i):
        v = self.popn(x.arg)
        self.push(mk(ast.List(v, ast.Load()), x.pos, *v))

    def op_BUILD_SET(self, x, i):
        v = self.popn(x.arg)
        self.push(mk(ast.Set(v), x.pos, *v))

    def op_BUILD_MAP(self, x, i):
        v = self.popn(2 * x.arg)
        self.push(mk(ast.Dict(v[::2], v[1::2]), x.pos, *v))

    def op_BUILD_CONST_KEY_MAP(self, x, i):
        k = self.pop()
        v = self.popn(x.arg)
        self.push(mk(ast.Dict(list(k.elts), v), x.pos, *v))

    def grown(self, n, x, *kids):
        mk(n, n._pos or x.pos, n, *kids)

    def op_LIST_APPEND(self, x, i):
        v = self.pop()
        l = self.stack[-x.arg]
        l.elts.append(v)
        self.grown(l, x, v)

    op_SET_ADD = op_LIST_APPEND

    def op_LIST_EXTEND(self, x, i):
        v = self.pop()
        l = self.stack[-x.arg]
        if isinstance(v, (ast.Tuple, ast.Set)) and v._pos is None or isinstance(v, (ast.Tuple, ast.Set)) and all(isinstance(e, (ast.Constant, ast.Tuple)) for e in v.elts):
            l.elts += v.elts
        else:
            l.elts.append(mk(ast.Starred(v, ast.Load()), None, v))
        self.grown(l, x, v)

    op_SET_UPDATE = op_LIST_EXTEND

    def op_MAP_ADD(self, x, i):
        v, k = self.pop(), self.pop()
        d = self.stack[-x.arg]
        d.keys.append(k)
        d.values.append(v)
        self.grown(d, x, k, v)

    def op_DICT_UPDATE(self, x, i):
        v = self.pop()
        d = self.stack[-x.arg]
        if isinstance(v, ast.Dict):
            d.keys += v.keys
            d.values += v.values
        else:
            d.keys.append(None)
            d.values.append(v)
        self.grown(d, x, v)

    op_DICT_MERGE = op_DICT_UPDATE

    # ---- text
    def op_CONVERT_VALUE(self, x, i):
        v = self.pop()
        self.push(mk(Ph("CONV", v=v, c={1: 115, 2: 114, 3: 97}[x.arg]), x.pos, v))

    def op_FORMAT_SIMPLE(self, x, i):
        v = self.pop()
        conv, inner = (v.c, v.v) if isinstance(v, Ph) and v.tag == "CONV" else (-1, v)
        self.push(mk(ast.FormattedValue(inner, conv, None), x.pos, inner))
        if self.I[i + 1].op != "BUILD_STRING" and not self.in_string(i):
            fv = self.pop()
            self.push(self.text([fv], x.pos))

    def op_FORMAT_WITH_SPEC(self, x, i):
        spec, v = self.pop(), self.pop()
        conv, inner = (v.c, v.v) if isinstance(v, Ph) and v.tag == "CONV" else (-1, v)
        spec = spec if isinstance(spec, ast.JoinedStr) else ast.JoinedStr([spec])
        self.push(mk(ast.FormattedValue(inner, conv, spec), x.pos, inner))
        if self.I[i + 1].op != "BUILD_STRING" and not self.in_string(i):
            fv = self.pop()
            self.push(self.text([fv], x.pos))

    def in_string(self, i):
        """Is this formatted piece part of a longer string being put together?"""
        p = self.I[i].pos
        depth = 1
        for k in range(i + 1, min(self.n, i + 600)):
            y = self.I[k]
            if y.op == "BUILD_STRING" and y.pos and p and y.pos[:2] <= p[:2] and y.pos[2:] >= p[2:]:
                return True
            if y.op in ("STORE_FAST", "RETURN_VALUE", "POP_TOP") and y.pos and p and y.pos[:2] <= p[:2] and k > i + 200:
                break
        return False

    @staticmethod
    def text(parts, pos):
        fvs = [p for p in parts if isinstance(p, ast.FormattedValue)]
        if fvs and all(p.conversion != -1 and p.format_spec is None for p in fvs):
            s = "".join(p.value.replace("%", "%%") if isinstance(p, ast.Constant) else "%" + chr(p.conversion) for p in parts)
            vals = [p.value for p in fvs]
            return mk(ast.BinOp(ast.Constant(s), ast.Mod(), ast.Tuple(vals, ast.Load())), pos, *parts)
        return mk(ast.JoinedStr(parts), pos, *parts)

    def op_BUILD_STRING(self, x, i):
        self.push(self.text(self.popn(x.arg), x.pos))

    # ---- calls
    def op_CALL(self, x, i):
        args = self.popn(x.arg)
        null, f = self.pop(), self.pop()
        self.push(self.call(f, null, args, [], x))

    def op_CALL_KW(self, x, i):
        names = [e.value for e in self.pop().elts]
        args = self.popn(x.arg)
        null, f = self.pop(), self.pop()
        cut = len(args) - len(names)
        self.push(self.call(f, null, args[:cut], [ast.keyword(n, v) for n, v in zip(names, args[cut:])], x))

    def call(self, f, null, args, kws, x):
        if isinstance(f, Ph) and f.tag == "FUNC" and f.code.co_name == "<genexpr>":
            return self.genexpr(f, null.v if isinstance(null, Ph) and null.tag == "ITER" else null, x)
        if isinstance(f, Ph) and f.tag == "BUILD_CLASS":
            return Ph("CLASS", code=args[0].code, bases=args[2:], kws=kws)
        if isinstance(f, Ph) and f.tag == "FUNC" and f.code.co_name != "<lambda>":
            raise Fail("function called where it is made")
        fv = [self.plain(a) for a in args]
        kws = [ast.keyword(k.arg, self.plain(k.value)) for k in kws]
        f = self.plain(f)
        if args and isinstance(args[0], Ph) and args[0].tag == "FUNC" and args[0].code.co_name != "<lambda>":
            d = Ph("FUNC", **{k: v for k, v in args[0].__dict__.items() if k not in ("tag",)})
            d.decorators = [f] + args[0].decorators
            return d
        return mk(ast.Call(f, fv, kws), x.pos, f, *fv, *[k.value for k in kws])

    def op_CALL_FUNCTION_EX(self, x, i):
        kw = self.pop() if x.arg & 1 else None
        a = self.pop()
        self.pop()
        f = self.pop()
        args = list(a.elts) if isinstance(a, (ast.Tuple, ast.List)) else [mk(ast.Starred(a, ast.Load()), None, a)]
        kws = []
        if kw is not None:
            if isinstance(kw, ast.Dict):
                kws = [ast.keyword(k.value if k is not None else None, v) for k, v in zip(kw.keys, kw.values)]
            else:
                kws = [ast.keyword(None, kw)]
        self.push(mk(ast.Call(f, args, kws), x.pos, f, *args, *[k.value for k in kws]))

    # ---- functions
    def op_MAKE_FUNCTION(self, x, i):
        c = self.pop()
        self.push(Ph("FUNC", code=c.code, defaults=None, kwdefaults=None, decorators=[], pos=x.pos))
        self.stack[-1]._s = x.pos[:2] if x.pos else INF
        self.stack[-1]._e = x.pos[2:] if x.pos else (0, 0)

    def op_SET_FUNCTION_ATTRIBUTE(self, x, i):
        f, v = self.pop(), self.pop()
        if x.arg == 1:
            f.defaults = v.elts
        elif x.arg == 2:
            f.kwdefaults = {k.value: d for k, d in zip(v.keys, v.values)}
        elif x.arg != 8:
            raise Fail("annotations")
        self.push(f)

    def args(self, f):
        c = f.code
        v = list(c.co_varnames)
        n, k = c.co_argcount, c.co_kwonlyargcount
        a = [ast.arg(p) for p in v[:n]]
        ko = [ast.arg(p) for p in v[n:n + k]]
        at = n + k
        va = kw = None
        if c.co_flags & 4:
            va = ast.arg(v[at])
            at += 1
        if c.co_flags & 8:
            kw = ast.arg(v[at])
        p = c.co_posonlyargcount
        return ast.arguments(a[:p], a[p:], va, ko, [(f.kwdefaults or {}).get(z.arg) for z in ko], kw, list(f.defaults or []))

    def plain(self, n):
        """A lambda made on the stack becomes an expression."""
        if isinstance(n, Ph) and n.tag == "FUNC" and n.code.co_name == "<lambda>":
            sub = Fn(n.code)
            sub.scan()
            rets = [e for e in sub.evs if e.kind == "stmt" and isinstance(e.node, ast.Return)]
            if len(sub.evs) != 1 or not rets:
                raise Fail(f"lambda not understood: {sub.evs}")
            e = ast.Lambda(self.args(n), rets[0].node.value or ast.Constant(None))
            return mk(e, n.pos)
        if isinstance(n, Ph) and n.tag in ("FUNC", "CLASS", "CODE", "NULL", "ITER", "UNDER", "CHAIN", "SAVED", "EXC"):
            raise Fail(f"placeholder used as a value: {n.tag}")
        return n

    # ---- comprehensions
    def op_GET_ITER(self, x, i):
        v = self.pop()
        self.push(v if isinstance(v, Ph) and v.tag == "ITER" else mk(Ph("ITER", v=v), x.pos, v))

    def generators(self, i, it, ends):
        """From a FOR_ITER to the instruction that hands over each element."""
        keep = (self.stack, self.conds, self.comp, self.begin, self.multi)
        self.stack, self.conds, self.multi = [], [], []
        gens = []
        while True:
            t, i = self.target(i + 1)
            gens.append(ast.comprehension(t, it, [], 0))
            first = self.I[i - 1].pos or t._pos
            self.comp = start(t) if start(t) != INF else (first[:2] if first else None)
            j, frag = i, i
            while True:
                x = self.I[j]
                if not self.stack:
                    frag = j
                if x.op in ends and (x.op == "YIELD_VALUE" or x.arg >= 2):
                    if self.conds:
                        gens[-1].ifs.append(self.reduce(self.conds, frag)[0])
                    out = self.stack
                    self.stack, self.conds, self.comp, self.begin, self.multi = keep
                    return gens, [self.plain(o) for o in out], j
                if x.op == "FOR_ITER" and self.stack and isinstance(self.stack[-1], Ph) and self.stack[-1].tag == "ITER" and len(self.stack) == 1:
                    if self.conds:
                        gens[-1].ifs.append(self.reduce(self.conds, frag)[0])
                        self.conds = []
                    it, i = self.pop().v, j
                    break
                try:
                    j = self.step(j)
                except CompIf:
                    gens[-1].ifs.append(self.reduce(self.conds, j)[0])
                    self.conds = []

    def op_FOR_ITER(self, x, i):
        it = self.pop()
        it = it.v if isinstance(it, Ph) and it.tag == "ITER" else it
        under = self.stack[-1] if self.stack else None
        empty = isinstance(under, (ast.List, ast.Set)) and not under.elts or isinstance(under, ast.Dict) and not under.keys
        if empty:
            gens, elt, j = self.generators(i, it, ("LIST_APPEND", "SET_ADD", "MAP_ADD"))
            built = self.pop()
            if isinstance(built, ast.Dict):
                n = ast.DictComp(elt[0], elt[1], gens)
            else:
                n = (ast.ListComp if isinstance(built, ast.List) else ast.SetComp)(elt[0], gens)
            self.push(mk(n, built._pos, built))
            j = x.tgt
            while self.I[j].op in ("END_FOR", "POP_TOP") and j < x.tgt + 2:
                j += 1
            return j
        self.flush_before(i)
        t, j = self.target(i + 1)
        self.stack.clear()
        s = start(t)
        ev = self.event(Ev("for", (*s, *end(it)), self.begin, target=t, iter=it, stop=x.tgt))
        self.loop_ends[id(ev)] = x.tgt
        return j

    def flush_before(self, i):
        pass

    def saved(self, var):
        return any(isinstance(s, Ph) and s.tag == "SAVED" and s.var == var for s in self.stack)

    def unsave(self, var):
        for k in range(len(self.stack) - 1, -1, -1):
            s = self.stack[k]
            if isinstance(s, Ph) and s.tag == "SAVED" and s.var == var:
                del self.stack[k]
                return

    def skip_restore(self, j):
        """x = [.. for y in ..]: the store of x and the return of y were swapped into plain stores."""
        for s in [s for s in self.stack if isinstance(s, Ph) and s.tag == "SAVED"]:
            for k in range(j + 1, min(j + 12, self.n)):
                if self.I[k].op in STORES and self.I[k].val == s.var:
                    self.skip[k] = k + 1
                    break
            self.stack.remove(s)

    def op_END_FOR(self, x, i):
        self.stack.clear()
        return i + 2 if self.I[i + 1].op == "POP_TOP" else i + 1

    def genexpr(self, f, it, x):
        sub = Fn(f.code)
        k = next(k for k, y in enumerate(sub.I) if y.op == "FOR_ITER")
        gens, elt, _ = sub.generators(k, self.plain(it), ("YIELD_VALUE",))
        return mk(ast.GeneratorExp(elt[0], gens), x.pos, it)

    # ---- jumps on a condition
    def cond(self, x, i):
        e = self.plain(self.pop())
        if x.op in ("POP_JUMP_IF_NONE", "POP_JUMP_IF_NOT_NONE"):
            e = mk(ast.Compare(e, [ast.IsNot() if x.op == "POP_JUMP_IF_NONE" else ast.Is()], [ast.Constant(None)]), x.pos, e)
            e.flex, jump_if = True, False
        else:
            jump_if = x.op == "POP_JUMP_IF_TRUE"
        tgt, nxt = x.tgt, i + 1
        y = self.I[nxt] if nxt < self.n else None
        if y is not None and y.op.startswith("JUMP_BACKWARD") and tgt == nxt + 1 and (y.pos is None or y.pos == x.pos or y.pos in self.exprs):
            tgt, nxt, jump_if = y.tgt, nxt + 1, not jump_if
        clean = getattr(e, "clean", None)
        if clean is not None:                               # a < b < c as a test: step over its clean-up
            y = self.I[nxt]
            if y.op in JUMPS and nxt < clean < y.tgt:
                nxt = y.tgt
            else:
                self.skip[clean] = clean + 1
        here = self.conds[-1].nxt if self.conds else self.begin
        c = Cond(e, jump_if, tgt, nxt, here)
        if self.conds and not self.same_test(self.conds, c):
            self.flush(here)
        self.conds.append(c)
        if not self.stack:
            self.fresh = True
        return nxt

    op_POP_JUMP_IF_FALSE = op_POP_JUMP_IF_TRUE = op_POP_JUMP_IF_NONE = op_POP_JUMP_IF_NOT_NONE = cond

    def same_test(self, conds, c):
        """Is this the next part of the same test, or the test of an if inside it?"""
        last, first = conds[-1], conds[0]
        if self.comp:
            return True
        if start(c.expr) <= start(first.expr):
            return False
        if start(c.expr)[0] == end(last.expr)[0]:
            return True
        try:
            whole, _ = self.reduce(conds, conds[-1].nxt)    # could it end here?
        except Fail:
            return True
        d1 = self.if_depth(start(first.expr)[1] - 4 * self.leads_not(whole))
        col = start(c.expr)[1]
        return d1 + 4 not in (self.if_depth(col), self.if_depth(col - 4))

    # ---- statements
    def op_POP_TOP(self, x, i):
        if not self.stack:
            if x.pos and x.pos not in self.exprs and (x.pos[1] % 4 == 3 or x.pos[0] == x.pos[2] and x.pos[3] - x.pos[1] == 6):
                self.ret_at = x.pos                         # return from inside a loop: the loop is dropped first
                self.begin, self.fresh = i, False
                return
            if x.pos and x.pos not in self.exprs and x.pos[0] == x.pos[2] and x.pos[3] - x.pos[1] == 5:
                self.begin = i
                self.stmt(ast.Break(), x.pos, i)
            return
        v = self.pop()
        if isinstance(v, Ph):
            if v.tag == "EXC":                              # except: with no type
                self.event(Ev("except", x.pos, i, type=None, name=None))
            elif v.tag == "MODULE":
                if v.names:
                    self.stmt(ast.ImportFrom(v.module or None, v.names, v.level), x.pos, i)
            return
        self.stmt(ast.Expr(self.plain(v)), x.pos or v._pos or (*start(v), *end(v)), i)

    def op_RETURN_VALUE(self, x, i):
        if not self.stack:
            return
        v = self.pop()
        if isinstance(v, Ph) and v.tag in ("UNDER",):
            return
        pos, s, e = x.pos, start(v), end(v)
        if getattr(v, "_pos", None):
            s, e = v._pos[:2], v._pos[2:]
        if s != INF and (pos is None or not (pos[:2] <= s and pos[2:] >= e)):
            c = max(s[1] - 7, 0)                            # leaving a with moves it: take it from the value
            pos = (s[0], c - c % 4 if c % 4 < 3 else c, *e)
        self.stmt(ast.Return(self.plain(v)), pos, i)
        self.stack.clear()

    def op_RETURN_CONST(self, x, i):
        self.stack.clear()
        p = x.pos
        if self.ret_at:
            p, self.ret_at = self.ret_at, None
        else:
            self.begin = i
        if self.ret_stmt and (p is None or p in self.exprs):
            p, self.ret_stmt = self.ret_stmt, None
            self.stmt(ast.Return(None if x.val is None and p[3] - p[1] == 6 else const(x.val)), p, i)
            return
        if x.val is None:
            if p is None or p in self.exprs or p[0] != p[2]:
                self.fresh = True                           # the end of the function, not a return
                return
            w = p[3] - p[1]
            if w == 6:
                self.stmt(ast.Return(None), p, i)
            elif w == 4 and p[1] % 4 == 3:
                self.stmt(ast.Return(ast.Constant(None)), self.off(p, 7), i)
            elif w == 4:
                self.stmt(ast.Pass(), p, i)
            else:
                self.fresh = True
            return
        if p is None:
            raise Fail("return of a constant without a place")
        self.stmt(ast.Return(const(x.val)), self.off(p, 7), i)

    def op_YIELD_VALUE(self, x, i):
        v = self.pop()
        self.push(mk(ast.Yield(self.plain(v)), x.pos, v))
        return i + 2

    def op_RAISE_VARARGS(self, x, i):
        v = self.popn(x.arg)
        self.stmt(ast.Raise(*[self.plain(e) for e in v]), x.pos, i)
        self.stack.clear()

    def op_RERAISE(self, x, i):
        self.stack.clear()
        self.conds = []
        self.fresh = True

    def op_DELETE_FAST(self, x, i): self.stmt(ast.Delete([name(x.val, ast.Del())]), self.off(x.pos, 4), i)
    op_DELETE_NAME = op_DELETE_GLOBAL = op_DELETE_DEREF = op_DELETE_FAST

    @staticmethod
    def off(p, n):
        c = max(p[1] - n, 0)
        return (p[0], c - c % 4 if c % 4 < 3 else c, *p[2:])

    def op_DELETE_SUBSCR(self, x, i):
        k, o = self.pop(), self.pop()
        self.stmt(ast.Delete([ast.Subscript(o, k, ast.Del())]), self.off(x.pos, 4), i)

    def op_DELETE_ATTR(self, x, i):
        o = self.pop()
        self.stmt(ast.Delete([ast.Attribute(o, x.val, ast.Del())]), self.off(x.pos, 4), i)

    def assign(self, t, v, x, i):
        same = self.stack and self.stack[-1] is v
        if same:
            nxt = self.I[i + 1]
            if nxt.op in STORES or nxt.op in ("COPY", "UNPACK_SEQUENCE", "STORE_ATTR", "STORE_SUBSCR") or self.multi or self.leads_to_store(i + 1):
                self.multi.append(t)
                return
            self.pop()
            self.push(mk(ast.NamedExpr(t, v), x.pos, t, v))
            return
        ts = self.multi + [t]
        v = self.plain(v)
        s = min(start(z) for z in ts)
        if s == INF:
            s = start(v)
        e = max([end(v)] + [end(z) for z in ts])
        if getattr(v, "aug", False) and len(ts) == 1 and ast.dump(store(t)) == ast.dump(store(self.copy(v.left))):
            node = ast.AugAssign(t, v.op, v.right)
        else:
            node = ast.Assign(ts, v)
        self.stmt(node, (*s, *e), i)

    def leads_to_store(self, i):
        """a = b[k] = value: is what follows only the place to store into?"""
        depth = 0
        for k in range(i, min(i + 14, self.n)):
            op = self.I[k].op
            if op in ("STORE_SUBSCR", "STORE_ATTR") and self.I[k].pos and (self.I[i].pos is None or self.I[k].pos[:2] == self.I[i].pos[:2]):
                return True
            if op in STORES or op.startswith("CALL") or op in CONDS or op in JUMPS:
                return False
        return False

    @staticmethod
    def copy(n):
        return ast.parse(ast.unparse(n), mode="eval").body

    def op_STORE_FAST(self, x, i):
        self.note_store(x)
        t = mk(name(x.val, ast.Store()), x.pos)
        v = self.pop()
        if isinstance(v, Ph):
            if v.tag in ("SAVED", "UNDER"):
                return
            if v.tag == "EXC":
                return
            if v.tag == "FUNC" and v.code.co_name != "<lambda>":
                self.stmt(v, x.pos, i, func=x.val)
                return
            if v.tag == "CLASS":
                self.stmt(v, x.pos, i, cls=x.val)
                return
            if v.tag == "MODULE":
                as_ = x.val if v.module.split(".")[0] != x.val or "." in v.module and False else None
                self.imported(ast.alias(v.module, as_), x.pos, i)
                return
            if v.tag == "FROM":
                m = v.of
                if m.names is not None and not m.dotted:
                    m.names.append(ast.alias(v.name, x.val if x.val != v.name else None))
                else:
                    self.imported(ast.alias(m.module, x.val), x.pos, i)
                return
        if self.is_class and x.val in ("__module__", "__qualname__", "__firstlineno__", "__static_attributes__", "__classcell__", "__classdictcell__"):
            return
        real = [s for s in self.stack if not isinstance(s, Ph)]
        if real and self.stack[-1] is not v and not self.multi:
            return self.tuple_assign(v, i)
        self.assign(t, v, x, i)

    op_STORE_NAME = op_STORE_GLOBAL = op_STORE_DEREF = op_STORE_FAST

    def tuple_assign(self, v, i, first=None):
        """a, b = x, y keeps its values on the stack and stores them one by one."""
        st, self.stack = self.stack + [v], []
        order, j = [], i
        while any(not isinstance(z, Ph) or z.tag in ("FUNC", "CONV") for z in st):
            while self.I[j].op == "SWAP":
                n = self.I[j].arg
                st[-1], st[-n] = st[-n], st[-1]
                j += 1
            val = st.pop()
            if self.I[j].op not in STORES and not self.I[j].op.startswith(("UNPACK", "LOAD", "STORE")):
                raise Fail(f"assignment to several names not understood: {self.I[j].op}")
            if first is not None:
                t, j, first = first, j + 1, None
            else:
                t, j = self.target(j)
            if not isinstance(val, Ph) or val.tag == "FUNC":
                order.append((val, t))
        order.reverse()
        if all(hasattr(z, "_i") for z, _ in order):
            order.sort(key=lambda p: p[0]._i)
        elif all(start(z) != INF for z, _ in order):
            order.sort(key=lambda p: start(p[0]))
        self.skip_saved(j)
        self.places([t for _, t in order])
        tt = mk(ast.Tuple([t for _, t in order], ast.Store()), None, *[t for _, t in order])
        vv = mk(ast.Tuple([self.plain(a) for a, _ in order], ast.Load()), None, *[a for a, _ in order])
        self.stmt(ast.Assign([tt], vv), (*start(tt), *end(vv)), i)
        return j

    @staticmethod
    def places(ts):
        """Names whose column was lost when two stores were fused: put them next to their neighbours."""
        for k in range(len(ts) - 2, -1, -1):
            if start(ts[k]) == INF and start(ts[k + 1]) != INF and isinstance(ts[k], ast.Name):
                l, c = start(ts[k + 1])
                ts[k]._s, ts[k]._e = (l, c - 2 - len(ts[k].id)), (l, c - 2)

    def skip_saved(self, j):
        pass

    def imported(self, alias, pos, i):
        old = self.imports.get(pos)
        if old:
            old.node.names.append(alias)
        else:
            self.imports[pos] = self.stmt(ast.Import([alias]), pos, i)

    def op_STORE_ATTR(self, x, i):
        t = self.store_place(x)
        v = self.pop()
        if not self.multi and not isinstance(v, Ph) and self.stack and self.stack[-1] is not v and any(not isinstance(z, Ph) for z in self.stack):
            return self.tuple_assign(v, i, t)
        self.assign(t, v, x, i)

    op_STORE_SUBSCR = op_STORE_SLICE = op_STORE_ATTR

    def op_UNPACK_SEQUENCE(self, x, i):
        v = self.pop()
        t, j = self.target(i)
        same = self.stack and self.stack[-1] is v
        if same:
            self.multi.append(t)
            return j
        ts = self.multi + [t]
        v = self.plain(v)
        self.stmt(ast.Assign(ts, v), (*min(start(z) for z in ts), *max(end(v), end(t))), i)
        return j

    op_UNPACK_EX = op_UNPACK_SEQUENCE

    def op_IMPORT_NAME(self, x, i):
        frm, level = self.pop(), self.pop()
        names = [] if isinstance(frm, ast.Tuple) else None
        dotted = names is None and self.I[i + 1].op == "IMPORT_FROM"
        self.push(Ph("MODULE", module=x.val, names=names, level=level.value, dotted=dotted))

    def op_IMPORT_FROM(self, x, i):
        m = self.stack[-1]
        if m.dotted:                                        # import a.b as c
            j = i + 1
            while self.I[j].op in ("SWAP", "POP_TOP", "IMPORT_FROM"):
                j += 1
            self.pop()
            self.imported(ast.alias(m.module, self.I[j].val), x.pos, i)
            return j + 1
        self.push(Ph("FROM", of=m, name=x.val))

    # ---- with and except
    def op_BEFORE_WITH(self, x, i):
        ctx = self.plain(self.pop())
        t, j = None, i + 1
        if self.I[j].op == "POP_TOP":
            j += 1
        else:
            t, j = self.target(j)
        self.event(Ev("with", (*start(ctx), *end(ctx)), self.begin, item=ast.withitem(ctx, t), last=max(end(ctx), end(t) if t else (0, 0))))
        self.stack.clear()
        return j

    def op_PUSH_EXC_INFO(self, x, i):
        self.stack = [Ph("EXC")]
        self.conds = []
        self.fresh = True
        if self.I[i + 1].op == "WITH_EXCEPT_START":
            j = i + 1
            while self.I[j].op != "RERAISE":
                j += 1
            j += 1
            while self.I[j].op in ("POP_TOP", "POP_EXCEPT") and j < self.n:
                j += 1
            self.stack.clear()
            return j
        k = i + 1
        while k < self.n and self.I[k].op not in ("CHECK_EXC_MATCH", "RERAISE", "POP_TOP", "PUSH_EXC_INFO") and not self.I[k].op.startswith("STORE"):
            k += 1
        bare = self.I[i + 1].op == "POP_TOP"
        if self.I[k].op != "CHECK_EXC_MATCH" and not bare:
            self.final_from = i + 1
            self.stack.clear()
            p = next((self.I[m].pos for m in range(i + 1, self.n) if self.I[m].pos), None)
            self.finals = getattr(self, "finals", [])
            self.finals.append(i + 1)

    def op_CHECK_EXC_MATCH(self, x, i):
        t = self.plain(self.pop())
        j = i + 1
        if self.I[j].op != "POP_JUMP_IF_FALSE":
            raise Fail("except not understood")
        j += 1
        nm = None
        if self.I[j].op in STORES:
            nm = self.I[j].val
        self.event(Ev("except", x.pos, i, type=t, name=nm))
        self.stack = [Ph("EXC")] if False else []
        return j + 1

    # ---- the whole code object
    def scan(self):
        i = 0
        while i < self.n:
            i = self.step(i)
        if self.conds:
            self.flush(self.conds[-1].nxt)
        fin = getattr(self, "finals", [])
        for ev in self.evs:
            if any(s in fin or any(0 <= s - f <= 1 and all(self.I[z].op == "NOP" for z in range(f, s)) for f in fin) for s in ev.starts):
                self.final_starts.add(id(ev))

    def body(self):
        self.scan()
        evs = sorted(self.evs, key=lambda e: (e.line, e.col))
        # headers of a with that has several items
        out = []
        for e in evs:
            if e.kind == "with" and out and out[-1].kind == "with" and out[-1].last[0] == e.line:
                out[-1].items.append(e.item)
                out[-1].last = e.last
                continue
            if e.kind == "with":
                e.items = [e.item]
            out.append(e)
        self.E = out
        self.depths()
        if not out:
            return []
        plain = [e.depth for e in out if not e.same and e.depth % 4 == 0 and e.depth >= 0]
        base = min(plain or [e.depth for e in out if not e.same])
        res, k = self.block(0, base, None)
        if k != len(out):
            raise Fail(f"left over: {out[k:k + 3]}")
        return res

    HEAD = {"for": 4, "with": 5, "whiletrue": 6}

    def header_end(self, e):
        if e.kind in ("if", "for", "whiletrue"):
            return e.el
        if e.kind == "with":
            return e.last[0]
        if e.kind == "except":
            return end(e.type)[0] if e.type is not None and end(e.type)[0] else e.line
        if e.kind == "try":
            return e.line
        return e.el

    def depths(self):
        E = self.E
        for k, e in enumerate(E):
            e.same = k > 0 and e.line == self.header_end(E[k - 1]) and (E[k - 1].kind != "stmt" or e.line == E[k - 1].el)
            if k > 0 and E[k - 1].kind == "try" and e.line == E[k - 1].line:
                e.same = True
        for k in range(len(E) - 1, -1, -1):
            e = E[k]
            if e.kind in ("stmt", "try", "except"):
                e.depth = e.col
                continue
            nxt = E[k + 1] if k + 1 < len(E) else None
            want = nxt.depth - 4 if nxt is not None and not nxt.same else None
            if e.kind in self.HEAD:
                d = e.col - self.HEAD[e.kind]
                d -= d % 4 if d % 4 < 3 else 0
                e.depth = want if want is not None and 0 <= d - want <= 2 else d
                continue
            d = self.if_depth(e.col - 4 * e.lead_not)
            e.depth = want if want is not None and want >= 0 and want in (d - 4, d) else d

    @staticmethod
    def if_depth(c):
        """'if ' is 3 wide, 'if (' 4, 'elif ' 5, 'while ' and 'elif (' 6; blocks go in fours."""
        return c - {3: 3, 0: 4, 1: 5, 2: 6}[c % 4]

    def is_loop(self, e):
        lo, hi = min(e.starts), e.body
        return any(k >= hi and lo <= t <= hi for k, t in self.back) and (e.col - 4 * e.lead_not - e.depth) in (6, 7, 8)

    def block(self, k, depth, stop, line=None, tr=None):
        """Statements at one depth. stop: where the else of the if above begins; line: a body on its header's line."""
        out = []
        first = k
        while k < len(self.E):
            e = self.E[k]
            if line is not None:
                if e.line != line:
                    break
            elif e.same and k > first:
                pass
            elif e.depth != depth:
                if e.depth > depth and e.kind == "stmt" and e.depth - depth in (2, 5):
                    break
                if e.depth > depth:
                    raise Fail(f"unexpected depth {e} in a block at {depth}")
                break
            if e.kind == "except":
                break
            if k > first and stop is not None and (stop in e.starts or min(e.starts) >= stop) and not (e.same and line is None):
                break
            if tr is not None and k > first and id(e) in self.final_starts and e.line <= tr.el:
                break
            if tr is not None and e.line > tr.el:
                break
            k = self.statement(k, out)
        return out, k

    def sub(self, k, e, stop=None, tr=None):
        """The body under header e, whose first statement is event k."""
        if k < len(self.E) and self.E[k].same:
            return self.block(k, None, stop, line=self.E[k].line, tr=tr)
        if k >= len(self.E):
            return [], k
        return self.block(k, e.depth + 4, stop, tr=tr)

    def statement(self, k, out):
        e = self.E[k]
        E = self.E
        if e.kind == "stmt":
            n = e.node
            if isinstance(n, Ph):
                n = self.define(e)
            n._line = e.line
            n._last = e.el
            out.append(n)
            return k + 1
        if e.kind == "if":
            loop = self.is_loop(e)
            f = e.false if e.false > e.body else None
            stop = f if not loop else None
            body, j = self.sub(k + 1, e, stop)
            node = (ast.While if loop else ast.If)(e.node, body or [ast.Pass()], [])
            node._line, node._last = e.line, e.el
            out.append(node)
            if loop:
                return j
            if j < len(E):
                g = E[j]
                gd = g.col - 4 * g.lead_not - e.depth if g.kind == "if" else None
                if g.kind == "if" and not g.same and gd in (5, 6) and (g.depth == e.depth or True) and not self.is_loop(g):
                    g.depth = e.depth
                    j = self.statement(j, node.orelse)
                elif not g.same and f is not None and (f in g.starts or min(g.starts) >= f):
                    if g.kind == "stmt" and g.col == e.depth + 6 and g.line > e.line:
                        node.orelse, j = self.block(j, None, None, line=g.line)
                    elif g.depth == e.depth + 4:
                        node.orelse, j = self.block(j, e.depth + 4, None)
            return j
        if e.kind == "whiletrue":
            body, j = self.sub(k + 1, e)
            node = ast.While(ast.Constant(True), body, [])
            node._line, node._last = e.line, e.el
            out.append(node)
            return j
        if e.kind == "for":
            body, j = self.sub(k + 1, e, e.stop)
            node = ast.For(e.target, e.iter, body, [])
            node._line, node._last = e.line, e.el
            out.append(node)
            if j < len(E) and not E[j].same and E[j].depth == e.depth + 4 and min(E[j].starts) >= e.stop:
                node.orelse, j = self.block(j, e.depth + 4, None)
            return j
        if e.kind == "with":
            body, j = self.sub(k + 1, e)
            node = ast.With(e.items, body)
            node._line, node._last = e.line, e.last[0]
            out.append(node)
            return j
        if e.kind == "try":
            body, j = self.sub(k + 1, e, tr=e)
            node = ast.Try(body, [], [], [])
            node._line, node._last = e.line, e.line
            out.append(node)
            while j < len(E) and E[j].kind == "except" and E[j].depth == e.depth and E[j].line <= e.el:
                h = E[j]
                hb, j = self.sub(j + 1, h, tr=e)
                hn = ast.ExceptHandler(h.type, h.name, hb or [ast.Pass()])
                node.handlers.append(hn)
            if j < len(E) and E[j].line <= e.el and id(E[j]) not in self.final_starts and node.handlers:
                g = E[j]
                if g.col == e.depth + 6:
                    node.orelse, j = self.block(j, None, None, line=g.line)
                else:
                    node.orelse, j = self.block(j, e.depth + 4, None, tr=e)
            if j < len(E) and E[j].line <= e.el:
                g = E[j]
                if g.col == e.depth + 9:
                    node.finalbody, j = self.block(j, None, None, line=g.line)
                else:
                    node.finalbody, j = self.block(j, e.depth + 4, None)
            if not node.handlers and not node.finalbody:
                raise Fail(f"try without except or finally at line {e.line}")
            return j
        raise Fail(f"event not placed: {e}")

    def define(self, e):
        n = e.node
        if n.tag == "FUNC":
            sub = Fn(n.code)
            body = sub.body()
            head = []
            if sub.stored_global:
                head.append(ast.Global(sub.stored_global))
            if sub.stored_free:
                head.append(ast.Nonlocal(sub.stored_free))
            f = ast.FunctionDef(e.func, self.args(n), head + body or [ast.Pass()], n.decorators)
            f.returns = None
            f.type_params = []
            return f
        sub = Fn(n.code)
        body = sub.body()
        c = ast.ClassDef(e.cls, n.bases, n.kws, body or [ast.Pass()], [])
        c.type_params = []
        return c


class CompIf(Exception):
    """The element of a comprehension starts: the tests before it were its ifs."""


class Out(ast._Unparser):
    """ast.unparse, with a blank line where the original had blank or comment lines."""
    last = None

    def traverse(self, node):
        if isinstance(node, ast.stmt) and hasattr(node, "_line"):
            if self.last is not None and node._line - self.last > 1 and self._source and not self._source[-1].endswith(":\n"):
                self.write("\n")
            self.last = getattr(node, "_last", node._line)
        super().traverse(node)


def source(nodes):
    return Out().visit(ast.fix_missing_locations(ast.Module(nodes, [])))


def function_source(code, **sig):
    """The source of one function or class taken out of its module."""
    f = Fn.__new__(Fn)
    ph = Ph("FUNC", code=code, defaults=sig.get("defaults"), kwdefaults=None, decorators=[], pos=None)
    ev = types.SimpleNamespace(node=ph, func=code.co_name)
    return Fn.define(f, ev)
