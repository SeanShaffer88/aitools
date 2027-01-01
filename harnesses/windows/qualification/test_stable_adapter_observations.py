import copy
import unittest
from stable_adapter_observations import validate, MAX_ADAPTERS, MAX_ROUTES


def fixture(indices=(23, 39, 61)):
    expected = [
        {"guid": f"00000000-0000-4000-8000-00000000000{i}",
         "pnp": f"SYNTHETIC\\DEVICE\\{i}", "name": f"Test adapter {i}",
         "description": f"Synthetic pseudo {i}", "role": "pseudo"} for i in range(1, 4)
    ]
    expected.append({"guid":"00000000-0000-4000-8000-000000000004",
        "pnp":"SYNTHETIC\\LOOPBACK", "name":"Test loopback",
        "description":"Synthetic loopback", "role":"loopback"})
    rows = []
    for pin, index in zip(expected, (*indices, 9)):
        rows.append({k:v for k,v in pin.items() if k != "role"} |
                    {"index":index,"status":"Up","hardware":False,"media":"Connected"})
    rows.append({"guid":"00000000-0000-4000-8000-000000000005",
        "pnp":"SYNTHETIC\\DISCONNECTED", "name":"Test physical",
        "description":"Synthetic disconnected hardware","index":30,
        "status":"Disconnected","hardware":True,"media":"Disconnected"})
    snapshot = {"adapters":rows, "addresses":[{"index":9,"address":"127.0.0.1"},
        {"index":30,"address":"192.0.2.2"}], "routes":[{"index":9,"prefix":"127.0.0.0/8"},
        {"index":30,"prefix":"192.0.2.0/24"}], "rasClear":True,"mappedSharesClear":True}
    return expected,snapshot


class AdapterTests(unittest.TestCase):
    def test_valid_and_new_boot_indices(self):
        for indices in [(23,39,61),(43,57,72)]:
            e,s=fixture(indices)
            self.assertEqual(validate(e,s,copy.deepcopy(s)),{"status":"observed",
                "activePseudoCount":3,"approvedActivePseudoIndices":sorted(indices)})

    def test_zero_active_pseudo(self):
        e,s=fixture()
        for row in s["adapters"][:3]:
            row.update(status="Disconnected",media="Disconnected")
        self.assertEqual(validate(e,s,s)["activePseudoCount"],0)

    def test_pinned_identity_mutations(self):
        for name,value in [("guid","00000000-0000-4000-8000-000000000009"),
                           ("pnp","SYNTHETIC\\OTHER"),("name","Wrong"),
                           ("description","Wrong"),("hardware",True)]:
            e,s=fixture();s["adapters"][0][name]=value
            self.assertEqual(validate(e,s,s)["status"],"held")

    def test_duplicate_identity_and_index(self):
        for key in ("guid","pnp","name","index"):
            e,s=fixture();s["adapters"][1][key]=s["adapters"][0][key]
            self.assertEqual(validate(e,s,s)["code"],"adapter-duplicate")

    def test_case_variant_duplicate(self):
        for key in ("pnp","name"):
            e,s=fixture();s["adapters"][1][key]=s["adapters"][0][key].swapcase()
            self.assertEqual(validate(e,s,s)["code"],"adapter-duplicate")
    def test_unknown_and_partial_active(self):
        e,s=fixture();s["adapters"][-1].update(status="Up",media="Connected")
        self.assertEqual(validate(e,s,s)["code"],"unexpected-active-adapter")
        e,s=fixture();s["adapters"][0]["status"]="Unknown"
        self.assertEqual(validate(e,s,s)["code"],"adapter-state-unknown")
        e,s=fixture();s["adapters"][0].update(status="Down",media="Disconnected")
        self.assertEqual(validate(e,s,s)["code"],"partial-active-set")

    def test_false_and_unknown_metadata(self):
        for key,value in [("hardware",0),("index",True),("media",None),("status",None)]:
            e,s=fixture();s["adapters"][0][key]=value
            self.assertEqual(validate(e,s,s)["status"],"held")
        e,s=fixture();s["rasClear"]=1
        self.assertEqual(validate(e,s,s)["code"],"session-or-mapping")
        e,s=fixture();s["mappedSharesClear"]=False
        self.assertEqual(validate(e,s,s)["code"],"session-or-mapping")

    def test_missing_expected(self):
        e,s=fixture();s["adapters"].pop(0)
        self.assertEqual(validate(e,s,s)["code"],"adapter-identity")

    def test_pseudo_address_or_route_even_inactive(self):
        for inactive in (False,True):
            e,s=fixture()
            if inactive:
                for row in s["adapters"][:3]:row.update(status="Down",media="Disconnected")
            s["addresses"].append({"index":23,"address":"192.0.2.1"})
            self.assertEqual(validate(e,s,s)["code"],"pseudo-address")
            s["addresses"].pop()
            s["routes"].append({"index":23,"prefix":"192.0.2.0/24"})
            self.assertEqual(validate(e,s,s)["code"],"pseudo-route")

    def test_default_and_unknown_route(self):
        for prefix in ("0.0.0.0/0","::/0"):
            e,s=fixture();s["routes"].append({"index":30,"prefix":prefix})
            self.assertEqual(validate(e,s,s)["code"],"default-route")
        e,s=fixture();s["routes"].append({"index":99,"prefix":"192.0.2.0/24"})
        self.assertEqual(validate(e,s,s)["code"],"unknown-route-index")
        e,s=fixture();s["addresses"].append({"index":99,"address":"192.0.2.1"})
        self.assertEqual(validate(e,s,s)["code"],"unknown-address-index")

    def test_transition_and_reuse(self):
        e,s=fixture();t=copy.deepcopy(s)
        t["adapters"][0]["index"],t["adapters"][1]["index"]=39,23
        self.assertEqual(validate(e,s,t)["code"],"snapshot-transition")
        t=copy.deepcopy(s);t["adapters"][0]["index"]=25
        self.assertEqual(validate(e,s,t)["code"],"snapshot-transition")
        t=copy.deepcopy(s);t["addresses"][1]["address"]="192.0.2.3"
        self.assertEqual(validate(e,s,t)["code"],"snapshot-transition")
        t=copy.deepcopy(s);t["adapters"][-1]["guid"]="00000000-0000-4000-8000-000000000009"
        self.assertEqual(validate(e,s,t)["code"],"snapshot-transition")

    def test_order_is_not_identity(self):
        e,s=fixture();t=copy.deepcopy(s)
        for key in ("adapters","addresses","routes"):t[key].reverse()
        self.assertEqual(validate(e,s,t)["status"],"observed")

    def test_schema_bounds_and_no_raw_failure(self):
        e,s=fixture();s["adapters"]=[s["adapters"][0]]*(MAX_ADAPTERS+1)
        self.assertEqual(validate(e,s,s)["code"],"adapter-limit")
        e,s=fixture();s["routes"]=[s["routes"][0]]*(MAX_ROUTES+1)
        self.assertEqual(validate(e,s,s)["code"],"network-row-limit")
        e,s=fixture();s["adapters"][0]["pnp"]="DO_NOT_DISCLOSE"
        self.assertNotIn("DO_NOT_DISCLOSE",repr(validate(e,s,s)))
        e,s=fixture();e[0]["guid"]="unknown"
        self.assertEqual(validate(e,s,s)["code"],"expected-schema")


if __name__ == "__main__":
    unittest.main()
