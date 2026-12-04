"""Compare Direct instance columns and descriptor type checks with the Rust verifier."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import importlib.util
from pathlib import Path
import struct
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("transcript_vectors", HERE.parent / "compare.py")
helpers = importlib.util.module_from_spec(spec)
spec.loader.exec_module(helpers)

FP = 2**254 + 45560315531419706090280762371685220353
FQ = 2**254 + 45560315531506369815346746415080538113


def word(x):
    return x.to_bytes(32, "little")


def vectors():
    for curve, modulus in enumerate((FQ, FP)):
        def check(code, value):
            name = f"curve {curve} type {code} value {value}"
            return name, bytes([curve, 0]) + struct.pack("<Q", code) + word(value)

        def column(op, values, used=None, storage=0):
            raw = b"".join(word(v) for v in values)
            size = len(raw) if used is None else used
            assert len(raw) <= (512, 17, 0)[storage]
            return struct.pack("<BBBHH", curve, op, storage, size, len(raw)) + raw

        def admit(tag, values, rows, used=None, storage=0):
            name = f"curve {curve} admit {tag}, {len(values)} words, {rows} rows, size {used}"
            return name, column(2, values, used, storage) + struct.pack("<QI", tag, rows)

        def evaluate(k, rotation, x, xn, values, used=None, storage=0):
            name = f"curve {curve} evaluate k={k} r={rotation} x={x} xn={xn} len={len(values)} size={used}"
            fields = struct.pack("<Ii", k, rotation) + word(x) + word(xn)
            return name, column(1, values, used, storage) + fields

        for bits in range(254):
            # Every valid Bits tag on both sides of its integer boundary.
            for value in (2**bits - 1, 2**bits):
                yield check(2 + bits, value)
        for value in (0, 1, FP - 1, FP, FP + 1, FQ - 1, FQ, FQ + 1, 2**256 - 1):
            for code in (0, 1, 2, 3, 255, 256, 2**64 - 1):
                yield check(code, value)

        for code in (0, 1, 2, 3, 255, 256, 2**64 - 1):
            yield admit(code, [], 0, storage=2)
            yield admit(code, [0, 1], 2)
            yield admit(code, [0, FP], 2)
            yield admit(code, [0, modulus], 2)
            yield admit(code, [0, modulus], 1, used=32)
        for rows in (0, 1, 3, 2**32 - 1):
            yield admit(0, [5, 6], rows)
        for used, storage in ((1, 0), (31, 0), (513, 0), (32, 1), (32, 2)):
            yield admit(0, [], 1, used, storage)

        rotations = (-(2**31), -65, -1, 0, 1, 65, 2**31 - 1)
        for k in (0, 1, 3, 6, 16, 28, 31, 32):
            n = 2**k
            x = modulus - 11
            xn = pow(x, n, modulus)
            values = [modulus - 1, 5, 0, 2**128 + 1, 7]
            for rotation in rotations:
                yield evaluate(k, rotation, x, xn, values)
            yield evaluate(k, -1, x, 1, values)
            yield evaluate(k, 1, x, 123, values)
            yield evaluate(k, 1, 0, 0, values)
            yield evaluate(k, -(2**31), x, xn, [], storage=2)
            omega = pow(5, (modulus - 1) // n, modulus)
            # The exact Rust denominator test only sees occupied rows, including zero rows.
            for rotation in (0, 1, -1):
                hit = pow(omega, -rotation % n, modulus)
                miss = pow(omega, (1 - rotation) % n, modulus)
                yield evaluate(k, rotation, hit, 1, [0])
                yield evaluate(k, rotation, hit, 117, [0])
                yield evaluate(k, rotation, miss, 1, [7])
                yield evaluate(k, rotation, miss, 117, [7])
        for k in (33, 63, 64, 2**32 - 1):
            yield evaluate(k, 0, 7, 23, [], storage=2)
            yield evaluate(k, -1, 7, 23, [9])
        for length in (0, 1, 2, 7, 9, 16):
            values = list(range(1, length + 1))
            yield evaluate(1, 2**31 - 1, 8, 64, values)
        # Noncanonical words at each occupied position; untouched extra capacity
        # may contain a noncanonical word.
        for values in ([modulus], [0, modulus], [modulus - 1, 2**256 - 1], [modulus, 0]):
            yield evaluate(6, -1, 6, 19, values)
        yield evaluate(6, 0, 6, 19, [3, modulus], 32)
        for used, storage in ((1, 0), (31, 0), (33, 0), (513, 0), (32, 1), (32, 2)):
            yield evaluate(6, 0, 6, 19, [], used, storage)


def batches(records, evaluation_limit):
    # Bound reference interpreter work per stream, including expensive inversions.
    chunk = []
    evaluations = 0
    for record in records:
        if len(chunk) == 100 or evaluations == evaluation_limit:
            yield chunk
            chunk = []
            evaluations = 0
        chunk.append(record)
        evaluations += int(record[1][1] == 1)
    if chunk:
        yield chunk


def run(command, packet):
    result = subprocess.run(command, input=packet, capture_output=True, check=False)
    if result.returncode:
        raise RuntimeError(f"{command[0]} exited {result.returncode}: "
                           f"{result.stderr[-1000:].decode(errors='replace')}")
    return result.stdout.splitlines()


def compare(command, records, golden):
    got = run(command, b"".join(packet for _, packet in records))
    if got != golden:
        for (name, _), actual, expected in zip(records, got, golden):
            if actual != expected:
                raise ValueError(f"{name}: expected {expected!r}, received {actual!r}")
        raise ValueError(f"expected {len(golden)} rows, received {len(got)}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--kamotsu", type=Path, required=True)
    parser.add_argument("--plonk-rlib", type=Path, required=True)
    parser.add_argument("--interpreter", type=Path, help="reference runner with a raised step allowance")
    parser.add_argument("--backend", choices=("both", "native", "interpreter"), default="both")
    parser.add_argument("--workers", type=int, default=2)
    args = parser.parse_args()
    if args.workers < 1:
        parser.error("worker count must be positive")
    compiler = args.kamotsu.resolve(strict=True)
    records = list(vectors())
    groups = list(batches(records, 40 if args.interpreter else 6))
    with tempfile.TemporaryDirectory(prefix="instance-vectors-") as temp:
        oracle = Path(temp) / "reference"
        helpers.build_oracle(args.plonk_rlib.resolve(strict=True), oracle, HERE / "reference.rs")
        golden = [run([oracle], b"".join(p for _, p in batch)) for batch in groups]
        assert all(len(want) == len(batch) for want, batch in zip(golden, groups, strict=True))
        commands = []
        if args.backend in ("both", "native"):
            subprocess.run([compiler, "--package", HERE, "build"], check=True)
            commands.append(("Checked native", [HERE / "target/debug/instance_vectors"]))
        if args.backend in ("both", "interpreter"):
            runner = ([args.interpreter.resolve(strict=True), HERE] if args.interpreter
                      else [compiler, "--package", HERE, "run"])
            commands.append(("Interpreter", runner))
        for label, command in commands:
            with ThreadPoolExecutor(max_workers=args.workers) as pool:
                for _ in pool.map(lambda group: compare(command, *group), zip(groups, golden, strict=True)):
                    pass
            print(f"{label} matched Rust on {len(records)} Direct instance cases.", flush=True)


if __name__ == "__main__":
    main()
