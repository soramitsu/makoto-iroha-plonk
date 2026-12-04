//! Generate public envelopes, proof bytes and instance columns for the three stock confidential relations.
use iroha_core_zk::{
    confidential::{ConfidentialProver, ConfidentialTree},
    confidential_v2::{
        self as notes, ConfidentialTransferInputV2, ConfidentialTransferOutputV2,
        ConfidentialUnshieldInputV2, ConfidentialUnshieldOutputV3,
    },
};
use iroha_crypto::{Hash, HashOf};
use iroha_data_model::{
    NetworkId,
    asset::AssetDefinitionId,
    block::BlockHeader,
    zk::{NativePipaRProofV1, OpenVerifyEnvelope},
};
use std::{
    error::Error,
    fs::{self, File},
    io::Read,
    path::{Path, PathBuf},
};
use zeroize::Zeroizing;

fn public_material(dir: &Path, kind: &str, bytes: &[u8]) -> Result<(), Box<dyn Error>> {
    let envelope: OpenVerifyEnvelope = norito::decode_canonical(bytes)?;
    let inner: NativePipaRProofV1 = norito::decode_canonical(&envelope.proof_bytes)?;
    fs::write(dir.join(format!("{kind}.envelope")), bytes)?;
    fs::write(dir.join(format!("{kind}.native")), &envelope.proof_bytes)?;
    fs::write(dir.join(format!("{kind}.proof")), &inner.proof)?;
    fs::write(
        dir.join(format!("{kind}.inputs")),
        inner.public_inputs.as_flattened(),
    )?;
    println!(
        "{kind} envelope {} proof {} public scalars {}",
        bytes.len(),
        inner.proof.len(),
        inner.public_inputs.len()
    );
    Ok(())
}
fn main() -> Result<(), Box<dyn Error>> {
    let dir = PathBuf::from(std::env::args_os().nth(1).ok_or("output directory")?);
    fs::create_dir_all(&dir)?;
    let network = NetworkId::from_genesis_hash(HashOf::<BlockHeader>::from_untyped_unchecked(
        Hash::new(b"Makoto confidential public conformance"),
    ));
    let asset = AssetDefinitionId::from_uuid_bytes([
        1, 2, 3, 4, 5, 6, 0x47, 8, 0x89, 10, 11, 12, 13, 14, 15, 16,
    ])?;
    let mut spend = Zeroizing::new([0u8; 32]);
    File::open("/dev/urandom")?.read_exact(spend.as_mut())?;
    let diversifier = notes::default_confidential_diversifier_v2();
    let owner = notes::derive_confidential_owner_tag_v2_with_diversifier(&spend[..], diversifier)?;
    let amount = 7;
    let rho = [92; 32];
    let leaves = [notes::derive_confidential_note_v2(
        &asset.to_string(),
        amount,
        rho,
        owner,
    )?];
    let root = notes::compute_confidential_root_v2(&leaves)?;
    let prover = ConfidentialProver::new(network, &asset, spend)?;
    let tree = || ConfidentialTree::Commitments {
        root,
        leaves: &leaves,
    };
    let input = || ConfidentialUnshieldInputV2 {
        amount,
        rho,
        diversifier,
        leaf_index: 0,
    };
    let transfer = prover.prove_transfer(
        tree(),
        vec![ConfidentialTransferInputV2 {
            amount,
            rho,
            diversifier,
            leaf_index: 0,
        }],
        vec![ConfidentialTransferOutputV2 {
            amount,
            rho: [94; 32],
            owner_tag: owner,
        }],
    )?;
    public_material(&dir, "transfer", &transfer.proof.bytes)?;
    let full = prover.prove_unshield(tree(), vec![input()], amount, None)?;
    public_material(&dir, "full", &full.proof.bytes)?;
    let change = prover.prove_unshield(
        tree(),
        vec![input()],
        4,
        Some(ConfidentialUnshieldOutputV3 {
            amount: 3,
            rho: [95; 32],
        }),
    )?;
    public_material(&dir, "change", &change.proof.bytes)?;
    Ok(())
}
