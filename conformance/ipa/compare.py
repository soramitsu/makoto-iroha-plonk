"""Compare the terminal BasePoseidon opening on both Pasta curves with production Rust."""
import argparse
import json
import re
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
import struct
import subprocess
import tempfile

from build_oracle import build_oracle

HERE = Path(__file__).resolve().parent


@dataclass(frozen=True)
class Case:
    name: str
    packet: bytes
    answer: bytes


def as_record(curve, operation, k, suffix, payload, size=0):
    return bytes([curve, operation, k, suffix]) + size.to_bytes(2, "little") + payload


def pin_mutations(params):
    # Serialized k, first G, unused higher G, G_lagrange, W and U respectively.
    for label, offset in [("degree", 0), ("g0", 4), ("unused-g", 64 + 4), ("lagrange", 2052),
                          ("w", 4100), ("u", 4132)]:
        changed = bytearray(params)
        changed[offset] ^= 1
        yield label, bytes(changed)


def cases(directory):
    params = [(directory / f"{name}.params").read_bytes() for name in ("pallas", "vesta")]
    for line in (directory / "manifest.tsv").read_text().splitlines():
        name, verdict = line.split("\t")
        original = (directory / name).read_bytes()
        curve, k, suffix, size, generators = struct.unpack_from("<BBBHH", original)
        commitment, x, value = (original[i:i + 32] for i in (7, 39, 71))
        proof = original[7 + (5 + generators) * 32:]
        assert len(proof) == size
        assert len(params[curve]) == 4164

        def opening(blob):
            return as_record(curve, 0, k, suffix, x + commitment + value + blob + proof, size)

        yield Case(name, opening(params[curve]), verdict.encode())
        if "-k0-bare." in name:
            for suffix_name, wrong in pin_mutations(params[curve]):
                yield Case(f"{name}-changed-params-{suffix_name}", opening(wrong), b"0")
            yield Case(f"{name}-other-curve-params", opening(params[1 - curve]), b"0")
    for line in (directory / "fold.tsv").read_text().splitlines():
        curve, k, x, challenges, evaluation, coefficients = line.split("\t")
        want = bytes.fromhex(evaluation + coefficients)
        reply = b"".join(str(b).encode() + b"," for b in want)
        yield Case(f"fold-{curve}-k{k}",
                   as_record(int(curve), 1, int(k), 0, bytes.fromhex(x + challenges)), reply)


def compare(command, case):
    proc = subprocess.run(command, input=case.packet, capture_output=True)
    if proc.returncode or proc.stdout.rstrip(b"\r\n") != case.answer:
        raise RuntimeError(f"{case.name}: exit {proc.returncode}, expected {case.answer[:48]!r}, "
                           f"received {proc.stdout[:48]!r}; {proc.stderr[-1100:].decode(errors='replace')}")
    return case.name


def run(corpus, command, workers):
    with ThreadPoolExecutor(max_workers=workers) as pool:
        for name in pool.map(lambda case: compare(command, case), corpus):
            print(f"  passed {name}", flush=True)


def build_interpreter(checkout, work):
    build = subprocess.run(
        ["cargo", "build", "--release", "--locked", "-p", "kamotsu", "--lib",
         "--message-format=json"], cwd=checkout, stdout=subprocess.PIPE, check=True)
    crates = {}
    for line in build.stdout.splitlines():
        event = json.loads(line)
        if event["reason"] == "compiler-artifact" and event["target"]["name"] in ("kamotsu", "makoto_interp"):
            for f in event["filenames"]:
                if f.endswith(".rlib"):
                    crates[event["target"]["name"]] = Path(f)
    if set(crates) != {"kamotsu", "makoto_interp"}:
        raise RuntimeError("missing compiler or interpreter library")
    dst = work / "ipa-interpreter"
    cmd = ["rustc", "--edition=2024", "-C", "opt-level=2", "-L",
           "dependency=" + str(crates["kamotsu"].parent)]
    for k, path in crates.items():
        cmd += ["--extern", f"{k}={path}"]
    subprocess.run([*cmd, HERE / "interpreter.rs", "-o", dst], cwd=checkout, check=True)
    return dst

def check_pins(directory):
    literal = (HERE.parents[1] / "src/ipa_opening.mkt").read_text()
    tables = {name.lower(): bytes(int(x) for x in re.findall(r"\d+", values))
              for name, values in re.findall(r"const ([A-Z]+)_PINS: \[u8; 352\] = \[(.*?)\];", literal, re.S)}
    rows = tuple((directory / "pins.tsv").read_text().splitlines())
    assert len(rows) == 22 and set(tables) == {"pallas", "vesta"}
    for row in rows:
        name, k, digest = row.split("\t")
        start = 32 * (int(k) - 6)
        assert tables[name][start:start + 32].hex() == digest, (name, k)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--kamotsu", required=True, type=Path)
    parser.add_argument("--plonk-rlib", type=Path, help="production iroha_plonk Cargo artifact")
    parser.add_argument("--fixtures", type=Path, help="reuse output from reference.rs")
    parser.add_argument("--package", type=Path, default=HERE)
    parser.add_argument("--backend", choices=["native", "interpreter", "both"], default="both")
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument("--interpreter", type=Path, help="reference runner with a full-opening step allowance")
    parser.add_argument("--makoto", type=Path, help="compiler checkout for the reference interpreter")
    args = parser.parse_args()
    if args.workers < 1 or not (args.fixtures or args.plonk_rlib):
        parser.error("provide a positive worker count and either --plonk-rlib or --fixtures")
    with tempfile.TemporaryDirectory(prefix="makoto-ipa-") as tmp:
        if args.fixtures:
            directory = args.fixtures.resolve(strict=True)
        else:
            oracle = build_oracle(args.plonk_rlib, Path(tmp) / "oracle")
            directory = Path(tmp) / "corpus"
            subprocess.run([oracle, directory], check=True)
        check_pins(directory)
        vectors = list(cases(directory))
        package = args.package.resolve(strict=True)
        if args.backend in ("native", "both"):
            subprocess.run([args.kamotsu, "--package", package, "build"], check=True)
            run(vectors, [package / "target/debug/ipa_vectors"], args.workers)
            print(f"Checked native matched {len(vectors)} IPA cases.", flush=True)
        if args.backend in ("interpreter", "both"):
            if not args.interpreter and not args.makoto:
                parser.error("provide --makoto or --interpreter for complete proof arithmetic")
            vm = (args.interpreter.resolve(strict=True) if args.interpreter else
                  build_interpreter(args.makoto.resolve(strict=True), Path(tmp)))
            run(vectors, [vm, package], args.workers)
            print(f"Interpreter matched {len(vectors)} IPA cases.", flush=True)


if __name__ == "__main__":
    main()
