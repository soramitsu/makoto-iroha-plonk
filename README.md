# Iroha PLONK for Makoto

This Kamotsu package implements the public inputs and challenge maps of Iroha's PIPA-R proof transcript for both Pasta curves. It derives the descriptor-bound verification-key commitment using personalized BLAKE2b-512 over the 32-byte descriptor digest followed by the exact VK bytes. Pallas uses an Fp binding and a two-element scalar absorption. Vesta uses an Fq binding and a single scalar element.

The API keeps scalar and base values in their Pasta field types. The IPA nonzero map, evaluation challenge and multiopening challenge correspond to the production functions in Iroha. Verification of a complete proof also requires the Poseidon transcript, proof and descriptor decoders, PLONK constraint evaluation and the IPA opening equation.

The interpreter and checked native build each matched 533 decisions from the Rust transcript implementation. The comparisons cover both curves, modulus boundaries, zeros, deterministic full-width values and VK input lengths up to 4097 bytes.

With sibling Kamotsu packages from the source catalog and matching Rust build artifacts, run

```sh
kamotsu --package . test --native
python3 conformance/compare.py --kamotsu "$KAMOTSU" --plonk-rlib "$IROHA_PLONK_RLIB"
```

Licensed under Apache-2.0.
