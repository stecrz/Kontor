"""Which payment stands behind which booking of an account mirror: every explanation the bank data allow -- each one a world --
and what follows from them (rules._payment_legs): the days a mirrored booking may have, whether Kontor may book it on its own,
whether it waits for a credit still on its way, and the world it books by.

A world:
- transfers: each a payment out of one area's bank account and a credit of the same amount into the other area's (the possible
  pairs: rules._payment_legs), each booking in one at most -- as many credits naming their payment's account paired as can be
  (a credit naming the payer is that payment's), then as many bookings naming the other area's account paired as can be (its
  money arrives there: what has not, comes back as a return; a booking naming no account may be a stranger's: paired or not,
  as the others leave it). A payment (or credit) naming the other area's account, or none, whose other end is not there yet,
  still within rules.MIRROR_WAIT_DAYS, may pair with one still on its way (LATER). Once that time is over, a payment naming
  the other area's account or none counts as arrived (SOMEDAY: lost money would come back as a return) -- only where no
  credit can be its: not where another choice pairs every booking it pairs, with fewer counted as arrived (a credit more than
  EARLY days before its payment counted alike: only possibly its);
- and each original (a booking of the mirror's offline side: a stake booked against a capital account) standing for one such
  transfer -- by its leg on the original's side: the opposite amount, at most rules.LEG_DAYS away -- as many as can be (every
  such transfer is a stake's), each leg one original's, then each on the transfer nearest to its own day (0 from the day of
  the payment to the credit's: booked on either is right; else the squares of the days: each in its order rather than one near
  and one far -- payments from one account arrive in their order; one still on its way: as near as it could be -- its credit
  up to WAIT days after the payment), then as few on a transfer paired by amount alone as can be (on such a one: its day or
  the original's own, either may be). Two choices alike in all of that are both worlds; between choices of transfers, those
  whose originals stand best (by amount alone or named: alike).
Its mirrored booking: on the day of the transfer's other leg (the money came in there, or left from there), an original without
one, or on one counted as arrived, on its own day. What is mirrored already (held) and the days you chose hold the worlds to
them: the best worlds that keep them.

Kontor books on its own what has the same day in every world -- or, where only which booking is which differs, the same number
of bookings in each month (two alike stakes and two credits: whichever is whose, the month sums are the same). An original
whose day is not certain waits where a leg it may stand on, or a possible other end of one, has in a world its own other end
still on its way -- for the latest of them, at most MIRROR_WAIT_DAYS after that one's day (then nothing of it is on its way). Nor
is a day certain that would be no possible day, or a question, if nothing of what is on its way came (future: the worlds as after
those days -- a credit naming an account whose payment may still come stands for that payment in every world until then). A
payment naming no account may be any credit's of the amount there that does not say it came from elsewhere (rules._payment_legs:
by amount alone). Otherwise each original whose day differs is a question to you, with all its possible days (the true one is
among them). Your answer -- the day chosen in the
approval -- holds the world booked by to it.

Exact: per group of bookings that could stand for each other (a component), every best choice of transfers is tried, and for
each the originals by a matching of least cost -- which original may take which leg, which may stay without one: the edges of
the residual graph whose reduced cost is 0 within one strongly connected component; the month sums the same in all such
matchings iff each component has a potential of month vectors for its edges. A component with too many choices of transfers or
too much work (TooMany) is judged cautiously: each original's own day and the days of every transfer it could stand for."""
from __future__ import annotations

from collections import Counter, deque
from dataclasses import dataclass, field
from datetime import date, timedelta
from heapq import heappop, heappush
from itertools import product
from typing import Dict, Hashable, List, Optional, Set, Tuple

WORLDS = 20000          # choices of transfers per component (those that differ in a day) up to which every world is looked at
STEPS = 200000          # steps of the search for those choices per component (a long chain of one amount: forced, quickly)
WORK = 4000000          # steps of the matchings of one component's worlds: above it cautiously (a few seconds at most)
CAUTIOUS_WORK = 1000000  # cautiously: steps spent on finding a choice of transfers that keeps what is mirrored and chosen
TRY = 2000              # cautiously: choices of transfers tried for one that keeps what is mirrored and chosen
LATER = date.max        # the day of the other end of a transfer still on its way (not there yet)
SOMEDAY = date(9999, 12, 30)  # ... of one whose time is over: counted as arrived on a day the bank data do not show (an
                        # original standing on it: its own day -- it takes that transfer, no other)
WAIT = 5                # as rules.MIRROR_WAIT_DAYS: the days a transfer's two ends may lie apart (still on its way: up to them)
EARLY = 2               # as rules.EARLY_DAYS: a credit booked more days than this before its payment is only possibly its money --
                        # as one counted as arrived: such a pair does not make that one impossible (no less a guess than it)
NAMED = 4               # a pair's kind: + NAMED where its credit names the payment's account, + 1 for each end naming an account
                        # of the other area (each such booking claims its other end): 0 -- by amount alone -- to NAMED + 2

Id = Hashable


@dataclass
class Result:
    days: Dict[Id, Set[date]] = field(default_factory=dict)        # original -> the days its mirrored booking may have
    ask: Dict[Id, List[date]] = field(default_factory=dict)        # original -> its days, where Kontor asks you
    wait: Dict[Id, Id] = field(default_factory=dict)               # original -> the leg whose other end may be on its way
    leg: Dict[Id, Id] = field(default_factory=dict)                # original -> the leg it stands on, in the world booked by
    pairs: List[Tuple[Id, Id]] = field(default_factory=list)       # that world's transfers (payment, credit)
    clash: Set[Id] = field(default_factory=set)                    # originals whose chosen days do not fit together
    unchecked: Set[Id] = field(default_factory=set)                # ... or may not: too many worlds to tell (cautious) -- kept
    cautious: Set[Id] = field(default_factory=set)                  # originals of a component judged cautiously (too many worlds)
    own: Dict[Id, Id] = field(default_factory=dict)                 # original -> the booking of the transfer counted as arrived
                                                                    # (SOMEDAY) it stands on: its own day
    ahead: Dict[Id, Id] = field(default_factory=dict)               # original -> the other end of the transfer counted as arrived
                                                                    # it stands on, its own leg never there: that one's day


