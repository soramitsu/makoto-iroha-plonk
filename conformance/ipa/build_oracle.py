"""Build the IPA oracle with the exact Rust dependencies of a warm iroha_plonk rlib."""

import json
from pathlib import Path
import subprocess


def _dependency_artifact(fingerprints, deps, name, stamp):
    expected = stamp.to_bytes(8, "little").hex()
    for fingerprint in sorted(fingerprints.glob(f"*/lib-{name}")):
        artifact = deps / f"lib{fingerprint.parent.name}.rlib"
        if artifact.is_file() and fingerprint.read_text().strip() == expected:
            return artifact
    raise FileNotFoundError(f"missing {name} rlib with Cargo fingerprint {expected} under {deps}")


def build_oracle(plonk_rlib, destination):
    """Compile reference.rs and return the executable path."""
    plonk = Path(plonk_rlib).resolve(strict=True)
    if not (plonk.name.startswith("libiroha_plonk-") and plonk.suffix == ".rlib"):
        raise ValueError(f"expected a Cargo-built libiroha_plonk-<hash>.rlib, got {plonk}")
    destination = Path(destination).resolve()
    deps = plonk.parent
    fingerprints = deps.parent / ".fingerprint"
    identity = plonk.stem.removeprefix("lib")
    metadata = json.loads((fingerprints / identity / "lib-iroha_plonk.json").read_bytes())
    stamps = {name: stamp for _, name, _, stamp in metadata["deps"]}
    command = ["rustc", "--edition=2024", "-Dwarnings", "-L", f"dependency={deps}",
               "--extern", f"iroha_plonk={plonk}"]
    for name in ("ff", "group", "iroha_pasta", "rand_chacha", "rand_core"):
        if name not in stamps:
            raise ValueError(f"{identity} has no {name} dependency in its Cargo fingerprint")
        artifact = _dependency_artifact(fingerprints, deps, name, stamps[name])
        command.extend(["--extern", f"{name}={artifact}"])
    subprocess.run([*command, Path(__file__).with_name("reference.rs"), "-o", destination],
                   check=True)
    return destination
