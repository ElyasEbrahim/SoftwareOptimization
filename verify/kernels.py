#!/usr/bin/env python3
"""Proves, in IEEE-754 binary32 semantics, that every distance kernel in this project returns
exactly the same value on vectors whose components are integers from 0 to 255, such as SIFT.

Each lemma asserts its negation, so Z3 reporting unsat proves it. Each control asserts something
false and expects sat, which shows the checks can fail.

How the lemmas compose. A kernel's result is an evaluation tree over the 128 squared differences,
built from subtraction, multiplication, addition, and fused multiply-add, in whatever order the
compiler or a hand-written kernel chooses. K0 and K1 make every leaf exact, and K4 makes every
fused square-and-add exact. Every intermediate value is a sum of non-negative squares, so it lies
between 0 and 128 * 255^2 = 8,323,200, below 2^24. K2 says all such values are representable,
and K3 says adding two of them is exact. By induction over the tree, every kernel computes the
exact integer sum, whatever the order. K5 shows the uint8 kernel computes the same integer, and
its conversion to float is exact by K2. Partial sums are therefore exact too, and never exceed the
final sum, which is what early abandon relies on.

Usage: python3 -I kernels.py
"""
import multiprocessing
import sys
import time

from z3 import (And, BitVec, BitVecSort, BitVecVal, Float32, FPVal, If, Not, RNE, RTZ, Solver, UGE,
                ULE, ZeroExt, fpAdd, fpFMA, fpMul, fpSignedToFP, fpSub, fpToUBV, fpUnsignedToFP, sat,
                unsat)

MAX_SUM = 128 * 255 * 255
TIMEOUT_MS = 120000


def fp_unsigned(value):
    return fpUnsignedToFP(RNE(), value, Float32())


def fp_signed(value):
    return fpSignedToFP(RNE(), value, Float32())


def solve(premise, claim):
    solver = Solver()
    solver.set("timeout", TIMEOUT_MS)
    solver.add(premise, Not(claim))
    return solver.check()


def report(name, result, expected, seconds):
    ok = result == expected
    if expected == unsat:
        verdict = "PROVED" if ok else f"NOT PROVED ({result})"
    else:
        verdict = "COUNTEREXAMPLE FOUND (expected)" if ok else f"NO COUNTEREXAMPLE ({result})"
    print(f"  {name:<66} {verdict}  [{seconds:.2f}s]", flush=True)
    return ok


def timed(name, premise, claim, expected=unsat):
    start = time.time()
    result = solve(premise, claim)
    return report(name, result, expected, time.time() - start)


def fma_case(d):
    """K4 for one value of the difference d, with the accumulator symbolic."""
    s = BitVec("s", 32)
    square = d * d
    value = FPVal(d, Float32())
    claim = fpFMA(RNE(), value, value, fp_unsigned(s)) == fp_unsigned(s + square)
    return d, solve(ULE(s, MAX_SUM - square), claim) == unsat


def main():
    print(f"Kernel lemmas for 128-dimensional vectors with integer components in [0, 255]; "
          f"largest sum {MAX_SUM:,} < 2^24 = {2 ** 24:,}")
    assert MAX_SUM < 2 ** 24
    results = []
    x, y = BitVec("x", 32), BitVec("y", 32)
    s, t, u = BitVec("s", 32), BitVec("t", 32), BitVec("u", 32)
    in_range = And(ULE(x, 255), ULE(y, 255))
    difference = fpSub(RNE(), fp_unsigned(x), fp_unsigned(y))
    absolute = If(UGE(x, y), x - y, y - x)

    results.append(timed("K0 subtracting two components is exact", in_range,
                         difference == fp_signed(x - y)))
    results.append(timed("K1 squaring a difference is exact", in_range,
                         fpMul(RNE(), difference, difference) == fp_unsigned(absolute * absolute)))
    results.append(timed("K2 every partial sum up to the maximum is representable", ULE(u, MAX_SUM),
                         fpToUBV(RTZ(), fp_unsigned(u), BitVecSort(32)) == u))
    results.append(timed("K3 adding two partial sums is exact",
                         And(ULE(s, MAX_SUM), ULE(t, MAX_SUM), ULE(s + t, MAX_SUM)),
                         fpAdd(RNE(), fp_unsigned(s), fp_unsigned(t)) == fp_unsigned(s + t)))

    start = time.time()
    with multiprocessing.Pool() as pool:
        cases = pool.map(fma_case, range(-255, 256))
    failed = [d for d, ok in cases if not ok]
    results.append(report(f"K4 fused square-and-add is exact, all {len(cases)} differences",
                          unsat if not failed else sat, unsat, time.time() - start))
    if failed:
        print(f"     failed for differences {failed[:10]}")

    a, b = BitVec("a", 8), BitVec("b", 8)
    gap = If(UGE(a, b), a - b, b - a)
    wide_gap = ZeroExt(24, gap)
    signed_gap = ZeroExt(24, a) - ZeroExt(24, b)
    results.append(timed("K5 uint8 absolute difference squared equals the true square",
                         BitVecVal(1, 1) == BitVecVal(1, 1),
                         wide_gap * wide_gap == signed_gap * signed_gap))
    results.append(timed("K5 the uint8 kernel's sum converts to float exactly", ULE(u, MAX_SUM),
                         fpToUBV(RTZ(), fp_unsigned(u), BitVecSort(32)) == u))

    big = BitVec("big", 32)
    p, q, r = BitVec("p", 32), BitVec("q", 32), BitVec("r", 32)
    limit = 2 ** 25
    results.append(timed("Control: summation order matters above 2^24",
                         And(ULE(p, limit), ULE(q, limit), ULE(r, limit)),
                         fpAdd(RNE(), fpAdd(RNE(), fp_unsigned(p), fp_unsigned(q)), fp_unsigned(r))
                         == fpAdd(RNE(), fp_unsigned(p), fpAdd(RNE(), fp_unsigned(q), fp_unsigned(r))),
                         expected=sat))
    results.append(timed("Control: components up to 5000 make some squares inexact",
                         ULE(big, 5000),
                         fpToUBV(RTZ(), fpMul(RNE(), fp_unsigned(big), fp_unsigned(big)),
                                 BitVecSort(32)) == big * big, expected=sat))

    passed = all(results)
    print(f"  {'ALL KERNEL CHECKS PASSED' if passed else 'SOME KERNEL CHECKS FAILED'}"
          f" ({sum(results)} of {len(results)})")
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
