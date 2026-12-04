"""Capture public arithmetic from the production verifier in a disposable source copy."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "ipa"))
from build_oracle import _dependency_artifact


def insert(path, marker, observation):
    source = path.read_text()
    if source.count(marker) != 1:
        raise ValueError(f"unexpected observation point in {path}")
    path.write_text(source.replace(marker, observation + "\n" + marker))


def build(iroha, plonk, work):
    src = work / "src"
    if src.exists():
        raise ValueError("Rust capture build directory must be new")
    shutil.copytree(iroha / "crates/iroha_plonk/src", src)
    insert(src / "verifier.rs", "    // The evaluations in opening-query order", """
    {
        use ff::PrimeField;
        let mut words = [C::ScalarExt::ZERO; 62];
        let fixed = advice_evals.len();
        let instance = fixed + fixed_evals.len();
        let sigma = instance + instance_evals.len();
        let permutation = sigma + sigma_evals.len();
        let lookup = permutation + set_evals.len() * 3;
        let random = lookup + lookup_evals.len() * 5;
        words[..fixed].copy_from_slice(&advice_evals);
        words[fixed..instance].copy_from_slice(&fixed_evals);
        words[instance..sigma].copy_from_slice(&instance_evals);
        words[sigma..permutation].copy_from_slice(&sigma_evals);
        for (i, set) in set_evals.iter().enumerate() {
            let offset = permutation + 3 * i;
            words[offset] = set.product;
            words[offset + 1] = set.next;
            words[offset + 2] = set.last.unwrap_or(C::ScalarExt::ZERO);
        }
        for (i, argument) in lookup_evals.iter().enumerate() {
            let offset = lookup + 5 * i;
            words[offset..offset + 5].copy_from_slice(&[
                argument.product, argument.product_next, argument.input,
                argument.input_prev, argument.table,
            ]);
        }
        words[random] = random_eval;
        words[random + 1] = expected_h;
        let bytes: Vec<u8> = [beta, gamma, theta, y, x, xn]
            .into_iter()
            .chain(words)
            .flat_map(|v| v.to_repr())
            .collect();
        let prefix = std::path::PathBuf::from(std::env::var_os("PUBLIC_IPA_CAPTURE").unwrap());
        std::fs::write(prefix.with_extension("evaluations"), bytes).unwrap();
    }
""")
    insert(src / "pcs/multiopen/verifier.rs", "    Ok(read_opening(k, combined, transcript, &x_3, &value)?)", """
    {
        use ff::PrimeField;
        let commitment = combined.evaluate(iroha_pasta::msm::MemoryBudget::DEFAULT).to_affine();
        let mut bytes = Vec::from(crate::transcript::encode_point::<C>(&commitment));
        bytes.extend(x_3.to_repr());
        bytes.extend(value.to_repr());
        let prefix = std::path::PathBuf::from(std::env::var_os("PUBLIC_IPA_CAPTURE").unwrap());
        std::fs::write(prefix.with_extension("opening"), bytes).unwrap();
    }
""")
    deps = plonk.parent
    fingerprints = deps.parent / ".fingerprint"
    identity = plonk.stem.removeprefix("lib")
    manifest = json.loads((fingerprints / identity / "lib-iroha_plonk.json").read_bytes())
    command = ["rustc", "--edition=2024", "-L", f"dependency={deps}"]
    artifacts = {
        name: _dependency_artifact(fingerprints, deps, name, stamp)
        for _, name, _, stamp in manifest["deps"]
    }
    lib = work / "libiroha_plonk.rlib"
    args = [*command, "--crate-name", "iroha_plonk", "--crate-type", "rlib", "-C", "opt-level=1"]
    for name, artifact in artifacts.items():
        args += ["--extern", f"{name}={artifact}"]
    for feature in json.loads(manifest["features"]):
        args += ["--cfg", f'feature="{feature}"']
    subprocess.run([*args, src / "lib.rs", "-o", lib], cwd=iroha, check=True)
    for tag, library in [("stock", plonk), ("capture", lib)]:
        args = [*command, "--extern", f"iroha_plonk={library}"]
        for name in ["iroha_pasta", "ff"]:
            args += ["--extern", f"{name}={artifacts[name]}"]
        subprocess.run([*args, HERE / "reference.rs", "-o", work / tag], cwd=iroha, check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--iroha", required=True, type=Path)
    parser.add_argument("--plonk-rlib", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    build(args.iroha.resolve(), args.plonk_rlib.resolve(), args.out.resolve())


if __name__ == "__main__":
    main()
