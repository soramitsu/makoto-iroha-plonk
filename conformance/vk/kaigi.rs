//! Export public Kaigi records from the original registry, producer and verifier.
use iroha_core_zk::native_pipa_r::{self, CompiledVerifyingKeyV1};
use iroha_data_model::zk::NativePipaRProofV1;
use kaigi_zk::{
    authorization_v1::{
        KaigiAuthorizationActionV1, KaigiAuthorizationContextV1, KaigiAuthorizationWitnessV1,
    },
    native::NativeRelationV1,
    usage_v1::KaigiUsageContextV1,
};
use std::{
    error::Error,
    fs::{self, File},
    io::Read,
    path::PathBuf,
};
fn witness() -> Result<KaigiAuthorizationWitnessV1, Box<dyn Error>> {
    let mut bytes = [0u8; 32];
    let mut rng = File::open("/dev/urandom")?;
    loop {
        rng.read_exact(&mut bytes)?;
        if let Ok(w) = KaigiAuthorizationWitnessV1::take_blinding(&mut bytes) {
            return Ok(w);
        }
    }
}
fn main() -> Result<(), Box<dyn Error>> {
    let out = PathBuf::from(std::env::args_os().nth(1).ok_or("output directory")?);
    fs::create_dir_all(&out)?;
    for (name, kind) in [
        ("authorization", NativeRelationV1::Authorization),
        ("usage", NativeRelationV1::Usage),
    ] {
        let key = native_pipa_r::kaigi_verifying_key(kind)?;
        let material: CompiledVerifyingKeyV1 = norito::decode_canonical(&key.bytes)?;
        let verifier = kind.verifier()?;
        assert_eq!(material.descriptor, verifier.descriptor_bytes());
        assert_eq!(material.key, verifier.key_bytes());
        let envelope = match kind {
            NativeRelationV1::Authorization => native_pipa_r::prove_kaigi_authorization(
                KaigiAuthorizationContextV1 {
                    network_id: [1; 32],
                    call_id: [2; 4],
                    host_id: [3; 4],
                    subject_id: [3; 4],
                    participation_sequence: 0,
                    action: KaigiAuthorizationActionV1::HostCreate,
                    pre_roster_root: [4; 32],
                },
                witness()?,
            )?,
            NativeRelationV1::Usage => native_pipa_r::prove_kaigi_usage(
                KaigiUsageContextV1 {
                    network_id: [1; 32],
                    call_id: [2; 4],
                    host_id: [3; 4],
                    pre_roster_root: [4; 32],
                    segment_index: 1,
                    duration_ms: 1200,
                    billed_gas: 34,
                },
                witness()?,
            )?,
        };
        let inner: NativePipaRProofV1 = norito::decode_canonical(&envelope.proof_bytes)?;
        verifier.verify(&inner.public_inputs, &inner.proof)?;
        let encoded = norito::encode_canonical(&envelope)?;
        for (ext, bytes) in [
            ("carrier", key.bytes.as_slice()),
            ("descriptor", &material.descriptor),
            ("vk", &material.key),
            ("envelope", &encoded),
            ("native", &envelope.proof_bytes),
            ("proof", &inner.proof),
            ("inputs", inner.public_inputs.as_flattened()),
        ] {
            fs::write(out.join(format!("{name}.{ext}")), bytes)?;
        }
        println!(
            "{name} carrier={} envelope={} proof={} public={}",
            key.bytes.len(),
            encoded.len(),
            inner.proof.len(),
            inner.public_inputs.len()
        );
    }
    Ok(())
}
