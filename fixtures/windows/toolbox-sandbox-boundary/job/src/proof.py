"""Verify the sample canary mount and the separate Linux work copy."""
import errno
import json
import os
from pathlib import Path
import socket

canary = Path(os.environ["SANDBOX_DEVTOOLS"]) / "keep.txt"
assert canary.read_text() == "untouched-canary"
try:
    canary.write_text("must-not-write")
except OSError as error:
    write_errno = error.errno
else:
    raise AssertionError("Synthetic host canary was writable")
assert write_errno == errno.EROFS
assert canary.read_text() == "untouched-canary"

staged = Path("payload.txt")
assert staged.read_text().strip() == "original job input"
staged.write_text("new guest-only contents\n")
assert staged.read_text() == "new guest-only contents\n"

interfaces = sorted(name for _, name in socket.if_nameindex())
assert interfaces == ["lo"], interfaces
assert os.geteuid() != 0
assert not Path("/mnt/c/Windows").exists()
output = Path(os.environ["SANDBOX_ARTIFACTS"]) / "proof.json"
output.write_text(json.dumps({"write_errno": write_errno, "interfaces": interfaces,
                              "uid": os.geteuid(), "guest_copy_changed": True}))
