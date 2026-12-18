"""A small framework for models that run inside a font: finite-state passes over cells on an invisible tape.

Every character of the text carries a few zero-width cells (glyphs of GDEF class "mark"), one per Track, in a fixed order.
A model is a list of passes; each pass is one GSUB lookup that skips the visible glyphs:

  Sweep    left to right. A Step rewrites the cell of one track from its own value and the cells it reads: cells of
           earlier characters and earlier cells of the same character hold what this sweep already wrote.
  Reverse  right to left, one track; reads cells of later characters, which this pass already rewrote.
  Remap    rewrites a cell from its own value alone.

A step is a plain Python function over small values, so the same description runs two ways: `run` executes it on a tape
in Python, and `fea` enumerates it into rules. Sums, minima and comparisons are fine as long as the values a cell can
take are few: the compiler tabulates the function over the domains the model declares.

How the rules stay small (docs/gsub-constraints.md): one subtable per value of the rewritten cell, and inside it the values
of each cell read are merged into classes that the function cannot tell apart, so the subtable compiles to one class table.
"""

from dataclasses import dataclass, field
from itertools import product

SUBTABLE_RULES = 3000  # a class-based subtable holds about 3,500 short rules (64 KB)
DISPATCH = int(__import__("os").environ.get("DISPATCH", 0))  # > 0: a Sweep step with more rows than this looks up in two levels


@dataclass(eq=False)
class Track:
    name: str
    glyph: callable  # value -> glyph name
    values: list = field(default_factory=list)  # every value the cell can hold so far, in the order they appeared

    def add(self, values):
        for v in values:
            if v not in self.values:
                self.values.append(v)
        return self

    def glyphs(self, values=None):
        """glyph names; of the values asked for, only those the cell can really hold (a declared domain may be wider)"""
        return [self.glyph(v) for v in (self.values if values is None else values) if v in self.values]


@dataclass
class Read:
    track: Track
    chars: int  # how many characters away (0 = the same character); back for a Sweep, ahead for a Reverse
    domain: list  # the values the function is tabulated for
    optional: bool = False  # the function gets None where the text ends before this cell


@dataclass
class Step:
    track: Track
    inputs: list  # the values of the cell that this step rewrites
    reads: list
    fn: callable  # (own value, *values read) -> new value, or None to leave the cell as it is


def cls(glyphs):
    return "[" + " ".join(glyphs) + "]"


def _classes(domain, signature):
    """the values of a domain, grouped by a signature that says how the function treats them"""
    groups = {}
    for v in domain:
        groups.setdefault(signature(v), []).append(v)
    return list(groups.values())


class _Pass:
    def __init__(self, name, order):
        self.name, self.order = name, order
        self.stats = {"rules": 0, "subtables": 0}

    def _pos(self, step, read):
        """where a cell read sits among the cells this pass looks at, counted from the rewritten cell"""
        n, sign = len(self.order), -1 if isinstance(self, Sweep) else 1
        return sign * read.chars * n + self.order.index(read.track) - self.order.index(step.track)

    def _variants(self, step):
        """sets of reads that are missing because the text ends, the full context first"""
        pos = [self._pos(step, r) for r in step.reads]
        far = -1 if isinstance(self, Sweep) else 1  # the far side of this pass: cells of other characters
        out = [frozenset()]
        for cut in sorted({abs(p) for p in pos if p * far > 0}, reverse=True):
            gone = frozenset(i for i, p in enumerate(pos) if p * far >= cut)
            if all(step.reads[i].optional for i in gone) and gone not in out:
                out.append(gone)
        return out

    def _apply(self, step, tape, i, sign):
        """the new value of the cell of step.track at character i, or None"""
        own = tape[i][step.track.name]
        if own not in step.inputs:
            return None
        for gone in self._variants(step):
            args, ok = [], True
            for k, r in enumerate(step.reads):
                j = i + sign * r.chars
                if k in gone:
                    ok &= not 0 <= j < len(tape)
                    args.append(None)
                else:
                    ok &= 0 <= j < len(tape) and tape[j][r.track.name] in r.domain
                    args.append(tape[j][r.track.name] if 0 <= j < len(tape) else None)
            if ok:
                return step.fn(own, *args)
        return None

    def _table(self, step, own):
        """for one value of the cell: [(missing reads, [(classes per read, new value or None)])], merged into classes"""
        variants = self._variants(step)
        doms = [list(r.domain) + ([None] if any(k in g for g in variants) else []) for k, r in enumerate(step.reads)]
        valid = lambda args: frozenset(k for k, a in enumerate(args) if a is None) in variants  # noqa: E731
        out = {args: step.fn(own, *args) for args in product(*doms) if valid(args)}
        sides = {}  # reads of one track on one side share a class table, so they share one way of grouping its values
        for k, r in enumerate(step.reads):
            sides.setdefault((r.track.name, self._pos(step, r) > 0), []).append(k)
        part = {}
        for ks in sides.values():
            dom = [v for v in dict.fromkeys(v for k in ks for v in step.reads[k].domain)]
            sig = lambda v: frozenset((k, args[:k] + args[k + 1 :], o) for args, o in out.items() for k in ks if args[k] == v)  # noqa: E731, B023
            groups = _classes(dom, sig)
            for k in ks:
                part[k] = [[v for v in g if v in step.reads[k].domain] for g in groups]
                part[k] = [g for g in part[k] if g]
        table = []
        for gone in variants:
            rows = []
            for combo in product(*[[None] if k in gone else part[k] for k in range(len(step.reads))]):
                rows.append((combo, out[tuple(None if c is None else c[0] for c in combo)]))
            table.append((gone, rows))
        return table

    def _context(self, step, combo, gone):
        """the glyph classes before and after the rewritten cell for one row of the table"""
        at = {self._pos(step, r): (r, c) for (k, r), c in zip(enumerate(step.reads), combo) if k not in gone}
        n, me = len(self.order), self.order.index(step.track)
        side = lambda ps: [cls(at[p][0].track.glyphs(at[p][1])) if p in at else cls(self.order[(me + p) % n].glyphs()) for p in ps]  # noqa: E731
        lo, hi = min([p for p in at if p < 0], default=0), max([p for p in at if p > 0], default=0)
        for p in list(range(lo, 0)) + list(range(1, hi + 1)):
            t = self.order[(me + p) % n]
            assert p in at or not any(r.track is t and (q > 0) == (p > 0) for q, (r, _) in at.items()), f"{self.name}: {t.name} is both read and skipped on one side"
        return side(range(lo, 0)), side(range(1, hi + 1))

    def filter(self):
        return cls(g for t in self.order for g in t.glyphs())


