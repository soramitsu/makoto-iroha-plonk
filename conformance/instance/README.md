# Direct instance-column conformance

From the package root, run the checked native and reference Makoto implementations against the production Rust verifier.

```sh
python3 conformance/instance/compare.py --kamotsu "$KAMOTSU" --plonk-rlib "$IROHA_PLONK_RLIB"
```

The corpus covers both curves and every valid Bits width. It checks canonical encodings, the smaller Pasta modulus for Bounded, exact column lengths, unused buffer capacity and invalid type tags. Direct evaluations include empty and wrapping columns, signed rotation extrema, and subgroup points both inside and outside the occupied rows. The Rust oracle calls `protocol::instance_evaluation` and `InstanceType::contains`. Pass `--interpreter` to reuse the larger-step runner from the [IPA conformance tests](../ipa/README.md).
