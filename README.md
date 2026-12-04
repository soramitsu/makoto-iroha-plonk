# Iroha PLONK for Makoto

This Kamotsu package verifies complete stock Vesta Direct confidential transfer, full redemption, redemption-with-change, Kaigi authorization and Kaigi usage PLONK proofs. It also implements the public inputs and challenge maps of Iroha's PIPA-R proof transcript for both Pasta curves. It derives the descriptor-bound verification-key commitment using personalized BLAKE2b-512 over the 32-byte descriptor digest followed by the exact VK bytes. Pallas uses an Fp binding and a two-element scalar absorption. Vesta uses an Fq binding and a single scalar element.

The API keeps scalar and base values in their Pasta field types. The IPA nonzero map, evaluation challenge and multiopening challenge correspond to the production functions in Iroha. The stateful RP57 proof reader binds the original proof length, absorbs the domain, descriptor and typed instance frame, and reads canonical commitments, scalars and the unabsorbed generator suffix. The caller supplies the same immutable proof buffer throughout. The whole-proof entry point authenticates the five stock descriptors and verification keys, evaluates their constraints, and reduces all queries to one IPA opening. The [whole-proof conformance guide](conformance/whole/README.md) gives the input contract and commands to regenerate the stock proofs.

The `instance_column` module checks the descriptor's row count and `Field`, `Bounded` or `Bits` type for a packed public instance column. Its Direct-mode evaluator computes the zero-padded column at a signed rotation of the evaluation challenge, using constant working storage and one field inversion for a nonempty column. Pallas public inputs are Fq scalars. Vesta public inputs are Fp scalars. Both Makoto engines matched 1,648 Rust type, admission and evaluation results. See the [instance-column conformance suite](conformance/instance/README.md).

The terminal IPA verifier derives all opening challenges from this reader and independently computes the folded generator over the pinned Pasta setup. It verifies the complete group equation, any claimed generator suffix, and the proof boundary. Its input statement comes from the multiopening reduction. The [opening interface and Rust differential](conformance/ipa/README.md) document the authenticated parameters and test cases.

The interpreter and checked native build each matched 533 decisions from the Rust transcript implementation. The comparisons cover both curves, modulus boundaries, zeros, deterministic full-width values and VK input lengths up to 4097 bytes.

The checked native reader matched all 300 cursor, acceptance and challenge results from the stock Rust reader over 64 streams. They cover both curves, the proof and accumulation domains, repeated squeezes, truncated or noncanonical words, identity commitments and identity generator claims.

With sibling Kamotsu packages from the source catalog and matching Rust build artifacts, run

```sh
kamotsu --package . test --native
python3 conformance/compare.py --kamotsu "$KAMOTSU" --plonk-rlib "$IROHA_PLONK_RLIB"
python3 conformance/reader/compare.py --kamotsu "$KAMOTSU" --plonk-rlib "$IROHA_PLONK_RLIB" --interpreter "$REFERENCE_INTERPRETER"
```

Licensed under Apache-2.0.