class TooMany(Exception):
    pass


def _month(d: date) -> Tuple[int, int]:
    return d.year, d.month


@dataclass
class Group:
    """One bipartite part of a world: the originals of one side and sign, the legs they may stand on that are paired."""
    left: List[Id]
    right: List[Id]
    adj: Dict[Id, List[Id]]                 # original -> legs (all links)
    own: Dict[Id, date]                     # original -> its own day
    far: Dict[Id, date]                     # leg -> the day of its other leg (LATER: still on its way; SOMEDAY: see _on)
    allowed: Dict[Id, Set[date]]            # original -> the days it is held to (its mirrored booking, your choice)
    span: Dict[Id, Tuple[date, date]] = field(default_factory=dict)   # leg -> the days of its transfer (first, last)
    weak: Set[Id] = field(default_factory=set)      # legs paired by amount alone: an original on one may as well be on none


def _on(g: Group, o: Id, r: Id) -> date:
    """The day of an original standing on a leg: its other leg's -- on one counted as arrived, its own."""
    return g.own[o] if g.far[r] == SOMEDAY else g.far[r]


def _gap(g: Group, o: Id, r: Id) -> int:
    """How far an original is from a transfer: the square of the days from its own day to the transfer's (0 on the day of
    the payment, of the credit or one between -- booked on either is right)."""
    lo, hi = g.span.get(r, (g.own[o], g.own[o]))
    d = g.own[o]
    return 0 if lo <= d <= hi else min(abs((d - lo).days), abs((d - hi).days)) ** 2


def _min_cost(left: List[Id], right: List[Id], keep: Dict[Id, List[Id]], c: Dict[Tuple[Id, Id], int],
              work: Optional[List[int]] = None) -> Tuple[Dict[Id, Id], Dict[Id, Id]]:
    """A matching of least total cost c (of any size: an edge is worth taking only where it lowers the cost) -- successive
    shortest paths with potentials (Dijkstra over reduced costs). work: steps so far, past WORK: TooMany."""
    ml: Dict[Id, Id] = {}
    mr: Dict[Id, Id] = {}
    pot_r = {r: min((c[(o, r)] for o in left if (o, r) in c), default=0) for r in right}
    pot_l = {o: 0 for o in left}
    while True:
        # Dijkstra from all free left vertices over reduced costs: left -> right (not its own), right -> its left (back)
        dist: Dict[Tuple[str, Id], int] = {}
        prev: Dict[Tuple[str, Id], Tuple[str, Id]] = {}
        heap: List[Tuple[int, int, Tuple[str, Id]]] = []
        tie = 0
        for o in left:
            if o not in ml:
                dist[("o", o)] = 0
                heappush(heap, (0, tie, ("o", o)))
                tie += 1
        done: Set[Tuple[str, Id]] = set()
        while heap:
            d, _, v = heappop(heap)
            if v in done:
                continue
            done.add(v)
            if work is not None:
                work[0] += 1
                if work[0] > WORK:
                    raise TooMany
            if v[0] == "o":
                o = v[1]
                for r in keep[o]:
                    if ml.get(o) == r:
                        continue
                    w = ("r", r)
                    nd = d + c[(o, r)] + pot_l[o] - pot_r[r]
                    if nd < dist.get(w, nd + 1):
                        dist[w], prev[w] = nd, v
                        heappush(heap, (nd, tie, w))
                        tie += 1
            else:
                r = v[1]
                if r in mr:
                    o = mr[r]
                    w = ("o", o)
                    nd = d - c[(o, r)] + pot_r[r] - pot_l[o]
                    if nd < dist.get(w, nd + 1):
                        dist[w], prev[w] = nd, v
                        heappush(heap, (nd, tie, w))
                        tie += 1
        best, end = None, None
        for r in right:
            w = ("r", r)
            if r not in mr and w in dist:
                real = dist[w] + pot_r[r]                     # (free left vertices' potential: all equal along the way)
                if best is None or real < best:
                    best, end = real, r
        if end is None or best >= 0:
            return ml, mr
        top = max(dist.values())                 # (not reached: as far as the farthest, the reduced costs stay >= 0)
        for o in left:
            pot_l[o] += dist.get(("o", o), top)
        for r in right:
            pot_r[r] += dist.get(("r", r), top)
        w = ("r", end)
        while True:                              # along the path back: each left vertex now with the right one after it
            v = prev[w]
            ml[v[1]], mr[w[1]] = w[1], v[1]
            if v not in prev:
                break
            w = prev[v]


def _weigh(base: Dict[Tuple[Id, Id], int], must: Set[Id], n: int) -> Dict[Tuple[Id, Id], int]:
    """Costs that cover the originals held to a leg first, then as many originals as can be on legs, then the least base
    cost."""
    big1 = (max(base.values(), default=0) + 1) * (n + 1)
    big2 = big1 * (n + 2)
    return {k: v - big1 - (big2 if k[0] in must else 0) for k, v in base.items()}


def _alt(g: Group, o: Id, r: Id) -> List[date]:
    """The days of an original standing on a leg, the first the one counted by: its other leg's (_on) -- on one paired by
    amount alone also its own (either may be: then it stands on none) -- those it is held to."""
    ds = [_on(g, o, r)] + ([g.own[o]] if r in g.weak and g.own[o] != _on(g, o, r) else [])
    return [d for d in ds if o not in g.allowed or d in g.allowed[o]]


