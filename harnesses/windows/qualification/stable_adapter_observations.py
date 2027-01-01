"""Pure validation of two bounded, already-authorized adapter observations.

No networking, enumeration, process, file access, or authority to admit a VM.
"""
import ipaddress
import re

MAX_ADAPTERS = 64
MAX_ADDRESSES = 256
MAX_ROUTES = 512
_GUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\Z")
_STATUS = {"Up", "Down", "Disconnected", "Disabled", "Not Present", "Lower Layer Down"}
_MEDIA = {"Connected", "Disconnected"}
_ID_FIELDS = {"guid", "pnp", "name", "description"}
_ADAPTER_FIELDS = _ID_FIELDS | {"index", "status", "hardware", "media"}


def _hold(code):
    return {"status": "held", "code": code}


def _text(x, limit):
    return type(x) is str and 1 <= len(x) <= limit and all(32 <= ord(c) <= 126 for c in x)


def _identity(row):
    return (
        type(row["guid"]) is str and _GUID.fullmatch(row["guid"]) is not None
        and row["guid"] != "00000000-0000-0000-0000-000000000000"
        and _text(row["pnp"], 256) and _text(row["name"], 128)
        and _text(row["description"], 256)
    )


def _index(x):
    return type(x) is int and 1 <= x <= 2**31 - 1


def _contract(expected):
    if type(expected) is not list or len(expected) not in (3, 4):
        return None
    result = {}
    pnp = set()
    names = set()
    pseudo = loop = 0
    for row in expected:
        if type(row) is not dict or set(row) != _ID_FIELDS | {"role"} or not _identity(row):
            return None
        if type(row["role"]) is not str or row["role"] not in ("pseudo", "loopback"):
            return None
        if row["guid"] in result or row["pnp"].casefold() in pnp or row["name"].casefold() in names:
            return None
        result[row["guid"]] = row
        pnp.add(row["pnp"].casefold())
        names.add(row["name"].casefold())
        pseudo += row["role"] == "pseudo"
        loop += row["role"] == "loopback"
    return result if pseudo == 3 and loop <= 1 else None


def _snapshot(snapshot, expected):
    if type(snapshot) is not dict or set(snapshot) != {"adapters", "addresses", "routes", "rasClear", "mappedSharesClear"}:
        return None, "snapshot-schema"
    if snapshot["rasClear"] is not True or snapshot["mappedSharesClear"] is not True:
        return None, "session-or-mapping"
    rows, addresses, routes = snapshot["adapters"], snapshot["addresses"], snapshot["routes"]
    if type(rows) is not list or not 1 <= len(rows) <= MAX_ADAPTERS:
        return None, "adapter-limit"
    if type(addresses) is not list or len(addresses) > MAX_ADDRESSES or type(routes) is not list or len(routes) > MAX_ROUTES:
        return None, "network-row-limit"
    by_guid, by_index, pnps, names = {}, {}, set(), set()
    for row in rows:
        if type(row) is not dict or set(row) != _ADAPTER_FIELDS or not _identity(row) or not _index(row["index"]):
            return None, "adapter-schema"
        if type(row["status"]) is not str or row["status"] not in _STATUS or type(row["hardware"]) is not bool or type(row["media"]) is not str or row["media"] not in _MEDIA:
            return None, "adapter-state-unknown"
        guid, index = row["guid"], row["index"]
        if guid in by_guid or index in by_index or row["pnp"].casefold() in pnps or row["name"].casefold() in names:
            return None, "adapter-duplicate"
        by_guid[guid] = row
        by_index[index] = row
        pnps.add(row["pnp"].casefold()); names.add(row["name"].casefold())
        if row["status"] == "Up" and (row["hardware"] is not False or guid not in expected):
            return None, "unexpected-active-adapter"
    pseudo_indices, active_pseudo = set(), set()
    for guid, pin in expected.items():
        row = by_guid.get(guid)
        if row is None or any(row[k] != pin[k] for k in _ID_FIELDS) or row["hardware"] is not False:
            return None, "adapter-identity"
        if row["status"] == "Up" and row["media"] != "Connected":
            return None, "adapter-state-unknown"
        if pin["role"] == "pseudo":
            pseudo_indices.add(row["index"])
            if row["status"] == "Up":
                active_pseudo.add(row["index"])
    if len(active_pseudo) not in (0, 3):
        return None, "partial-active-set"

    address_set, route_set = set(), set()
    for row in addresses:
        if type(row) is not dict or set(row) != {"index", "address"} or not _index(row["index"]) or not _text(row["address"], 64):
            return None, "address-schema"
        index, address = row["index"], row["address"]
        if index not in by_index:
            return None, "unknown-address-index"
        if index in pseudo_indices:
            return None, "pseudo-address"
        try:
            parsed = ipaddress.ip_address(address)
            if "%" in address or str(parsed) != address:
                return None, "address-schema"
        except ValueError:
            return None, "address-schema"
        if (index, address) in address_set:
            return None, "address-duplicate"
        address_set.add((index, address))
    for row in routes:
        if type(row) is not dict or set(row) != {"index", "prefix"} or not _index(row["index"]) or not _text(row["prefix"], 64):
            return None, "route-schema"
        index, prefix = row["index"], row["prefix"]
        if index not in by_index:
            return None, "unknown-route-index"
        try:
            parsed = ipaddress.ip_network(prefix, strict=True)
            if "%" in prefix or str(parsed) != prefix:
                return None, "route-schema"
        except ValueError:
            return None, "route-schema"
        if parsed.prefixlen == 0:
            return None, "default-route"
        if index in pseudo_indices:
            return None, "pseudo-route"
        if (index, prefix) in route_set:
            return None, "route-duplicate"
        route_set.add((index, prefix))
    return (by_guid, address_set, route_set, active_pseudo), None


def validate(expected, before, after):
    """Validate independently captured snapshots with no identity/index drift.

    A fresh pair may use different current indices from an earlier reboot.
    Within one pair all adapter identities, indices, state and observed rows
    must agree. Input is trusted bounded data, not direct device authority.
    """
    contract = _contract(expected)
    if contract is None:
        return _hold("expected-schema")
    first, error = _snapshot(before, contract)
    if error:
        return _hold(error)
    second, error = _snapshot(after, contract)
    if error:
        return _hold(error)
    if first != second:
        return _hold("snapshot-transition")
    return {"status": "observed", "activePseudoCount": len(first[3]),
            "approvedActivePseudoIndices": sorted(first[3])}