class Sweep(_Pass):
    def __init__(self, name, order, steps):
        super().__init__(name, order)
        self.steps = steps

    def run(self, tape):
        for i in range(len(tape)):
            for t in self.order:
                for s in self.steps:
                    new = self._apply(s, tape, i, -1) if s.track is t else None
                    if new is not None:
                        tape[i][t.name] = new
                        break

    def fea(self):
        """(lines to put before the feature, the lookup to put inside it)"""
        pre, body, n_to, plan, dispatch = [], [], 0, [], []
        for step in self.steps:  # first every table, so that a cell skipped by one step is known with all the values it can hold
            tables = [(own, self._table(step, own)) for own in step.inputs]
            to = {}
            for o in dict.fromkeys(o for _, tb in tables for _, rows in tb for _, o in rows if o is not None):
                to[o] = f"{self.name}_TO{n_to}"
                n_to += 1
                pre.append(f"lookup {to[o]} useExtension {{ sub {cls(step.track.glyphs(step.inputs))} by {step.track.glyph(o)}; }} {to[o]};")
            plan.append((step, tables, to))
        for step, _, to in plan:
            step.track.add(to)
        n_d = 0
        for step, tables, to in plan:
            fallback = len(self._variants(step)) > 1
            for own, table in tables:
                lines = []
                g = step.track.glyph(own)

                def rule(combo, gone, o, lookup=None):
                    back, ahead = self._context(step, combo, gone)
                    if "[]" in back + ahead:  # a context no cell can hold
                        return None
                    if lookup is not None:
                        return f"  sub {' '.join(back)} {g}' lookup {lookup} {' '.join(ahead)};"
                    return f"  sub {' '.join(back)} {g}' lookup {to[o]} {' '.join(ahead)};" if o is not None else f"  ignore sub {' '.join(back)} {g}' {' '.join(ahead)};"

                rows0 = [r for r in table[0][1] if r[1] is not None or fallback]
                if DISPATCH and not fallback and len(step.reads) > 1 and len(rows0) > DISPATCH:
                    # Two levels: the shaper tries the rules of a class table one by one, so one table of |A| x |B| rows
                    # costs |A| x |B| tries per cell. Here the lookup in the pass sorts by the class of one read only and
                    # calls a lookup that holds the rows of that class (all reads again, so that every rule of a table
                    # puts the same class partition at each position and the table stays a class table). The read
                    # sorted on is the nearest one: the rule of the first level then needs no class at the positions of
                    # the other reads. With one variant (no read is optional) a missing read leaves the cell as it is
                    # either way: no row matches, or the called lookup finds none.
                    k0 = min(range(len(step.reads)), key=lambda k: abs(self._pos(step, step.reads[k])))
                    by = {}
                    for combo, o in rows0:
                        by.setdefault(tuple(combo[k0]), []).append((combo, o))
                    for key, rows in by.items():
                        inner = [x for x in (rule(combo, frozenset(), o) for combo, o in rows) if x]
                        if not inner:
                            continue
                        name = f"{self.name}_D{n_d}"
                        n_d += 1
                        dispatch.append(f"lookup {name} useExtension {{ lookupflag IgnoreBaseGlyphs UseMarkFilteringSet {{FILTER}};\n" + "\n".join(inner) + f"\n}} {name};")
                        self.stats["rules"] += len(inner)
                        top = rule(tuple(c if k == k0 else None for k, c in enumerate(rows[0][0])), frozenset(k for k in range(len(step.reads)) if k != k0), None, name)
                        if top:
                            lines.append(top)
                else:
                    for gone, rows in table:
                        for combo, o in rows:
                            if o is None and not fallback:
                                continue
                            x = rule(combo, gone, o)
                            if x:
                                lines.append(x)
                for at in range(0, len(lines), SUBTABLE_RULES):
                    body += (["  subtable;"] if body else []) + lines[at : at + SUBTABLE_RULES]
                    self.stats["subtables"] += 1
                self.stats["rules"] += len(lines)
        head = f"  lookup {self.name} useExtension {{ lookupflag IgnoreBaseGlyphs UseMarkFilteringSet {self.filter()};\n"
        pre += [d.replace("{FILTER}", self.filter()) for d in dispatch]
        return pre, head + "\n".join(body) + f"\n  }} {self.name};"