def _kept(g: Group) -> Tuple[Dict[Id, List[Id]], Set[Id]]:
    """Links to days an original is not held to dropped; the originals that must stand on a leg (their own day not allowed)."""
    keep = {o: [r for r in g.adj.get(o, ()) if _alt(g, o, r)] for o in g.left}
    return keep, {o for o in g.left if o in g.allowed and g.own[o] not in g.allowed[o]}


def cheapest(g: Group, cost) -> Dict[Id, Id]:
    """The world booked by, of one group: covering the originals held to a leg, then as many as can be, then the least cost
    (cost(original, leg) >= 0). Links to days an original is not held to dropped."""
    keep, must = _kept(g)
    c = _weigh({(o, r): cost(o, r) for o in g.left for r in keep[o]}, must, len(g.left))
    return _min_cost(g.left, g.right, keep, c)[0]


def _plus(a: Dict, lab: Tuple) -> Dict:
    out = dict(a)
    for k, v in lab:
        n = out.get(k, 0) + v
        if n:
            out[k] = n
        else:
            out.pop(k, None)
    return out


def analyse(g: Group, work: Optional[List[int]] = None):
    """The worlds of one group (its transfers fixed): None if none keeps what the originals are held to; else (days per
    original, whether the month sums are the same in all, the month sums of one, a matching of them, its worth: (-originals on a
    leg, the squares of their days apart, the originals on a leg paired by amount alone)). The worlds: of the matchings that
    keep what is held (links to other days dropped, an original whose own day is not allowed must stand on a leg), those with
    the most originals on a leg, then the least squares, then the fewest on a leg paired by amount alone -- one on such a leg
    may as well stand on none (either may be: its own day too). As a flow
    s -> original -> leg -> t (and t -> s): one of least cost found, an edge is in another such iff it is in this one or its
    reduced cost is 0 and both ends lie in one strongly connected component of the edges of reduced cost 0 (potentials by
    Bellman-Ford); the month sums are the same in all iff each such component has a potential of month vectors (an edge
    original -> leg: + the leg's other day, - the original's own day) and no such edge to a leg paired by amount alone
    has its two days in different months."""
    keep, must = _kept(g)
    n = len(g.left)
    base = {(o, r): _gap(g, o, r) for o in g.left for r in keep[o]}
    c = _weigh({k: v * (n + 1) + (k[1] in g.weak) for k, v in base.items()}, must, n)
    ml, mr = _min_cost(g.left, g.right, keep, c, work)
    if any(o not in ml for o in must):
        return None
    worth = (-len(ml), sum(base[(o, r)] for o, r in ml.items()), sum(r in g.weak for r in ml.values()))
    S, T = ("s",), ("t",)
    nodes: List[Tuple] = [S, T] + [("o", o) for o in g.left] + [("r", r) for r in g.right]
    out: Dict[Tuple, List[Tuple[Tuple, int, Tuple]]] = {v: [] for v in nodes}
    out[T].append((S, 0, ()))
    if ml:
        out[S].append((T, 0, ()))
    for o in g.left:
        v = ("o", o)
        if o in ml:
            out[v].append((S, 0, ()))
        else:
            out[S].append((v, 0, ()))
        for r in keep[o]:
            lab = ((_month(_alt(g, o, r)[0]), 1), (_month(g.own[o]), -1))
            if ml.get(o) == r:
                out[("r", r)].append((v, -c[(o, r)], tuple((k, -n) for k, n in lab)))
            else:
                out[v].append((("r", r), c[(o, r)], lab))
    for r in g.right:
        if r in mr:
            out[T].append((("r", r), 0, ()))
        else:
            out[("r", r)].append((T, 0, ()))
    # potentials: shortest distances from a root joined to every node (Bellman-Ford, by a queue) -- no cycle of negative cost
    # (the matching is of least cost); were there one, the count of a node's improvements would exceed the nodes: TooMany
    pot = {v: 0 for v in nodes}
    queue, inq, times = deque(nodes), set(nodes), Counter()
    while queue:
        u = queue.popleft()
        inq.discard(u)
        if work is not None:
            work[0] += len(out[u]) + 1
            if work[0] > WORK:
                raise TooMany
        for v, w, _ in out[u]:
            if pot[u] + w < pot[v]:
                pot[v] = pot[u] + w
                times[v] += 1
                if times[v] > len(nodes):
                    raise TooMany
                if v not in inq:
                    inq.add(v)
                    queue.append(v)
    tight = {u: [(v, lab) for v, w, lab in out[u] if w + pot[u] - pot[v] == 0] for u in nodes}
    comp = _sccs(nodes, {u: [v for v, _ in es] for u, es in tight.items()})
    inner = lambda u, v: comp[u] == comp[v]
    days: Dict[Id, Set[date]] = {}
    same = True
    for o in g.left:
        v = ("o", o)
        on = [ml[o]] if o in ml else []
        ds = set() if on else {g.own[o]}
        for x, _ in tight[v]:
            if inner(v, x):
                if x == S:
                    ds.add(g.own[o])
                else:
                    on.append(x[1])
        for r in on:
            alt = _alt(g, o, r)
            ds.update(alt)
            same = same and len({_month(d) for d in alt}) == 1
        days[o] = ds
    phi: Dict[Tuple, Dict] = {}
    for root in nodes:
        if root in phi or not same:
            continue
        phi[root] = {}
        stack = [root]
        while stack and same:
            u = stack.pop()
            for x, lab in tight[u]:
                if not inner(u, x):
                    continue
                want = _plus(phi[u], lab)
                if x not in phi:
                    phi[x] = want
                    stack.append(x)
                elif phi[x] != want:
                    same = False
                    break
    sums = Counter(_month(g.own[o]) for o in g.left if o not in ml) + Counter(_month(_alt(g, o, r)[0]) for o, r in ml.items())
    return days, same, sums, ml, worth


