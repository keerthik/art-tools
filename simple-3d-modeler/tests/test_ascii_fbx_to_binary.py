"""Tests for the ASCII FBX → binary FBX converter."""

import pytest

from FileInterfaces._blender_fbx import parse_fbx
from tools.ascii_fbx_to_binary import (
    Node,
    Prop,
    ascii_to_binary,
    serialize,
    tokenize,
)


# --- Tokenizer ---

class TestTokenize:
    def test_skips_comments_and_whitespace(self):
        toks = tokenize("; a comment\n  Foo: 1\n")
        assert [t.kind for t in toks] == ["IDENT", "COLON", "NUMBER"]

    def test_strings_have_quotes_in_value(self):
        toks = tokenize('Name: "hello"')
        assert toks[2].kind == "STRING"
        assert toks[2].value == '"hello"'

    def test_array_marker(self):
        toks = tokenize("Vertices: *9 { a: 0 }")
        kinds = [t.kind for t in toks]
        assert "ARRAY" in kinds
        assert toks[2].value == "*9"

    def test_negative_number(self):
        toks = tokenize("a: -3")
        assert toks[-1].kind == "NUMBER"
        assert toks[-1].value == "-3"


# --- Parser + serializer end-to-end via the vendored parser ---

def _parse_binary(data: bytes, tmp_path) -> object:
    p = tmp_path / "out.fbx"
    p.write_bytes(data)
    return parse_fbx.parse(str(p))[0]


def _find(elem, name: bytes):
    for c in elem.elems:
        if c is not None and c.id == name:
            return c
    return None


class TestRoundTrip:
    def test_simple_scalar_props(self, tmp_path):
        binary = ascii_to_binary('Header: 100, "name"')
        root = _parse_binary(binary, tmp_path)
        node = _find(root, b"Header")
        assert node is not None
        assert node.props[0] == 100
        assert node.props[1] == b"name"

    def test_nested_block(self, tmp_path):
        binary = ascii_to_binary(
            "Outer: {\n"
            "    Inner: 42\n"
            "}\n"
        )
        root = _parse_binary(binary, tmp_path)
        outer = _find(root, b"Outer")
        assert outer is not None
        inner = _find(outer, b"Inner")
        assert inner is not None
        assert inner.props[0] == 42

    def test_int_array(self, tmp_path):
        binary = ascii_to_binary("PolygonVertexIndex: *3 { a: 0,1,-3 }")
        root = _parse_binary(binary, tmp_path)
        node = _find(root, b"PolygonVertexIndex")
        assert list(node.props[0]) == [0, 1, -3]

    def test_double_array_forced_by_name(self, tmp_path):
        # "Vertices" forces double encoding even when values look integer
        binary = ascii_to_binary("Vertices: *3 { a: 0,1,2 }")
        root = _parse_binary(binary, tmp_path)
        node = _find(root, b"Vertices")
        # array.array typecode 'd' for double
        assert node.props[0].typecode == "d"
        assert list(node.props[0]) == [0.0, 1.0, 2.0]

    def test_double_array_inferred_from_decimal(self, tmp_path):
        binary = ascii_to_binary("Misc: *2 { a: 1.5,2.5 }")
        root = _parse_binary(binary, tmp_path)
        node = _find(root, b"Misc")
        assert node.props[0].typecode == "d"
        assert list(node.props[0]) == [1.5, 2.5]

    def test_comments_ignored(self, tmp_path):
        binary = ascii_to_binary(
            "; a leading comment\n"
            "Foo: 1 ; trailing comment\n"
        )
        root = _parse_binary(binary, tmp_path)
        assert _find(root, b"Foo") is not None


class TestErrors:
    def test_array_length_mismatch(self):
        with pytest.raises(SyntaxError, match="length mismatch"):
            ascii_to_binary("Things: *5 { a: 1,2,3 }")

    def test_unknown_token(self):
        with pytest.raises(SyntaxError, match="unexpected character"):
            ascii_to_binary("Foo: @")

    def test_missing_a_marker(self):
        with pytest.raises(SyntaxError, match="'a:'"):
            ascii_to_binary("Vertices: *1 { b: 1 }")


class TestSerializerHeader:
    def test_emits_kaydara_header(self):
        binary = ascii_to_binary("Foo: 1")
        assert binary.startswith(b"Kaydara FBX Binary\x20\x20\x00\x1a\x00")

    def test_serialize_rejects_7500_plus(self):
        with pytest.raises(NotImplementedError):
            serialize([Node("Foo", [Prop("L", 1)])], version=7500)


class TestFixtureRoundTrip:
    """End-to-end: convert tests/fixtures/triangle.fbx.ascii through
    the converter + parser and verify the resulting tree."""

    def test_fixture_geometry(self, tmp_path):
        from pathlib import Path
        ascii_text = (Path(__file__).parent / "fixtures" / "triangle.fbx.ascii").read_text()
        binary = ascii_to_binary(ascii_text)
        root = _parse_binary(binary, tmp_path)
        objects = _find(root, b"Objects")
        assert objects is not None
        geom = _find(objects, b"Geometry")
        assert geom is not None
        verts = _find(geom, b"Vertices")
        idx = _find(geom, b"PolygonVertexIndex")
        assert verts is not None and idx is not None
        assert len(verts.props[0]) == 9
        assert list(idx.props[0]) == [0, 1, -3]
