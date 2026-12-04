# Vesta Direct quotient conformance

The probe compares Makoto's quotient evaluation with the value calculated inside
Rust's full verifier over the three deployed confidential circuits and the two
Kaigi circuits. Use the public descriptors, verifying keys, Vesta parameters at
degrees 12 and 13, input columns and genuine proofs from `../vk`.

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

The seven changed confidential proofs exercise advice, fixed, sigma, permutation
product, permutation link, lookup product and previous lookup input evaluations
across the three circuits. The Kaigi cases change fixed and sigma evaluations,
the final permutation product, the preceding link and one public field in
each relation. Eight other cases cover malformed field encodings,
a wrong public-column length and out-of-domain challenges.

| Profile | Fixed | Direct instance | Sigma | Permutation | Lookup | Random | Quotient |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Confidential | 15 | 37 | 38 | 46 | 55 | 60 | 61 |
| Kaigi authorization | 15 | 23 | 24 | 36 | — | 54 | 55 |
| Kaigi usage | 15 | 22 | 23 | 35 | — | 53 | 54 |

Offsets are canonical 32-byte field words. Advice starts at zero in each
profile. Each permutation set reserves product, next and last. The last
rotation is absent for the final set. The outer reader and the quotient
calculation share these offsets through `pipa_constraints::layout`.