class Reverse(_Pass):
    def __init__(self, name, step):
        super().__init__(name, [step.track])
        self.step = step
        assert all(r.track is step.track and r.chars > 0 for r in step.reads), "a Reverse pass reads its own track in later characters"

    def run(self, tape):
        for i in reversed(range(len(tape))):
            new = self._apply(self.step, tape, i, 1)
            if new is not None:
                tape[i][self.step.track.name] = new

    def fea(self):
        step, t = self.step, self.step.track
        variants = self._variants(step)
        # one rule per context: [cells]' context by [new cells]. Contexts are grouped by what they do to every input at once.
        doms = [r.domain for r in step.reads]
        body, new = [], []
        for gone in variants:
            rows = {}
            for args in product(*[[None] if k in gone else d for k, d in enumerate(doms)]):
                rows.setdefault(tuple(step.fn(own, *args) for own in step.inputs), []).append(args)
            for outs, argss in rows.items():
                pairs = [(own, o if o is not None else own) for own, o in zip(step.inputs, outs) if o is not None or len(variants) > 1]
                if not pairs:
                    continue
                per = [list(dict.fromkeys(a[k] for a in argss)) for k in range(len(doms))]
                assert len(argss) == len(list(product(*per))), f"{self.name}: contexts with one outcome do not form a box"
                at = {self._pos(step, r): c for (k, r), c in zip(enumerate(step.reads), per) if k not in gone}
                body.append((pairs, at))
                new += [n for _, n in pairs]
        t.add(new)
        ctx = lambda at: " ".join(cls(t.glyphs(at[p])) if p in at else cls(t.glyphs()) for p in range(1, max(at, default=0) + 1))  # noqa: E731
        body = [f"    rsub {cls(t.glyphs(o for o, _ in pairs))}' {ctx(at)} by {cls(t.glyphs(n for _, n in pairs))};" for pairs, at in body]
        body = [ln for ln in body if "[]" not in ln]  # a context no cell can hold
        self.stats = {"rules": len(body), "subtables": len(body)}
        return [], f"  lookup {self.name} useExtension {{ lookupflag IgnoreBaseGlyphs UseMarkFilteringSet {self.filter()};\n" + "\n".join(body) + f"\n  }} {self.name};"


class Remap:
    def __init__(self, name, track, inputs, fn):
        self.name, self.track, self.inputs, self.fn = name, track, inputs, fn
        self.stats = {"rules": len(inputs), "subtables": 1}

    def run(self, tape):
        for cell in tape:
            if cell[self.track.name] in self.inputs:
                cell[self.track.name] = self.fn(cell[self.track.name])

    def fea(self):
        groups = _classes(self.inputs, self.fn)
        self.track.add(self.fn(g[0]) for g in groups)
        subs = " ".join(f"sub {cls(self.track.glyphs(g))} by {self.track.glyph(self.fn(g[0]))};" for g in groups)
        return [], f"  lookup {self.name} useExtension {{ lookupflag 0; {subs} }} {self.name};"


def run(passes, tape):
    """the model in Python: tape = one {track name: value} per character, rewritten in place"""
    for p in passes:
        p.run(tape)
    return tape
