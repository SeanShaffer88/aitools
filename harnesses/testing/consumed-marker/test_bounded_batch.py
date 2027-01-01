import copy
import hashlib
import json
import unittest

from bounded_batch import Held, batch_schedule, compare_plan, recovery_plan


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def raw(value):
    return json.dumps(value, sort_keys=True).encode("utf-8")


def row(data):
    return {"bytes": len(data), "sha256": digest(data)}


def fixture(marker=True, missing=False):
    old = {"schema": 1, "directories": ["sample"], "files": {
        "sample/edit.txt": row(b"old"),
        "sample/keep.txt": row(b"keep"),
    }}
    if marker:
        old["files"]["sample/ready.marker"] = row(b"ready")
    new = copy.deepcopy(old)
    new["files"]["sample/edit.txt"] = row(b"newer")
    new["files"]["sample/add.txt"] = row(b"add")
    donor = copy.deepcopy(old)
    if marker and missing:
        del donor["files"]["sample/ready.marker"]
    contract = {
        "schema": 1,
        "old_roster_sha256": digest(raw(old)),
        "new_roster_sha256": digest(raw(new)),
        "replacements": ["sample/edit.txt"],
        "additions": ["sample/add.txt"],
        "optional_marker": {
            "path": "sample/ready.marker",
            "prior_evidence_sha256": digest(b"invented prior evidence"),
        } if marker else None,
    }
    return contract, old, new, donor


def run(values, repin=True):
    c, old, new, donor = values
    c = copy.deepcopy(c)
    if repin:
        c["old_roster_sha256"] = digest(raw(old))
        c["new_roster_sha256"] = digest(raw(new))
    contract_raw = raw(c)
    donor_raw = raw(donor)
    return compare_plan(contract_raw=contract_raw,
                        contract_sha256=digest(contract_raw),
                        old_raw=raw(old), new_raw=raw(new),
                        donor_raw=donor_raw, donor_sha256=digest(donor_raw))


class Tests(unittest.TestCase):
    def test_examples(self):
        for marker, missing in ((False, False), (True, False), (True, True)):
            result = run(fixture(marker, missing))
            self.assertEqual(result["copy_files"], 1)
            self.assertEqual(result["destination_files"], 4 if marker else 3)
            self.assertEqual(result["destination_bytes"], 17 if marker else 12)
            self.assertEqual(result["marker_present_in_observation"],
                             (not missing) if marker else None)
            for key in ("filesystem_verified", "execution_verified", "marker_consumption_verified"):
                self.assertIs(result[key], False)

    def test_refusals(self):
        edits = [
            lambda c,o,n,d: c["replacements"].append("sample/edit.txt"),
            lambda c,o,n,d: c["additions"].append("sample/ADD.txt"),
            lambda c,o,n,d: c["replacements"].append("sample/add.txt"),
            lambda c,o,n,d: c["optional_marker"].update(prior_evidence_sha256="x"),
            lambda c,o,n,d: c["optional_marker"].update(path="sample/edit.txt"),
            lambda c,o,n,d: n["files"].pop("sample/keep.txt"),
            lambda c,o,n,d: n["files"].update({"sample/keep.txt":row(b"different")}),
            lambda c,o,n,d: n["files"].update({"sample/other.txt":row(b"extra")}),
            lambda c,o,n,d: n["directories"].append("other"),
            lambda c,o,n,d: d["files"].update({"sample/edit.txt":row(b"bad")}),
            lambda c,o,n,d: d["files"].pop("sample/keep.txt"),
            lambda c,o,n,d: d["files"].update({"sample/add.txt":row(b"add")}),
            lambda c,o,n,d: d["directories"].clear(),
            lambda c,o,n,d: n["files"].update({"sample/KEEP.txt":row(b"keep")}),
            lambda c,o,n,d: n["files"].update({"sample":row(b"collision")}),
            lambda c,o,n,d: n["files"].update({"sample/../bad":row(b"bad")}),
            lambda c,o,n,d: n["files"].update({"sample/CON.txt":row(b"bad")}),
            lambda c,o,n,d: n["files"].update({"sample/stream:ads":row(b"bad")}),
            lambda c,o,n,d: n["files"]["sample/add.txt"].update(bytes=True),
            lambda c,o,n,d: n["files"]["sample/add.txt"].update(bytes=1.0),
            lambda c,o,n,d: n["files"]["sample/add.txt"].update(bytes=256*1024*1024+1),
            lambda c,o,n,d: n["files"]["sample/add.txt"].update(sha256="X"*64),
            lambda c,o,n,d: c.update(schema=True),
        ]
        for index, edit in enumerate(edits):
            with self.subTest(index=index):
                values = fixture()
                edit(*values)
                with self.assertRaises(Held):
                    run(values)

    def test_pins_and_duplicate_json(self):
        c, old, new, donor = fixture()
        new["files"]["sample/add.txt"] = row(b"changed")
        with self.assertRaises(Held):
            run((c, old, new, donor), repin=False)
        bad = raw(old).replace(b'"schema": 1', b'"schema": 1, "schema": 1')
        c["old_roster_sha256"] = digest(bad)
        contract = raw(c)
        with self.assertRaises(Held):
            compare_plan(contract_raw=contract, contract_sha256=digest(contract),
                         old_raw=bad, new_raw=raw(new),
                         donor_raw=raw(donor), donor_sha256=digest(raw(donor)))
        with self.assertRaises(Held):
            compare_plan(contract_raw=contract, contract_sha256="0"*64,
                         old_raw=bad, new_raw=raw(new),
                         donor_raw=raw(donor), donor_sha256=digest(raw(donor)))

    def test_batch_schedule(self):
        self.assertEqual(batch_schedule([("file",1)]*1025),
                         [(512,512,512),(512,512,512),(1,1,1)])
        self.assertEqual(batch_schedule([("dir",1)]*513),[(512,0,512),(1,0,1)])
        self.assertEqual(batch_schedule([("dir",2000),("file",3000),("file",8000)]),
                         [(2,1,5000),(1,1,8000)])
        self.assertEqual(batch_schedule([],max_files=1),[])
        for kwargs in ({"max_files":True},{"max_entries":512.0},{"max_milliseconds":5001}):
            with self.assertRaises(Held):
                batch_schedule([("file",1)],**kwargs)
        for value in (("file",True),("dir",-1),("other",1),("file",1.0)):
            with self.assertRaises(Held):
                batch_schedule([("file",1)]*512+[value])

    def test_recovery(self):
        base = dict(phase="verify", gate_failed=False, independent_admission=True,
                    copy_complete_receipt=True, old_control_preserved=True,
                    untouched_target=True)
        self.assertEqual(recovery_plan(**base),"restart-complete-readback-only")
        for key,value in (("gate_failed",True),("independent_admission",False),
                          ("old_control_preserved",False)):
            self.assertEqual(recovery_plan(**(base|{key:value})),"hold")
        for key,value in (("phase","copy"),("phase","payload"),
                          ("copy_complete_receipt",False),("untouched_target",False)):
            self.assertEqual(recovery_plan(**(base|{key:value})),"fresh-target-full-copy-required")
        with self.assertRaises(Held):
            recovery_plan(**(base|{"gate_failed":1}))


if __name__ == "__main__":
    unittest.main()
