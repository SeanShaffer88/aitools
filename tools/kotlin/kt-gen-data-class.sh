#!/usr/bin/env bash
set -euo pipefail
if [[ "${1:-}" == "--help" || "${1:-}" == "-h" || $# -lt 2 ]]; then echo "Usage: kt-gen-data-class.sh <ClassName> <sample.json>"; exit 0; fi
python3 - "$1" "$2" <<'PY'
import json, sys
cls, path = sys.argv[1], sys.argv[2]
data = json.load(open(path, encoding="utf-8"))
def ktype(v):
    if isinstance(v, bool): return "Boolean"
    if isinstance(v, int): return "Long"
    if isinstance(v, float): return "Double"
    if isinstance(v, list): return "List<Any>"
    if isinstance(v, dict): return "Map<String, Any>"
    return "String"
fields = [f"    val {k}: {ktype(v)}," for k, v in data.items()]
print("package com.aitools.model\n\ndata class " + cls + "(\n" + "\n".join(fields) + "\n)")
PY