def _sccs(nodes: List[Id], out: Dict[Id, List[Id]]) -> Dict[Id, int]:
    """Strongly connected components (Tarjan, without recursion): node -> number of its component."""
    index: Dict[Id, int] = {}
    low: Dict[Id, int] = {}
    comp: Dict[Id, int] = {}
    stack: List[Id] = []
    on: Set[Id] = set()
    n = c = 0
    for s in nodes:
        if s in index:
            continue
        work = [(s, 0)]
        index[s] = low[s] = n
        n += 1
        stack.append(s)
        on.add(s)
        while work:
            v, i = work[-1]
            succ = out.get(v, ())
            if i < len(succ):
                work[-1] = (v, i + 1)
                w = succ[i]
                if w not in index:
                    index[w] = low[w] = n
                    n += 1
                    stack.append(w)
                    on.add(w)
                    work.append((w, 0))
                elif w in on:
                    low[v] = min(low[v], index[w])
                continue
            work.pop()
            if work:
                low[work[-1][0]] = min(low[work[-1][0]], low[v])
            if low[v] == index[v]:
                while True:
                    w = stack.pop()
                    on.discard(w)
                    comp[w] = c
                    if w == v:
                        break
                c += 1
    return comp


def _claims(kind: int) -> int:
    return kind % NAMED


def _most(pairs: List[Tuple[Id, Id, int]]) -> Tuple[int, int]:
    """The most credits naming their payment's account that can be paired -- and with as many of them, the most bookings
    naming the other area's account paired (a matching of greatest weight: each named pair worth more than all claims)."""
    credits = sorted({c for _, c, _ in pairs}, key=str)
    pays = sorted({d for d, _, _ in pairs}, key=str)
    heavy = 2 * len(credits) + 1
    keep: Dict[Id, List[Id]] = {c: [] for c in credits}
    cost: Dict[Tuple[Id, Id], int] = {}
    kinds: Dict[Tuple[Id, Id], int] = {}
    for d, c, kind in pairs:
        if kind and (c, d) not in cost:
            keep[c].append(d)
            cost[(c, d)] = -(heavy if kind >= NAMED else 0) - _claims(kind)
            kinds[(c, d)] = kind
    ml, _ = _min_cost(credits, pays, keep, cost)
    return sum(kinds[x] >= NAMED for x in ml.items()), sum(_claims(kinds[x]) for x in ml.items())


def choices(pairs: List[Tuple[Id, Id, int]], order: Dict[Id, tuple], steps: List[int]):
    """Every best choice of transfers of one group of payments and credits, one after the other: each booking in one at most,
    as many credits naming their payment's account paired as can be, then as many bookings naming the other area's account
    (each end counts; one on its way pairs with it), the others paired or not. Too long a search (STEPS): TooMany."""
    most_n, most_s = _most(pairs)
    credits = sorted({c for _, c, _ in pairs}, key=lambda c: order[c])
    adj: Dict[Id, List[Tuple[Id, int]]] = {}
    for d, c, kind in sorted(pairs, key=lambda p: (order[p[0]], order[p[1]])):
        adj.setdefault(c, []).append((d, kind))
    can_n = [0] * (len(credits) + 1)                     # credits from i on that could still be paired by name / strongly
    can_s = [0] * (len(credits) + 1)
    for i in range(len(credits) - 1, -1, -1):
        can_n[i] = can_n[i + 1] + any(k >= NAMED for _, k in adj[credits[i]])
        can_s[i] = can_s[i + 1] + max(_claims(k) for _, k in adj[credits[i]])
    chosen: List[Tuple[Id, Id]] = []
    taken: Set[Id] = set()
    # depth first without recursion: a frame per credit -- [its index, named so far, strong so far, next option (0: none, k:
    # k-th payment)], and what it has applied (undone before its next option)
    frames: List[list] = [[0, 0, 0, 0]]
    applied: List[Optional[Tuple[Id, Id]]] = [None]
    while frames:
        steps[0] += 1
        if steps[0] > STEPS:
            raise TooMany
        f = frames[-1]
        if applied[-1] is not None:
            taken.discard(applied[-1][0])
            chosen.pop()
            applied[-1] = None
        i, named, strong, k = f
        if i == len(credits):
            if named == most_n and strong == most_s:
                yield list(chosen)
            frames.pop()
            applied.pop()
            continue
        opts = adj[credits[i]]
        while k <= len(opts):
            if k == 0:
                if named + can_n[i + 1] >= most_n and strong + can_s[i + 1] >= most_s:
                    break
            else:
                d, kind = opts[k - 1]
                if d not in taken and named + (kind >= NAMED) + can_n[i + 1] >= most_n \
                        and strong + _claims(kind) + can_s[i + 1] >= most_s:
                    break
            k += 1
        if k > len(opts):
            frames.pop()
            applied.pop()
            continue
        f[3] = k + 1
        if k == 0:
            frames.append([i + 1, named, strong, 0])
        else:
            d, kind = opts[k - 1]
            chosen.append((d, credits[i]))
            taken.add(d)
            applied[-1] = (d, credits[i])
            frames.append([i + 1, named + (kind >= NAMED), strong + _claims(kind), 0])
        applied.append(None)


def _top(up: Dict, n):
    while up[n] != n:
        up[n] = up[up[n]]
        n = up[n]
    return n


def _join(up: Dict, a, b) -> None:
    up.setdefault(a, a)
    up.setdefault(b, b)
    ra, rb = _top(up, a), _top(up, b)
    if ra != rb:
        up[max(ra, rb, key=str)] = min(ra, rb, key=str)


