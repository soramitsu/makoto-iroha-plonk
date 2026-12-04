//! Export the canonical, digest-pinned Vesta degree-13 IPA parameter bytes.
use iroha_pasta::Eq;
use iroha_plonk::pcs::ipa::PinnedParams;
use std::{error::Error, fs};

fn main() -> Result<(), Box<dyn Error>> {
    let out = std::env::args_os().nth(1).ok_or("output file")?;
    let params = PinnedParams::<Eq>::derive(13)?.params().to_bytes();
    PinnedParams::<Eq>::from_bytes(&params)?;
    fs::write(out, params)?;
    Ok(())
}
