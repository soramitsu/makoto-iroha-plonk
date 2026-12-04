"""Compare each decoded descriptor operand with stock Iroha Rust."""
import argparse
from pathlib import Path
import struct
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
NAMES = ("transfer", "full", "change")


def checksum(data):
    crc = (1 << 64) - 1
    for byte in data:
        crc ^= byte
        for _ in range(8):
            crc = (crc >> 1) ^ (0xc96c5795d7870f42 if crc & 1 else 0)
    return crc ^ ((1 << 64) - 1)


def records(raws, projections):
    def packet(kind, op, buf, start, end):
        return struct.pack("<BBIII", kind, op, len(buf), start, end) + buf
    for i, raw in enumerate(raws):
        yield f"projection-{i}", packet(i, 1, b"abc"+raw+b"tail", 3, 3+len(raw)), projections[i]
        for j, alt in enumerate(raws):
            yield f"kind-{i}-input-{j}", packet(i, 0, alt, 0, len(alt)), b"1," if raw == alt else b"0,"
        bad = bytearray(raw)
        bad[128] ^= 1
        bad[31:39] = checksum(bad[40:]).to_bytes(8, "little")
        yield f"valid-crc-foreign-{i}", packet(i, 0, bad, 0, len(raw)), b"0,"
    raw = raws[0]
    for name, b, start, end in [
        ("short",raw,0,len(raw)-1), ("trailing",raw+b"?",0,len(raw)+1),
        ("schema",raw[:15]+bytes([raw[15]^1])+raw[16:],0,len(raw)),
        ("crc",raw[:31]+bytes([raw[31]^1])+raw[32:],0,len(raw)),
        ("layout",raw[:39]+b"\x00"+raw[40:],0,len(raw)),
        ("reverse-span",raw,2,1),("oversized-span",raw,0,20001),
    ]:
        yield name, packet(0,0,b,start,end),b"0,"
    yield "unknown-relation", packet(5,0,raw,0,len(raw)), b"0,"


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--kamotsu",type=Path,required=True)
    ap.add_argument("--rustc", default="rustc", help="compiler matching the --plonk-rlib artifact")
    ap.add_argument("--plonk-rlib",type=Path,required=True)
    ap.add_argument("--stock",type=Path,required=True,help="directory from conformance/vk/material.rs")
    ap.add_argument("--kaigi-registry", type=Path, help="Iroha kaigi_registry_v1 directory for both deployed Kaigi circuits")
    ap.add_argument("--interpreter",type=Path,help="reference runner from ../ipa with extended step allowance")
    ap.add_argument("--backend",choices=["native","interpreter","both"],default="both")
    args=ap.parse_args()
    compiler=args.kamotsu.resolve(strict=True)
    artifact=args.plonk_rlib.resolve(strict=True)
    paths=[args.stock/f"{name}.descriptor" for name in NAMES]
    if args.kaigi_registry:
        paths.extend(args.kaigi_registry / f"{name}.descriptor" for name in ("authorization", "usage"))
    with tempfile.TemporaryDirectory() as tmp:
        oracle=Path(tmp)/"oracle"
        subprocess.run([args.rustc,"--edition=2024","-L",f"dependency={artifact.parent}","--extern",
                        f"iroha_plonk={artifact}", HERE/"reference.rs","-o",oracle],check=True)
        projections=[subprocess.check_output([oracle,path]) for path in paths]
    all_records=list(records([p.read_bytes() for p in paths],projections))
    for backend in ("native","interpreter"):
        if args.backend not in (backend,"both"): continue
        if backend=="native":
            subprocess.run([compiler,"--package",HERE,"build"],check=True)
            command=[HERE/"target/debug/descriptor_vectors"]
        else:
            command=[args.interpreter.resolve(strict=True),HERE] if args.interpreter else [compiler,"--package",HERE,"run"]
        for label, request, expected in all_records:
            proc=subprocess.run(command,input=request,stdout=subprocess.PIPE,check=True)
            if proc.stdout!=expected:
                raise AssertionError(f"{label}: Rust produced {len(expected)} bytes, Makoto {len(proc.stdout)}")
        print(f"{backend} matched {len(all_records)} admission/typed projection cases "
              f"({sum(x.count(b',') for x in projections)} projected values).",flush=True)


if __name__=="__main__":
    main()
