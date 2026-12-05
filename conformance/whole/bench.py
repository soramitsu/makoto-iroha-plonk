"""Time identical complete degree-13 proofs in alternating checked Makoto and release Rust processes."""
import argparse
from hashlib import sha256
import os
from pathlib import Path
import resource
import statistics
import struct
import subprocess
import time


def packets(stock):
    params = (stock / "vesta-k13.params").read_bytes()
    for i, relation in enumerate(("transfer", "full", "change")):
        parts = [(stock / f"{relation}.{ext}").read_bytes()
                 for ext in ("descriptor", "vk", "inputs", "proof")]
        header = struct.pack("<B4H", i, *(len(part) for part in parts))
        yield relation, header + b"".join(parts) + params


def children_cpu():
    usage = resource.getrusage(resource.RUSAGE_CHILDREN)
    return usage.ru_utime + usage.ru_stime


def benchmark(stock, native, rust, samples):
    workers = {"Makoto": [native], "Rust": [rust, stock]}
    digests = {name: sha256(command[0].read_bytes()).hexdigest()
               for name, command in workers.items()}
    inputs = list(packets(stock))
    times = {name: [] for name in workers}
    print("SHA-256", digests, "initial load", os.getloadavg(), flush=True)
    print("sample,relation,implementation,cpu_s,elapsed_s", flush=True)
    for i in range(samples):
        relation, packet = inputs[i % len(inputs)]
        for name, command in workers.items():
            if sha256(command[0].read_bytes()).hexdigest() != digests[name]:
                raise ValueError(f"{name} executable changed during sampling")
            start = time.monotonic()
            cpu = children_cpu()
            result = subprocess.run(command, input=packet, capture_output=True,
                                    check=True, env={**os.environ, "PATH": ""})
            elapsed = time.monotonic() - start
            consumed = children_cpu() - cpu
            if result.stdout.strip() != b"verified":
                raise ValueError(f"{name} rejected {relation}: {result.stdout!r}")
            times[name].append((consumed, elapsed))
            print(f"{i},{relation},{name},{consumed:.6f},{elapsed:.6f}", flush=True)
    for name, rows in times.items():
        cpu, elapsed = map(statistics.median, zip(*rows))
        print(f"{name} medians across {len(rows)} proofs: {cpu:.6f} s CPU, {elapsed:.6f} s elapsed")
    print("final load", os.getloadavg())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stock", type=Path, required=True)
    parser.add_argument("--native", type=Path, required=True)
    parser.add_argument("--rust", type=Path, required=True)
    parser.add_argument("--samples", type=int, default=30)
    args = parser.parse_args()
    if args.samples < 30 or args.samples % 3:
        parser.error("use at least 30 samples, equally divided across the three relations")
    benchmark(args.stock.resolve(), args.native.resolve(), args.rust.resolve(), args.samples)
