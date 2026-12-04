"""Render the exact stock query plans emitted by the Rust protocol owner."""
import argparse
import ast
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
NAMES = ("transfer","full","change","authorization","usage")
TABLES = ("SLOT_KIND","SLOT_INDEX","SLOT_SET","SLOT_VALUES","SET_SIZE","SET_POINT")


def plan(text, confidential):
    slots, queries, sets = [], [], []
    for line in text.splitlines():
        tag, rest = line.split(" ", 1)
        if tag == "slot":
            kind, column, group, points = rest.split(" ", 3)
            slots.append((int(kind), int(column), int(group), ast.literal_eval(points)))
        elif tag == "set":
            sets.append(ast.literal_eval(rest))
        elif tag == "first":
            queries.append(tuple(map(int, rest.split())))
        elif tag == "rotations":
            rotations = ast.literal_eval(rest)
        else:
            raise ValueError("unexpected stock query plan entry: " + tag)
    standard = [0,1,-1,-6]
    assert rotations == (standard if confidential else [0,1,-6])
    # The evaluation buffer stores three words per permutation set. The final last
    # rotation is absent from the transcript and the buffer's corresponding word is unused.
    fixed = sum(kind == 1 for kind, _, _, _ in slots)
    sigma = sum(kind == 6 for kind, _, _, _ in slots)
    perms = sum(kind == 2 for kind, _, _, _ in slots)
    lookups = sum(kind == 3 for kind, _, _, _ in slots)
    fixed_at, sigma_at = 15, 16 + fixed
    perm_at = sigma_at + sigma
    lookup_at = perm_at + 3 * perms
    random_at = lookup_at + 5 * lookups
    # See Rust verifier::read_proof for the evaluation order that corresponds to queries().
    ordered = list(range(15))
    for i in range(perms):
        ordered += [perm_at+3*i, perm_at+3*i+1]
    ordered += [perm_at+3*i+2 for i in reversed(range(perms-1))]
    for i in range(lookups):
        ordered += [lookup_at+5*i+j for j in (0,2,4,3,1)]
    ordered += list(range(fixed_at,fixed_at+fixed))
    ordered += list(range(sigma_at,sigma_at+sigma))
    ordered += [random_at+1,random_at]
    values = [255] * (len(slots) * 3)
    for word, (slot, position) in zip(ordered, queries, strict=True):
        assert values[slot * 3 + position] == 255
        values[slot * 3 + position] = word
    for i, (_, _, group, points) in enumerate(slots):
        assert sets[group] == points and len(points) <= 3
        assert all(values[i * 3 + j] <= random_at+1 for j in range(len(points)))
    points = [i for group in sets for i in
              [standard.index(rotations[j]) for j in group] + [255] * (3-len(group))]
    return [[s[0] for s in slots],[s[1] for s in slots],[s[2] for s in slots],
            values,[len(v) for v in sets],points]


def render(source):
    plans = [(source / f"{name}.plan").read_text() for name in NAMES]
    assert plans[0] == plans[1] == plans[2]
    parts = [plan(plans[0],True),plan(plans[3],False),plan(plans[4],False)]
    assert [(len(p[0]),len(p[4])) for p in parts] == [(47,5),(39,3),(38,3)]
    rows = [[x for p in parts for x in p[i]] for i in range(len(TABLES))]
    return "\n".join(f"const {name}: [u8; {len(row)}] = [{', '.join(map(str,row))}];"
                     for name,row in zip(TABLES,rows,strict=True))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="directory with plans for all five stock descriptors")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    expected = render(args.directory)
    if args.check:
        pattern = r"const (\w+): \[u8; \d+\] = \[(.*?)\];"
        def tables(text):
            return {tag: bytes(map(int, re.findall(r"\d+", words)))
                    for tag, words in re.findall(pattern, text, flags=re.S)}
        actual = (ROOT / "src/pipa_multiopen.mkt").read_text()
        if tables(expected) != tables(actual):
            raise SystemExit("compiled Makoto query tables differ from the stock Rust plans")
    else:
        print(expected)
