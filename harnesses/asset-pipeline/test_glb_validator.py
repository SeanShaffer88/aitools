"""Pure local fixture tests. No Node runtime or vendor package is loaded."""
import hashlib
import json
from pathlib import Path
import runpy
import struct
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
TOOL = ROOT / "tools/asset-pipeline/glb-validator"
MOD = runpy.run_path(str(TOOL / "validate-glb.py"))

def glb(raw_json, binary=None):
    raw_json += b" " * (-len(raw_json) % 4)
    chunks = struct.pack("<I4s", len(raw_json), b"JSON") + raw_json
    if binary is not None:
        binary += b"\x00" * (-len(binary) % 4)
        chunks += struct.pack("<I4s", len(binary), b"BIN\x00") + binary
    return struct.pack("<4sII", b"glTF", 2, len(chunks) + 12) + chunks

def triangle():
    # Original synthetic three vertices, no texture, external resource, or model file.
    data = {"asset":{"version":"2.0"},"scene":0,"scenes":[{"nodes":[0]}],
        "nodes":[{"mesh":0}],"meshes":[{"primitives":[{"attributes":{"POSITION":0}}]}],
        "buffers":[{"byteLength":36}],"bufferViews":[{"buffer":0,"byteLength":36,"target":34962}],
        "accessors":[{"bufferView":0,"componentType":5126,"count":3,"type":"VEC3",
            "min":[0,0,0],"max":[1,1,0]}]}
    return glb(json.dumps(data,separators=(",",":")).encode("ascii"),struct.pack("<9f",0,0,0,1,0,0,0,1,0))

def report(errors=0,warnings=0,infos=0,truncated=False):
    counts=[errors,warnings,infos,0]
    return {"validatorVersion":"2.0.0-dev.3.10","report":{"issues":{
        "numErrors":errors,"numWarnings":warnings,"numInfos":infos,"numHints":0,
        "truncated":truncated,"messages":[{"severity":s,"code":"SYNTHETIC","message":"synthetic"}
            for s,n in enumerate(counts) for _ in range(n)]}}}

class PureValidation(unittest.TestCase):
    def test_exact_published_source_bytes(self):
        for name,pin in {
            "validate-glb.py":"1817F680F4C3E3FCD903E832D7AA3FA4590AE088002BACA10CCCAFA1E4AE0892",
            "validator-child.mjs":"24602DDEC341D8A429CD277EB317CD3ABF87207B80EC7A69DB7F1958FDA3036B",
        }.items():
            self.assertEqual(hashlib.sha256((TOOL/name).read_bytes()).hexdigest().upper(),pin)
    def test_good_container(self):
        MOD["preflight"](triangle())
    def test_bad_containers(self):
        for data,reason in [(triangle()[:-4],"GLB_HEADER"),
            (glb(b'[]'),"GLB_JSON_OBJECT_REQUIRED"),
            (glb(b'{"a":1,"a":2}'),"DUPLICATE_JSON_KEY"),
            (glb(b'{"nested":{"u\\u0072i":"data:application/octet-stream;base64,AAAA"}}'),"URI_FIELD_REFUSED"),
            (glb(b'{"uri":"https://example.invalid/resource"}'),"URI_FIELD_REFUSED"),
            (glb(b'{"uri":"../resource.bin"}'),"URI_FIELD_REFUSED"),
            (glb(b'{"x":NaN}'),"NONFINITE_JSON")]:
            with self.subTest(reason=reason),self.assertRaisesRegex(MOD["Refused"],reason):MOD["preflight"](data)
    def test_score(self):
        for obj,want in [(report(),"valid"),(report(infos=1),"valid"),(report(errors=1),"invalid"),
            (report(warnings=1),"review-required"),(report(truncated=True),"review-required")]:
            with self.subTest(want=want):self.assertEqual(MOD["score"](obj)[0],want)
        bad=report(errors=1);bad["report"]["issues"]["messages"]=[]
        with self.assertRaisesRegex(MOD["Failed"],"VALIDATOR_REPORT_INVALID"):MOD["score"](bad)
    def test_path_syntax(self):
        self.assertEqual(MOD["path_parts"](r"D:\scratch\triangle.glb"),("D:\\",["scratch","triangle.glb"]))
        for bad in ("triangle.glb",r"\\server\share\file.glb",r"D:\scratch\..\triangle.glb",r"D:\scratch\triangle.glb:stream"):
            with self.subTest(path=bad),self.assertRaises(MOD["Refused"]):MOD["path_parts"](bad)

if __name__ == "__main__":
    if len(sys.argv)==3 and sys.argv[1]=="--write-fixture":
        p=Path(sys.argv[2])
        if p.suffix.lower()!=".glb" or not p.is_absolute():raise SystemExit("Use an explicit absolute new .glb path.")
        data=triangle()
        with p.open("xb") as f:f.write(data)
        print(hashlib.sha256(data).hexdigest())
    else:unittest.main()
