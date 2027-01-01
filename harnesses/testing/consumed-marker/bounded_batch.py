"""Pure planned roster and bounded batch checks; no filesystem or execution."""
from __future__ import annotations
from consumed_marker import Held, require, hash_id, keys, pinned_json, path_name, roster

MAX_FILES = 10_000
MAX_DIRS = 2_000
MAX_FILE_BYTES = 256 * 1024 * 1024
MAX_MARKER_BYTES = 4_096
MAX_ENTRIES_PER_BATCH = 512
MAX_FILES_PER_BATCH = 512
MAX_MILLISECONDS_PER_BATCH = 5_000


def _names(values):
    require(type(values) is list and len(values) <= MAX_FILES, "operation count")
    seen, result = set(), set()
    for value in values:
        name = path_name(value)
        folded = name.casefold()
        require(folded not in seen, "duplicate or case-conflicting operation")
        seen.add(folded)
        result.add(name)
    return result


def _bounded_roster(raw, digest):
    directories, files = roster(pinned_json(raw, digest))
    require(len(directories) <= MAX_DIRS and len(files) <= MAX_FILES,
            "batch roster count")
    require(all(size <= MAX_FILE_BYTES for size, _ in files.values()),
            "batch file size")
    return directories, files


def compare_plan(*, contract_raw: bytes, contract_sha256: str,
                 old_raw: bytes, new_raw: bytes,
                 donor_raw: bytes, donor_sha256: str):
    """Compare three independently pinned roster descriptions. No live verification.

    The expected old/new SHA-256 digests are bound by the separately reviewed
    contract. The donor digest must be independently established by the caller.
    The donor includes full observed byte/hash rows, not mere path membership.
    """
    contract = pinned_json(contract_raw, contract_sha256)
    keys(contract, ("schema", "old_roster_sha256", "new_roster_sha256",
                    "replacements", "additions", "optional_marker"))
    require(type(contract["schema"]) is int and contract["schema"] == 1,
            "batch contract version")
    old_dirs, old = _bounded_roster(old_raw, contract["old_roster_sha256"])
    new_dirs, new = _bounded_roster(new_raw, contract["new_roster_sha256"])
    donor_dirs, donor = _bounded_roster(donor_raw, donor_sha256)
    replace = _names(contract["replacements"])
    add = _names(contract["additions"])
    require(old_dirs == new_dirs == donor_dirs, "directory membership changed")
    require(bool(new), "empty destination plan")
    require(replace.isdisjoint(add), "overlapping operations")
    require(set(new) - set(old) == add and not set(old) - set(new),
            "unplanned file membership change")
    require({name for name in old if old[name] != new[name]} == replace,
            "unplanned file row change")

    marker = contract["optional_marker"]
    marker_name = None
    if marker is not None:
        keys(marker, ("path", "prior_evidence_sha256"))
        marker_name = path_name(marker["path"])
        hash_id(marker["prior_evidence_sha256"])
        require(marker_name in old and old[marker_name] == new[marker_name] and
                old[marker_name][0] <= MAX_MARKER_BYTES and
                marker_name not in replace | add, "marker differs from plan")
    missing = set(old) - set(donor)
    allowed_missing = set() if marker_name is None else {marker_name}
    require(not set(donor) - set(old) and
            missing in (set(), allowed_missing), "donor membership differs")
    require(all(old[name] == row for name, row in donor.items()),
            "donor file row differs")

    marker_set = allowed_missing
    copied = len(set(donor) - replace - marker_set)
    require(copied + len(replace) + len(add) + len(marker_set) == len(new),
            "destination accounting differs")
    return {
        "schema": 1,
        "comparison": "exact-bounded-batch-plan",
        "copy_files": copied,
        "replacement_files": len(replace),
        "addition_files": len(add),
        "marker_payload_files": len(marker_set),
        "marker_present_in_observation": None if marker_name is None else marker_name in donor,
        "destination_files": len(new),
        "destination_directories": len(new_dirs),
        "destination_bytes": sum(size for size, _ in new.values()),
        "filesystem_verified": False,
        "marker_consumption_verified": False,
        "execution_verified": False,
    }


def batch_schedule(entries, *, max_files=MAX_FILES_PER_BATCH,
                   max_entries=MAX_ENTRIES_PER_BATCH,
                   max_milliseconds=MAX_MILLISECONDS_PER_BATCH):
    """Model finite entry boundaries using supplied synthetic elapsed costs.

    Returns a complete list only after validating every input entry. No path,
    real clock, gate, copy operation, or approval is involved.
    """
    for value, maximum in ((max_files, MAX_FILES_PER_BATCH),
                           (max_entries, MAX_ENTRIES_PER_BATCH),
                           (max_milliseconds, MAX_MILLISECONDS_PER_BATCH)):
        require(type(value) is int and 1 <= value <= maximum, "batch bound")
    require(type(entries) is list and len(entries) <= MAX_FILES + MAX_DIRS,
            "entry count")
    for entry in entries:
        require(type(entry) is tuple and len(entry) == 2, "entry schema")
        kind, elapsed = entry
        require(type(kind) is str and kind in ("file", "dir") and
                type(elapsed) is int and 0 <= elapsed <= 600_000,
                "entry value")
    result = []
    count = files = elapsed = 0
    for kind, cost in entries:
        count += 1
        files += kind == "file"
        elapsed += cost
        if count == max_entries or files == max_files or elapsed >= max_milliseconds:
            result.append((count, files, elapsed))
            count = files = elapsed = 0
    if count:
        result.append((count, files, elapsed))
    return result


def recovery_plan(*, phase, gate_failed, independent_admission,
                  copy_complete_receipt, old_control_preserved, untouched_target):
    """Synthetic planning outcome, never permission to resume or touch files."""
    for value in (gate_failed, independent_admission, copy_complete_receipt,
                  old_control_preserved, untouched_target):
        require(type(value) is bool, "recovery boolean")
    require(type(phase) is str and phase in ("copy", "payload", "verify", "receipt"),
            "recovery phase")
    if gate_failed or not independent_admission or not old_control_preserved:
        return "hold"
    if phase in ("verify", "receipt") and copy_complete_receipt and untouched_target:
        return "restart-complete-readback-only"
    return "fresh-target-full-copy-required"
