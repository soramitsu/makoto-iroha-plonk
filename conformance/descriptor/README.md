# Canonical confidential descriptors

Iroha's deployed native confidential verifier requires the exact compiled
descriptor and verifying key selected by the registered relation. This probe
compares the projection of every field, selector, query, gate, expression opcode
and lookup with Rust's canonical V2 descriptor decoder. Transfer and redemption
with change have identical descriptors and distinct verifying keys. Admission
of the complete carrier also authenticates its verifying key.

From the package root, use the descriptors emitted by `../vk/material.rs` and
the reference-interpreter runner documented in `../ipa`.

```sh
python3 conformance/descriptor/compare.py --kamotsu /path/to/kamotsu \
  --plonk-rlib /path/to/libiroha_plonk-HASH.rlib --stock /path/to/public-material \
  --interpreter /path/to/ipa-interpreter
```

The corpus includes shifted buffers, cross-profile labels, mutated checksums
and schemas, valid checksums on foreign data, trailing bytes and invalid bounds.
