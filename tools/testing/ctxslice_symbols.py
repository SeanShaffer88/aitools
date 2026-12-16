"""Declaration spans and lexical references for ctxslice, not semantic resolution."""
import ast
import bisect
from pathlib import PurePath
import re


def unique(values):
    return list(dict.fromkeys(values))[:128]


def python_index(text):
    try:
        tree = ast.parse(text)
    except (SyntaxError, ValueError, RecursionError):
        return [], []
    decls, imports = [], []
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            start = min([node.lineno] + [x.lineno for x in node.decorator_list])
            if isinstance(node, ast.ClassDef):
                kind = "class"
                args = [ast.unparse(x) for x in [*node.bases, *node.keywords]]
                signature = f"class {node.name}" + ("(" + ", ".join(args) + ")" if args else "")
            else:
                kind = "function"
                prefix = "async def" if isinstance(node, ast.AsyncFunctionDef) else "def"
                signature = f"{prefix} {node.name}({ast.unparse(node.args)})"
                if node.returns:
                    signature += " -> " + ast.unparse(node.returns)
            refs = unique(x.id if isinstance(x, ast.Name) else x.attr
                          for x in ast.walk(node)
                          if isinstance(x, (ast.Name, ast.Attribute)))
            decls.append(dict(name=node.name, kind=kind, start_line=start,
                              end_line=node.end_lineno or node.lineno,
                              signature=signature[:600], refs=refs))
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            names = [x.asname or (x.name.split(".")[0] if isinstance(node, ast.Import) else x.name)
                     for x in node.names]
            imports.append(dict(start_line=node.lineno, end_line=node.end_lineno or node.lineno,
                                names=unique(names)))
    return decls, imports


RUST = re.compile(
    r'//[^\r\n]*|/\*|(?:br|cr|r)(?P<raw>#{0,255})"|'
    r'(?:b|c)?"(?:[^"\\]|\\[\s\S])*"|'
    r"(?:b)?'(?:[^'\\\r\n]|\\(?:u\{[a-fA-F0-9]+\}|x[a-fA-F0-9]{2}|[^\r\n]))'|"
    r'(?:r#)?[^\W\d]\w*|[{}()[\];!]', re.UNICODE)
COMMENT = re.compile(r'/\*|\*/')
ID = re.compile(r'(?:r#)?[^\W\d]\w*\Z', re.UNICODE)
DECL = {"fn": "function", "struct": "struct", "enum": "enum", "trait": "trait",
        "type": "type", "union": "union", "mod": "module"}
BRACKETS = {"(": ")", "[": "]", "{": "}"}


def rust_tokens(text):
    pos = 0
    while match := RUST.search(text, pos):
        value = match[0]
        pos = match.end()
        if value == "/*":
            depth = 1
            while depth and (edge := COMMENT.search(text, pos)):
                depth += 1 if edge[0] == "/*" else -1
                pos = edge.end()
            if depth:
                return
        elif match["raw"] is not None:
            ending = '"' + match["raw"]
            end = text.find(ending, pos)
            if end < 0:
                return
            pos = end + len(ending)
        elif not value.startswith("//") and not any(c in value for c in "\"'"):
            yield value, match.start(), match.end()


def rust_index(text):
    tok = list(rust_tokens(text))
    words = [x[0] for x in tok]
    ends = {}
    stack = []
    for i, word in enumerate(words):
        if word in BRACKETS:
            stack.append(i)
        elif word in BRACKETS.values():
            if stack and BRACKETS[words[stack[-1]]] == word:
                ends[stack.pop()] = i
            else:
                stack.clear()
    lines = [m.start() for m in re.finditer(r"\n", text)]

    def line(offset):
        return bisect.bisect_left(lines, offset) + 1

    decls, imports = [], []
    # Tokens inside macro invocations cannot safely be treated as declarations.
    macros = set()
    for i, word in enumerate(words):
        if word == "!" and i + 1 < len(words):
            j = i + 1
            if i and words[i - 1] == "macro_rules":
                j += 1
            if j in ends:
                macros.add((j, ends[j]))
    skip_through = -1
    starts = {start: end for start, end in macros}
    for i, word in enumerate(words):
        skip_through = max(skip_through, starts.get(i, -1))
        if i <= skip_through:
            continue
        if word not in DECL and word != "use":
            continue
        if i + 1 >= len(words) or not ID.fullmatch(words[i + 1]):
            continue
        j = i + 1
        while j < len(tok):
            token = words[j]
            if token == ";":
                break
            if token == "{" and word != "use":
                break
            if token in BRACKETS:
                if j not in ends:
                    break
                j = ends[j] + 1
                continue
            if token in BRACKETS.values():
                break
            j += 1
        if j >= len(tok):
            continue
        token = words[j]
        if token == ";":
            end = j
        elif token == "{" and j in ends and word != "use":
            end = ends[j]
        else:
            continue
        if word == "use":
            names = unique(x.removeprefix("r#") for x in words[i + 1:end]
                           if ID.fullmatch(x) and x not in {"as", "self", "super", "crate"})
            imports.append(dict(start_line=line(tok[i][1]), end_line=line(tok[end][2] - 1),
                                names=names))
            continue
        start_offset = tok[i][1]
        left = text.rfind("\n", 0, start_offset) + 1
        prefix = text[left:start_offset]
        if re.fullmatch(r"\s*(?:(?:pub(?:\([^)]*\))?|unsafe|async|const|default)\s+)*", prefix):
            start_offset = left
            left = text.rfind("\n", 0, max(0, left - 1)) + 1
            while left < start_offset and re.fullmatch(
                    r"\s*#\[[^\n]*\]\s*", text[left:start_offset]):
                start_offset = left
                left = text.rfind("\n", 0, max(0, left - 1)) + 1
        signature_start = tok[i][1] if start_offset < tok[i][1] else start_offset
        signature = " ".join(text[signature_start:tok[j][1]].split())[:600]
        refs = unique(x.removeprefix("r#") for x in words[i + 2:end]
                      if ID.fullmatch(x)
                      and x not in {"fn", "struct", "enum", "trait", "type", "mod",
                                    "pub", "use", "let", "mut", "self", "Self", "as",
                                    "where", "const", "match", "if", "else", "return"})
        decls.append(dict(name=words[i + 1].removeprefix("r#"), kind=DECL[word],
                          start_line=line(start_offset), end_line=line(tok[end][2] - 1),
                          signature=signature, refs=refs))
    return decls, imports


def index_source(path: str, text: str) -> tuple[list[dict], list[dict]]:
    """Return source-ordered declaration and import records with 1-based spans."""
    suffix = PurePath(path).suffix.lower()
    if suffix == ".py":
        try:
            result = python_index(text)
        except RecursionError:
            return [], []
    elif suffix == ".rs":
        result = rust_index(text)
    else:
        return [], []
    return tuple(sorted(rows, key=lambda row: (row["start_line"], row["end_line"],
                                               row.get("name", ""))) for rows in result)
