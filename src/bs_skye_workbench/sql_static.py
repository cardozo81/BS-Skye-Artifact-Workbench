"""Análise lexical e estrutural somente leitura. Nenhum executor SQL ou gerador."""
from dataclasses import dataclass
import hashlib
import re
from typing import BinaryIO

MARKER = "/* -- Add attribute"


class SqlUnsupported(ValueError):
    """Código sanitizado; nunca contém o texto importado."""


@dataclass(frozen=True, slots=True)
class SqlLimits:
    max_bytes: int = 8 * 1024**2
    max_tokens: int = 100_000
    max_token_chars: int = 65536
    max_depth: int = 64
    max_blocks: int = 4096

    def __post_init__(self):
        for name, cap in (("max_bytes",8*1024**2),("max_tokens",100_000),
                          ("max_token_chars",65536),("max_depth",64),("max_blocks",4096)):
            value=getattr(self,name)
            if type(value) is not int or not 0 < value <= cap:
                raise ValueError("Limite SQL inválido.")


@dataclass(frozen=True, slots=True)
class Span:
    start: int
    end: int


@dataclass(frozen=True, slots=True)
class Token:
    kind: str
    text: str
    span: Span


@dataclass(frozen=True, slots=True)
class SqlBlock:
    marker: Span
    statement: Span
    state: str
    code: str
    columns: tuple[str,...] = ()
    projections: tuple[Span,...] = ()
    value_field: Span | None = None
    guard: Span | None = None
    root_observed: str | None = None
    attribute_observed: str | None = None
    value_state: str = "UNKNOWN"


@dataclass(frozen=True, slots=True)
class SqlAnalysis:
    sha256: str
    size_bytes: int
    encoding: str | None
    state: str
    code: str
    blocks: tuple[SqlBlock,...] = ()


def _decode(raw):
    if raw.startswith((b"\xff\xfe\x00\x00",b"\x00\x00\xfe\xff")):
        raise SqlUnsupported("SQL_ENCODING_UNSUPPORTED")
    for bom,encoding in ((b"\xef\xbb\xbf","utf-8"),(b"\xff\xfe","utf-16-le"),(b"\xfe\xff","utf-16-be")):
        if raw.startswith(bom):
            return raw[len(bom):].decode(encoding,"strict"),encoding,len(bom)
    # ASCII has no ambiguity for this restricted lexer; BOM-less non-ASCII
    # cannot establish a unique source encoding without external evidence.
    if not raw.isascii():
        raise SqlUnsupported("SQL_ENCODING_UNCONFIRMED")
    return raw.decode("ascii"),"ascii",0


_WORD=re.compile(r"[A-Za-z_][A-Za-z0-9_$]*")
_NUMBER=re.compile(r"[0-9]+(?:\.[0-9]+)?")
_SPACE=re.compile(r"[ \t\r\n\f]+")


def _lex(text,encoding,offset,limits,check_cancel):
    i=0
    tokens=0
    while i<len(text):
        check_cancel()
        start=i
        kind=None
        if match:=_SPACE.match(text,i):
            i=match.end()
        elif text.startswith("/*",i):
            end=text.find("*/",i+2)
            if end<0 or text.find("/*",i+2,end)>=0:
                raise SqlUnsupported("SQL_COMMENT_UNSUPPORTED")
            i=end+2
            fragment=text[start:i]
            if fragment.startswith(("/*!","/*+","/*M!","/*m!")):
                raise SqlUnsupported("SQL_EXECUTABLE_COMMENT")
            if fragment.startswith(MARKER) and (fragment[len(MARKER):].startswith("*/") or
                    fragment[len(MARKER):len(MARKER)+1] in (" ","\t","\r","\n")):
                kind="MARKER"
        elif text.startswith("--",i):
            if i+2<len(text) and text[i+2] not in " \t\r\n\f":
                raise SqlUnsupported("SQL_COMMENT_MODE_UNCONFIRMED")
            end=text.find("\n",i+2)
            i=len(text) if end<0 else end
        elif text[i] in ("'",chr(96)):
            quote=text[i]
            i+=1
            while i<len(text):
                if text[i]=="\\":
                    raise SqlUnsupported("SQL_ESCAPE_MODE_UNCONFIRMED")
                if text[i]==quote:
                    if i+1<len(text) and text[i+1]==quote:
                        i+=2
                        continue
                    i+=1
                    break
                i+=1
                if i-start>limits.max_token_chars:
                    raise SqlUnsupported("SQL_TOKEN_LIMIT")
            else:
                raise SqlUnsupported("SQL_QUOTE_UNCLOSED")
            kind="STRING" if quote=="'" else "IDENT"
        elif match:=_WORD.match(text,i):
            i=match.end()
            kind="WORD"
        elif match:=_NUMBER.match(text,i):
            i=match.end()
            kind="NUMBER"
        elif text[i] in "(),.;=+-*/<>!%":
            i+=1
            kind="SYMBOL"
        else:
            raise SqlUnsupported("SQL_TOKEN_UNSUPPORTED")
        if i-start>limits.max_token_chars:
            raise SqlUnsupported("SQL_TOKEN_LIMIT")
        fragment=text[start:i]
        end_offset=offset+len(fragment.encode(encoding))
        if kind is not None:
            tokens+=1
            if tokens>limits.max_tokens:
                raise SqlUnsupported("SQL_TOKEN_COUNT")
            yield Token(kind,fragment,Span(offset,end_offset))
        offset=end_offset


