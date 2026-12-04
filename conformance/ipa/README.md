# Terminal IPA openings

The `ipa_opening` module implements the PIPA-R opening checked by Rust's
`pcs::ipa::verifier::read_opening` and `PendingOpening::verify_full`.
Call `pallas_verify` or `vesta_verify` with the BasePoseidon reader already
bound to the statement, the original proof buffer, the degree `k`, the
combined commitment, evaluation point and value from multiopening, the
descriptor's suffix flag, and the complete canonical `ParamsIpa` bytes.

Both entry points authenticate the parameter curve, encoded degree, exact
length, and SHA-256 against Rust's 22 `PINNED_PARAMS_V1` entries. Parameter
degrees 6 through 16 can serve an opening of equal or smaller degree.
For a full PLONK proof, the upstream statement admission must also require the
selected parameter degree and curve to equal the descriptor degree and curve,
as in Rust’s `verifier::admit_statement`. Initialize the reader with the actual
proof length and pass the same immutable proof bytes on each read.
The hash covers both generator bases and the terminal W and U points.
The verifier recomputes the folded generator from the first `2^k` G points.

The reader absorbs the masking commitment, squeezes xi and z, then absorbs
each left and right commitment before squeezing its round challenge. Xi and
each round challenge map zero to one. The verifier absorbs the canonical c
and f scalars, reads the optional unabsorbed generator suffix, and checks the
reader reached its original proof boundary. It verifies the complete group
equation and any supplied suffix. A failed call consumes an unspecified
prefix of the reader. Discard that reader.

For round challenges `u[0..k]`, the coefficient for index `i` multiplies
the challenges selected by the set bits of `i`, with the first challenge
assigned to the most significant bit. The two field-specific coefficient
and evaluation functions take packed canonical scalar words and reject
malformed words, short prefixes and out-of-range indices. The opening port
provides the final step after PLONK and multiopening have derived the
statement. Each curve uses public variable-time group arithmetic.

## Differential tests

From the package root, use a Kamotsu executable and its matching Makoto
checkout, together with a Cargo-built Iroha `libiroha_plonk` artifact.

```sh
python3 conformance/ipa/compare.py --kamotsu /path/to/kamotsu \
  --makoto /path/to/makoto --plonk-rlib /path/to/libiroha_plonk-HASH.rlib
```

The Rust oracle deterministically proves openings with production
`prover::create_proof` and checks each outcome with `verify_full`. Both
curves use their authenticated degree-6 parameter artifact. Degree-6
cases use all 64 generators. Degree 0 through 4 cases exercise the prefix
rule under the same artifacts. Mutations cover the statement, each
commitment, c/f, the suffix, and proof boundaries. One forged suffix per
curve solves the succinct equation for a changed f. Rust's intermediate
claim check succeeds on it, and both full verifiers reject it.

The fixture generator also emits the folding polynomial, all generator
coefficients, and the production pin table. The test checks every table
entry and alters each region of the parameter blob, including an unused
generator for a degree-0 opening. Test `--backend native` or
`--backend interpreter` individually as needed. The reference-interpreter
runner raises its test step allowance for full-opening arithmetic and
checks its runtime contract results and exit status.
