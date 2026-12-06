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
