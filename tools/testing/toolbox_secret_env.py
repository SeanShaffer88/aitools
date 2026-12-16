"""Build a bounded child environment without copying ambient credentials."""
import ctypes
import hashlib
import json
import os
import re
import sys

from toolbox_run_control import clean_environment

SECRET_NAME = re.compile(r"[A-Z][A-Z0-9_]{1,50}_(?:TOKEN|SECRET|PASSWORD|API_KEY)\Z")
WORKFLOW = re.compile(r"[a-z][a-z0-9-]{0,31}\Z")
VAULT = re.compile(r"Toolbox/[a-z][a-z0-9-]{0,31}/[a-z0-9][a-z0-9-]{0,47}\Z")
HEX = re.compile(r"[0-9a-f]{64}\Z")


def bindings_digest(workflow, program_sha256, bindings):
    """Bind reviewed credential references to one named and pinned consumer."""
    if (type(workflow) is not str or not WORKFLOW.fullmatch(workflow)
            or type(program_sha256) is not str or not HEX.fullmatch(program_sha256)
            or type(bindings) is not dict or not 1 <= len(bindings) <= 4):
        raise ValueError("invalid secret binding")
    for name, entry in bindings.items():
        if (type(name) is not str or not SECRET_NAME.fullmatch(name)
                or type(entry) is not dict or set(entry) != {"source", "reference"}
                or type(entry["reference"]) is not str):
            raise ValueError("invalid secret reference")
        source, ref = entry["source"], entry["reference"]
        if not (source == "env" and SECRET_NAME.fullmatch(ref) and ref == name
                or source == "windows-vault" and VAULT.fullmatch(ref)
                and ref.startswith("Toolbox/" + workflow + "/")):
            raise ValueError("secret source is outside the selected workflow")
    # References identify sources. This digest never reads or hashes a secret.
    raw = json.dumps({"schema": 1, "workflow": workflow, "program_sha256": program_sha256,
                      "bindings": bindings}, sort_keys=True, separators=(",", ":")).encode("ascii")
    return hashlib.sha256(raw).hexdigest()


class Credential(ctypes.Structure):
    _fields_ = [("flags", ctypes.c_uint32), ("type", ctypes.c_uint32),
                ("target", ctypes.c_wchar_p), ("comment", ctypes.c_wchar_p),
                ("written_low", ctypes.c_uint32), ("written_high", ctypes.c_uint32),
                ("size", ctypes.c_uint32), ("blob", ctypes.c_void_p),
                ("persist", ctypes.c_uint32), ("count", ctypes.c_uint32),
                ("attributes", ctypes.c_void_p), ("alias", ctypes.c_wchar_p),
                ("user", ctypes.c_wchar_p)]


def read_windows_vault(reference):
    if sys.platform != "win32" or not VAULT.fullmatch(reference):
        raise ValueError("Windows Toolbox vault is not available")
    dll = ctypes.WinDLL("Advapi32.dll", use_last_error=True)
    dll.CredReadW.argtypes = (ctypes.c_wchar_p, ctypes.c_uint32, ctypes.c_uint32,
                              ctypes.POINTER(ctypes.POINTER(Credential)))
    dll.CredReadW.restype = ctypes.c_int
    dll.CredFree.argtypes = (ctypes.c_void_p,)
    dll.CredFree.restype = None
    record = ctypes.POINTER(Credential)()
    if not dll.CredReadW(reference, 1, 0, ctypes.byref(record)):
        raise ValueError("approved Toolbox vault entry is unavailable")
    try:
        item = record.contents
        if item.type != 1 or not item.blob or not 0 < item.size <= 2560 or item.size % 2:
            raise ValueError("approved vault entry is not supported text")
        try:
            return ctypes.string_at(item.blob, item.size).decode("utf-16-le")
        except UnicodeError:
            raise ValueError("approved vault entry is not supported text") from None
    finally:
        dll.CredFree(record)


def scoped_environment(workflow, program_sha256, bindings, approved_bindings_sha256,
                       parent=None, vault_reader=read_windows_vault):
    """For a trusted consumer whose executable pin the caller has verified."""
    if bindings_digest(workflow, program_sha256, bindings) != approved_bindings_sha256:
        raise ValueError("secret approval does not match the pinned workflow")
    parent = os.environ if parent is None else parent
    result = clean_environment(parent)
    for name, entry in bindings.items():
        value = (parent.get(entry["reference"]) if entry["source"] == "env"
                 else vault_reader(entry["reference"]))
        if type(value) is not str or not value or len(value) > 4096 or any(ord(c) < 32 for c in value):
            raise ValueError("approved secret is missing or has unsupported text")
        result[name] = value
    return result
