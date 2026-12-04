//! Generate deterministic opening fixtures with Iroha's IPA prover and full verifier.
//! Each proof uses the PIPA-R BasePoseidon domain and the statement (commitment, x, v).
use std::{
    error::Error,
    fmt::Write as _,
    fs,
    path::{Path, PathBuf},
};

use ff::{Field, PrimeField};
use group::CurveAffine;
use iroha_pasta::{Ep, Eq, PastaCurve, msm::MemoryBudget};
use iroha_plonk::{
    cs::{CurveV1, descriptor::PINNED_PARAMS_V1},
    pcs::ipa::{
        IpaError, PinnedParams,
        commit::{Msm, Secrecy, commit},
        evaluate_polynomial, fold_evaluation, fold_scalars,
        prover::create_proof,
        verifier::{PendingOpening, read_opening},
    },
    transcript::{
        BasePoseidonHash, Transcript, TranscriptError, TranscriptReader, TranscriptWriter,
        decode_scalar, encode_point,
    },
};
use rand_chacha::ChaCha20Rng;
use rand_core::SeedableRng;

const BUDGET: MemoryBudget = MemoryBudget::DEFAULT;
type Result<T> = std::result::Result<T, Box<dyn Error>>;

#[derive(Clone)]
struct Opening<C: PastaCurve> {
    k: u8,
    commitment: C::AffineExt,
    x: C::ScalarExt,
    v: C::ScalarExt,
    proof: Vec<u8>,
    folded: C::AffineExt,
}

fn statement<C: PastaCurve>(
    transcript: &mut impl Transcript<C>,
    commitment: &C::AffineExt,
    x: &C::ScalarExt,
    v: &C::ScalarExt,
) -> std::result::Result<(), TranscriptError> {
    transcript.common_point(commitment)?;
    transcript.common_scalar(x);
    transcript.common_scalar(v);
    Ok(())
}

fn prove<C: PastaCurve>(k: u8, curve: u8) -> Result<Opening<C>> {
    // Only published test vectors use this fixed ChaCha seed.
    let mut rng = ChaCha20Rng::seed_from_u64(0x5a7c_a51d + 256 * u64::from(curve) + u64::from(k));
    let params = PinnedParams::<C>::derive(k.into())?;
    let p = params.params();
    let coefficients: Vec<_> = (0..p.n()).map(|_| C::ScalarExt::random(&mut rng)).collect();
    let blind = C::ScalarExt::random(&mut rng);
    let x = C::ScalarExt::random(&mut rng);
    let v = evaluate_polynomial(&coefficients, x);
    let commitment = commit(p, &coefficients, &blind, Secrecy::Secret, BUDGET)?.to_affine();
    let mut writer = TranscriptWriter::new(BasePoseidonHash::new());
    statement(&mut writer, &commitment, &x, &v)?;
    let folded = create_proof(p, &mut rng, &mut writer, &coefficients, &blind, &x, BUDGET)?;
    Ok(Opening {
        k,
        commitment,
        x,
        v,
        proof: writer.finish(),
        folded,
    })
}

fn read<C: PastaCurve>(
    opening: &Opening<C>,
    proof: &[u8],
    suffix: bool,
) -> std::result::Result<(PendingOpening<C>, Option<C::AffineExt>), IpaError> {
    let mut reader = TranscriptReader::new(BasePoseidonHash::new(), proof);
    statement(&mut reader, &opening.commitment, &opening.x, &opening.v)?;
    let pending = read_opening(
        u32::from(opening.k),
        Msm::from_point(opening.commitment),
        &mut reader,
        &opening.x,
        &opening.v,
    )?;
    let claimed = if suffix {
        Some(reader.read_unabsorbed_generator()?)
    } else {
        None
    };
    reader.finish()?;
    Ok((pending, claimed))
}

fn hex(bytes: &[u8]) -> String {
    bytes.iter().fold(String::new(), |mut s, b| {
        write!(s, "{b:02x}").unwrap();
        s
    })
}

struct Corpus {
    directory: PathBuf,
    manifest: String,
    folds: String,
}

