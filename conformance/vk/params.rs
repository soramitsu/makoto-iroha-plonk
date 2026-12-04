//! Export the canonical, digest-pinned Vesta IPA parameter bytes.
use iroha_pasta::Eq;
use iroha_plonk::pcs::ipa::PinnedParams;
use std::{error::Error, fs};

fn main() -> Result<(), Box<dyn Error>> {
    let mut args = std::env::args().skip(1);
    let out = args.next().ok_or("output file")?;
    let k = args
        .next()
        .unwrap_or_else(|| String::from("13"))
        .parse::<u32>()?;
    let params = PinnedParams::<Eq>::derive(k)?.params().to_bytes();
    PinnedParams::<Eq>::from_bytes(&params)?;
    fs::write(out, params)?;
    Ok(())
}
