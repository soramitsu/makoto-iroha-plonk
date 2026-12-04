# Stock confidential proof verification

The whole-proof entry point verifies the three Vesta Direct relations selected by the Iroha confidential prover. Relation codes 0, 1 and 2 select transfer, full redemption and redemption with change. Pass the original canonical descriptor and VK spans, the contiguous public column, the original 3,776-byte proof span including its terminal generator, and the complete pinned degree-13 parameter artifact. The caller authenticates outer Norito envelopes and registry/ledger policy.

The compiled Rust relation determines the admitted descriptor and key. The VK reader checks its header and dimensions, admits only the exact per-relation processed-key digest (including all compressed selector activations), decodes its 30 nonidentity commitments, and binds the role's descriptor digest and original VK into the transcript. Transfer and change share the same descriptor bytes but use distinct VKs. Rust's relation-specific carrier equality and the public generator reproduce these bindings.

All three actual descriptors produce the same 47-slot, 60-query multiopening plan. The tables in `pipa_multiopen` are generated from the stock plan. The verifier still evaluates every postfix gate, lookup and permutation constraint over the current proof scalars. It derives the expected quotient value and combined opening statement, verifies the IPA equation using all 8,192 generators from the pinned parameter prefix, checks the suffix and requires exact exhaustion. The result distinguishes malformed fields or points, unknown relation, untrusted key or setup, public-input shape/type mismatch, and a decoded proof whose equation fails.

## Reproduce

From the package root, use the matching Rust Iroha checkout, its Cargo-built `iroha_core_zk` and `iroha_plonk` artifacts, and the matching checked Kamotsu toolchain. The fixture exporter generates fresh private proving inputs in memory and writes only public records.

```sh
work="$(mktemp -d)"
python3 conformance/vk/build.py "$CORE_RLIB" material "$work/material"
python3 conformance/vk/build.py "$CORE_RLIB" proofs "$work/proofs"
python3 conformance/vk/build.py "$CORE_RLIB" params "$work/params"
"$work/material" "$work/stock"
"$work/proofs" "$work/stock"
"$work/params" "$work/stock/vesta-k13.params"
rustc --edition=2024 -L "dependency=$(dirname "$PLONK_RLIB")" \
  --extern "iroha_plonk=$PLONK_RLIB" conformance/whole/plan.rs -o "$work/plan"
for kind in transfer full change; do
  "$work/plan" "$work/stock/$kind.descriptor" > "$work/stock/$kind.plan"
done
python3 conformance/whole/sync_plan.py "$work/stock" --check
python3 conformance/whole/compare.py --stock "$work/stock" \
  --kamotsu "$KAMOTSU" --core-rlib "$CORE_RLIB"
```

The Rust comparison invokes its production `verify_full`. The Makoto comparison uses nonzero offsets for every carrier field. Cases include the three corresponding proofs, swapping same-descriptor circuits, substituted keys and selector bits, malformed words and proof boundaries, altered canonical public values, changed parameters, terminal scalar changes, and false folded-generator claims.
