"""Compare checked Makoto transcript operations with iroha_plonk from a warm Cargo build."""

import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent


def build_oracle(artifact, destination, source=HERE / "reference.rs"):
    deps = artifact.parent
    fingerprints = deps.parent / ".fingerprint"
    build = artifact.stem.removeprefix("lib")
    metadata = json.loads((fingerprints / build / "lib-iroha_plonk.json").read_bytes())
    command = ["rustc", "--edition=2024", "-L", f"dependency={deps}", "--extern",
               f"iroha_plonk={artifact}"]
    for _, name, _, stamp in metadata["deps"]:
        if name not in ("ff", "iroha_pasta"):
            continue
        selected = next(path for path in fingerprints.glob(f"*/lib-{name}")
                        if path.read_text().strip() == stamp.to_bytes(8, "little").hex()
                        and (deps / f"lib{path.parent.name}.rlib").is_file())
        command.extend(["--extern", f"{name}={deps / ('lib' + selected.parent.name + '.rlib')}"])
    subprocess.run([*command, source, "-o", destination], check=True)


def vectors():
    primes = (2**254 + 45560315531419706090280762371685220353,
              2**254 + 45560315531506369815346746415080538113)
    edges = [0, 1, 5, 2**64, 2**128-1, 2**128, (1 << 256)-1]
    edges.extend(v+k for v in primes for k in (-1, 0, 1))
    for lane in (0, 1):
        def record(op, data, vk=b""):
            return bytes((lane, op)) + len(vk).to_bytes(2, "little") + data + vk

        for length in (0, 1, 31, 32, 95, 96, 97, 127, 128, 129, 255, 256, 4095, 4096, 4097):
            vk = hashlib.shake_256(b"PIPA-R key" + length.to_bytes(2, "little")).digest(length)
            for digest in (bytes(32), hashlib.sha256(vk).digest()):
                yield record(0, digest, vk)
        words = [x.to_bytes(32, "little") for x in edges]
        words += [hashlib.sha256(b"PIPA-R scalar" + bytes([i])).digest() for i in range(30)]
        for word in words:
            for op in range(1, 7 if lane == 0 else 6):
                yield record(op, word)


def evaluate(command, records):
    proc = subprocess.run(command, input=b"".join(records), stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, check=False)
    if proc.returncode:
        raise RuntimeError(proc.stderr.decode(errors="replace")[-1800:])
    results = proc.stdout.splitlines()
    if len(results) != len(records):
        raise ValueError(f"{len(results)} results for {len(records)} requests")
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--kamotsu", type=Path, required=True)
    parser.add_argument("--plonk-rlib", type=Path, required=True)
    args = parser.parse_args()
    compiler = args.kamotsu.resolve(strict=True)
    cases = list(vectors())
    with tempfile.TemporaryDirectory() as d:
        rust = Path(d) / "reference"
        build_oracle(args.plonk_rlib.resolve(strict=True), rust)
        expected = evaluate([rust], cases)
        subprocess.run([compiler, "--package", HERE, "build"], check=True)
        native = evaluate([HERE / "target/debug/transcript_vectors"], cases)
        assert native == expected
        print(f"Checked native matched {len(cases)} Rust PIPA-R operations.", flush=True)
        start = 0
        while start < len(cases):
            end = start + 1
            while end < min(start+20, len(cases)) and sum(map(len,cases[start:end+1])) < 1100:
                end += 1
            actual = evaluate([compiler, "--package", HERE, "run"], cases[start:end])
            assert actual == expected[start:end], f"mismatch at batch {start}"
            start = end
        print(f"Interpreter matched {len(cases)} Rust PIPA-R operations.")


if __name__ == "__main__":
    main()
