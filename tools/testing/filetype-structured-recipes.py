"""Original deterministic structured-data recipes and independent stdlib readers.

No fixture is executable; all parse inputs are exact approved small bytes.
SQLite is frozen from the reproducible SQL recipe below, not generated at
runtime by an arbitrary SQLite version.
"""
from __future__ import annotations

import configparser
import csv
from html.parser import HTMLParser
import io
try:
    import sqlite3
except ImportError:  # Optional CPython build feature; never fake a parser pass.
    sqlite3 = None
import sys
import xml.etree.ElementTree as ET

FORMATS = {
    "tsv": ("TSV", "text/tab-separated-values"),
    "xml": ("XML", "application/xml"),
    "html": ("HTML", "text/html"),
    "ini": ("INI", "text/plain"),
    "sqlite": ("SQLite 3", "application/vnd.sqlite3"),
}

SQLITE_GENERATOR_VERSION = "3.53.4"
SQLITE_SHA256 = "c9ff5792fb05dcbf60c91c49e60a5eff3a9ad4913bed3829b39aee57ca77d5b0"
SQLITE_SQL = (
    "PRAGMA page_size=512; PRAGMA auto_vacuum=NONE; "
    "CREATE TABLE items (id INTEGER PRIMARY KEY, name TEXT NOT NULL, "
    "quantity INTEGER NOT NULL, note TEXT); "
    "INSERT INTO items VALUES (1,'ALPHA',3,NULL),(2,'BETA',0,'');"
)


def regenerate_sqlite_for_provenance():
    """Reproduce the 1024-byte fixture with the declared original SQLite version.

    This helper only creates an in-memory database using a fixed SQL literal.
    Do not substitute newer library output into the frozen recipe.
    """
    if sqlite3 is None or sqlite3.sqlite_version != SQLITE_GENERATOR_VERSION:
        raise RuntimeError("original SQLite generator version required")
    connection = sqlite3.connect(":memory:")
    try:
        connection.executescript(SQLITE_SQL)
        connection.commit()
        return connection.serialize()
    finally:
        connection.close()


def sqlite_bytes():
    # Exact nonzero runs from SQLite 3.53.4 in-memory serialization; two
    # 512-byte pages, no reserved payload, extensions, views, or triggers.
    # Explicit offsets are easier to inspect than a compressed opaque blob.
    data = bytearray(1024)
    for offset, hex_bytes in (
        (0, "53514c69746520666f726d617420330002000101004020200000000000000002"),
        (43, "0100000004"),
        (59, "01"),
        (100, "0d000000010182000182"),
        (386, "7c01071717170181577461626c656974656d736974656d7302435245415445205441424c45206974656d732028696420494e5445474552205052494d415259204b45592c206e616d652054455854204e4f54204e554c4c2c207175616e7469747920494e5445474552204e4f54204e554c4c2c206e6f74652054455854290d0000000201e80001f301e8"),
        (1000, "0902050015080d424554410b010500170100414c50484103"),
    ):
        chunk = bytes.fromhex(hex_bytes)
        data[offset:offset + len(chunk)] = chunk
    return bytes(data)


