//! Compare canonical instance words and direct column evaluations with Iroha's verifier.
use std::io::{self, Read, Write};

use iroha_pasta::{Fp, Fq, PastaField};
use iroha_plonk::{cs::descriptor_v2::InstanceType, protocol::instance_evaluation};

fn bytes<const N: usize>(r: &mut impl Read) -> io::Result<[u8; N]> {
    let mut b = [0; N];
    r.read_exact(&mut b)?;
    Ok(b)
}

fn kind(code: u64) -> Option<InstanceType> {
    match code {
        0 => Some(InstanceType::Field),
        1 => Some(InstanceType::Bounded),
        2..=255 => Some(InstanceType::Bits((code - 2) as u8)),
        _ => None,
    }
}

fn test<F: PastaField>(op: u8, r: &mut impl Read, out: &mut impl Write) -> io::Result<()> {
    if op == 0 {
        let declared = kind(u64::from_le_bytes(bytes(r)?));
        let word = Option::<F>::from(F::from_repr(bytes(r)?));
        let accepted = declared.zip(word).is_some_and(|(ty, v)| ty.contains(&v));
        return writeln!(out, "{}", u8::from(accepted));
    }
    let class = bytes::<1>(r)?[0];
    let cap = match class {
        0 => 512,
        1 => 17,
        2 => 0,
        _ => panic!("unknown source capacity"),
    };
    let used = usize::from(u16::from_le_bytes(bytes(r)?));
    let stored = usize::from(u16::from_le_bytes(bytes(r)?));
    assert!(stored <= cap);
    let mut storage = vec![0; cap];
    r.read_exact(&mut storage[..stored])?;
    let words: Option<Vec<F>> = storage.get(..used).and_then(|prefix| {
        if prefix.len() % 32 != 0 {
            return None;
        }
        prefix
            .chunks_exact(32)
            .map(|b| Option::from(F::from_repr(b.try_into().unwrap())))
            .collect()
    });
    match op {
        1 => {
            let k = u32::from_le_bytes(bytes(r)?);
            let rotation = i32::from_le_bytes(bytes(r)?);
            let x = Option::<F>::from(F::from_repr(bytes(r)?));
            let xn = Option::<F>::from(F::from_repr(bytes(r)?));
            let result = words
                .zip(x)
                .zip(xn)
                .and_then(|((v, x), xn)| instance_evaluation(&v, rotation, x, xn, k));
            match result {
                Some(value) => {
                    for byte in value.to_repr() {
                        write!(out, "{byte},")?;
                    }
                    writeln!(out)
                }
                None => writeln!(out, "x"),
            }
        }
        2 => {
            let ty = kind(u64::from_le_bytes(bytes(r)?));
            let rows = u32::from_le_bytes(bytes(r)?) as usize;
            let accepted = ty
                .zip(words)
                .is_some_and(|(t, v)| v.len() == rows && v.iter().all(|value| t.contains(value)));
            writeln!(out, "{}", u8::from(accepted))
        }
        _ => panic!("unknown operation"),
    }
}

fn main() -> io::Result<()> {
    let mut input = io::stdin().lock();
    let mut out = io::BufWriter::new(io::stdout().lock());
    let mut curve = [0; 1];
    while input.read(&mut curve)? == 1 {
        let op = bytes::<1>(&mut input)?[0];
        match curve[0] {
            0 => test::<Fq>(op, &mut input, &mut out)?,
            1 => test::<Fp>(op, &mut input, &mut out)?,
            _ => panic!("unknown curve"),
        }
    }
    Ok(())
}
