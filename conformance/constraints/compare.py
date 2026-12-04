"""Compare the quotient scalar with actual stock confidential-proof verification."""
import argparse
import os
from pathlib import Path
import struct
import subprocess
import tempfile

from capture import build as build_observer

HERE = Path(__file__).resolve().parent
PROFILES = ("transfer", "full", "change", "authorization", "usage")
QUOTIENT_WORD = (61, 61, 61, 55, 54)
DESCRIPTOR_LENGTH = (19742, 19742, 19742, 6912, 5126)
PUBLIC_CAPACITY = (288, 288, 288, 800, 672)
# A changed canonical proof evaluation from each family. Offsets count full
# proof words, including the 23 point commitments before the first evaluation.
CHANGES = (
    ((23, "advice"), (69, "permutation-product")),
    ((38, "fixed"), (71, "permutation-link")),
    ((61, "sigma"), (77, "lookup-product"), (80, "lookup-previous")),
    ((38, "fixed"), (73, "last-permutation-link")),
    ((46, "sigma"), (73, "final-permutation-product")),
)


def show(word):
    return b"".join(str(x).encode() + b"," for x in word)


def call(binary, stock, name, proof, inputs_path, prefix=None):
    env = os.environ.copy()
    if prefix:
        env["PUBLIC_IPA_CAPTURE"] = str(prefix)
    return subprocess.check_output([binary, stock, name, proof, inputs_path], env=env).strip()


def packet(kind, desc, evaluations, inputs, used=None):
    assert len(desc) == DESCRIPTOR_LENGTH[kind] and len(evaluations) == 2176
    # Leave the output slot empty to verify that Makoto computes its own scalar.
    return (struct.pack("<BH", kind, len(inputs) if used is None else used) +
            desc + replace(evaluations, 6 + QUOTIENT_WORD[kind], bytes(32)) +
            inputs.ljust(PUBLIC_CAPACITY[kind], b"\0"))


def replace(data, word, value):
    offset = 32 * word
    return data[:offset] + value + data[offset + 32:]


def records(stock, refs, work, profiles):
    for i, name in enumerate(PROFILES):
        if name not in profiles:
            continue
        proof = (stock / f"{name}.proof").read_bytes()
        desc = (stock / f"{name}.descriptor").read_bytes()
        inputs = (stock / f"{name}.inputs").read_bytes()
        trials = [(name, proof, inputs, b"1")]
        for pos, label in CHANGES[i]:
            offset = 32 * pos
            # Word 0 and 1 are canonical and one always differs from the source.
            v = int(proof[offset:offset + 32] == bytes(32)).to_bytes(32, "little")
            trials.append((f"{name}-{label}", replace(proof, pos, v), inputs, b"0"))
        if i >= 3:
            changed = replace(inputs, 0, int(inputs[:32] == bytes(32)).to_bytes(32, "little"))
            trials.append((f"{name}-changed-public", proof, changed, b"0"))
        for label, candidate, column, verdict in trials:
            path = work / f"{label}.proof"
            prefix = work / label
            path.write_bytes(candidate)
            inputs_path = work / f"{label}.inputs"
            inputs_path.write_bytes(column)
            for binary in ("stock", "capture"):
                got = call(refs / binary, stock, name, path, inputs_path, prefix if binary == "capture" else None)
                if got != verdict:
                    raise AssertionError(f"unexpected Rust verdict for {binary}/{label}: {got!r}")
            trace = prefix.with_suffix(".evaluations").read_bytes()
            assert len(prefix.with_suffix(".opening").read_bytes()) == 96
            offset = (6 + QUOTIENT_WORD[i]) * 32
            expected = trace[offset:offset+32]
            yield label, packet(i, desc, trace, column), show(expected)
            if i == 0 and label == name:
                zero, one, invalid = bytes(32), bytes([1]) + bytes(31), bytes([255]) * 32
                for word, value, tag in ((4, zero, "zero-x"), (5, one, "subgroup-xn"),
                                          (5, zero, "inconsistent-xn"), (6, invalid, "bad-advice"),
                                          (6+38, invalid, "bad-sigma"), (6+55, invalid, "bad-lookup")):
                    yield tag, packet(i, desc, replace(trace, word, value), inputs), b"x"
                yield "bad-public-field", packet(i, desc, trace, replace(inputs, 0, invalid)), b"x"
                yield "short-public-column", packet(i, desc, trace, inputs, len(inputs)-32), b"x"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stock", type=Path, required=True, help="public conformance/vk/material.rs outputs")
    parser.add_argument("--kamotsu", type=Path, required=True)
    parser.add_argument("--iroha", type=Path, help="Rust source matching the --plonk-rlib build")
    parser.add_argument("--plonk-rlib", type=Path)
    parser.add_argument("--capture-build", type=Path, help="use an existing capture.py build")
    parser.add_argument("--profiles", nargs="+", choices=PROFILES, default=PROFILES)
    parser.add_argument("--backend", choices=["native", "interpreter", "both"], default="both")
    parser.add_argument("--interpreter", type=Path, help="extended-budget runner from conformance/ipa")
    args = parser.parse_args()
    compiler = args.kamotsu.resolve(strict=True)
    with tempfile.TemporaryDirectory() as temp:
        work = Path(temp)
        refs = args.capture_build
        if refs is None:
            if not (args.iroha and args.plonk_rlib):
                parser.error("provide --iroha and --plonk-rlib or --capture-build")
            refs = work / "build"
            refs.mkdir()
            build_observer(args.iroha.resolve(), args.plonk_rlib.resolve(), refs)
        cases = list(records(args.stock, refs, work, args.profiles))
        for mode in ("native", "interpreter"):
            if args.backend not in (mode, "both"):
                continue
            if mode == "native":
                subprocess.run([compiler, "--package", HERE, "build"], check=True)
                command = [HERE / "target/debug/constraint_vectors"]
            elif args.interpreter:
                command = [args.interpreter.resolve(strict=True), HERE]
            else:
                command = [compiler, "--package", HERE, "run"]
            for label, request, expected in cases:
                actual = subprocess.check_output(command, input=request)
                if actual != expected:
                    raise AssertionError(f"{mode}/{label}: Rust {expected!r}, Makoto {actual!r}")
                print(f"{mode} {label}: matched", flush=True)
            print(f"{mode} matched {len(cases)} quotient and refusal cases.", flush=True)


if __name__ == "__main__":
    main()
