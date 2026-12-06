"""Byte-preservation checks only. Does not construct SQL or authorize edits."""
from dataclasses import dataclass
from hashlib import sha256


class IntegrityError(ValueError):
    """Fixed code, without source contents or paths."""


@dataclass(frozen=True, slots=True)
class ByteEdit:
    start: int
    end: int
    before: bytes
    after: bytes


@dataclass(frozen=True, slots=True)
class ByteVerification:
    original_sha256: str
    revised_sha256: str
    original_size: int
    revised_size: int
    edit_count: int


def verify_byte_changes(original: bytes, revised: bytes, edits: tuple[ByteEdit, ...]):
    """Prove exactly the declared replacements/deletions, not their authority.

    Edits are half-open byte ranges in original order. Insertion-only and no-op
    edits are intentionally unsupported. No output is constructed or written.
    """
    if type(original) is not bytes or type(revised) is not bytes or type(edits) is not tuple:
        raise IntegrityError("BYTE_INPUT_INVALID")
    src, dst = memoryview(original), memoryview(revised)
    left = right = 0
    for edit in edits:
        if (type(edit) is not ByteEdit or type(edit.start) is not int or type(edit.end) is not int
                or not left <= edit.start < edit.end <= len(src)
                or type(edit.before) is not bytes or type(edit.after) is not bytes):
            raise IntegrityError("BYTE_EDIT_RANGE_INVALID")
        if src[edit.start:edit.end] != edit.before:
            raise IntegrityError("BYTE_EDIT_ORIGINAL_MISMATCH")
        if edit.before == edit.after:
            raise IntegrityError("BYTE_EDIT_NOOP")
        unchanged = edit.start - left
        if src[left:edit.start] != dst[right:right + unchanged]:
            raise IntegrityError("BYTE_UNAUTHORIZED_CHANGE")
        right += unchanged
        if dst[right:right + len(edit.after)] != edit.after:
            raise IntegrityError("BYTE_EDIT_RESULT_MISMATCH")
        right += len(edit.after)
        left = edit.end
    if src[left:] != dst[right:]:
        raise IntegrityError("BYTE_UNAUTHORIZED_CHANGE")
    return ByteVerification(sha256(original).hexdigest(), sha256(revised).hexdigest(),
                            len(original), len(revised), len(edits))


@dataclass(frozen=True, slots=True)
class ExpectedSource:
    occurrence: int
    sha256: str
    size: int
    edits: tuple[ByteEdit, ...]


@dataclass(frozen=True, slots=True)
class CandidateBytes:
    occurrence: int
    original: bytes
    revised: bytes


def verify_complete_batch(expected: tuple[ExpectedSource, ...], candidates):
    """Verify every occurrence in order; return receipts only after total success.

    The caller must supply an independently authorized expected plan in the future.
    This function accepts an iterable of byte pairs and performs no filesystem IO,
    manifest publication, SQL interpretation, or authorization.
    """
    from itertools import zip_longest
    import re
    if type(expected) is not tuple or not expected:
        raise IntegrityError("BATCH_EXPECTED_INVALID")
    seen = set()
    for source in expected:
        if (type(source) is not ExpectedSource or type(source.occurrence) is not int
                or source.occurrence <= 0 or source.occurrence in seen
                or type(source.sha256) is not str or re.fullmatch(r"[0-9a-f]{64}", source.sha256) is None
                or type(source.size) is not int or source.size <= 0 or type(source.edits) is not tuple):
            raise IntegrityError("BATCH_EXPECTED_INVALID")
        seen.add(source.occurrence)
    missing = object()
    receipts = []
    for source, candidate in zip_longest(expected, candidates, fillvalue=missing):
        if source is missing or candidate is missing:
            raise IntegrityError("BATCH_COUNT_MISMATCH")
        if (type(candidate) is not CandidateBytes or type(candidate.occurrence) is not int
                or candidate.occurrence != source.occurrence):
            raise IntegrityError("BATCH_OCCURRENCE_MISMATCH")
        if (type(candidate.original) is not bytes or len(candidate.original) != source.size
                or sha256(candidate.original).hexdigest() != source.sha256):
            raise IntegrityError("BATCH_SOURCE_INTEGRITY")
        receipt = verify_byte_changes(candidate.original, candidate.revised, source.edits)
        receipts.append((source.occurrence, receipt))
    return tuple(receipts)