def _word(token,word):
    return token.kind=="WORD" and token.text.upper()==word


def _identifier(token):
    if token.kind=="WORD":
        return token.text
    if token.kind=="IDENT" and _WORD.fullmatch(token.text[1:-1]):
        return token.text[1:-1]
    raise SqlUnsupported("SQL_IDENTIFIER_UNSUPPORTED")


def _symbol(token,symbol):
    return token.kind=="SYMBOL" and token.text==symbol


def _span(tokens):
    return Span(tokens[0].span.start,tokens[-1].span.end)


def _matching(tokens,start,limit):
    depth=0
    for i in range(start,len(tokens)):
        token=tokens[i]
        if _symbol(token,"("):
            depth+=1
            if depth>limit:
                raise SqlUnsupported("SQL_DEPTH")
        elif _symbol(token,")"):
            depth-=1
            if not depth:
                return i
    raise SqlUnsupported("SQL_PARENTHESES")


def _split_top(tokens):
    depth=0
    start=0
    parts=[]
    for i,token in enumerate(tokens):
        if _symbol(token,"("):
            depth+=1
        elif _symbol(token,")"):
            depth-=1
        elif _symbol(token,",") and not depth:
            if i==start:
                raise SqlUnsupported("SQL_PROJECTION")
            parts.append(tokens[start:i])
            start=i+1
    if depth or start==len(tokens):
        raise SqlUnsupported("SQL_PROJECTION")
    parts.append(tokens[start:])
    return parts


# Hypothetical synthetic column names; never assert these are the real roles.
_UUID_LITERAL=re.compile(r"'([0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12})'")

def _observed_uuid(parts,columns,name):
    if name not in columns:
        return None
    part=parts[columns.index(name)]
    if len(part)!=1 or part[0].kind!="STRING":
        return None
    match=_UUID_LITERAL.fullmatch(part[0].text)
    return match[1] if match else None


