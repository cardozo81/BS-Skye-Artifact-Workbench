import sqlite3
import unittest
from types import SimpleNamespace as NS

from bs_skye_workbench.source_preflight import compare_source_records


def span(start,end):
    return NS(start=start,end=end)


class SourceRecordTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(':memory:')
        self.addCleanup(self.db.close)
        self.db.executescript('''CREATE TABLE sql_items(id,encoding,state,code);
        CREATE TABLE sql_blocks(id,item_id,ordinal,marker_start,marker_end,statement_start,statement_end,state,code,
            root_observed,attribute_observed,value_state,value_start,value_end,guard_start,guard_end);
        CREATE TABLE sql_projections(block_id,ordinal,column_name,start_byte,end_byte);
        CREATE TABLE sql_observed_evidence(block_id,brick_uuid,header_text_id,header_brick,sql_text_id,generator_is_uuid,
            generator_start,generator_end,comment_start,comment_end,value_form);
        INSERT INTO sql_items VALUES (1,'ascii','INDETERMINATE','shape');
        INSERT INTO sql_blocks VALUES (1,1,1,0,3,3,9,'INDETERMINATE','shape','r','a','EMPTY_LITERAL',5,7,7,9);
        INSERT INTO sql_projections VALUES (1,1,'uuid',3,4),(1,2,'value_field',5,7);
        INSERT INTO sql_observed_evidence VALUES (1,'b','name','brick','name',1,3,4,0,11,'EMPTY_LITERAL');''')
        self.raw = b"/*\nG ''XX*/"
        ev = NS(brick_uuid='b',header_text_id='name',header_brick='brick',sql_text_id='name',generator_is_uuid=True,
                generator=span(3,4),comment=span(0,11),value_form='EMPTY_LITERAL')
        self.block = NS(marker=span(0,3),statement=span(3,9),state='INDETERMINATE',code='shape',root_observed='r',
                        attribute_observed='a',value_state='EMPTY_LITERAL',value_field=span(5,7),guard=span(7,9),
                        observed=ev,columns=('uuid','value_field'),projections=(span(3,4),span(5,7)))
        self.parsed = NS(encoding='ascii',state='INDETERMINATE',code='shape',blocks=(self.block,))

    def compare(self):
        return compare_source_records(self.db,1,self.raw,self.parsed)

    def test_exact_read_only(self):
        before = self.db.total_changes
        self.db.execute('PRAGMA query_only=ON')
        self.assertEqual(self.compare(),'REPLAY_MATCH_OBSERVED')
        self.assertEqual(self.db.total_changes,before)

    def test_record_drift(self):
        cases = [('UPDATE sql_items SET encoding=\'utf-8\'','SCRIPT_RECORD_MISMATCH'),
                 ('DELETE FROM sql_blocks','BLOCK_COUNT_MISMATCH'),
                 ('UPDATE sql_blocks SET attribute_observed=\'other\'','BLOCK_RECORD_MISMATCH'),
                 ('UPDATE sql_projections SET start_byte=4 WHERE ordinal=1','PROJECTION_RECORD_MISMATCH'),
                 ('UPDATE sql_observed_evidence SET brick_uuid=\'other\'','ROLE_RECORD_MISMATCH'),
                 ('DELETE FROM sql_observed_evidence','ROLE_RECORD_MISMATCH')]
        for statement,expected in cases:
            with self.subTest(expected=expected):
                self.db.execute('SAVEPOINT example')
                self.db.execute(statement)
                self.assertEqual(self.compare(),expected)
                self.db.execute('ROLLBACK TO example')
                self.db.execute('RELEASE example')

    def test_invalid_bytes(self):
        self.raw = self.raw.replace(b"''",b"xx")
        self.assertEqual(self.compare(),'SOURCE_SPAN_INVALID')
        self.raw = b"/*\nG ''XX//"
        self.assertEqual(self.compare(),'SOURCE_SPAN_INVALID')
        self.raw = b"/*\nG ''XX*/"
        self.block.observed.comment.end = 12
        self.assertEqual(self.compare(),'SOURCE_SPAN_INVALID')

    def test_limited_and_unsupported_are_not_observed(self):
        self.db.execute('DELETE FROM sql_blocks')
        self.parsed.blocks = ()
        self.assertEqual(self.compare(),'REPLAY_MATCH_LIMITED')
        self.parsed.state = 'UNSUPPORTED'
        self.db.execute("UPDATE sql_items SET state='UNSUPPORTED'")
        self.assertEqual(self.compare(),'REPLAY_MATCH_UNSUPPORTED')

    def test_cancellation(self):
        def stop():
            raise InterruptedError
        with self.assertRaises(InterruptedError):
            compare_source_records(self.db,1,self.raw,self.parsed,check_cancel=stop)