def recipes(row):
    """New opt-in profile; original core/negative records stay byte-identical."""
    def f(id_, ext, family, expected, builder, negative=False):
        return {**row(id_, ext, family, expected, builder, negative),
                "profile": "structured"}
    return (
        f("tsv-quoted", "tsv", "tsv", {"decode": "pass", "encoding": "utf-8",
            "rows": [["name", "value"], ["ALPHA\tBETA", "003"], ["line\nbreak", "5"]]},
          lambda: b'name\tvalue\r\n"ALPHA\tBETA"\t003\r\n"line\nbreak"\t5\r\n'),
        f("tsv-bom-empty", "tsv", "tsv", {"decode": "pass", "encoding": "utf-8-sig",
            "rows": [["name", "value"], ["caf\u00e9", ""], ["", "0"]]},
          lambda: b"\xef\xbb\xbfname\tvalue\r\ncaf\xc3\xa9\t\r\n\t0\r\n"),
        f("tsv-broken-quote", "tsv", "tsv", {"decode": "reject", "signature": "text"},
          lambda: b'name\tvalue\n"ALPHA\t3\n', True),
        f("xml-namespaces", "xml", "xml", {"decode": "pass", "signature": "xml",
            "root": "{urn:ftt}catalog",
            "elements": [["{urn:ftt}catalog", {}, ""],
                         ["{urn:ftt}item", {"id": "01"}, "A & B"],
                         ["{urn:ftt}item", {"id": "02"}, "caf\u00e9"]]},
          lambda: b'<?xml version="1.0" encoding="UTF-8"?>\n<catalog xmlns="urn:ftt"><item id="01">A &amp; B</item><item id="02">caf\xc3\xa9</item></catalog>\n'),
        f("xml-utf16", "xml", "xml", {"decode": "pass", "signature": "xml",
            "root": "sample", "elements": [["sample", {"code": "003"}, "\u03a9"]],
            },
          lambda: b"\xff\xfe" + '<?xml version="1.0" encoding="UTF-16"?><sample code="003">\u03a9</sample>'.encode("utf-16le")),
        f("xml-unclosed", "xml", "xml", {"decode": "reject", "signature": "xml"},
          lambda: b'<?xml version="1.0"?>\n<root><item></root>\n', True),
        f("html-entities", "html", "html", {"decode": "pass", "signature": "html",
            "tags": ["html", "head", "meta", "title", "body", "h1", "p", "a"],
            "text": ["FTT demo", "A & B", "caf\u00e9", "local"], "links": ["#local"],
            "doctype": ["doctype html"]},
          lambda: b'<!doctype html><html><head><meta charset="utf-8"><title>FTT demo</title></head><body><h1>A &amp; B</h1><p id="local">caf&#233;</p><a href="#local">local</a></body></html>'),
        f("html-table", "html", "html", {"decode": "pass", "signature": "html",
            "tags": ["html", "head", "meta", "title", "body", "table", "tr", "th", "th", "tr", "td", "td"],
            "text": ["FTT table", "Name", "Value", "ALPHA", "003"],
            "links": [], "doctype": ["doctype html"]},
          lambda: b'<!doctype html><html><head><meta charset="utf-8"><title>FTT table</title></head><body><!-- inert fixture --><table><tr><th>Name</th><th>Value</th></tr><tr><td>ALPHA</td><td>003</td></tr></table></body></html>'),
        f("html-unicode", "html", "html", {"decode": "pass", "signature": "html",
            "tags": ["html", "head", "meta", "title", "body", "p"],
            "text": ["FTT UTF-8", "\u03a9 \u00e9"], "links": [], "doctype": ["doctype html"]},
          lambda: b'<!doctype html><html><head><meta charset="utf-8"><title>FTT UTF-8</title></head><body><p>\xce\xa9 \xc3\xa9</p></body></html>'),
        f("ini-sections", "ini", "ini", {"decode": "pass", "encoding": "utf-8",
            "sections": [["General", [["enabled", "true"], ["count", "003"]]], ["Display", [["scale", "1.25"]]]],
            },
          lambda: b"; independent synthetic settings\n[General]\nenabled=true\ncount=003\n[Display]\nscale=1.25\n"),
        f("ini-bom-empty", "ini", "ini", {"decode": "pass", "encoding": "utf-8-sig",
            "sections": [["Names", [["Case", "ALPHA"], ["case", "BETA"], ["empty", ""], ["literal", "%VALUE%"]]]],
            },
          lambda: b"\xef\xbb\xbf[Names]\r\nCase=ALPHA\r\ncase=BETA\r\nempty=\r\nliteral=%VALUE%\r\n"),
        f("ini-duplicate", "ini", "ini", {"decode": "reject", "signature": "text"},
          lambda: b"[General]\ncount=1\ncount=2\n", True),
        f("sqlite-rows", "sqlite", "sqlite", {"decode": "pass", "signature": "sqlite",
            "integrity": ["ok"], "page_size": 512,
            "tables": ["items"],
            "rows": [[1, "ALPHA", 3, None, "integer"], [2, "BETA", 0, "", "integer"]]},
          sqlite_bytes),
        f("sqlite-truncated", "sqlite", "sqlite", {"decode": "reject", "signature": "sqlite"},
          lambda: sqlite_bytes()[:512], True),
    )


def signature(data):
    """Conservative leading-byte checks, not general format detection."""
    if data.startswith(b"SQLite format 3\x00"):
        return "sqlite"
    if data.startswith((b"<?xml", b"\xef\xbb\xbf<?xml", b"\xff\xfe<\x00?\x00x\x00m\x00l\x00",
                        b"\xfe\xff\x00<\x00?\x00x\x00m\x00l")):
        return "xml"
    if data[:16].lower().startswith(b"<!doctype html"):
        return "html"
    return None


