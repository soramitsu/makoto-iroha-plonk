//! Run one complete public IPA test in the standard reference interpreter.
use makoto_interp::{Interpreter, Limits, Outcome};
use std::{io, path::PathBuf};

fn main() {
    let package = PathBuf::from(std::env::args_os().nth(1).expect("conformance package"));
    let checked =
        kamotsu::load(&package).unwrap_or_else(|_| panic!("cannot check {}", package.display()));
    let vm = Interpreter::new(checked.program())
        .expect("valid Core")
        .with_limits(Limits {
            max_steps: 20_000_000_000,
            ..Limits::default()
        });
    let result = vm
        .run_entry_with_io(&mut io::stdin(), &mut io::stdout())
        .expect("interpreter execution");
    assert!(
        matches!(result.run.outcome, Outcome::Returned(_)),
        "{:?}",
        result.run.outcome
    );
    assert!(result.run.contracts_ok());
    assert_eq!(result.exit_status, Some(0));
}
