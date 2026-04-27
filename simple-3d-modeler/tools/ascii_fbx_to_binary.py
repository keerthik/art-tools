"""Convert ASCII FBX files to binary FBX.

ASCII FBX is a human-readable nested-block format; binary FBX is the
canonical interchange form. Blender's FBX importer (and our vendored
parser) only accept binary, so this module exists to migrate any
hand-written or tool-emitted ASCII files into something the loader can
read.

Scope:
- Tokenizes and parses a permissive subset of ASCII FBX (identifiers,
  strings, numbers, nested ``{ ... }`` blocks, and ``*N { a: ... }``
  array properties).
- Emits FBX binary, version 7400 by default. Pre-7500 binary uses 32-bit
  offsets and a 13-byte sentinel block; this matches the vendored parser
  in ``FileInterfaces/_blender_fbx``.
- Property type inference:
    string  → S      number-with-dot/exponent → D       integer → L
    array of integers → i (int32)            array of floats → d
- Element-name overrides force conventional types regardless of value
  shape (e.g. ``Vertices`` always becomes a double array even when all
  values look like integers).

CLI: ``python -m tools.ascii_fbx_to_binary input.fbx.ascii output.fbx``
"""

from __future__ import annotations

import argparse
import re
import struct
import sys
from dataclasses import dataclass, field
from pathlib import Path


HEADER_MAGIC = b"Kaydara FBX Binary\x20\x20\x00\x1a\x00"
DEFAULT_VERSION = 7400
SENTINEL = b"\x00" * 13

# Element names whose array properties have a conventional FBX type
# regardless of how the values look (e.g. integer-valued positions still
# encoded as doubles for tool compatibility).
_FORCE_DOUBLE_ARRAY = {
    "Vertices", "Normals", "Tangents", "Binormals",
    "UV", "Colors", "PointsIndex", "Points", "KnotVector",
    "Transform", "TransformLink", "Weights",
}
_FORCE_INT32_ARRAY = {
    "PolygonVertexIndex", "Edges", "UVIndex", "NormalsIndex",
    "ColorIndex", "Materials", "TextureUV", "Smoothing",
    "Indexes",
}


# --- Tokenizer ---

_TOKEN_RE = re.compile(
    r"""
    (?P<COMMENT>;[^\n]*)|
    (?P<WS>\s+)|
    (?P<STRING>"[^"]*")|
    (?P<ARRAY>\*\d+)|
    (?P<NUMBER>-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?)|
    (?P<IDENT>[A-Za-z_][A-Za-z0-9_]*)|
    (?P<COLON>:)|
    (?P<COMMA>,)|
    (?P<LBRACE>\{)|
    (?P<RBRACE>\})
    """,
    re.VERBOSE,
)


@dataclass
class Token:
    kind: str
    value: str
    pos: int


def tokenize(text: str) -> list[Token]:
    tokens: list[Token] = []
    pos = 0
    n = len(text)
    while pos < n:
        m = _TOKEN_RE.match(text, pos)
        if not m:
            ctx = text[pos:pos + 30].replace("\n", "\\n")
            raise SyntaxError(f"unexpected character at offset {pos}: {ctx!r}")
        kind = m.lastgroup
        value = m.group()
        pos = m.end()
        if kind in ("COMMENT", "WS"):
            continue
        tokens.append(Token(kind, value, m.start()))
    return tokens


# --- Parser ---

@dataclass
class Prop:
    """A single property on an FBX node.

    kind is one of: 'S' (string), 'L' (int), 'D' (float),
    'i' (int32 array), 'd' (double array).
    value is the unwrapped Python value (str, int, float, list[int|float]).
    """
    kind: str
    value: object


@dataclass
class Node:
    name: str
    props: list[Prop] = field(default_factory=list)
    children: list["Node"] = field(default_factory=list)


class _Parser:
    def __init__(self, tokens: list[Token]):
        self._tokens = tokens
        self._i = 0

    def _peek(self, offset: int = 0) -> Token | None:
        idx = self._i + offset
        return self._tokens[idx] if idx < len(self._tokens) else None

    def _eat(self, kind: str) -> Token:
        tok = self._peek()
        if tok is None or tok.kind != kind:
            got = "EOF" if tok is None else f"{tok.kind}({tok.value!r})"
            raise SyntaxError(f"expected {kind}, got {got}")
        self._i += 1
        return tok

    def parse_root(self) -> list[Node]:
        nodes: list[Node] = []
        while self._peek() is not None:
            nodes.append(self._parse_element())
        return nodes

    def _parse_element(self) -> Node:
        name_tok = self._eat("IDENT")
        self._eat("COLON")
        node = Node(name=name_tok.value)

        # Properties (comma-separated). Stop at LBRACE (body) or
        # at the start of the next element (IDENT followed by COLON)
        # or at RBRACE (end of parent's body) or EOF.
        first = True
        while True:
            tok = self._peek()
            if tok is None or tok.kind in ("LBRACE", "RBRACE"):
                break
            if tok.kind == "IDENT" and self._peek(1) is not None and self._peek(1).kind == "COLON":
                break
            if not first:
                self._eat("COMMA")
            node.props.append(self._parse_prop(node.name))
            first = False

        # Optional body
        if self._peek() is not None and self._peek().kind == "LBRACE":
            self._eat("LBRACE")
            while self._peek() is not None and self._peek().kind != "RBRACE":
                node.children.append(self._parse_element())
            self._eat("RBRACE")

        return node

    def _parse_prop(self, parent_name: str) -> Prop:
        tok = self._peek()
        if tok.kind == "STRING":
            self._i += 1
            return Prop("S", tok.value[1:-1])
        if tok.kind == "NUMBER":
            self._i += 1
            return _number_prop(tok.value)
        if tok.kind == "ARRAY":
            return self._parse_array_prop(parent_name, tok)
        raise SyntaxError(f"expected property, got {tok.kind}({tok.value!r})")

    def _parse_array_prop(self, parent_name: str, marker: Token) -> Prop:
        self._eat("ARRAY")
        declared_len = int(marker.value[1:])
        self._eat("LBRACE")
        ident = self._eat("IDENT")
        if ident.value != "a":
            raise SyntaxError(f"expected 'a:' in array body, got {ident.value!r}")
        self._eat("COLON")
        values: list = []
        first = True
        while self._peek() is not None and self._peek().kind == "NUMBER":
            if not first:
                # Allow trailing commas / commas between numbers; tolerate either
                pass
            tok = self._eat("NUMBER")
            values.append(tok.value)
            # Optional comma
            if self._peek() is not None and self._peek().kind == "COMMA":
                self._eat("COMMA")
            first = False
        self._eat("RBRACE")
        if len(values) != declared_len:
            raise SyntaxError(
                f"{parent_name}: array length mismatch (declared *{declared_len}, "
                f"got {len(values)} values)"
            )
        kind = _array_kind(parent_name, values)
        if kind == "i":
            return Prop("i", [int(v) for v in values])
        return Prop("d", [float(v) for v in values])