class FixtureHTMLParser(HTMLParser):
    """Observe tokenized start tags, text, anchors and declaration. No browser."""
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.tags = []
        self.text = []
        self.links = []
        self.doctype = []

    def handle_starttag(self, tag, attrs):
        self.tags.append(tag)
        if tag == "a":
            self.links.extend(value for key, value in attrs if key == "href")

    def handle_data(self, data):
        if data.strip():
            self.text.append(data.strip())

    def handle_decl(self, decl):
        self.doctype.append(decl.lower())


def sqlite_observation(data):
    # Only known fixture bytes have reached this function. No external file,
    # extension loading, caller SQL, runtime script, or file/network URI.
    if sqlite3 is None:
        return None
    connection = sqlite3.connect(":memory:")
    try:
        if not hasattr(connection, "deserialize"):
            return None
        connection.execute("PRAGMA trusted_schema=OFF")
        connection.execute("PRAGMA query_only=ON")
        connection.deserialize(data)
        if connection.execute("PRAGMA query_only").fetchone() != (1,) or connection.execute("PRAGMA trusted_schema").fetchone() != (0,):
            return "oracle-error", {}
        observed = {
            "integrity": [x[0] for x in connection.execute("PRAGMA integrity_check")],
            "page_size": connection.execute("PRAGMA page_size").fetchone()[0],
            "tables": [x[0] for x in connection.execute(
                "SELECT name FROM sqlite_schema WHERE type='table' ORDER BY name")],
            "rows": [list(x) for x in connection.execute(
                "SELECT id,name,quantity,note,typeof(quantity) FROM items ORDER BY id")],
        }
        return "pass", observed
    except sqlite3.DatabaseError as exc:
        # Only a database corruption/not-a-database error is a valid negative
        # decode observation. Environmental, SQL, or feature failures are not.
        if (getattr(exc, "sqlite_errorcode", -1) & 0xff) in (sqlite3.SQLITE_CORRUPT, sqlite3.SQLITE_NOTADB):
            return "reject", {}
        return "oracle-error", {}
    finally:
        connection.close()


def observation(record, data, comparison):
    family = record["family"]
    expected = record["expected"]
    oracle = {"tsv": "python-csv-tab", "xml": "python-ElementTree",
              "html": "python-HTMLParser", "ini": "python-configparser",
              "sqlite": "sqlite3-deserialize"}[family]
    version = (sqlite3.sqlite_version if sqlite3 is not None else "unavailable") if family == "sqlite" else sys.version.split()[0]
    if family == "sqlite":
        result = sqlite_observation(data)
        if result is None:
            return {"status": "not-run", "oracle": oracle, "version": version,
                    "reason": "deserialize-unavailable"}
        return comparison(record, *result, oracle, version, data)
    try:
        if family == "tsv":
            encoding = expected.get("encoding", "utf-8")
            observed = {"rows": list(csv.reader(io.StringIO(data.decode(encoding), newline=""),
                                             delimiter="\t", strict=True)),
                        "encoding": encoding}
        elif family == "xml":
            root = ET.fromstring(data)
            observed = {"root": root.tag,
                        "elements": [[node.tag, dict(node.attrib), node.text or ""] for node in root.iter()]}
        elif family == "html":
            parser = FixtureHTMLParser()
            parser.feed(data.decode("utf-8"))
            parser.close()
            observed = {"tags": parser.tags, "text": parser.text,
                        "links": parser.links, "doctype": parser.doctype}
        else:  # INI has strict unique keys, case-preserving and no interpolation.
            encoding = expected.get("encoding", "utf-8")
            parser = configparser.ConfigParser(interpolation=None, strict=True)
            parser.optionxform = str
            parser.read_string(data.decode(encoding))
            observed = {"encoding": encoding,
                        "sections": [[section, [list(pair) for pair in parser.items(section, raw=True)]]
                                     for section in parser.sections()]}
        decoded = "pass"
    except (UnicodeError, ValueError, csv.Error, ET.ParseError, configparser.Error):
        decoded, observed = "reject", {}
    return comparison(record, decoded, observed, oracle, version, data)