impl Corpus {
    fn emit<C: PastaCurve>(
        &mut self,
        curve: u8,
        label: &str,
        expected: bool,
        params: &PinnedParams<C>,
        opening: &Opening<C>,
        proof: &[u8],
        suffix: bool,
    ) -> Result<()> {
        let accepted = read(opening, proof, suffix)
            .and_then(|(pending, claimed)| pending.verify_full(params, claimed.as_ref(), BUDGET))
            .is_ok();
        assert_eq!(accepted, expected, "unexpected Rust result for {label}");
        let generators = &params.params().g()[..1 << opening.k];
        let mut bytes = vec![curve, opening.k, u8::from(suffix)];
        bytes.extend_from_slice(&u16::try_from(proof.len())?.to_le_bytes());
        bytes.extend_from_slice(&u16::try_from(generators.len())?.to_le_bytes());
        bytes.extend_from_slice(&encode_point::<C>(&opening.commitment));
        bytes.extend_from_slice(&opening.x.to_repr());
        bytes.extend_from_slice(&opening.v.to_repr());
        bytes.extend_from_slice(&encode_point::<C>(&params.params().u()));
        bytes.extend_from_slice(&encode_point::<C>(&params.params().w()));
        for g in generators {
            bytes.extend_from_slice(&encode_point::<C>(g));
        }
        bytes.extend_from_slice(proof);
        let filename = format!("{}-k{}-{label}.bin", C::CURVE_ID, opening.k);
        fs::write(self.directory.join(&filename), bytes)?;
        writeln!(&mut self.manifest, "{filename}\t{}", u8::from(accepted))?;
        Ok(())
    }

