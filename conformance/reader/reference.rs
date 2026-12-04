//! Drive the production PIPA-R reader with public operations and compare its cursor and challenges.
use ff::PrimeField;
use iroha_pasta::{Ep, Eq, PastaCurve};
use iroha_plonk::{
    cs::InstanceType,
    transcript::{
        BasePoseidonHash, Transcript, TranscriptRead, TranscriptReader, TranscriptRepr,
        absorb_prelude_v2, encode_point,
    },
};
use std::io::{self, Read, Write};

fn compare<C: PastaCurve>(domain: [u8; 8], ops: &[u8], input: &[u8]) -> io::Result<()> {
    let mut r = TranscriptReader::<C, _>::new(BasePoseidonHash::with_domain(domain), input);
    let mut out = io::BufWriter::new(io::stdout().lock());
    for op in ops {
        let mut bytes = [0; 32];
        let ok = match *op {
            0 => {
                bytes = r.squeeze_challenge().to_repr();
                true
            }
            1 => r
                .read_point()
                .map(|p| bytes = encode_point::<C>(&p))
                .is_ok(),
            2 => r.read_scalar().map(|s| bytes = s.to_repr()).is_ok(),
            3 => r
                .read_unabsorbed_generator()
                .map(|p| bytes = encode_point::<C>(&p))
                .is_ok(),
            4 => absorb_prelude_v2(
                &mut r,
                &TranscriptRepr::Base(C::Base::from(93)),
                &[0, 7, u32::MAX],
                &[
                    InstanceType::Field,
                    InstanceType::Bounded,
                    InstanceType::Bits(0),
                    InstanceType::Bits(253),
                ],
            )
            .is_ok(),
            5 => {
                r.common_scalar(&C::ScalarExt::from(317));
                true
            }
            6 => r.common_point(&C::generator().to_affine()).is_ok(),
            7 => r.common_point(&C::identity().to_affine()).is_ok(),
            8 => r.remaining() == 0,
            _ => panic!("unknown operation"),
        };
        write!(out, "{},{},", u8::from(ok), input.len() - r.remaining())?;
        for byte in bytes {
            write!(out, "{byte},")?;
        }
        writeln!(out)?;
    }
    Ok(())
}
fn main() -> io::Result<()> {
    let mut all = Vec::new();
    io::stdin().read_to_end(&mut all)?;
    let lane = all[0];
    let count = usize::from(all[1]);
    let len = usize::from(all[2]);
    let domain = all[3..11].try_into().unwrap();
    let ops = &all[11..11 + count];
    let data = &all[11 + count..];
    assert_eq!(data.len(), len);
    match lane {
        0 => compare::<Ep>(domain, ops, data),
        1 => compare::<Eq>(domain, ops, data),
        _ => panic!("unknown curve"),
    }
}
