//! Compare public transcript inputs with the production PIPA-R protocol functions.
use ff::PrimeField;
use iroha_pasta::{Ep, Eq, Fp, Fq, PastaField};
use iroha_plonk::{
    cs::TranscriptV2,
    transcript::{
        TranscriptRepr,
        pipa_r::{
            challenge_from_base, evaluation_challenge, multiopening_challenge, nonzero_challenge,
            scalar_elements,
        },
    },
};
use std::io::{self, Read, Write};

fn main() -> io::Result<()> {
    let mut input = io::stdin().lock();
    let mut output = io::BufWriter::new(io::stdout().lock());
    let mut head = [0; 4];
    while input.read(&mut head[..1])? != 0 {
        input.read_exact(&mut head[1..])?;
        let mut data = [0; 32];
        input.read_exact(&mut data)?;
        let mut vk = vec![0; u16::from_le_bytes([head[2], head[3]]) as usize];
        input.read_exact(&mut vk)?;
        let limbs =
            std::array::from_fn(|i| u64::from_le_bytes(data[8 * i..8 * i + 8].try_into().unwrap()));
        let p = Fp::from_raw_reduced(limbs);
        let q = Fq::from_raw_reduced(limbs);
        let op = head[1];
        let bytes = match (head[0], op) {
            (0, 0) => TranscriptRepr::<Ep>::derive(
                true,
                TranscriptV2::KagemushaPoseidonRp57Base,
                &data,
                &vk,
            )
            .to_repr(),
            (1, 0) => TranscriptRepr::<Eq>::derive(
                true,
                TranscriptV2::KagemushaPoseidonRp57Base,
                &data,
                &vk,
            )
            .to_repr(),
            (0, 1) => challenge_from_base::<Ep>(&p).to_repr(),
            (1, 1) => challenge_from_base::<Eq>(&q).to_repr(),
            (0, 2) => nonzero_challenge(q).to_repr(),
            (1, 2) => nonzero_challenge(p).to_repr(),
            (0, 3) => evaluation_challenge(q).to_repr(),
            (1, 3) => evaluation_challenge(p).to_repr(),
            (0, 4) => multiopening_challenge(q).to_repr(),
            (1, 4) => multiopening_challenge(p).to_repr(),
            (0, 5 | 6) => scalar_elements::<Ep>(&q)[(op - 5) as usize].to_repr(),
            (1, 5) => scalar_elements::<Eq>(&p)[0].to_repr(),
            _ => panic!("unrecognized curve or operation"),
        };
        for byte in bytes {
            write!(output, "{byte},")?;
        }
        writeln!(output)?;
    }
    Ok(())
}
