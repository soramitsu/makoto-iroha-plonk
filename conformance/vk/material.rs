//! Write the production confidential relations' compiled public key material.
use iroha_core_zk::{
    confidential_v2::{
        confidential_transfer_v2_vk_box, confidential_unshield_v2_vk_box,
        confidential_unshield_v3_vk_box,
    },
    native_pipa_r::CompiledVerifyingKeyV1,
};
use std::{error::Error, fs, path::PathBuf};

fn main() -> Result<(), Box<dyn Error>> {
    let output = PathBuf::from(std::env::args_os().nth(1).ok_or("output directory")?);
    fs::create_dir_all(&output)?;
    for (kind, generate) in [
        ("transfer", confidential_transfer_v2_vk_box as fn() -> _),
        ("full", confidential_unshield_v2_vk_box),
        ("change", confidential_unshield_v3_vk_box),
    ] {
        let key = generate()?;
        fs::write(output.join(format!("{kind}.carrier")), &key.bytes)?;
        let material: CompiledVerifyingKeyV1 = norito::decode_canonical(&key.bytes)?;
        fs::write(
            output.join(format!("{kind}.descriptor")),
            &material.descriptor,
        )?;
        fs::write(output.join(format!("{kind}.vk")), &material.key)?;
        println!(
            "{kind} descriptor {} VK {} carrier {}",
            material.descriptor.len(),
            material.key.len(),
            key.bytes.len()
        );
    }
    Ok(())
}
