# Confidential quotient conformance

The probe compares Makoto's quotient evaluation with the value calculated inside
Rust's full verifier over the three deployed Vesta Direct circuits. Use the public
descriptors, verifying keys, k=13 parameter bytes, input columns and genuine
proofs exported by the programs in `../vk`.

From the package root, run

```sh
python3 conformance/constraints/compare.py --kamotsu /path/to/kamotsu \
  --iroha /path/to/iroha --plonk-rlib /path/to/libiroha_plonk-HASH.rlib \
  --stock /path/to/public-material --interpreter /path/to/ipa-interpreter
```

The source checkout and Cargo-built artifact must correspond to the same Iroha
revision. The interpreter runner and its test step allowance are described in
`../ipa`. Use `--backend native` for the checked native executable.

The test builds two Rust verifiers from the same dependency graph. One links
the original Cargo artifact. In a disposable copy of the matching crate, the
second emits the six challenges, evaluations, quotient and combined IPA opening
statement during full verification. Both run the complete original acceptance
checks on every proof. The Makoto probe receives the six challenges and
evaluations with the quotient output slot cleared, decodes the descriptor, and
recomputes the quotient from its gate, permutation and lookup terms.

The seven changed-proof cases exercise advice, fixed, sigma, permutation
product, permutation link, lookup product and previous lookup input evaluations
across the three circuits. Eight other cases cover malformed field encodings,
a wrong public-column length and out-of-domain challenges.
