"""Synthetic source-delivery gate fixtures; no PAF tools or real vendor files."""
import copy
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

TOOL = Path(__file__).resolve().parents[2] / "tools" / "portableapps" / "source-delivery.py"
spec = importlib.util.spec_from_file_location("paf_source_delivery", TOOL)
gate = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gate)


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(value if isinstance(value, bytes) else json.dumps(value, sort_keys=True).encode())
    return {"bytes": path.stat().st_size, "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}


class Fixture:
    def __init__(self, root, profile="installer-only"):
        self.root = root
        self.profile = profile
        self.sources = root / "source"
        self.origins = root / "origins"
        self.readback = root / "readback"
        self.modules = root / "modules"
        for folder in (self.sources, self.origins, self.readback, self.modules):
            folder.mkdir()
        self.plan_path = root / "plan.json"
        self.preflight_plan_path = root / "preflight-plan.json"
        self.preflight_receipt_path = root / "preflight-receipt.json"
        self.initial_sources = root / "initial-source"
        self.inventory_path = root / "inventory.json"
        self.package = root / "synthetic.paf.exe"
        self.package_row = write(self.package, b"not an executable; invented package fixture")
        self.config = root / "installer.ini"
        config_data = b"[Source]\nIncludeInstallerSource=true\n"
        write(self.config, config_data)
        self.payload = [{"path": "App/payload.txt", **write(self.readback / "App/payload.txt", b"approved app payload")}]
        self.readback_rows = [{**self.payload[0], "role": "approved-payload"}, {"path": "App/AppInfo/installer.ini", "role": "installer-resource", **write(self.readback / "App/AppInfo/installer.ini", config_data)}]
        self.plan = {"schema": 1, "phase": "preflight", "preflight_plan_sha256": None, "profile": profile, "review_id": "synthetic-source-review", "origins": [], "components": [], "unresolved_components": [], "payload_roots": ["App"]}
        self.containers = [{"id": "installer", "role": "vendor-installer", "path": "@package", "sha256": self.package_row["sha256"]}]
        self.module_rows = []
        self.installer_pin = self.component("installer", "vendor-installer", "vendor-raw", "installer", b"synthetic installer source origin")
        self.launcher_pin = None
        if profile != "installer-only":
            role = "vendor-launcher" if profile.endswith("vendor-launcher") else "first-party-launcher"
            kind = "vendor-raw" if role == "vendor-launcher" else "first-party-source"
            launcher = write(self.readback / "ExamplePortable.exe", b"MZ synthetic root launcher")
            self.readback_rows.append({"path": "ExamplePortable.exe", "role": "launcher", **launcher})
            self.containers.append({"id": "launcher", "role": role, "path": "ExamplePortable.exe", "sha256": launcher["sha256"]})
            pin = self.component("launcher", role, kind, "launcher", b"synthetic launcher origin")
            if kind == "vendor-raw":
                self.launcher_pin = pin
        self.component("plugin", "covered-module", "exact-source", "installer", b"synthetic separately reviewed module source origin")
        self.sync()

    def component(self, ident, role, kind, container, origin_data):
        origin_path = ident + ".origin"
        origin = write(self.origins / origin_path, origin_data)
        self.plan["origins"].append({"id": ident, "kind": kind, "version": "synthetic-1", "source_commit": "a" * 40 if kind == "first-party-source" else None, "path": origin_path, **origin})
        members = []
        for purpose in ("source", "license", "notice", "build-input"):
            name = f"{ident}/{purpose}.txt"
            data = f"invented {ident} {purpose}".encode()
            row = write(self.sources / name, data)
            write(self.readback / "Other/Source" / name, data)
            members.append({"path": name, "kind": purpose, **row})
            self.readback_rows.append({"path": "Other/Source/" + name, "role": "source-delivery", **row})
        self.plan["components"].append({"id": ident, "role": role, "origin": ident, "license": "GPL-2.0-or-later" if role in {"vendor-installer", "vendor-launcher"} else "SYNTHETIC-REVIEWED-NOT-A-LICENSE", "files": members})
        mod = f"{container}/{ident}.bin"
        self.module_rows.append({"path": mod, "container": container, "component": ident, "readback_path": None, **write(self.modules / mod, b"invented module " + ident.encode())})
        return origin["sha256"]

    def sync(self, preserve_preflight=False):
        if preserve_preflight:
            initial_row = {"bytes": self.preflight_plan_path.stat().st_size, "sha256": hashlib.sha256(self.preflight_plan_path.read_bytes()).hexdigest()}
        else:
            initial = copy.deepcopy(self.plan)
            initial["phase"] = "preflight"
            initial["preflight_plan_sha256"] = None
            initial_row = write(self.preflight_plan_path, initial)
            if self.initial_sources.exists():
                shutil.rmtree(self.initial_sources)
            shutil.copytree(self.sources, self.initial_sources)
            source_count = len({row["path"] for part in initial["components"] for row in part["files"]})
            write(self.preflight_receipt_path, {"status": "source-preflight-only", "profile": self.profile, "plan_sha256": initial_row["sha256"], "source_file_count": source_count, "snapshot_verified": True, "compiled_modules_verified": False, "release_authorized": False})
        final_plan = copy.deepcopy(self.plan)
        final_plan["phase"] = "final"
        final_plan["preflight_plan_sha256"] = initial_row["sha256"]
        plan_row = write(self.plan_path, final_plan)
        payload_record = {"path": "approved.json", **write(self.origins / "approved.json", {"schema": 1, "files": self.payload})}
        receipt = {"schema": 1, "review_id": "synthetic independent reviewer", "inspector_id": "invented inert inspector", "scope": "complete-code-bearing-members-and-source-correspondence-reviewed", "package_sha256": self.package_row["sha256"], "plan_sha256": plan_row["sha256"], "preflight_plan_sha256": initial_row["sha256"], "preflight_receipt_sha256": hashlib.sha256(self.preflight_receipt_path.read_bytes()).hexdigest(), "readback_sha256": gate.canonical_hash(self.readback_rows), "containers_sha256": gate.canonical_hash(self.containers), "modules_sha256": gate.canonical_hash(self.module_rows), "payload_record_sha256": payload_record["sha256"]}
        inspector_receipt = {"path": "inspector.json", **write(self.origins / "inspector.json", receipt)}
        self.inventory = {"schema": 1, "profile": self.profile, "plan_sha256": plan_row["sha256"], "package": self.package_row, "readback": self.readback_rows, "containers": self.containers, "modules": self.module_rows, "payload_record": payload_record, "inspector_receipt": inspector_receipt}
        write(self.inventory_path, self.inventory)

    def preflight(self):
        return gate.preflight(self.preflight_plan_path, self.sources, self.origins, self.profile, self.installer_pin, self.launcher_pin, self.config)

    def final(self):
        return gate.final(self.plan_path, self.sources, self.origins, self.profile, self.installer_pin, self.launcher_pin, self.preflight_plan_path, self.initial_sources, self.preflight_receipt_path, self.config, self.package, self.readback, self.modules, self.inventory_path)


class SourceDeliveryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="paf-source-fixture-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).absolute()

    def fixture(self, profile="installer-only"):
        path = self.root / profile.replace("+", "-")
        path.mkdir()
        return Fixture(path, profile)

    def test_all_three_explicit_profiles_match_only_bytes(self):
        for profile in gate.PROFILES:
            f = self.fixture(profile)
            f.preflight()
            result = f.final()
            self.assertEqual(result["status"], "byte-inventory-match")
            self.assertFalse(result["license_clearance"])
            self.assertFalse(result["native_qualified"])
            self.assertFalse(result["release_authorized"])

    def test_unresolved_module_blocks_preflight(self):
        f = self.fixture(); f.plan["unresolved_components"] = ["unknown native plugin"]; f.sync()
        with self.assertRaises(gate.Hold): f.preflight()

    def test_source_disabled_blocks(self):
        f = self.fixture(); write(f.config, b"[Source]\nIncludeInstallerSource=false\n")
        with self.assertRaises(gate.Hold): f.preflight()

    def test_unknown_license_blocks(self):
        f = self.fixture(); f.plan["components"][0]["license"] = "NOASSERTION"; f.sync()
        with self.assertRaises(gate.Hold): f.preflight()

    def test_wrong_vendor_raw_pin_blocks(self):
        f = self.fixture(); f.installer_pin = "0" * 64
        with self.assertRaises(gate.Hold): f.preflight()

    def test_wrong_raw_origin_bytes_blocks(self):
        f = self.fixture(); write(f.origins / "installer.origin", b"changed")
        with self.assertRaises(gate.Hold): f.preflight()

    def test_missing_notice_source_delivery_blocks(self):
        f = self.fixture(); (f.sources / "installer/notice.txt").unlink()
        with self.assertRaises((gate.Hold, OSError)): f.preflight()

    def test_changed_source_bytes_blocks(self):
        f = self.fixture(); write(f.sources / "installer/source.txt", b"changed")
        with self.assertRaises(gate.Hold): f.preflight()

    def test_executable_disguised_as_source_blocks_even_with_matching_hash(self):
        f = self.fixture(); new = write(f.sources / "installer/source.txt", b"MZ disguised")
        f.plan["components"][0]["files"][0].update(new); f.sync()
        with self.assertRaises(gate.Hold): f.preflight()

    def test_unknown_source_file_blocks(self):
        f = self.fixture(); write(f.sources / "unknown.txt", b"not planned")
        with self.assertRaises(gate.Hold): f.preflight()

    def test_case_colliding_source_plan_row_blocks(self):
        f = self.fixture(); row = copy.deepcopy(f.plan["components"][0]["files"][0]); row["path"] = row["path"].upper()
        f.plan["components"][0]["files"].append(row); f.sync()
        with self.assertRaises(gate.Hold): f.preflight()

    def test_snapshot_cannot_be_the_live_source_tree(self):
        f = self.fixture(); _, _, _, expected = f.preflight()
        with self.assertRaises(gate.Hold): gate.verify_snapshot(f.sources, f.sources, expected)

    def test_traversal_source_path_blocks(self):
        f = self.fixture(); f.plan["components"][0]["files"][0]["path"] = "../escape"; f.sync()
        with self.assertRaises(gate.Hold): f.preflight()

    def test_hard_linked_source_blocks(self):
        f = self.fixture(); os.link(f.sources / "installer/source.txt", f.root / "outside-link")
        with self.assertRaises(gate.Hold): f.preflight()

    def test_linked_parent_blocks(self):
        f = self.fixture(); link = f.root / "link"
        try: link.symlink_to(f.sources, target_is_directory=True)
        except OSError: self.skipTest("Synthetic symlink privilege not available; no workaround")
        with self.assertRaises(gate.Hold): gate.preflight(f.preflight_plan_path, link, f.origins, f.profile, f.installer_pin, f.launcher_pin, f.config)

    def test_unknown_compiled_module_blocks(self):
        f = self.fixture(); f.module_rows[-1]["component"] = "unknown"; f.sync()
        with self.assertRaises(gate.Hold): f.final()

    def test_unlisted_actual_module_blocks(self):
        f = self.fixture(); write(f.modules / "installer/hidden.dll", b"unknown actual bytes")
        with self.assertRaises(gate.Hold): f.final()

    def test_source_component_without_actual_module_blocks(self):
        f = self.fixture(); (f.modules / "installer/plugin.bin").unlink(); f.module_rows.pop(); f.sync()
        with self.assertRaises(gate.Hold): f.final()

    def test_readback_source_stripped_blocks(self):
        f = self.fixture(); (f.readback / "Other/Source/installer/license.txt").unlink()
        f.readback_rows = [r for r in f.readback_rows if r["path"] != "Other/Source/installer/license.txt"]; f.sync()
        with self.assertRaises(gate.Hold): f.final()

    def test_unreviewed_payload_mislabeled_blocks(self):
        f = self.fixture(); new = write(f.readback / "App/unknown.exe", b"MZ unknown")
        f.readback_rows.append({"path": "App/unknown.exe", "role": "approved-payload", **new}); f.sync()
        with self.assertRaises(gate.Hold): f.final()

    def test_vendor_plugin_cannot_be_labeled_as_app_payload_even_if_roster_agrees(self):
        f = self.fixture(); name = "$PLUGINSDIR/unknown.dll"; data = write(f.readback / name, b"MZ unknown")
        f.payload.append({"path": name, **data})
        f.readback_rows.append({"path": name, "role": "approved-payload", **data}); f.sync()
        with self.assertRaises(gate.Hold): f.final()

    def test_code_bearing_installer_resource_requires_module_mapping(self):
        f = self.fixture(); new = write(f.readback / "$PLUGINSDIR/unknown.dll", b"MZ unknown")
        f.readback_rows.append({"path": "$PLUGINSDIR/unknown.dll", "role": "installer-resource", **new}); f.sync()
        with self.assertRaises(gate.Hold): f.final()

    def test_known_resource_mapping_binds_exact_bytes(self):
        f = self.fixture(); data = (f.modules / "installer/plugin.bin").read_bytes(); name = "$PLUGINSDIR/plugin.dll"
        f.readback_rows.append({"path": name, "role": "installer-resource", **write(f.readback / name, data)})
        f.module_rows[-1]["readback_path"] = name; f.sync()
        self.assertEqual(f.final()["module_file_count"], 2)

    def test_missing_vendor_launcher_container_blocks(self):
        f = self.fixture("vendor-installer+vendor-launcher"); f.containers.pop(); f.sync()
        with self.assertRaises(gate.Hold): f.final()

    def test_first_party_launcher_requires_exact_commit(self):
        f = self.fixture("vendor-installer+first-party-launcher"); f.plan["origins"][1]["source_commit"] = None; f.sync()
        with self.assertRaises(gate.Hold): f.preflight()

    def test_reviewed_generated_source_can_extend_preflight_not_replace_it(self):
        f = self.fixture(); name = "installer/generated-config.txt"; data = b"invented exact generated configuration"
        row = write(f.sources / name, data); write(f.readback / "Other/Source" / name, data)
        f.plan["components"][0]["files"].append({"path": name, "kind": "build-input", **row})
        f.readback_rows.append({"path": "Other/Source/" + name, "role": "source-delivery", **row})
        f.sync(preserve_preflight=True)
        self.assertEqual(f.final()["source_file_count"], 9)

    def test_reviewed_final_cannot_replace_preflight_source(self):
        f = self.fixture(); name = "installer/source.txt"; data = b"invented replacement not the preflight bytes"
        row = write(f.sources / name, data); write(f.readback / "Other/Source" / name, data)
        f.plan["components"][0]["files"][0].update(row)
        next(r for r in f.readback_rows if r["path"] == "Other/Source/" + name).update(row)
        f.sync(preserve_preflight=True)
        with self.assertRaises(gate.Hold): f.final()

    def test_wrong_package_bytes_blocks(self):
        f = self.fixture(); write(f.package, b"different artifact")
        with self.assertRaises(gate.Hold): f.final()

    def test_inspector_receipt_not_bound_to_changed_mapping_blocks(self):
        f = self.fixture(); changed = copy.deepcopy(f.inventory)
        changed["modules"][0], changed["modules"][1] = changed["modules"][1], changed["modules"][0]
        write(f.inventory_path, changed)
        with self.assertRaises(gate.Hold): f.final()

    def test_duplicate_json_record_refused(self):
        f = self.fixture(); write(f.preflight_plan_path, b'{"schema":1,"schema":1}')
        with self.assertRaises(gate.Hold): f.preflight()


class ExtractedToolTests(unittest.TestCase):
    def test_positive_exact_tool_tree_then_distinct_refusals(self):
        with tempfile.TemporaryDirectory() as temp:
            parent=Path(temp); root=parent/"tool"; root.mkdir()
            rows=[]
            for name,data in (("PortableApps.comInstaller.exe", b"synthetic only"),
                              ("App/installer/PortableApps.comInstaller.ico", b"stock icon"),
                              ("App/installer/PortableApps.comInstaller.bmp", b"stock banner"),
                              ("App/support.txt", b"synthetic support")):
                rows.append({"path":name, **write(root/name,data)})
            raw="a"*64; receipt=parent/"receipt.json"
            record={"schema":1,"role":"installer","raw_sha256":raw,"review_id":"synthetic",
                    "scope":"complete-reviewed-raw-extraction","files":rows}
            pin=write(receipt,record)["sha256"]
            check=lambda path=root, p=pin, r=raw, role="installer", **kw: gate.verify_extracted_tool(path,receipt,p,role,r,**kw)
            self.assertEqual(check()["file_count"],4);self.assertFalse(check()["execution_authorized"])
            cmd=[sys.executable,"-B",str(TOOL),
                 "--verify-tool-tree",str(root),"--tool-receipt",str(receipt),
                 "--tool-receipt-sha256",pin,"--tool-role","installer","--raw-sha256",raw]
            run=subprocess.run(cmd,capture_output=True,timeout=10)
            self.assertEqual(run.returncode,0);self.assertEqual(json.loads(run.stdout),check())
            wrong=subprocess.run(cmd[:-1]+["b"*64],capture_output=True,timeout=10)
            self.assertEqual(wrong.returncode,1);self.assertFalse(wrong.stdout)
            for kwargs in ({"p":"b"*64},{"r":"b"*64},{"role":"launcher"}):
                with self.assertRaises(gate.Hold):check(**kwargs)
            extra=root/"extra.txt";write(extra,b"extra")
            with self.assertRaisesRegex(gate.Hold,"roster/bytes differ"):check()
            extra.unlink();self.assertEqual(check()["file_count"],4)
            support=root/"App/support.txt";support.unlink()
            with self.assertRaisesRegex(gate.Hold,"roster/bytes differ"):check()
            write(support,b"synthetic support");self.assertEqual(check()["file_count"],4)
            exe=root/"PortableApps.comInstaller.exe";write(exe,b"changed executable")
            with self.assertRaisesRegex(gate.Hold,"roster/bytes differ"):check()
            write(exe,b"synthetic only");self.assertEqual(check()["file_count"],4)
            icon=parent/"brand.ico"; banner=parent/"brand.bmp"
            write(icon,b"approved invented icon");write(banner,b"approved invented banner")
            write(root/"App/installer/PortableApps.comInstaller.ico",icon.read_bytes())
            write(root/"App/installer/PortableApps.comInstaller.bmp",banner.read_bytes())
            with self.assertRaisesRegex(gate.Hold,"roster/bytes differ"):check()
            self.assertEqual(check(branded_icon=icon,branded_banner=banner)["file_count"],4)
            write(support,b"changed support")
            with self.assertRaisesRegex(gate.Hold,"roster/bytes differ"):check(branded_icon=icon,branded_banner=banner)

    def test_ordinary_recently_written_file_matches_stable_digest_and_prefix(self):
        with tempfile.TemporaryDirectory() as temp:
            p=Path(temp)/"plain.txt"; expected=write(p,b"synthetic text")
            self.assertEqual(gate.digest(p),expected)
            self.assertEqual(gate.prefix(p),b"synt")

if __name__ == "__main__":
    unittest.main()