def solve(legs: Dict[Id, Tuple[Hashable, date, tuple]], pairs: List[Tuple[Id, Id, int]],
          originals: Dict[Id, Tuple[Hashable, date, tuple]], links: Dict[Id, List[Id]], held: Dict[Id, Set[date]],
          chosen: Dict[Id, date], prefer: Set[Tuple[Id, Id]], future: Optional[Result] = None) -> Result:
    """As _solve -- and what is mirrored on its original's own day may stand there for two reasons: for no transfer known, or for
    the one whose other end came in on just that day. The nearest choice takes the first where a payment by amount alone lies
    close by, and gives that transfer to another original, whose day it calls certain. So where a mirrored booking's day is that of
    a transfer it may stand on, the worlds in which it does are looked at too: an original not mirrored yet with another day there
    waits as there, or is asked about."""
    res = _solve(legs, pairs, originals, links, held, chosen, prefer, future)
    weak = {(d, c) for d, c, kind in pairs if not kind}
    partners: Dict[Id, List[Tuple[Id, bool]]] = {}
    for d, c, _ in pairs:
        partners.setdefault(d, []).append((c, (d, c) in weak))
        partners.setdefault(c, []).append((d, (d, c) in weak))
    real = {}
    for o, days in held.items():
        if originals[o][1] in days and any(w for l in links.get(o, ()) for _, w in partners.get(l, ())):
            on = [l for l in links[o] if any(legs[p][1] in days and not w for p, w in partners.get(l, ()))]
            if on:
                real[o] = on
    if not real:
        return res
    also = _solve(legs, pairs, originals, {**links, **real}, held, chosen, prefer, future)
    ok = lambda r: sum(chosen[o] in r.days.get(o, ()) for o in chosen)
    if ok(also) > ok(res):                                   # (your answer is one of those worlds)
        res, also = also, res
    for o in originals:
        if o in held or o in chosen or also.days.get(o, set()) <= res.days.get(o, set()):
            continue
        res.days[o] = res.days.get(o, set()) | also.days[o]
        ds = res.days[o] - {LATER, SOMEDAY}
        if o in also.wait:
            res.wait.setdefault(o, also.wait[o])
        elif o not in res.wait and len({(d.year, d.month) for d in ds}) > 1:
            res.ask[o] = sorted(ds)
    return res


def _solve(legs: Dict[Id, Tuple[Hashable, date, tuple]], pairs: List[Tuple[Id, Id, int]],
           originals: Dict[Id, Tuple[Hashable, date, tuple]], links: Dict[Id, List[Id]], held: Dict[Id, Set[date]],
           chosen: Dict[Id, date], prefer: Set[Tuple[Id, Id]], future: Optional[Result] = None) -> Result:
    """legs: bank booking -> (the group of originals it may stand for: side and sign, its day -- LATER: one still on its way --,
    its place in a fixed order); pairs: the possible transfers (payment, credit, kind: NAMED, claims); originals: booking ->
    (its group, its day, its place); links: original -> the legs it may stand on; held: original -> the days of its mirrored
    bookings; chosen: original -> the day you chose in the approval; prefer: the best transfers (rules._transfer_pairs: most
    pairs, credits naming their payment, older payments first, closest days) -- the world booked by keeps them where it can;
    future: the result once nothing of what is on its way comes (solved as after WAIT days) -- what is booked on its own now
    only where that is a world then too, and no question then: else it is not certain yet (it waits).
    A transfer with one still on its way is never in `pairs` or `leg` of the result."""
    res = Result()
    up: Dict = {}
    for d, c, _ in pairs:
        _join(up, ("l", d), ("l", c))
    paired = {x for d, c, _ in pairs for x in (d, c)}
    links = {o: sorted({l for l in links.get(o, ()) if l in paired}, key=lambda l: legs[l][2]) for o in originals}
    for o, ls in links.items():
        for l in ls:
            _join(up, ("o", o), ("l", l))
    comps: Dict = {}
    for o in sorted(originals, key=lambda o: originals[o][2]):
        if links[o]:
            comps.setdefault(_top(up, ("o", o)), ([], []))[0].append(o)
    for d, c, kind in pairs:
        k = _top(up, ("l", d))
        if k in comps:
            comps[k][1].append((d, c, kind))
    rank_o = {o: i + 1 for i, o in enumerate(sorted(originals, key=lambda o: originals[o][2]))}
    rank_l = {l: i + 1 for i, l in enumerate(sorted(legs, key=lambda l: legs[l][2]))}
    most_t = len(rank_o) * len(rank_l) + 1
    for o in originals:
        if not links[o]:
            res.days[o] = {originals[o][1]}
    for os_, ps in comps.values():
        _component(res, legs, ps, originals, os_, links, held, chosen, prefer, rank_o, rank_l, most_t, future)
    res.pairs.extend((d, c) for d, c, _ in pairs if (d, c) in prefer and _top(up, ("l", d)) not in comps)   # (no original near)
    return res


