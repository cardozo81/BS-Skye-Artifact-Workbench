import unittest
from hashlib import sha256

from bs_skye_workbench.byte_verification import ByteEdit, IntegrityError, verify_byte_changes


class ByteVerificationTests(unittest.TestCase):
    def test_identity(self):
        raw = b'\xef\xbb\xbfunchanged\r\n'
        receipt = verify_byte_changes(raw, raw, ())
        self.assertEqual(receipt.original_sha256, sha256(raw).hexdigest())
        self.assertEqual(receipt.original_sha256, receipt.revised_sha256)
        self.assertEqual(receipt.edit_count, 0)

    def test_replacement_and_deletions(self):
        raw = b"prefix\r\n/*a''b*/\r\nsuffix"
        start = raw.index(b'/*')
        value = raw.index(b"''")
        end = raw.index(b'*/')
        edits = (ByteEdit(start, start+2, b'/*', b''),
                 ByteEdit(value, value+2, b"''", b"'new'"),
                 ByteEdit(end, end+2, b'*/', b''))
        result = b"prefix\r\na'new'b\r\nsuffix"
        receipt = verify_byte_changes(raw, result, edits)
        self.assertEqual(receipt.edit_count, 3)
        self.assertEqual(receipt.revised_size, len(result))
        for changed in (result+b'x', result[:-1], result.replace(b'\r\n',b'\n'), result.replace(b'new',b'bad')):
            with self.subTest(changed=changed), self.assertRaises(IntegrityError):
                verify_byte_changes(raw, changed, edits)

    def test_utf16_bom_and_adjacent_ranges(self):
        raw = b'\xff\xfe' + 'ABZ'.encode('utf-16-le')
        result = b'\xff\xfe' + 'longZ'.encode('utf-16-le')
        edits = (ByteEdit(2,4,b'A\0',b''), ByteEdit(4,6,b'B\0','long'.encode('utf-16-le')))
        self.assertEqual(verify_byte_changes(raw,result,edits).edit_count,2)
        with self.assertRaises(IntegrityError):
            verify_byte_changes(raw,result[2:],edits)

    def test_invalid_edits(self):
        cases = ((ByteEdit(-1,1,b'a',b'x'),), (ByteEdit(1,1,b'',b'x'),),
                 (ByteEdit(1,4,b'bc',b'x'),), (ByteEdit(0,1,b'z',b'x'),),
                 (ByteEdit(0,1,b'a',b'a'),), (ByteEdit(True,2,b'b',b'x'),),
                 (ByteEdit(0,2,b'ab',b'x'),ByteEdit(1,3,b'bc',b'y')),
                 (ByteEdit(2,3,b'c',b'x'),ByteEdit(0,1,b'a',b'y')))
        for edits in cases:
            with self.subTest(edits=edits), self.assertRaises(IntegrityError):
                verify_byte_changes(b'abc',b'xyz',edits)
        with self.assertRaises(IntegrityError):
            verify_byte_changes(b'abc',b'xyz',())
        with self.assertRaises(IntegrityError):
            verify_byte_changes(b'abc',b'abc',[])


class BatchVerificationTests(unittest.TestCase):
    def setUp(self):
        from bs_skye_workbench.byte_verification import CandidateBytes, ExpectedSource
        raw = b'abc'
        digest = sha256(raw).hexdigest()
        self.expected = (ExpectedSource(5,digest,3,(ByteEdit(1,2,b'b',b'new'),)),
                         ExpectedSource(8,digest,3,()))
        self.candidates = (CandidateBytes(5,raw,b'anewc'), CandidateBytes(8,raw,raw))

    def test_complete_distinct_occurrences_with_equal_original_content(self):
        from bs_skye_workbench.byte_verification import verify_complete_batch
        results = verify_complete_batch(self.expected,iter(self.candidates))
        self.assertEqual([i for i,_ in results],[5,8])
        self.assertEqual([r.edit_count for _,r in results],[1,0])
        self.assertEqual(results[1][1].original_sha256,results[1][1].revised_sha256)

    def test_missing_extra_reordered_and_duplicate(self):
        from bs_skye_workbench.byte_verification import verify_complete_batch
        for items in (self.candidates[:1], self.candidates+self.candidates[:1],
                      self.candidates[::-1], self.candidates[:1]*2):
            with self.subTest(items=items), self.assertRaises(IntegrityError):
                verify_complete_batch(self.expected,items)
        for expected in ((),self.expected[:1]*2):
            with self.assertRaises(IntegrityError):
                verify_complete_batch(expected,self.candidates)

    def test_changed_original_and_undeclared_edit(self):
        from bs_skye_workbench.byte_verification import CandidateBytes, verify_complete_batch
        for bad in (CandidateBytes(8,b'xyz',b'xyz'),CandidateBytes(8,b'abc',b'abx')):
            with self.assertRaises(IntegrityError):
                verify_complete_batch(self.expected,(self.candidates[0],bad))
