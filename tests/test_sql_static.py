import hashlib
import io
import unittest

from bs_skye_workbench.sql_static import SqlLimits, SqlUnsupported, analyze_sql

MARKER="/* -- Add attribute synthetic */"
STATEMENT="INSERT INTO target (value_field, a) SELECT '', fn('x,y') FROM DUAL WHERE NOT EXISTS (SELECT 1 FROM target);"

class SqlStaticTests(unittest.TestCase):
    def test_structure_and_offsets(self):
        for encoding,bom in (("ascii",b""),("utf-8",b"\xef\xbb\xbf"),("utf-16-le",b"\xff\xfe"),("utf-16-be",b"\xfe\xff")):
            with self.subTest(encoding=encoding):
                raw=bom+(MARKER+"\r\n"+STATEMENT).encode(encoding)
                stream=io.BytesIO(raw)
                result=analyze_sql(stream)
                self.assertEqual(result.sha256,hashlib.sha256(raw).hexdigest())
                self.assertEqual(stream.getvalue(),raw)
                self.assertEqual(result.state,"INDETERMINATE")
                block=result.blocks[0]
                self.assertEqual(block.state,"INDETERMINATE")
                self.assertEqual(block.columns,("value_field","a"))
                self.assertEqual(raw[block.value_field.start:block.value_field.end].decode(encoding),"''")
                self.assertEqual(raw[block.guard.start:block.guard.end].decode(encoding),"WHERE NOT EXISTS (SELECT 1 FROM target)")

    def test_reordered_column_and_filled_value(self):
        statement="INSERT INTO target (a, value_field) SELECT fn(1,2), 'filled' WHERE NOT EXISTS (SELECT 1);"
        raw=(MARKER+statement).encode()
        block=analyze_sql(io.BytesIO(raw)).blocks[0]
        self.assertEqual(raw[block.value_field.start:block.value_field.end],b"'filled'")
        self.assertEqual(block.state,"INDETERMINATE")

    def test_marker_inside_string_or_comment(self):
        for source in ("SELECT '/* -- Add attribute */';","-- /* -- Add attribute */\nSELECT 1;","/* -- Add attributeX */ SELECT 1;"):
            result=analyze_sql(io.BytesIO(source.encode()))
            self.assertEqual(result.code,"SQL_MARKER_MISSING")
            self.assertEqual(result.blocks,())

    def test_unsupported_grammar(self):
        for statement in ("UPDATE target SET value_field='';","INSERT INTO target (a) SELECT 1;",
                          "INSERT INTO target (a,value_field) SELECT 1 WHERE NOT EXISTS (SELECT 1);"):
            result=analyze_sql(io.BytesIO((MARKER+statement).encode()))
            self.assertEqual(result.blocks[0].state,"UNSUPPORTED")

    def test_fail_closed_modes(self):
        for source in ("/*! SELECT 1 */;","SELECT \"mode\";","SELECT 'a\\b';","SELECT 1 "+MARKER+";",
                       MARKER+MARKER+STATEMENT,MARKER+STATEMENT[:-1]):
            result=analyze_sql(io.BytesIO(source.encode()))
            self.assertEqual(result.state,"UNSUPPORTED")
            self.assertEqual(result.blocks,())

    def test_unknown_encoding_and_limits(self):
        result=analyze_sql(io.BytesIO("SELECT 'ç';".encode()))
        self.assertEqual(result.code,"SQL_ENCODING_UNCONFIRMED")
        with self.assertRaises(SqlUnsupported):
            analyze_sql(io.BytesIO(b"SELECT 1;"),limits=SqlLimits(max_bytes=4))
        result=analyze_sql(io.BytesIO(b"SELECT 1;"),limits=SqlLimits(max_tokens=1))
        self.assertEqual(result.code,"SQL_TOKEN_COUNT")