def _component(res: Result, legs, ps, originals, os_, links, held, chosen, prefer, rank_o, rank_l, most_t,
               future: Optional[Result] = None) -> None:
    own = {o: originals[o][1] for o in os_}
    partners: Dict[Id, List[Id]] = {}
    for d, c, _ in ps:
        partners.setdefault(d, []).append(c)
        partners.setdefault(c, []).append(d)
    # held to days no world can give (a mirrored booking you moved): stands on nothing, takes no leg (its note: plan_mirror)
    maybe = {o: {own[o] if legs[p][1] == SOMEDAY else LATER if legs[l][1] == LATER else legs[p][1]
                 for l in links[o] for p in partners.get(l, ())} | {own[o]} for o in os_}      # (as _groups gives them)
    lost = {o for o in os_ if o in held and not (held[o] & maybe[o])}
    os_ = [o for o in os_ if o not in lost]
    for o in lost:
        res.days[o] = set(held[o])
    hold = {o: set(held[o]) for o in os_ if o in held}
    payers = {d for d, _, _ in ps}
    weak = {(d, c) for d, c, kind in ps if not kind}
    # what may decide which transfer an original stands for: the legs it may stand on and their possible other ends -- where
    # one of them may still have its other end on its way (come: in a world, a transfer still to come), it waits for the
    # latest of them (no longer than MIRROR_WAIT_DAYS after that one's day: then nothing of it is on its way any more)
    def touch(o: Id) -> Set[Id]:
        return set(links[o]) | {p for l in links[o] for p in partners.get(l, ())}

    def waits_for(o: Id, come: Set[Id]) -> Optional[Id]:
        near_ = [x for x in touch(o) & come if legs[x][1] not in (LATER, SOMEDAY)]
        return max(near_, key=lambda x: legs[x][2]) if near_ else None
    # the transfers: each group of payments and credits that could pair, every best choice -- one of each per world
    up: Dict = {}
    for d, c, _ in ps:
        _join(up, d, c)
    lcs: Dict = {}
    for p in ps:
        lcs.setdefault(_top(up, p[0]), []).append(p)
    linkable = {l for o in os_ for l in links[o]}
    keys = sorted(lcs, key=lambda k: min(legs[x][2] for p in lcs[k] for x in p[:2]))
    inside = {k: sorted({x for p in lcs[k] for x in p[:2]} & linkable, key=lambda l: legs[l][2]) for k in keys}
    work = [0]
    try:
        steps = [0]
        each: List[List[List[Tuple[Id, Id]]]] = []
        coming: List[List[frozenset]] = []       # per choice of each: in one like it, the bookings of transfers still to come
        for k in keys:
            got: Dict[tuple, List[Tuple[Id, Id]]] = {}
            coming_: Dict[tuple, frozenset] = {}
            best = {(d, c) for d, c, _ in lcs[k] if (d, c) in prefer}
            named = {(d, c) for d, c, kind in lcs[k] if kind >= NAMED}

            def worth(m):
                return (sorted(p for p in m if not _later(legs, p)) != sorted(best), _somedays(legs, m),
                        sum(map(lambda p: _later(legs, p), m)), -len(m), -len(set(m) & named),
                        sum(min((legs[c][1] - legs[d][1]).days ** 2, 10 ** 6) for d, c in m), sorted(legs[x][2] for p in m for x in p))
            some = any(SOMEDAY in (legs[d][1], legs[c][1]) or _early(legs, (d, c)) for d, c, _ in lcs[k])
            for m in choices(lcs[k], {x: legs[x][2] for p in lcs[k] for x in p[:2]}, steps):
                part = {x: y for d, c in m for x, y in ((d, c), (c, d))}
                label = tuple((legs[part[l]][1], (l, part[l]) in weak or (part[l], l) in weak) if l in part else None
                              for l in inside[k])
                key = (label, _arrived(legs, m), _real(legs, m) if some else None)
                coming_[key] = coming_.get(key, frozenset()) | _coming(legs, m)
                if key not in got or worth(m) < worth(got[key]):
                    got[key] = m
                    if len(got) > WORLDS:
                        raise TooMany
            # counted as arrived only where no credit can be its: not where another choice pairs every booking it pairs, with
            # fewer counted as arrived (a credit there in its stead) -- leaving one unpaired is no such choice, nor one whose
            # credit came more than EARLY days before its payment (counted alike: only possibly its)
            sr = {key[1:] for key in got}
            keep = {(n, r) for n, r in sr if not any(n2 < n and r2 >= r for n2, r2 in sr)}
            by_label: Dict[tuple, List[Tuple[Id, Id]]] = {}
            later_: Dict[tuple, frozenset] = {}      # label -> the bookings of its choices' transfers still to come
            for key, m in got.items():
                if key[1:] in keep:
                    later_[key[0]] = later_.get(key[0], frozenset()) | coming_[key]
                    if key[0] not in by_label or worth(m) < worth(by_label[key[0]]):
                        by_label[key[0]] = m
            labels = sorted(by_label, key=lambda lb: worth(by_label[lb]))
            each.append([by_label[lb] for lb in labels])
            coming.append([later_[lb] for lb in labels])
        total = 1
        for e in each:
            total *= len(e)
        if total > WORLDS:
            raise TooMany

        def worlds(fixed: Dict[Id, Set[date]]):
            """The best worlds that keep `fixed`: of all choices of transfers, those whose originals stand on legs best."""
            out = []
            for idx in product(*[range(len(e)) for e in each]):
                m = [p for e, i in zip(each, idx) for p in e[i]]
                part = {x: y for d, c in m for x, y in ((d, c), (c, d))}
                gs = _groups(legs, originals, os_, links, part, fixed, payers, weak)
                got = [analyse(g, work) for g in gs.values()]
                if all(x is not None for x in got):
                    worth_ = tuple(sum(x[4][i] for x in got) for i in range(2))   # (by amount alone or named: alike)
                    out.append((worth_, sum(idx), idx, m, part, gs, got))
            top = min((w[0] for w in out), default=None)
            return [w for w in out if w[0] == top]
        found = worlds(hold)
        if not found and hold:
            hold = {}                                # (what is mirrored cannot all be: judged as if nothing were -- notes there)
            found = worlds(hold)
        days: Dict[Id, Set[date]] = {o: set() for o in os_}
        same = True
        sums0 = None
        for w in found:
            sums = {}
            for gk, (ds, sm, su, _, _) in zip(w[5], w[6]):
                for o, d in ds.items():
                    days[o] |= d
                same = same and sm
                sums[gk] = su
            if sums0 is None:
                sums0 = sums
            same = same and sums == sums0
        mine = {o: {chosen[o]} for o in os_ if o in chosen and o not in held and chosen[o] in days[o] - {LATER}}
        fit = worlds({**hold, **mine}) if mine else []
    except TooMany:
        _cautious(res, legs, [lcs[k] for k in keys], originals, os_, links, hold, chosen, prefer, maybe, rank_o, rank_l,
                  most_t, waits_for, payers, weak)
        return
    res.days.update(days)
    come = set().union(*(coming[k][i] for w in found for k, i in enumerate(w[2])))      # (in a world: still to come)
    guessed = {o for w in found for o in os_ if days[o] == {own[o]} and any(l in w[4] and legs[w[4][l]][1] == SOMEDAY for l in links[o])}
    _decide(res, os_, held, chosen, days, not same, waits_for, come, future, guessed)
    # the world booked by: your choices where they fit together (else as if you had chosen nothing -- a note), then the best
    # transfers, then the originals each on the nearest leg
    use = found
    if mine:
        if fit:
            use = fit
        else:
            res.clash |= set(mine)
    best_c = sorted(p[:2] for p in ps if p[:2] in prefer)
    _, _, _, m, part, gs, _ = min(use, key=lambda w: (sorted(p for p in w[3] if not _later(legs, p)) != best_c, w[1], w[2]))
    _book(res, legs, originals, gs, m, rank_o, rank_l, most_t)


