#!/usr/bin/env python3
"""Proves that every change this project makes to hnswlib's search loop leaves every search
decision unchanged, and so returns the same top-10 results.

Each proof is an inductive step: if the original and the changed loop are related before an
iteration, they are related after it. With the relation holding at the start, induction over
iterations gives the same final state, for neighbor lists of any length. Z3 checks every step
for all inputs. Each lemma asserts its negation and expects unsat, and its hypotheses are also
checked to be satisfiable, so no lemma holds vacuously. Each control is a deliberately broken
variant that must produce a counterexample (sat), which shows the proofs have teeth.

All formulas are quantifier-free, which keeps every check decidable. A property "for all x" is
proved for an arbitrary fresh constant, which is equivalent, and assumed only at the instances
the step needs.

Model. Distances are reals and only compared, so the proofs hold for any distance values. The
two priority queues are an abstract sort with push, pop, size, top_key, and top_node. Two
properties of hnswlib's std::priority_queue are assumed, both standard:
  - Max-heap semantics, used only by the early-abandon proof: push adds one element, pop removes
    one, the top key after a push is the larger of the old top and the new key, and popping never
    raises the top key.
  - Payload parametricity, used only by the relabeling proof: the queue orders elements by their
    key alone (CompareByFirst never reads the node id), so renaming every node id commutes with
    every operation.

Usage: python3 -I search.py
"""
import sys
import time

from z3 import (And, Array, Bool, BoolSort, Const, Consts, DeclareSort, Function, If, Implies, Int,
                IntSort, Not, Or, Real, RealSort, Reals, Select, Solver, Store, sat, unsat)

Node = DeclareSort("Node")
Queue = DeclareSort("Queue")
Rest = DeclareSort("Rest")  # all loop state except the visited set

push = Function("push", Queue, RealSort(), Node, Queue)
pop = Function("pop", Queue, Queue)
size = Function("size", Queue, IntSort())
top_key = Function("top_key", Queue, RealSort())
top_node = Function("top_node", Queue, Node)

TIMEOUT_MS = 120000
RESULTS = []


def solve(formulas):
    solver = Solver()
    solver.set("timeout", TIMEOUT_MS)
    solver.add(*formulas)
    return solver.check()


def check(name, hypotheses, goal, expect_unsat=True):
    start = time.time()
    result = solve(hypotheses + [Not(goal)])
    seconds = time.time() - start
    if expect_unsat:
        consistent = solve(hypotheses) == sat
        ok = result == unsat and consistent
        if result != unsat:
            verdict = f"NOT PROVED ({result})"
        elif not consistent:
            verdict = "VACUOUS (hypotheses unsatisfiable)"
        else:
            verdict = "PROVED"
    else:
        ok = result == sat
        verdict = "COUNTEREXAMPLE FOUND (expected)" if ok else f"NO COUNTEREXAMPLE ({result})"
    print(f"  {name:<70} {verdict}  [{seconds:.2f}s]", flush=True)
    RESULTS.append(ok)


def stock_body(T, C, L, ef, v, d):
    """hnswlib's per-neighbor body in the bare-bones search, after the visited check."""
    pushed = push(T, d, v)
    trimmed = If(size(pushed) > ef, pop(pushed), pushed)
    accept = Or(size(T) < ef, L > d)
    return (If(accept, trimmed, T), If(accept, push(C, -d, v), C),
            If(accept, top_key(trimmed), L), pushed)


def heap_axioms(T, pushed, d):
    return [size(pushed) == size(T) + 1,
            size(pop(pushed)) == size(pushed) - 1,
            Implies(size(T) >= 1, top_key(pushed) == If(top_key(T) >= d, top_key(T), d)),
            Implies(size(pushed) >= 2, top_key(pop(pushed)) <= top_key(pushed))]


def filter_first():
    """PILOT_PREFETCH 2: mark visited neighbors first, then run the body over the pending list.

    The body never reads or writes the visited set, and the filter never reads the body's state,
    so the body is left abstract and the proof holds for any body.
    """
    body = Function("body", Rest, Node, Rest)
    after = Function("after_pending", IntSort(), Rest)  # state after the body ran on k entries
    V = Array("V", Node, BoolSort())
    P = Array("P", IntSort(), Node)
    R = Const("R", Rest)
    c, k = Int("c"), Int("k")
    v = Const("v", Node)
    fresh = Not(Select(V, v))

    V_stock = If(fresh, Store(V, v, True), V)
    R_stock = If(fresh, body(R, v), R)
    V_filter = If(fresh, Store(V, v, True), V)
    P_next = If(fresh, Store(P, c, v), P)
    c_next = If(fresh, c + 1, c)

    check("S1 filter-first loop tracks the stock loop, one neighbor per step",
          [c >= 0, R == after(c), after(c + 1) == body(after(c), Select(P_next, c))],
          And(V_stock == V_filter, R_stock == after(c_next)))
    check("S1 pending entries below the count are never overwritten",
          [c >= 0, k >= 0, k < c], Select(P_next, k) == Select(P, k))


