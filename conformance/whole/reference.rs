//! Verify full stock Vesta Direct PLONK proofs with the production Rust implementations.
use ff::PrimeField;
use iroha_pasta::{Eq, Fp, msm::MemoryBudget};
use iroha_plonk::{
    keys::{DescriptorBinding, VerifyingKey},
    pcs::ipa::PinnedParams,
    verifier::verify_full,
};
use std::{
    error::Error,
    fs,
    io::{self, Read},
    path::PathBuf,
};

fn main() -> Result<(), Box<dyn Error>> {
    let stock = PathBuf::from(
        std::env::args_os()
            .nth(1)
            .ok_or("trusted production stock directory")?,
    );
    let mut input = Vec::new();
    io::stdin().read_to_end(&mut input)?;
    let kind = match input[0] {
        0 => "transfer",
        1 => "full",
        2 => "change",
        3 => "authorization",
        4 => "usage",
        _ => {
            println!("reject");
            return Ok(());
        }
    };
    let size = |i: usize| usize::from(u16::from_le_bytes([input[i], input[i + 1]]));
    let (a, b, c, d) = (size(1), size(3), size(5), size(7));
    let offset = 9;
    let (desc, rest) = input[offset..].split_at(a);
    let (vk, rest) = rest.split_at(b);
    let (column, rest) = rest.split_at(c);
    let (proof, params) = rest.split_at(d);
    // The stock Vesta Direct verifier requires exactly the carrier generated for this relation.
    let outer = desc == fs::read(stock.join(format!("{kind}.descriptor")))?
        && vk == fs::read(stock.join(format!("{kind}.vk")))?;
    let verified = (|| -> Result<bool, Box<dyn Error>> {
        let mut words = column.chunks_exact(32);
        if !words.remainder().is_empty() {
            return Ok(false);
        }
        let public = words
            .by_ref()
            .map(|w| Option::<Fp>::from(Fp::from_repr(w.try_into().unwrap())))
            .collect::<Option<Vec<Fp>>>()
            .ok_or("noncanonical public input")?;
        let binding = DescriptorBinding::decode_v2(desc)?;
        let key = VerifyingKey::<Eq>::read(vk, &binding)?;
        let params = PinnedParams::<Eq>::from_bytes(params)?;
        Ok(verify_full(
            &params,
            &binding,
            &key,
            &[public],
            proof,
            MemoryBudget::DEFAULT,
        )
        .is_ok())
    })();
    println!(
        "{}",
        if outer && verified.unwrap_or(false) {
            "verified"
        } else {
            "reject"
        }
    );
    Ok(())
}
