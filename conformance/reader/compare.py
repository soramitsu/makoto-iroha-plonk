"""Compare challenges, canonical decoding, read offsets and completion with the Rust verifier."""
import argparse
import importlib.util
from pathlib import Path
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("helpers", HERE.parent / "compare.py")
helpers = importlib.util.module_from_spec(spec)
spec.loader.exec_module(helpers)


def cases():
    primes = (2**254 + 45560315531419706090280762371685220353,
              2**254 + 45560315531506369815346746415080538113)
    def word(v):
        return v.to_bytes(32, "little")

    for lane in range(2):
        # Compressed generator uses x=-1 and the even root y=2.
        generator = word(primes[lane]-1)
        scalar_prime = primes[1-lane]
        scenarios = [
            ([0,0,8], b""), ([5,6,0,7,0], b""), ([4,0,4,0], b""),
            ([8,1,2,3,8,0], generator + word(scalar_prime-1) + bytes(32)),
            ([1,0,2,0,3,8,0], word(0) + word(scalar_prime) + bytes([255])*32),
            ([1,3,8,0], generator + generator),
            ([0,2,3,2,8,0], word(0) + word(0) + word(257) + b"x"),
            ([3,1,8,0], word(0) + generator),
            ([1,0,8], word(primes[lane])), ([2,0,8], word(2**255)),
        ]
        for n in (0,1,31,32,33,63):
            scenarios.append(([2,8,3,8,0], bytes(n)))
        for domain in (b"pipa-rb1", b"pipa-as1"):
            for ops, data in scenarios:
                yield bytes((lane,len(ops),len(data)))+domain+bytes(ops)+data, len(ops)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--kamotsu",type=Path,required=True)
    parser.add_argument("--plonk-rlib",type=Path,required=True)
    parser.add_argument("--interpreter",type=Path,help="reference interpreter with a larger step budget")
    args=parser.parse_args()
    compiler=args.kamotsu.resolve(strict=True)
    with tempfile.TemporaryDirectory() as tmp:
        rust=Path(tmp)/"reference"
        helpers.build_oracle(args.plonk_rlib.resolve(strict=True),rust,HERE/"reference.rs")
        subprocess.run([compiler,"--package",HERE,"build"],check=True)
        all_cases=list(cases())
        golden=[subprocess.check_output([rust],input=data) for data,_ in all_cases]
        for name,command in [("Native",[HERE/"target/debug/reader_vectors"]),
                             ("Interpreter",[args.interpreter.resolve(strict=True),HERE] if args.interpreter else [compiler,"--package",HERE,"run"])]:
            for (data,steps),expected in zip(all_cases,golden,strict=True):
                got=subprocess.run(command,input=data,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
                assert got.returncode==0 and len(expected.splitlines())==steps and got.stdout==expected, (name,data[:11],got.stderr.decode(errors="replace")[-500:])
            print(f"{name} matched {sum(n for _,n in all_cases)} Rust operations in {len(all_cases)} complete streams.",flush=True)

if __name__=="__main__":
    main()
