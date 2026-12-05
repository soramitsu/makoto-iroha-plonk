# Stock Vesta Direct proof verification

The whole-proof entry point verifies five Vesta Direct relations in the Rust native registry. Relation codes 0, 1 and 2 select confidential transfer, full redemption and redemption with change. Codes 3 and 4 select Kaigi authorization and usage. Pass the original canonical descriptor and VK spans, the contiguous public column, the original proof span including its terminal generator, and the complete pinned parameter artifact.

| Profiles | k | Scalars | Proof bytes | Permutation sets | Lookups |
|---|---:|---:|---:|---:|---:|
| Transfer, full, change | 13 | 9, 8, 9 | 3776 | 3 | 1 |
| Kaigi authorization | 12 | 25 | 3456 | 6 | 0 |
| Kaigi usage | 12 | 21 | 3424 | 6 | 0 |

The caller authenticates outer Norito envelopes and registry/ledger policy.

The compiled Rust relation determines the admitted descriptor and key. The VK reader checks its header and dimensions, admits only the exact per-relation processed-key digest (including all compressed selector activations), decodes every nonidentity commitment, and binds the role's descriptor digest and original VK into the transcript. Transfer and change share the same descriptor bytes but use distinct VKs. Rust's relation-specific carrier equality and the public generator reproduce these bindings.

The three confidential descriptors produce the same 47-slot, 60-query multiopening plan. Authorization has 39 slots, 54 queries and three sets. Usage has 38 slots, 53 queries and three sets. The tables in `pipa_multiopen` are generated from the stock plan. The verifier still evaluates every postfix gate, lookup and permutation constraint over the current proof scalars. It derives the expected quotient value and combined opening statement, verifies the IPA equation using all 8,192 or 4,096 generators of the admitted degree from the pinned parameter prefix, checks the suffix and requires exact exhaustion. The result distinguishes malformed fields or points, unknown relation, untrusted key or setup, public-input shape/type mismatch, and a decoded proof whose equation fails.

## Reproduce

From the package root, use the matching Rust Iroha checkout, its Cargo-built `iroha_core_zk` and `iroha_plonk` artifacts, and the matching checked Kamotsu toolchain. The fixture exporter generates fresh private proving inputs in memory and writes only public records.

```sh
work="$(mktemp -d)"
python3 conformance/vk/build.py "$CORE_RLIB" material "$work/material"
python3 conformance/vk/build.py "$CORE_RLIB" proofs "$work/proofs"
python3 conformance/vk/build.py "$CORE_RLIB" params "$work/params"
python3 conformance/vk/build.py "$CORE_RLIB" kaigi "$work/kaigi"
"$work/material" "$work/stock"
"$work/kaigi" "$work/stock"
"$work/proofs" "$work/stock"
"$work/params" "$work/stock/vesta-k13.params" 13
"$work/params" "$work/stock/vesta-k12.params" 12
rustc --edition=2024 -L "dependency=$(dirname "$PLONK_RLIB")" \
  --extern "iroha_plonk=$PLONK_RLIB" conformance/whole/plan.rs -o "$work/plan"
for kind in transfer full change authorization usage; do
  "$work/plan" "$work/stock/$kind.descriptor" > "$work/stock/$kind.plan"
done
python3 conformance/whole/sync_plan.py "$work/stock" --check
python3 conformance/whole/compare.py --stock "$work/stock" \
  --kamotsu "$KAMOTSU" --core-rlib "$CORE_RLIB"
```

The Rust comparison invokes its production `verify_full`. The Makoto comparison uses nonzero offsets for every carrier field. Cases include the five corresponding proofs, swapping same-descriptor circuits, substituted keys and selector bits, malformed words and proof boundaries, altered canonical public values, changed parameters, terminal scalar changes, and false folded-generator claims.

Time the complete degree-13 verifier with a checked native executable and a
release-linked Rust reference. Each sample includes process startup, parsing,
pinned parameter authentication and the full opening equation.

```sh
python3 conformance/whole/bench.py --stock "$work/stock" --native "$native" --rust "$reference"
```