def _number_prop(text: str) -> Prop:
    if "." in text or "e" in text or "E" in text:
        return Prop("D", float(text))
    return Prop("L", int(text))


def _array_kind(parent_name: str, values: list[str]) -> str:
    if parent_name in _FORCE_DOUBLE_ARRAY:
        return "d"
    if parent_name in _FORCE_INT32_ARRAY:
        return "i"
    if all(("." not in v and "e" not in v and "E" not in v) for v in values):
        return "i"
    return "d"


# --- Binary serializer ---

def _encode_prop(prop: Prop) -> bytes:
    kind = prop.kind
    if kind == "S":
        data = prop.value.encode("utf-8")
        return b"S" + struct.pack("<I", len(data)) + data
    if kind == "L":
        return b"L" + struct.pack("<q", int(prop.value))
    if kind == "D":
        return b"D" + struct.pack("<d", float(prop.value))
    if kind == "i":
        vals = prop.value
        raw = struct.pack(f"<{len(vals)}i", *vals)
        return b"i" + struct.pack("<III", len(vals), 0, len(raw)) + raw
    if kind == "d":
        vals = prop.value
        raw = struct.pack(f"<{len(vals)}d", *vals)
        return b"d" + struct.pack("<III", len(vals), 0, len(raw)) + raw
    raise ValueError(f"unsupported prop kind: {kind!r}")


def _serialize_node(node: Node, offset: int) -> bytes:
    name_bytes = node.name.encode("ascii")
    prop_blob = b"".join(_encode_prop(p) for p in node.props)
    prop_list_len = len(prop_blob)

    children_blob = b""
    if node.children:
        child_offset = offset + 13 + len(name_bytes) + prop_list_len
        for child in node.children:
            cb = _serialize_node(child, child_offset)
            children_blob += cb
            child_offset += len(cb)
        children_blob += SENTINEL

    end_offset = offset + 13 + len(name_bytes) + prop_list_len + len(children_blob)
    header = struct.pack(
        "<IIIB",
        end_offset,
        len(node.props),
        prop_list_len,
        len(name_bytes),
    )
    return header + name_bytes + prop_blob + children_blob


def serialize(nodes: list[Node], version: int = DEFAULT_VERSION) -> bytes:
    if version >= 7500:
        raise NotImplementedError("FBX 7500+ binary writer not implemented")
    out = HEADER_MAGIC + struct.pack("<I", version)
    cursor = len(out)
    for node in nodes:
        chunk = _serialize_node(node, cursor)
        out += chunk
        cursor += len(chunk)
    out += SENTINEL  # top-level terminator
    return out


# --- Public API ---

def ascii_to_binary(ascii_text: str, version: int = DEFAULT_VERSION) -> bytes:
    tokens = tokenize(ascii_text)
    parser = _Parser(tokens)
    nodes = parser.parse_root()
    return serialize(nodes, version=version)


def convert_file(in_path: Path | str, out_path: Path | str, version: int = DEFAULT_VERSION) -> int:
    in_path = Path(in_path)
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    data = ascii_to_binary(in_path.read_text(), version=version)
    out_path.write_bytes(data)
    return len(data)


# --- CLI ---

def _build_argparser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="ascii_fbx_to_binary",
        description="Convert an ASCII FBX file to binary FBX.",
    )
    p.add_argument("input", type=Path, help="ASCII FBX path")
    p.add_argument("output", type=Path, help="Output binary FBX path")
    p.add_argument(
        "--version",
        type=int,
        default=DEFAULT_VERSION,
        help=f"FBX version to write (default: {DEFAULT_VERSION}, must be < 7500)",
    )
    return p


def main(argv: list[str] | None = None) -> int:
    args = _build_argparser().parse_args(argv)
    n = convert_file(args.input, args.output, version=args.version)
    print(f"wrote {args.output} ({n} bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