    fn curve<C: PastaCurve>(&mut self, curve: u8) -> Result<()> {
        let params = PinnedParams::<C>::derive(6)?;
        let params_bytes = params.params().to_bytes();
        // Also prove these transparently derived parameters match the pinned production artifact.
        let params = PinnedParams::<C>::from_bytes(&params_bytes)?;
        for at in [0, 4, 68, 2052, 4100, 4132] {
            let mut changed = params_bytes.clone();
            changed[at] ^= 1;
            assert!(PinnedParams::<C>::from_bytes(&changed).is_err());
        }
        fs::write(
            self.directory.join(format!("{}.params", C::CURVE_ID)),
            params_bytes,
        )?;
        for k in [0, 1, 2, 3, 4, 6] {
            let opening = prove::<C>(k, curve)?;
            let proof = &opening.proof;
            let mut claimed = proof.clone();
            claimed.extend_from_slice(&encode_point::<C>(&opening.folded));
            self.emit(curve, "bare", true, &params, &opening, proof, false)?;
            self.emit(curve, "suffix", true, &params, &opening, &claimed, true)?;

            let challenges = read(&opening, proof, false)?.0.challenges().to_vec();
            let b = fold_evaluation(opening.x, &challenges);
            let coefficients = fold_scalars(&challenges, C::ScalarExt::ONE);
            let words =
                |v: &[C::ScalarExt]| v.iter().map(|s| hex(&s.to_repr())).collect::<String>();
            writeln!(
                &mut self.folds,
                "{curve}\t{k}\t{}\t{}\t{}\t{}",
                hex(&opening.x.to_repr()),
                words(&challenges),
                hex(&b.to_repr()),
                words(&coefficients)
            )?;

            if k != 2 && k != 0 {
                continue;
            }
            let shortened = &proof[..proof.len() - 1];
            self.emit(
                curve,
                "truncated",
                false,
                &params,
                &opening,
                shortened,
                false,
            )?;
            self.emit(curve, "trailing", false, &params, &opening, &claimed, false)?;
            self.emit(
                curve,
                "suffix-absent",
                false,
                &params,
                &opening,
                proof,
                true,
            )?;
            let mut wrong = claimed.clone();
            wrong[proof.len()..].fill(0);
            self.emit(
                curve,
                "identity-suffix",
                false,
                &params,
                &opening,
                &wrong,
                true,
            )?;
            wrong[proof.len()..].fill(0xff);
            self.emit(
                curve,
                "noncanonical-suffix",
                false,
                &params,
                &opening,
                &wrong,
                true,
            )?;
            if k == 0 {
                continue;
            }

            for (name, index) in [("s", 0), ("l0", 1), ("r0", 2), ("l1", 3), ("r1", 4)] {
                for (kind, replacement) in [
                    ("identity", [0; 32]),
                    ("noncanonical", [0xff; 32]),
                    ("substitution", encode_point::<C>(&params.params().g()[0])),
                ] {
                    let mut modified = proof.clone();
                    modified[32 * index..32 * (index + 1)].copy_from_slice(&replacement);
                    self.emit(
                        curve,
                        &format!("{name}-{kind}"),
                        false,
                        &params,
                        &opening,
                        &modified,
                        false,
                    )?;
                }
            }

            let c_offset = proof.len() - 64;
            let f_offset = proof.len() - 32;
            for (name, at) in [("c", c_offset), ("f", f_offset)] {
                let mut modified = proof.clone();
                let word: [u8; 32] = proof[at..at + 32].try_into()?;
                let scalar = decode_scalar::<C::ScalarExt>(&word)?;
                modified[at..at + 32].copy_from_slice(&(scalar + C::ScalarExt::ONE).to_repr());
                self.emit(
                    curve,
                    &format!("{name}-changed"),
                    false,
                    &params,
                    &opening,
                    &modified,
                    false,
                )?;
                modified[at..at + 32].fill(0xff);
                self.emit(
                    curve,
                    &format!("{name}-noncanonical"),
                    false,
                    &params,
                    &opening,
                    &modified,
                    false,
                )?;
            }
            for (label, alternate) in [
                (
                    "statement-commitment",
                    Opening {
                        commitment: params.params().g()[0],
                        ..opening.clone()
                    },
                ),
                (
                    "statement-x",
                    Opening {
                        x: opening.x + C::ScalarExt::ONE,
                        ..opening.clone()
                    },
                ),
                (
                    "statement-value",
                    Opening {
                        v: opening.v + C::ScalarExt::ONE,
                        ..opening.clone()
                    },
                ),
            ] {
                self.emit(curve, label, false, &params, &alternate, proof, false)?;
            }

            // The suffix is chosen after all challenges. Changing f by one and subtracting W/c
            // from G deliberately preserves the succinct equation. Only recomputing G rejects it.
            let c = decode_scalar::<C::ScalarExt>(&proof[c_offset..f_offset].try_into()?)?;
            let f = decode_scalar::<C::ScalarExt>(&proof[f_offset..].try_into()?)?;
            let c_inv = Option::<C::ScalarExt>::from(c.invert()).expect("nonzero fixture c");
            let forged = (opening.folded.to_curve() - params.params().w() * c_inv).to_affine();
            let mut forged_proof = proof.clone();
            forged_proof[f_offset..].copy_from_slice(&(f + C::ScalarExt::ONE).to_repr());
            forged_proof.extend_from_slice(&encode_point::<C>(&forged));
            let (pending, suffix) = read(&opening, &forged_proof, true)?;
            pending.check_claim(&params, &suffix.unwrap(), BUDGET)?;
            self.emit(
                curve,
                "false-solved-suffix",
                false,
                &params,
                &opening,
                &forged_proof,
                true,
            )?;
        }
        Ok(())
    }
}

fn main() -> Result<()> {
    let directory = std::env::args_os()
        .nth(1)
        .ok_or("expected output directory")?;
    fs::create_dir_all(Path::new(&directory))?;
    let mut corpus = Corpus {
        directory: directory.into(),
        manifest: String::new(),
        folds: String::new(),
    };
    corpus.curve::<Ep>(0)?;
    corpus.curve::<Eq>(1)?;
    fs::write(corpus.directory.join("manifest.tsv"), corpus.manifest)?;
    fs::write(corpus.directory.join("fold.tsv"), corpus.folds)?;
    let mut pins = String::new();
    for (curve, k, digest) in PINNED_PARAMS_V1 {
        let name = match curve {
            CurveV1::Pallas => "pallas",
            CurveV1::Vesta => "vesta",
        };
        writeln!(pins, "{name}\t{k}\t{}", hex(digest))?;
    }
    fs::write(corpus.directory.join("pins.tsv"), pins)?;
    Ok(())
}
