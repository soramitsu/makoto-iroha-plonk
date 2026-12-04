//! Emit the verifier's static multiopening plan for the selected stock Vesta Direct descriptor.
use iroha_plonk::{
    keys::DescriptorBinding,
    pcs::multiopen::{PlannedQuery, SlotKind},
    protocol::Protocol,
};
use std::{error::Error, fs, path::PathBuf};
fn main() -> Result<(), Box<dyn Error>> {
    let arg = std::env::args_os().nth(1).ok_or("descriptor path")?;
    let b = DescriptorBinding::decode_v2(&fs::read(PathBuf::from(arg))?)?;
    let p = Protocol::new(b.descriptor())?;
    let plan = p.plan();
    println!("rotations {:?}", plan.rotations());
    for slot in plan.slots() {
        let kind = match slot.slot.kind {
            SlotKind::Advice => 0,
            SlotKind::Fixed => 1,
            SlotKind::PermutationProduct => 2,
            SlotKind::LookupProduct => 3,
            SlotKind::LookupPermutedInput => 4,
            SlotKind::LookupPermutedTable => 5,
            SlotKind::PermutationSigma => 6,
            SlotKind::Vanishing => 7,
            SlotKind::Random => 8,
            SlotKind::Instance => 9,
        };
        println!(
            "slot {} {} {} {:?}",
            kind, slot.slot.index, slot.set, slot.points
        );
    }
    for set in plan.sets() {
        println!("set {set:?}");
    }
    for query in plan.queries() {
        match query {
            PlannedQuery::First { slot, position } => println!("first {slot} {position}"),
            PlannedQuery::Repeat { of } => println!("repeat {of}"),
        }
    }
    Ok(())
}