def branchless():
    """PILOT_BRANCHLESS: write the visited mark and the pending slot unconditionally."""
    V = Array("V", Node, BoolSort())
    P, Q = Array("P", IntSort(), Node), Array("Q", IntSort(), Node)
    c, k = Int("c"), Int("k")  # k is an arbitrary slot
    v = Const("v", Node)
    fresh = Not(Select(V, v))
    prefix_at_k = Implies(And(k >= 0, k < c), Select(P, k) == Select(Q, k))

    V_branchy = If(fresh, Store(V, v, True), V)
    P_branchy = If(fresh, Store(P, c, v), P)
    c_branchy = If(fresh, c + 1, c)
    V_branchless = Store(V, v, True)
    c_branchless = c + If(fresh, 1, 0)

    def related(P_new):
        return And(V_branchy == V_branchless, c_branchy == c_branchless,
                   Implies(And(k >= 0, k < c_branchy), Select(P_branchy, k) == Select(P_new, k)))

    check("S2 branchless filter tracks the branchy filter, one neighbor per step",
          [c >= 0, prefix_at_k], related(Store(Q, c, v)))
    check("Control: branchless filter that counts before writing",
          [c >= 0, prefix_at_k], related(Store(Q, c_branchless, v)), expect_unsat=False)


def batched():
    """PILOT_BATCH: compute every pending distance before any heap update."""
    body = Function("body_with_distance", Rest, Node, RealSort(), Rest)
    dist = Function("dist", Node, RealSort())
    P, D = Array("P", IntSort(), Node), Array("D", IntSort(), RealSort())
    R = Const("R", Rest)
    i, j = Int("i"), Int("j")  # j is an arbitrary slot

    check("S3 precomputing a distance keeps D[j] = dist(P[j]) for every filled slot",
          [i >= 0, Implies(And(j >= 0, j < i), Select(D, j) == dist(Select(P, j)))],
          Implies(And(j >= 0, j < i + 1),
                  Select(Store(D, i, dist(Select(P, i))), j) == dist(Select(P, j))))
    check("S3 the batched body sees the same distance as the unbatched body",
          [i >= 0, Select(D, i) == dist(Select(P, i))],
          body(R, Select(P, i), Select(D, i)) == body(R, Select(P, i), dist(Select(P, i))))


def early_abandon(name, bound_slack=0, require_full=True, expect_unsat=True):
    """PILOT_EARLY_ABANDON: a candidate may return a partial sum once it reaches the bound.

    The batch records the bound L0 and whether the result set was full when the batch started.
    Abandoning is allowed only while full, and the returned partial sum p satisfies
    L0 <= p <= d, where d is the full distance. Partial sums never exceed the full sum because
    every term is a non-negative square and, on this data, every partial sum is exact
    (verify/kernels.py).
    """
    T, C = Consts("T C", Queue)
    L, L0, d, p = Reals("L L0 d p")
    ef = Int("ef")
    v = Const("v", Node)
    full_at_start, abandoned = Bool("full_at_start"), Bool("abandoned")

    allowed = And(full_at_start, abandoned) if require_full else abandoned
    returned = If(allowed, p, d)
    T1, C1, L1, pushed1 = stock_body(T, C, L, ef, v, d)
    T2, C2, L2, pushed2 = stock_body(T, C, L, ef, v, returned)

    hypotheses = [ef >= 1, size(T) >= 0, size(T) <= ef, Implies(size(T) >= 1, L == top_key(T)),
                  Implies(full_at_start, And(size(T) == ef, L <= L0)),
                  Implies(allowed, And(L0 - bound_slack <= p, p <= d))]
    hypotheses += heap_axioms(T, pushed1, d) + heap_axioms(T, pushed2, returned)
    goal = And(T1 == T2, C1 == C2, L1 == L2, size(T1) <= ef,
               Implies(size(T1) >= 1, L1 == top_key(T1)),
               Implies(full_at_start, And(size(T1) == ef, L1 <= L0)))
    check(name, hypotheses, goal, expect_unsat=expect_unsat)


