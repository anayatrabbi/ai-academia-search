#!/usr/bin/env python3
"""Estimate a German grade from a foreign one (modified Bavarian formula).

  python tools/grade.py --grade 3.45 --best 4.0 --pass 2.0

German grade = 1 + 3 * (best - yours) / (best - lowest pass). 1.0 is best, 4.0
is the lowest pass. An estimate only: each university decides which best and
pass marks it uses. No other country's conversion is offered, because no
agreed formula exists for them.
"""
import argparse
import math
import sys

from common import UserError, run


def german_grade(grade, best, lowest):
    if not all(map(math.isfinite, (grade, best, lowest))):
        raise UserError("grades must be ordinary numbers")
    if best == lowest:
        raise UserError("best mark and lowest pass mark cannot be equal")
    if not min(best, lowest) <= grade <= max(best, lowest):
        raise UserError("your grade must lie between the lowest pass mark and the best mark")
    result = 1 + 3 * (best - grade) / (best - lowest)
    return math.floor(result * 10 + 1e-9) / 10  # one decimal, cut off, as is usual


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--grade", type=float, required=True)
    parser.add_argument("--best", type=float, required=True)
    parser.add_argument("--pass", dest="lowest", type=float, required=True)
    args = parser.parse_args(argv)
    print(f"German grade (estimate): {german_grade(args.grade, args.best, args.lowest):.1f}")
    print("Estimate only. The university or uni-assist makes the official conversion.")
    return 0


if __name__ == "__main__":
    sys.exit(run(main))