def _somedays(legs, m) -> int:
    return sum(SOMEDAY in (legs[d][1], legs[c][1]) for d, c in m)


def _early(legs, p) -> bool:
    """A pair of bank bookings whose credit came more than EARLY days before its payment."""
    d, c = legs[p[0]][1], legs[p[1]][1]
    return d not in (LATER, SOMEDAY) and c not in (LATER, SOMEDAY) and (d - c).days > EARLY


def _arrived(legs, m) -> int:
    """How many of a choice's transfers are counted as arrived, or paired with a credit only possibly theirs (EARLY)."""
    return sum(SOMEDAY in (legs[p[0]][1], legs[p[1]][1]) or _early(legs, p) for p in m)


def _real(legs, m) -> frozenset:
    """The bank bookings a choice pairs (not the ends on their way or counted as arrived)."""
    return frozenset(x for p in m for x in p if legs[x][1] not in (LATER, SOMEDAY))


def _coming(legs, m) -> frozenset:
    """The bank bookings of a choice's transfers whose other end is still on its way."""
    return frozenset(x for p in m if LATER in (legs[p[0]][1], legs[p[1]][1]) for x in p[:2] if legs[x][1] != LATER)


def _later(legs, p) -> bool:
    """A transfer with one end not there (still on its way, or counted as arrived)."""
    return bool({LATER, SOMEDAY} & {legs[p[0]][1], legs[p[1]][1]})


def _decide(res: Result, os_, held, chosen, days, open_question: bool, waits_for, come: Set[Id],
            future: Optional[Result] = None, guessed: Set[Id] = frozenset()) -> None:
    """Asked: an original not mirrored yet with more than one possible day, where the month sums are not the same in all worlds.
    Where something near it may still be on its way (waits_for: a leg it may stand on, or that leg's other end, of a transfer
    whose other end is still to come in a world -- come; LATER among its days), an original whose day is not certain waits
    for it -- what comes may decide which world it is (a credit naming its payer leaves fewer), so one booked now on a day of
    the same month might no longer fit; not one whose day you chose (of the days offered). Nor is a day certain that might not
    be if nothing of what is on its way came (future: other days then, or a question then): a credit
    naming an account whose payment may still come stands for that payment in every world now -- if it never comes, the
    credit may be another one's (the bank named the main account), and the day of what is booked on that one's transfer
    another. Nor one that would then have another day besides, where it stands on its own day for a payment counted as arrived
    (guessed; a day two bookings of the bank give is one): booked now, it fits no world once that payment has its credit -- of two
    stakes of one amount both stood in September, the money of one came in October (55427312)."""
    for o in os_:
        if o in held:
            continue
        ds = days[o] - {LATER}
        unsure = LATER in days[o] or len(days[o]) > 1 or (future is not None and o in future.days and (
            o in future.ask or not days[o] <= future.days[o] or (o in guessed and days[o] != future.days[o])))
        leg = waits_for(o, come) if unsure and not (o in chosen and chosen[o] in ds) else None
        if leg is not None:
            res.wait[o] = leg
        elif open_question and len(ds) > 1:
            res.ask[o] = sorted(ds)


def _groups(legs, originals, os_, links, part, fixed, payers, weak) -> Dict[Hashable, Group]:
    gs: Dict[Hashable, Group] = {}
    for o in os_:
        gk = originals[o][0]
        g = gs.get(gk)
        if g is None:
            g = gs[gk] = Group([], [], {}, {}, {}, {}, {}, set())
        g.left.append(o)
        g.own[o] = originals[o][1]
        g.adj[o] = [l for l in links[o] if l in part]
        if o in fixed:
            g.allowed[o] = fixed[o]
        for l in g.adj[o]:
            if l not in g.far:
                d, f = legs[l][1], legs[part[l]][1]
                if not {LATER, SOMEDAY} & {d, f}:
                    g.far[l], g.span[l] = f, (min(d, f), max(d, f))
                else:                                # (one end still on its way: the credit after its payment, within WAIT)
                    real, x = (f, part[l]) if d in (LATER, SOMEDAY) else (d, l)
                    g.far[l] = LATER if d == LATER else f   # (its own leg still to come: waits; never come: the other end's
                                                            # day; the other end still to come, LATER; never come, SOMEDAY)
                    g.span[l] = (real, real + timedelta(days=WAIT)) if x in payers else (real - timedelta(days=WAIT), real)
                g.right.append(l)
                if (l, part[l]) in weak or (part[l], l) in weak:
                    g.weak.add(l)
    for g in gs.values():
        g.right.sort(key=lambda l: legs[l][2])
    return gs


def _book(res: Result, legs, originals, gs: Dict[Hashable, Group], m, rank_o, rank_l, most_t) -> None:
    res.pairs.extend(p for p in m if not _later(legs, p))
    for g in gs.values():
        tie = (len(g.left) + 1) * most_t

        def cost(o, l, g=g, tie=tie):
            return (_gap(g, o, l) * (len(g.left) + 1) + (l in g.weak)) * tie + most_t - rank_o[o] * rank_l[l]
        for o, l in cheapest(g, cost).items():
            if legs[l][1] == SOMEDAY:
                res.ahead[o] = next(x for p in m if l in p for x in p if x != l)
            elif g.far[l] == SOMEDAY:
                res.own[o] = l
            elif g.far[l] != LATER and not (o in g.allowed and g.far[l] not in g.allowed[o]):
                res.leg[o] = l                   # (on one paired by amount alone, held to its own day: on none)


