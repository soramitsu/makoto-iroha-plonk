//! Emit the ordered typed projection of an admitted stock confidential descriptor.
use iroha_plonk::cs::{
    descriptor::{ColumnKindV1, ExprNodeV1, ExprV1},
    descriptor_v2::CircuitDescriptorV2,
};
use std::{
    fs,
    io::{self, Write},
};

fn expressions(out: &mut Vec<u64>, list: &[ExprV1]) {
    out.push(list.len() as u64);
    for expr in list {
        out.push(expr.len() as u64);
        for node in expr {
            use ExprNodeV1::*;
            match node {
                Constant(v) | Scaled(v) => {
                    out.push(if matches!(node, Constant(_)) { 0 } else { 7 });
                    out.extend(v.iter().copied().map(u64::from));
                }
                Fixed(i) => out.extend([1, (*i).into()]),
                Advice(i) => out.extend([2, (*i).into()]),
                Instance(i) => out.extend([3, (*i).into()]),
                Negated => out.push(4),
                Sum => out.push(5),
                Product => out.push(6),
                InstanceCell(c, r) => out.extend([8, (*c).into(), (*r).into()]),
            }
        }
    }
}

fn main() -> Result<(), Box<dyn std::error::Error>> {
    let path = std::env::args_os()
        .nth(1)
        .ok_or("descriptor file required")?;
    let raw = fs::read(path)?;
    let d = CircuitDescriptorV2::decode(&raw)?;
    assert_eq!(d.encode()?, raw);
    let mut out = vec![1u64];
    out.extend(d.digest()?.map(u64::from));
    out.extend(d.params_digest.map(u64::from));
    out.extend([
        d.k.into(),
        d.degree.into(),
        d.blinding_factors.into(),
        d.permutation_chunk_len.into(),
        d.quotient_pieces.into(),
        d.num_fixed_columns.into(),
        d.num_advice_columns.into(),
        d.selectors.compress.into(),
        d.selectors.first_column.into(),
        d.instance_lengths.len() as u64,
    ]);
    for (len, ty) in d.instance_lengths.iter().zip(&d.instance_types) {
        out.extend([(*len).into(), ty.code()]);
    }
    for queries in [&d.fixed_queries, &d.advice_queries, &d.instance_queries] {
        out.push(queries.len() as u64);
        for q in queries {
            out.extend([q.column.into(), u64::from(q.rotation as u32)]);
        }
    }
    out.push(d.selectors.entries.len() as u64);
    for s in &d.selectors.entries {
        out.extend([
            u64::from(s.max_degree),
            u64::from(s.combination),
            u64::from(s.root),
        ]);
    }
    out.push(d.permutation.len() as u64);
    for p in &d.permutation {
        let kind = match p.kind {
            ColumnKindV1::Advice => 0,
            ColumnKindV1::Fixed => 1,
            ColumnKindV1::Instance => 2,
        };
        out.extend([kind, p.index.into()]);
    }
    out.push(d.gates.len() as u64);
    for g in &d.gates {
        expressions(&mut out, g);
    }
    out.push(d.lookups.len() as u64);
    for l in &d.lookups {
        expressions(&mut out, &l.inputs);
        expressions(&mut out, &l.tables);
    }
    let mut stdout = io::BufWriter::new(io::stdout().lock());
    for value in out {
        write!(stdout, "{value},")?;
    }
    Ok(())
}