def relabeling():
    """Graph reordering renames every node id through a bijection pi, with inverse sigma, and
    keeps each neighbor list in its original order. The relation between the two searches: the
    relabeled queues are the images of the original queues under img, the relabeled visited set
    satisfies V2[y] = V[sigma(y)] for every y, and the bounds are equal."""
    img = Function("img", Queue, Queue)
    pi, sigma = Function("pi", Node, Node), Function("sigma", Node, Node)
    dist, dist2 = Function("dist", Node, RealSort()), Function("dist2", Node, RealSort())
    label, label2 = Function("label", Node, IntSort()), Function("label2", Node, IntSort())

    V, V2 = Array("V", Node, BoolSort()), Array("V2", Node, BoolSort())
    T, C = Consts("T C", Queue)
    L = Real("L")
    ef = Int("ef")
    v, y = Consts("v y", Node)  # y is an arbitrary node for the visited-set relation

    def step(V, T, C, L, v, d):
        fresh = Not(Select(V, v))
        V_next = If(fresh, Store(V, v, True), V)
        T_body, C_body, L_body, pushed = stock_body(T, C, L, ef, v, d)
        return (V_next, If(fresh, T_body, T), If(fresh, C_body, C), If(fresh, L_body, L), pushed)

    d = dist(v)
    V1, T1, C1, L1, pushed1 = step(V, T, C, L, v, d)
    V2n, T2, C2, L2, _ = step(V2, img(T), img(C), L, pi(v), dist2(pi(v)))
    hypotheses = [
        # pi is a bijection with inverse sigma, at the instances the step uses
        sigma(pi(v)) == v, pi(sigma(y)) == y,
        # the visited-set relation before the step, at the instances the step uses
        Select(V2, pi(v)) == Select(V, sigma(pi(v))), Select(V2, y) == Select(V, sigma(y)),
        # distances move with their nodes
        dist2(pi(v)) == d,
        # payload parametricity of the queue, at the operations the step performs
        img(push(T, d, v)) == push(img(T), d, pi(v)),
        img(push(C, -d, v)) == push(img(C), -d, pi(v)),
        img(pop(pushed1)) == pop(img(pushed1)),
        size(img(T)) == size(T), size(img(pushed1)) == size(pushed1),
        top_key(img(pushed1)) == top_key(pushed1),
        top_key(img(pop(pushed1))) == top_key(pop(pushed1)),
    ]
    check("S5 relabeled search tracks the original, one neighbor per step", hypotheses,
          And(Select(V2n, y) == Select(V1, sigma(y)), T2 == img(T1), C2 == img(C1), L2 == L1))

    check("S5 next node to expand, stop decision, and pop commute with relabeling",
          [top_node(img(C)) == pi(top_node(C)), top_key(img(C)) == top_key(C),
           img(pop(C)) == pop(img(C))],
          And(top_node(img(C)) == pi(top_node(C)),
              (-top_key(img(C)) > L) == (-top_key(C) > L), pop(img(C)) == img(pop(C))))

    current, candidate = Consts("current candidate", Node)
    current_dist = Real("current_dist")
    moved = dist(candidate) < current_dist
    moved2 = dist2(pi(candidate)) < current_dist
    check("S5 upper-layer greedy step picks the relabeled node",
          [dist2(pi(candidate)) == dist(candidate)],
          And(moved2 == moved,
              If(moved2, pi(candidate), pi(current)) == pi(If(moved, candidate, current)),
              If(moved2, dist2(pi(candidate)), current_dist)
              == If(moved, dist(candidate), current_dist)))

    check("S5 each extracted result has the same distance and label",
          [top_node(img(T)) == pi(top_node(T)), top_key(img(T)) == top_key(T),
           label2(pi(top_node(T))) == label(top_node(T)), img(pop(T)) == pop(img(T))],
          And(top_key(img(T)) == top_key(T), label2(top_node(img(T))) == label(top_node(T)),
              pop(img(T)) == img(pop(T))))

    # Control: visit two neighbors in swapped order, as sorting lists by new id would.
    u, w = Consts("u w", Node)
    du, dw = dist(u), dist(w)
    T_u, C_u, L_u, _ = stock_body(T, C, L, ef, u, du)
    T_uw, C_uw, L_uw, _ = stock_body(T_u, C_u, L_u, ef, w, dw)
    T_w, C_w, L_w, _ = stock_body(img(T), img(C), L, ef, pi(w), dist2(pi(w)))
    T_wu, C_wu, L_wu, _ = stock_body(T_w, C_w, L_w, ef, pi(u), dist2(pi(u)))
    check("Control: relabeling that reorders a neighbor list",
          [sigma(pi(u)) == u, sigma(pi(w)) == w, dist2(pi(u)) == du, dist2(pi(w)) == dw, u != w],
          And(T_wu == img(T_uw), C_wu == img(C_uw), L_wu == L_uw), expect_unsat=False)


def main():
    print("Search-loop lemmas (inductive steps, any list length, any distance values)")
    filter_first()
    branchless()
    batched()
    early_abandon("S4 early abandon makes the same decision as the full distance")
    early_abandon("Control: early abandon even when the result set is not full",
                  require_full=False, expect_unsat=False)
    early_abandon("Control: early abandon against a bound below the starting bound",
                  bound_slack=1, expect_unsat=False)
    relabeling()
    passed = all(RESULTS)
    print(f"  {'ALL SEARCH CHECKS PASSED' if passed else 'SOME SEARCH CHECKS FAILED'}"
          f" ({sum(RESULTS)} of {len(RESULTS)})")
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
