"""Build the public-material exporters against a matching production Iroha Cargo artifact."""
import argparse
import json
from pathlib import Path
import subprocess

HERE = Path(__file__).resolve().parent


def build(core_rlib, source, output, names):
    core = core_rlib.resolve(strict=True)
    deps = core.parent
    fingerprints = deps.parent / ".fingerprint"
    identity = core.stem.removeprefix("lib")
    graph = json.loads((fingerprints / identity / "lib-iroha_core_zk.json").read_bytes())
    stamps = {name: stamp for _, name, _, stamp in graph["deps"]}
    args = ["rustc", "--edition=2024", "-L", f"dependency={deps}", "--extern", f"iroha_core_zk={core}"]
    for name in names:
        stamp = stamps[name].to_bytes(8, "little").hex()
        for marker in fingerprints.glob(f"*/lib-{name}"):
            linked = deps / f"lib{marker.parent.name}.rlib"
            if marker.read_text().strip() == stamp and linked.is_file():
                args.extend(["--extern", f"{name}={linked}"])
                break
        else:
            raise FileNotFoundError(f"missing {name} matching fingerprint {stamp}")
    subprocess.run([*args, source, "-o", output], check=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("core_rlib", type=Path)
    parser.add_argument("program", choices=["material", "proofs", "params", "kaigi"])
    parser.add_argument("output", type=Path)
    a = parser.parse_args()
    extra = {"material": ["norito"], "params": ["iroha_plonk","iroha_pasta"],
             "kaigi": ["kaigi_zk", "iroha_data_model", "norito"],
             "proofs": ["iroha_crypto","iroha_data_model","norito","zeroize"]}
    build(a.core_rlib, HERE / f"{a.program}.rs", a.output, extra[a.program])
