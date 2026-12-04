//! Run the stock or passively instrumented Rust full verifier against public material.
use ff::PrimeField;
use iroha_pasta::{Eq, Fp, msm::MemoryBudget};
use iroha_plonk::{
    keys::{DescriptorBinding, VerifyingKey},
    pcs::ipa::PinnedParams,
    verifier::verify_full,
};
use std::{fs, path::PathBuf};

fn main() -> Result<(), Box<dyn std::error::Error>> {
    let mut args = std::env::args().skip(1);
    let root = PathBuf::from(args.next().ok_or("directory")?);
    let name = args.next().ok_or("profile")?;
    let proof = fs::read(args.next().ok_or("proof")?)?;
    let public_path = args
        .next()
        .map(PathBuf::from)
        .unwrap_or_else(|| root.join(format!("{name}.inputs")));
    let inputs = fs::read(public_path)?;
    assert_eq!(inputs.len() % 32, 0);
    let values = inputs
        .chunks_exact(32)
        .map(|p| Option::from(Fp::from_repr(p.try_into().unwrap())).unwrap())
        .collect();
    let desc = DescriptorBinding::decode_v2(&fs::read(root.join(format!("{name}.descriptor")))?)?;
    let k = desc.descriptor().k;
    let param =
        PinnedParams::<Eq>::from_bytes(&fs::read(root.join(format!("vesta-k{k}.params")))?)?;
    let vk = VerifyingKey::<Eq>::read(&fs::read(root.join(format!("{name}.vk")))?, &desc)?;
    let verified = verify_full(&param, &desc, &vk, &[values], &proof, MemoryBudget::DEFAULT);
    println!("{}", u8::from(verified.is_ok()));
    Ok(())
}