def _parse(marker,statement,limits):
    whole=_span(statement)
    try:
        if len(statement)<10 or not _symbol(statement[-1],";"):
            raise SqlUnsupported("SQL_STATEMENT_INCOMPLETE")
        t=statement[:-1]
        if not (_word(t[0],"INSERT") and _word(t[1],"INTO")):
            raise SqlUnsupported("SQL_GRAMMAR_UNSUPPORTED")
        _identifier(t[2])
        i=3
        if _symbol(t[i],"."):
            _identifier(t[i+1])
            i+=2
        if not _symbol(t[i],"("):
            raise SqlUnsupported("SQL_COLUMN_LIST_REQUIRED")
        end=_matching(t,i,limits.max_depth)
        columns=tuple(_identifier(part[0]).casefold() if len(part)==1 else "" for part in _split_top(t[i+1:end]))
        if "" in columns or len(set(columns))!=len(columns) or "value_field" not in columns:
            raise SqlUnsupported("SQL_COLUMN_MAPPING")
        if not _word(t[end+1],"SELECT"):
            raise SqlUnsupported("SQL_SELECT_REQUIRED")
        start=end+2
        depth=0
        boundary=None
        for j in range(start,len(t)):
            if _symbol(t[j],"("):
                depth+=1
            elif _symbol(t[j],")"):
                depth-=1
            elif not depth and (_word(t[j],"FROM") or _word(t[j],"WHERE")):
                boundary=j
                break
        if boundary is None:
            raise SqlUnsupported("SQL_GUARD_REQUIRED")
        parts=_split_top(t[start:boundary])
        projections=tuple(_span(part) for part in parts)
        if len(projections)!=len(columns):
            raise SqlUnsupported("SQL_PROJECTION_COUNT")
        j=boundary
        if _word(t[j],"FROM"):
            if not _word(t[j+1],"DUAL"):
                raise SqlUnsupported("SQL_FROM_UNSUPPORTED")
            j+=2
        if not (_word(t[j],"WHERE") and _word(t[j+1],"NOT") and _word(t[j+2],"EXISTS") and _symbol(t[j+3],"(")):
            raise SqlUnsupported("SQL_GUARD_REQUIRED")
        close=_matching(t,j+3,limits.max_depth)
        if close!=len(t)-1 or not _word(t[j+4],"SELECT"):
            raise SqlUnsupported("SQL_GUARD_UNSUPPORTED")
        # Structural spans only. Unknown expressions and roles are NOT validated.
        value=parts[columns.index("value_field")]
        value_state=("EMPTY_LITERAL" if value[0].text=="''" else "NONEMPTY_LITERAL") if len(value)==1 and value[0].kind=="STRING" else "EXPRESSION"
        return SqlBlock(marker,whole,"INDETERMINATE","SQL_ROLES_UNCONFIRMED",
                        columns,projections,projections[columns.index("value_field")],_span(t[j:]),
                        _observed_uuid(parts,columns,"definition_uuid"),
                        _observed_uuid(parts,columns,"attribute_uuid"),value_state)
    except (SqlUnsupported,IndexError) as exc:
        return SqlBlock(marker,whole,"UNSUPPORTED",str(exc) if isinstance(exc,SqlUnsupported) else "SQL_GRAMMAR_UNSUPPORTED")


def analyze_sql(stream: BinaryIO, *, limits=SqlLimits(), check_cancel=lambda:None):
    """Source bytes untouched; offsets are half-open byte ranges including BOM offset."""
    stream.seek(0,2)
    size=stream.tell()
    if not 0<size<=limits.max_bytes:
        raise SqlUnsupported("SQL_FILE_SIZE")
    stream.seek(0)
    raw=stream.read(limits.max_bytes+1)
    if len(raw)!=size:
        raise SqlUnsupported("SQL_SOURCE_CHANGED")
    digest=hashlib.sha256(raw).hexdigest()
    encoding=None
    try:
        text,encoding,bom=_decode(raw)
        marker=None
        statement=[]
        blocks=[]
        depth=0
        for token in _lex(text,encoding,bom,limits,check_cancel):
            if token.kind=="MARKER":
                if statement or marker is not None:
                    raise SqlUnsupported("SQL_MARKER_AMBIGUOUS")
                marker=token.span
                continue
            if _symbol(token,"("):
                depth+=1
                if depth>limits.max_depth:
                    raise SqlUnsupported("SQL_DEPTH")
            elif _symbol(token,")"):
                depth-=1
                if depth<0:
                    raise SqlUnsupported("SQL_PARENTHESES")
            if marker is not None:
                statement.append(token)
            elif not statement:
                statement.append(token)  # detect marker inside an unmarked statement
            if _symbol(token,";") and depth==0:
                if marker is not None:
                    blocks.append(_parse(marker,statement,limits))
                    if len(blocks)>limits.max_blocks:
                        raise SqlUnsupported("SQL_BLOCK_LIMIT")
                marker=None
                statement=[]
        if depth or marker is not None or statement:
            raise SqlUnsupported("SQL_STATEMENT_INCOMPLETE")
        return SqlAnalysis(digest,size,encoding,"INDETERMINATE",
                           "SQL_ROLES_UNCONFIRMED" if blocks else "SQL_MARKER_MISSING",tuple(blocks))
    except UnicodeError:
        return SqlAnalysis(digest,size,encoding,"UNSUPPORTED","SQL_ENCODING_INVALID")
    except SqlUnsupported as exc:
        return SqlAnalysis(digest,size,encoding,"UNSUPPORTED",str(exc))
