"""Render the common stock plan emitted by the Rust protocol owner."""
import argparse
import ast
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def render(text):
    slots, positions, sets = [], [], []
    rotations = []
    for line in text.splitlines():
        tag, rest = line.split(" ", 1)
        if tag == "slot":
            kind, column, group, points = rest.split(" ", 3)
            slots.append((int(kind), int(column), int(group), ast.literal_eval(points)))
        elif tag == "set":
            sets.append(ast.literal_eval(rest))
        elif tag == "first":
            positions.append(tuple(map(int, rest.split())))
        elif tag == "rotations":
            rotations = ast.literal_eval(rest)
        else:
            raise ValueError("unexpected stock query plan entry: " + tag)
    assert rotations == [0, 1, -1, -6]
    assert len(slots) == 47 and len(positions) == 60 and len(sets) == 5
    # Rust read_proof evaluation order, mapped into pipa_values workspace words.
    ordered = [*range(15), 46, 47, 49, 50, 52, 53, 51, 48, 55, 57, 59, 58, 56,
               *range(15, 37), *range(38, 46), 61, 60]
    values = [255] * (len(slots) * 3)
    for word, (slot, position) in zip(ordered, positions, strict=True):
        assert values[slot * 3 + position] == 255
        values[slot * 3 + position] = word
    for i, (_, _, group, points) in enumerate(slots):
        assert sets[group] == points
        assert all(values[i * 3 + j] < 62 for j in range(len(points)))
    def field(name, data):
        return f"const {name}: [u8; {len(data)}] = [{', '.join(str(x) for x in data)}];"
    return "\n".join([field("SLOT_KIND", [s[0] for s in slots]), field("SLOT_INDEX", [s[1] for s in slots]),
        field("SLOT_SET", [s[2] for s in slots]), field("SLOT_VALUES", values),
        field("SET_SIZE", [len(v) for v in sets]),
        field("SET_POINT", [i for group in sets for i in group + [255] * (3 - len(group))])])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="directory containing transfer/full/change.plan")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    plans = [(args.directory / f"{name}.plan").read_text() for name in ("transfer","full","change")]
    assert len(set(plans)) == 1, "the deployed profiles need distinct plans"
    expected = render(plans[0])
    if args.check:
        pattern = r"const (\w+): \[u8; \d+\] = \[(.*?)\];"
        def tables(text):
            return {tag: bytes(map(int, re.findall(r"\d+", words)))
                    for tag, words in re.findall(pattern, text, flags=re.S)}
        actual = (ROOT / "src/pipa_multiopen.mkt").read_text()
        if tables(expected) != tables(actual):
            raise SystemExit("compiled Makoto query tables differ from the stock Rust plan")
    else:
        print(expected)
