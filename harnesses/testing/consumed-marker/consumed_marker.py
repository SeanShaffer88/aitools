"""Pure comparison of reviewed roster observations; no filesystem or process access."""
from __future__ import annotations
import hashlib
import json
import re

MAX_JSON = 32 * 1024 * 1024
MAX_ENTRIES = 100_000
MAX_FILE = 2**63 - 1
MAX_MARKER = 4096
HEX = re.compile(r'[a-f0-9]{64}\Z')
PART = re.compile(r'[A-Za-z0-9_. -]{1,100}\Z')
RESERVED = {'CON', 'PRN', 'AUX', 'NUL'} | {f'{s}{i}' for s in ('COM','LPT') for i in range(1,10)}

class Held(ValueError):
    """Input or exact comparison is unqualified."""

def require(ok, why):
    if not ok:
        raise Held(why)

def hash_id(value):
    require(type(value) is str and HEX.fullmatch(value) is not None, 'invalid SHA-256')
    return value

def object_pairs(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, 'duplicate JSON key')
        result[key] = value
    return result

def reject_constant(_):
    raise Held('nonstandard JSON number')

def keys(value, expected):
    require(type(value) is dict and set(value) == set(expected), 'unexpected schema')

def pinned_json(raw, expected):
    hash_id(expected)
    require(type(raw) is bytes and 0 < len(raw) <= MAX_JSON, 'input size or type')
    require(hashlib.sha256(raw).hexdigest() == expected, 'input pin mismatch')
    try:
        return json.loads(raw.decode('utf-8'), object_pairs_hook=object_pairs,
                          parse_constant=reject_constant)
    except (UnicodeError, ValueError, RecursionError) as exc:
        raise Held('invalid bounded JSON') from exc

def path_name(path):
    require(type(path) is str and 0 < len(path) <= 480, 'invalid relative path')
    for part in path.split('/'):
        require(PART.fullmatch(part) is not None and part not in ('.','..')
                and not part.startswith(' ') and not part.endswith((' ','.'))
                and part.split('.')[0].rstrip(' ').upper() not in RESERVED,
                'unsafe relative path')
    return path

def int_in(value, maximum):
    require(type(value) is int and 0 <= value <= maximum, 'invalid byte count')
    return value

def file_row(value, maximum=MAX_FILE):
    keys(value, ('bytes','sha256'))
    return (int_in(value['bytes'],maximum), hash_id(value['sha256']))

def roster(value):
    keys(value, ('schema','directories','files'))
    require(type(value['schema']) is int and value['schema']==1,'roster version')
    dirs, files = value['directories'], value['files']
    require(type(dirs) is list and type(files) is dict and len(files)+len(dirs) <= MAX_ENTRIES, 'roster count')
    dset, fmap, seen = set(), {}, set()
    def add(path):
        name = path_name(path)
        require(name.casefold() not in seen,'duplicate or case-conflicting path')
        seen.add(name.casefold())
        return name
    for path in dirs:
        dset.add(add(path))
    for path,row in files.items():
        fmap[add(path)] = file_row(row)
    for path in list(dset)+list(fmap):
        parent = path.rpartition('/')[0]
        require(not parent or parent in dset,'missing directory parent')
    return dset,fmap

def compare(contract_raw:bytes, contract_sha256:str, expected_raw:bytes,
            before_raw:bytes, before_sha256:str, after_raw:bytes,
            after_sha256:str):
    """Return exact data comparison only; all pins require independent admission."""
    contract = pinned_json(contract_raw,contract_sha256)
    keys(contract,('schema','transition','expected_roster_sha256','marker','source_evidence_sha256'))
    require(type(contract['schema']) is int and contract['schema']==1
            and contract['transition']=='present-to-absent-consumed-marker','unsupported transition')
    hash_id(contract['source_evidence_sha256'])
    marker=contract['marker']; keys(marker,('path','bytes','sha256'))
    name=path_name(marker['path']); row=file_row({'bytes':marker['bytes'],'sha256':marker['sha256']},MAX_MARKER)
    dirs,files=roster(pinned_json(expected_raw,contract['expected_roster_sha256']))
    prior_dirs,prior_files=roster(pinned_json(before_raw,before_sha256))
    after_dirs,after_files=roster(pinned_json(after_raw,after_sha256))
    require(name in files and files[name]==row,'reviewed marker absent or mismatched')
    require(dirs==prior_dirs and files==prior_files,'prelaunch roster differs')
    # Never modify or ignore arbitrary entries. One exact, positively present marker
    # is the sole allowed removal. Every other path and byte row remains mandatory.
    require(name not in after_files and dirs==after_dirs,'postlaunch marker/directory mismatch')
    require(len(after_files)==len(files)-1 and all(k in after_files and after_files[k]==v
            for k,v in files.items() if k!=name),'other postlaunch file mismatch')
    return {'schema':1,'comparison':'exact-single-marker-transition','before_files':len(files),
            'after_files':len(after_files),'directories':len(dirs),
            'removed_bytes':row[0],'execution_verified':False,'filesystem_verified':False,
            'source_evidence_verified':False}
