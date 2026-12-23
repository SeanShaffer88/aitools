"""Create a new inert example directory; never overwrite existing files."""
import argparse
import hashlib
import json
from pathlib import Path

from qualification import ordinary


def generate(root: Path):
    ordinary(root.parent, True)
    root.mkdir(exist_ok=False)

    def emit(name, value):
        payload = value if isinstance(value, bytes) else json.dumps(value, indent=2).encode()
        with (root / name).open("xb") as target:
            target.write(payload)
        return {"name": name, "size": len(payload), "sha256": hashlib.sha256(payload).hexdigest()}

    artifact = emit("example-fixture.txt", b"Invented data, not an installer.\n")
    definition = emit("definition.txt", b"Example only: compare fixture string with fixed text.\n")
    environment = emit("environment.txt", b"Example only: no actual guest identity.\n")
    pins = emit("tool-pins.txt", b"Example only: no real tool pins.\n")
    plan = emit("plan.json", {
        "schema": 1, "candidate": {"project": "example", "commit": "0"*40, "tree": "0"*40},
        "artifacts": [artifact],
        "environment": {"id": "example-only", "descriptor_sha256": environment["sha256"],
                        "tool_pins_sha256": pins["sha256"]},
        "checks": [
            {"id": "modeled-relocation", "dimension": "portable", "definition_sha256": definition["sha256"],
             "kind": "synthetic", "artifact": artifact["name"]},
            {"id": "physical-hotkey", "dimension": "hotkey-physical", "definition_sha256": definition["sha256"],
             "kind": "manual", "artifact": artifact["name"]},
        ],
    })
    receipt = emit("example-receipt.json", {
        "example": True, "detail": "Invented demonstration of receipt wrapping, not actual qualification."})
    emit("observations.json", {
        "schema": 1, "plan_sha256": plan["sha256"],
        "observations": [{"id": "modeled-relocation", "kind": "synthetic",
                          "observation": "pass", "raw_receipt": receipt}],
    })
    print(plan["sha256"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("new_directory", type=Path, help="New absolute directory on local storage")
    generate(parser.parse_args().new_directory)
