"""Drive stock Rust and native Makoto whole-proof admissions on generated Vesta Direct envelopes."""
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, replace
from pathlib import Path
import struct
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "vk"))
from build import build


@dataclass(frozen=True)
class Case:
    name: str
    kind: int
    desc: bytes
    vk: bytes
    column: bytes
    transcript: bytes
    params: bytes
    verdict: str = "verified"

    def packet(self):
        data = [self.desc, self.vk, self.column, self.transcript]
        return struct.pack("<B4H", self.kind, *(len(v) for v in data)) + b"".join(data) + self.params


def word(data, n, replacement):
    return data[:32*n] + replacement + data[32*n+32:]


def cases(stock):
    names = ["transfer", "full", "change"]
    params = (stock / "vesta-k13.params").read_bytes()
    clean = [Case(name, i, *((stock / f"{name}.{ext}").read_bytes()
                             for ext in ("descriptor", "vk", "inputs", "proof")), params)
             for i, name in enumerate(names)]
    yield from clean
    a, full, change = clean

    def edit(name, verdict, **updates):
        return replace(a, name=name, verdict=verdict, **updates)

    for name, owner in [("full", full), ("change", change)]:
        yield edit(f"{name} key under transfer identity", "descriptor" if name == "full" else "key",
                   vk=owner.vk, desc=owner.desc)
    yield edit("foreign selector activations", "key", vk=a.vk[:-1]+bytes([a.vk[-1] ^ 1]))
    yield edit("unsupported relation", "unsupported", kind=5)
    yield edit("partial public column", "instances", column=a.column[:-1])
    yield edit("noncanonical public scalar", "instances", column=word(a.column,0,b"\xff"*32))
    yield edit("short proof", "malformed", transcript=a.transcript[:-1])
    yield edit("trailing proof bytes", "malformed", transcript=a.transcript+b"\x00")
    for index, role in [(0,"advice"),(82,"combined quotient"),(88,"mask"),(89,"left")]:
        yield edit(f"identity {role} commitment", "malformed", transcript=word(a.transcript,index,bytes(32)))
    for index in [23, 83, 115, 116, 117]:
        yield edit(f"noncanonical proof word {index}", "malformed", transcript=word(a.transcript,index,b"\xff"*32))
    yield edit("wrong parameter degree", "parameters", params=bytes([12])+a.params[1:])
    yield edit("changed Lagrange basis", "parameters", params=a.params[:262148]+bytes([a.params[262148]^1])+a.params[262149:])
    def increment(raw):
        p = 2**254 + 45560315531419706090280762371685220353
        return ((int.from_bytes(raw,"little")+1)%p).to_bytes(32,"little")
    yield edit("changed public input", "invalid", column=word(a.column,0,increment(a.column[:32])))
    yield edit("changed terminal blind", "invalid", transcript=word(a.transcript,116,increment(a.transcript[3712:3744])))
    yield edit("validly encoded false folded generator", "invalid", transcript=word(a.transcript,117,a.vk[10:42]))
    yield edit("exchange same-geometry transfer and change proofs", "invalid", transcript=change.transcript)

    for i, name in enumerate(("authorization", "usage"), 3):
        profile = Case(name, i, *((stock / f"{name}.{ext}").read_bytes()
                                 for ext in ("descriptor","vk","inputs","proof")),
                       (stock / "vesta-k12.params").read_bytes())
        yield profile
        def kaigi(label, verdict, **changes):
            return replace(profile, name=f"{name} {label}", verdict=verdict, **changes)
        words = len(profile.transcript)//32
        q = words - 32
        other = "usage" if name == "authorization" else "authorization"
        yield kaigi("foreign key", "key", vk=(stock/f"{other}.vk").read_bytes())
        yield kaigi("crossed descriptor", "descriptor", desc=(stock/f"{other}.descriptor").read_bytes())
        yield kaigi("corrupted selector", "key", vk=profile.vk[:-1]+bytes([profile.vk[-1]^1]))
        yield kaigi("changed public column", "invalid", column=word(profile.column,0,increment(profile.column[:32])))
        yield kaigi("noncanonical instance", "instances", column=word(profile.column,0,b"\xff"*32))
        yield kaigi("wrong statement rows","instances",column=(stock/f"{other}.inputs").read_bytes())
        yield kaigi("wrong setup","parameters",params=bytes([13])+profile.params[1:])
        yield kaigi("truncated","malformed",transcript=profile.transcript[:-32])
        yield kaigi("trailing","malformed",transcript=profile.transcript+b"\x00")
        yield kaigi("crossed proof","malformed",transcript=(stock/f"{other}.proof").read_bytes())
        for index, role in [(0,"advice"),(q,"combined quotient"),(q+4,"mask")]:
            yield kaigi(f"identity {role}", "malformed", transcript=word(profile.transcript,index,bytes(32)))
        for index in (23, q+1, words-2, words-1):
            yield kaigi(f"noncanonical word {index}","malformed",transcript=word(profile.transcript,index,b"\xff"*32))
        yield kaigi("wrong terminal blind","invalid",transcript=word(profile.transcript,words-2,increment(profile.transcript[-64:-32])))
        yield kaigi("false generator","invalid",transcript=word(profile.transcript,words-1,profile.vk[10:42]))


def run(case, rust, native, stock):
    packet=case.packet()
    def result(cmd):
        p=subprocess.run(cmd,input=packet,capture_output=True,check=True)
        return p.stdout.decode().strip()
    reference=result([rust,stock])
    actual=result([native])
    wanted="verified" if case.verdict=="verified" else "reject"
    if reference != wanted or actual != case.verdict:
        raise AssertionError(f"{case.name}: Rust={reference}, Makoto={actual}, expected {case.verdict}")
    return f"{case.name}: {actual}"


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stock",type=Path,required=True)
    parser.add_argument("--kamotsu",type=Path,required=True)
    parser.add_argument("--core-rlib",type=Path)
    parser.add_argument("--rust-reference",type=Path)
    parser.add_argument("--workers",type=int,default=2)
    args=parser.parse_args()
    if args.workers < 1 or not (args.core_rlib or args.rust_reference):
        parser.error("supply a positive worker count and either --core-rlib or --rust-reference")
    with tempfile.TemporaryDirectory(prefix="pipa-whole-") as tmp:
        ref=args.rust_reference
        if not ref:
            ref=Path(tmp)/"reference"
            build(args.core_rlib,HERE/"reference.rs",ref,["iroha_plonk","iroha_pasta","ff"])
        subprocess.run([args.kamotsu,"--package",HERE,"build"],check=True)
        suite=list(cases(args.stock))
        with ThreadPoolExecutor(max_workers=args.workers) as pool:
            jobs=[pool.submit(run,c,ref,HERE/"target/debug/whole_vectors",args.stock) for c in suite]
            for job in as_completed(jobs):
                print(job.result(),flush=True)
        print(f"Matched all {len(suite)} stock PLONK admission cases.")


if __name__=="__main__":
    main()