def _cautious(res: Result, legs, lcs, originals, os_, links, hold, chosen, prefer, maybe, rank_o, rank_l, most_t, waits_for,
              payers, weak) -> None:
    """Too many worlds to look at each: each original's own day and the days of every transfer it could stand for -- asked
    where there is more than one (in one month too: booked on its own, its day would hold another booking to its month);
    where one may still be on its way, waiting for it. Booked by: the best transfers -- or, where they cannot keep what is
    mirrored and chosen, the first of the choices tried (TRY, CAUTIOUS_WORK) that can; none of them: your choices hold all
    the same (each is one of its days; the few worlds tried cannot tell whether they fit together -- not said to clash on that
    alone, which could leave you nothing to book), unless they plainly cannot all be (_can_be): then they clash (a note)."""
    for o in os_:
        res.days[o] = set(maybe[o])
        res.cautious.add(o)
    _decide(res, os_, hold, chosen, maybe, True, waits_for, set().union(*(_coming(legs, ps) for ps in lcs)))
    fixed = dict(hold)
    fixed.update({o: {chosen[o]} for o in os_ if o not in hold and o not in res.wait and o in chosen
                  and chosen[o] in maybe[o] - {LATER}})
    best = [(d, c) for ps in lcs for d, c, _ in ps if (d, c) in prefer]
    work = [WORK - CAUTIOUS_WORK]

    def fits(m) -> bool:
        part = {x: y for d, c in m for x, y in ((d, c), (c, d))}
        return all(analyse(g, work) is not None for g in _groups(legs, originals, os_, links, part, fixed, payers, weak).values())
    m, ok = best, True
    try:
        if fixed and not fits(best):
            ok = False
            each = []
            for ps in lcs:
                got: List[List[Tuple[Id, Id]]] = []
                try:
                    for x in choices(ps, {y: legs[y][2] for p in ps for y in p[:2]}, [STEPS - TRY * 10]):
                        got.append(x)
                        if len(got) >= TRY:
                            break
                except TooMany:
                    pass
                each.append(got or [[]])
            for n, pick in enumerate(product(*each)):
                if n >= TRY:
                    break
                x = [p for e in pick for p in e]
                if fits(x):
                    m, ok = x, True
                    break
    except TooMany:
        pass
    clash = False
    if not ok:                                   # none of the worlds tried keeps your choices: one built from them -- a
        got = _can_be(legs, lcs, originals, links, fixed)        # transfer of its own for each booking off its own day
        if got is None:
            clash = True                         # (plainly cannot all be: said, as with every world seen)
        else:
            used = {y for p in got for y in p}
            x = got + [p for p in best if p[0] not in used and p[1] not in used]
            work[0] = max(work[0], CAUTIOUS_WORK)
            try:                                 # (a best choice, as every world: as many pairs by name and claim as can be)
                if all(_is_best(ps, x) for ps in lcs) and fits(x):
                    m, ok = x, True
            except TooMany:
                pass
    part = {x: y for d, c in m for x, y in ((d, c), (c, d))}
    _book(res, legs, originals, _groups(legs, originals, os_, links, part, fixed, payers, weak), m, rank_o, rank_l, most_t)
    mine = {o for o in os_ if o in fixed and o not in hold}
    if clash:
        res.clash |= mine
    elif not ok:                                 # else they hold, not checked (each one of its days): said so (a note)
        res.unchecked |= mine


def _is_best(ps, m) -> bool:
    """A choice of transfers is one of the best of this group (choices): as many pairs by name, then by claim, as can be."""
    kind = {p[:2]: p[2] for p in ps}
    got = [kind[p] for p in m if p in kind]
    return (sum(k >= NAMED for k in got), sum(_claims(k) for k in got)) == _most(ps)


def _can_be(legs, lcs, originals, links, fixed) -> Optional[List[Tuple[Id, Id]]]:
    """Where the worlds tried keep none of your choices: each booking held to a day other than its own needs a transfer of its
    own whose other end (on the mirror's side) is on that day -- never two on one end (a matching). None: they cannot all be;
    else the transfers found (each on a leg of its booking not taken by another: as far as there is one)."""
    partners: Dict[Id, Set[Id]] = {}
    pair: Dict[Tuple[Id, Id], Tuple[Id, Id]] = {}
    for ps in lcs:
        for d, c, _ in ps:
            partners.setdefault(d, set()).add(c)
            partners.setdefault(c, set()).add(d)
            pair[(d, c)] = pair[(c, d)] = (d, c)
    need = {o: next(iter(ds)) for o, ds in fixed.items() if len(ds) == 1 and next(iter(ds)) != originals[o][1]}
    ends = {o: sorted({x for l in links[o] for x in partners.get(l, ()) if legs[x][1] == day}, key=lambda x: legs[x][2])
            for o, day in need.items()}
    owner: Dict[Id, Id] = {}

    def take(o, tried: Set[Id]) -> bool:
        for x in ends[o]:
            if x not in tried:
                tried.add(x)
                if x not in owner or take(owner[x], tried):
                    owner[x] = o
                    return True
        return False
    if not all(take(o, set()) for o in sorted(need, key=lambda o: originals[o][2])):
        return None
    out, taken = [], set(owner)
    for x, o in sorted(owner.items(), key=lambda e: originals[e[1]][2]):
        l = next((l for l in links[o] if (l, x) in pair and l not in taken), None)
        if l is not None:
            taken.add(l)
            out.append(pair[(l, x)])
    return out
