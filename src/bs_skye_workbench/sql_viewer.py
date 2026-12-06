"""Private, read-only source presentation; no generation, edits or approval."""
from collections import Counter
from itertools import islice
import re

from .config import IngestLimits
from .correlation import RetainedScript, retained_inventory, retained_available
from .functional_review import classify_literal
from .lots import SelectionError
from .sql_static import (SqlLimits, SqlUnsupported, _decode, _lex,
                         _HEADER, _parse_observed, _observed_shape, _word, _symbol)

PAGE_CHARS = 12_000
PAGE_LINES = 100
BLOCK_PAGE = 40
_BREAK = re.compile(r"\r\n|\r|\n")
_ACTIVE_HEADER = re.compile(_HEADER.pattern.removeprefix(r"/\* "))
_KEYWORDS = frozenset("SELECT INSERT INTO UPDATE DELETE FROM WHERE JOIN INNER LEFT RIGHT OUTER ON AND OR NOT EXISTS AS VALUES SET NULL IS IN CASE WHEN THEN ELSE END ORDER BY GROUP HAVING LIMIT UNION ALL DISTINCT CREATE ALTER DROP TABLE BEGIN COMMIT ROLLBACK TRUE FALSE".split())
_FUNCTIONS = frozenset(("UUID", "UUID_TO_BIN", "BIN_TO_UUID"))


def _line_count(text):
    return text.count("\r")+text.count("\n")-text.count("\r\n")


def _tone(token):
    if token.kind in ("MARKER","COMMENT","LINE_COMMENT"):
        return "comment"
    if token.kind=="STRING":
        return "string"
    if token.kind=="IDENT":
        return "identifier"
    if token.kind=="NUMBER":
        return "number"
    if token.kind=="WORD":
        word=token.text.upper()
        if word in _KEYWORDS:
            return "keyword"
        if word in _FUNCTIONS:
            return "function"
    return "plain"


def _active_review(tokens,header,raw,encoding,first_byte,start_line):
    """Only lexical reasons; the absence of an alert is not a semantic approval."""
    try:
        _,_,_,locations,captures,_ = _observed_shape(tokens,SqlLimits())
    except SqlUnsupported:
        return ["ACTIVE_SHAPE_UNCONFIRMED"],None
    value=captures["value"]
    reasons=[]
    if captures["text"]!=header.group(1).replace("''","'"):
        reasons.append("TEXT_ID_MISMATCH")
    if captures["generator"]!="uuid":
        reasons.append("GENERATOR_UNCONFIRMED")
    if value is None or value=="":
        reasons.append("VALUE_NULL_OR_EMPTY")
    else:
        info=classify_literal(value)
        if info["kind"]=="FUNCTION":
            reasons.append("POSSIBLE_SKYE_EXPRESSION")
        elif info["review"]:
            reasons.append("VALUE_LEXICAL_REVIEW")
    line=start_line+_line_count(raw[first_byte:locations["value"].span.start].decode(encoding,"strict"))
    return reasons,line


def _scan(text,encoding,bom,raw):
    """One bounded lexical pass. Count only explicitly marked Add attribute sections."""
    tokens=[]
    blocks=[]
    pending=None
    statement=[]
    in_statement=False
    depth=0
    char=0
    line=1
    line_prefix_clean=True
    def record(kind,start,end,reasons=(),value_line=None,review=False):
        if len(blocks)>=SqlLimits().max_blocks:
            raise SqlUnsupported("SQL_VIEW_BLOCK_LIMIT")
        blocks.append({"kind":kind,"start_line":start,"end_line":end,
                       "value_line":value_line,"reasons":list(reasons),"review":review})
    def abandon():
        nonlocal pending,statement
        if pending is not None:
            record("UNKNOWN",pending[1],line,("ACTIVE_MARKER_UNRESOLVED",))
        pending=None
        statement=[]
    for token in _lex(text,encoding,bom,SqlLimits(),lambda:None,include_trivia=True):
        end_line=line+_line_count(token.text)
        end_char=char+len(token.text)
        tokens.append((char,end_char,_tone(token)))
        if token.kind=="MARKER":
            if pending is not None:
                abandon()
            header=_HEADER.fullmatch(_BREAK.split(token.text,1)[0])
            if not in_statement and header is not None:
                try:
                    shape=_parse_observed(token,encoding,SqlLimits(),lambda:None)
                    val_line=line+_line_count(raw[token.span.start:shape.value_field.start].decode(encoding,"strict"))
                    record("COMMENTED",line,end_line,value_line=val_line)
                except SqlUnsupported:
                    record("COMMENTED",line,end_line,("COMMENTED_SHAPE_UNCONFIRMED",))
            else:
                record("UNKNOWN",line,end_line,("COMMENT_MARKER_UNRESOLVED",))
        elif token.kind=="LINE_COMMENT":
            if re.match(r"--[ \t]+add[ \t]+attribute\b",token.text,re.I):
                if pending is not None:
                    abandon()
                header=_ACTIVE_HEADER.fullmatch(token.text)
                if header is not None and not in_statement and line_prefix_clean and "\\" not in token.text:
                    pending=(header,line,token.span.start)
                else:
                    record("UNKNOWN",line,end_line,("ACTIVE_MARKER_UNRESOLVED",))
            elif pending is not None:
                abandon()
        elif token.kind=="COMMENT":
            if pending is not None:
                abandon()
        elif token.kind!="SPACE":
            in_statement=True
            if pending is not None:
                statement.append(token)
            if _symbol(token,"("):
                depth+=1
                if depth>SqlLimits().max_depth:
                    raise SqlUnsupported("SQL_DEPTH")
            elif _symbol(token,")"):
                depth-=1
                if depth<0:
                    raise SqlUnsupported("SQL_PARENTHESES")
            elif _symbol(token,";") and depth==0:
                if pending is not None:
                    header,first,byte=pending
                    if len(statement)>2 and _word(statement[0],"INSERT") and _word(statement[1],"INTO"):
                        reasons,value_line=_active_review(statement,header,raw,encoding,byte,first)
                        record("ACTIVE",first,end_line,reasons,value_line,bool(reasons))
                    else:
                        record("UNKNOWN",first,end_line,("ACTIVE_MARKER_UNRESOLVED",))
                    pending=None
                    statement=[]
                in_statement=False
        if end_line!=line:
            # After a multiline token, only indentation following its final
            # physical newline qualifies as a standalone marker prefix.
            tail=_BREAK.split(token.text)[-1]
            line_prefix_clean=(token.kind=="SPACE" and not tail.strip(" \t"))
        elif token.kind!="SPACE" or token.text.strip(" \t"):
            line_prefix_clean=False
        line=end_line
        char=end_char
    if pending is not None:
        abandon()
    if depth or in_statement:
        raise SqlUnsupported("SQL_STATEMENT_INCOMPLETE")
    if char!=len(text):
        raise SqlUnsupported("SQL_VIEW_TOKEN_COVERAGE")
    blocks.sort(key=lambda b:(b["start_line"],b["end_line"]))
    for ordinal,block in enumerate(blocks,1):
        block["ordinal"]=ordinal
    return tokens,blocks


def _window(text,page,line):
    # Deterministic pages bounded by both characters and physical lines.
    # A long line may span pages; a CRLF is never split.
    target=None
    if line is not None:
        if line==1:
            target=0
        else:
            match=next(islice(_BREAK.finditer(text),line-2,line-1),None)
            if match is None:
                raise SelectionError("Linha fora do arquivo.")
            target=match.end()
    start=0
    number=0
    physical=1
    while True:
        end=min(len(text),start+PAGE_CHARS)
        if end<len(text) and text[end-1:end+1]=="\r\n":
            end-=1
        match=next(islice(_BREAK.finditer(text,start,end),PAGE_LINES-1,PAGE_LINES),None)
        if match is not None:
            end=match.end()
        if ((target is None and number==page) or
                (target is not None and (start<=target<end or target==len(text)==end))):
            return number,start,end,physical
        if end==len(text):
            raise SelectionError("Página fora do arquivo.")
        physical+=_line_count(text[start:end])
        start=end
        number+=1


def _display(text,tokens,start,end,physical):
    rows=[]
    row=[]
    number=physical
    spans=((a,b,tone) for a,b,tone in tokens if a<end and b>start)
    for a,b,tone in spans:
        piece=text[max(a,start):min(b,end)]
        pos=0
        for match in _BREAK.finditer(piece):
            if pos<match.start():
                row.append([tone,piece[pos:match.start()]])
            rows.append([number,row])
            row=[]
            number+=1
            pos=match.end()
        if pos<len(piece):
            row.append([tone,piece[pos:]])
    # Keep blank final line when it belongs to the end of the actual source.
    if row or not rows or end==len(text):
        rows.append([number,row])
    return rows


def source_view(service,load,item,*,page=0,line=None,block_page=0,review_only=False):
    if (type(item) is not int or not 0<item<2**63
            or type(page) is not int or not 0<=page<=8_388_608
            or type(block_page) is not int or not 0<=block_page<=SqlLimits().max_blocks
            or (line is not None and (type(line) is not int or not 1<=line<=8_388_609))
            or type(review_only) is not bool):
        raise SelectionError("Seleção de visualização inválida.")
    _,rows=retained_inventory(service.db,load)
    if not 1<=len(rows)<=IngestLimits().max_files:
        raise SelectionError("Inventário da revisão inválido.")
    selected=next((r for r in rows if r[0]==item),None)
    if selected is None:
        raise SelectionError("Script fora da revisão.")
    result={"item":item,"name":selected[1],"generation":"BLOCKED",
            "source":"UNAVAILABLE","coverage":"INDETERMINATE",
            "siblings":[[r[0],r[1]] for r in rows]}
    if not retained_available(selected) or Counter(r[3] for r in rows)[selected[3]]!=1:
        return result
    try:
        raw=service._retained_bytes(RetainedScript(selected[3],selected[1],selected[8],selected[4],selected[5]))
    except SqlUnsupported:
        return {**result,"source":"INTEGRITY_FAILED"}
    try:
        text,encoding,bom=_decode(raw)
        if "\x00" in text:
            raise SqlUnsupported("SQL_NUL")
    except (SqlUnsupported,UnicodeError):
        return {**result,"source":"ENCODING_UNCONFIRMED"}
    try:
        tokens,blocks=_scan(text,encoding,bom,raw)
        lexical="OBSERVED"
    except SqlUnsupported as exc:
        # Do not publish partial or misleading counts. The exact decoded text
        # remains readable with no guessed syntax colors.
        tokens=[(0,len(text),"plain")]
        blocks=[]
        lexical=str(exc)
    number,start,end,physical=_window(text,page,line)
    totals=None
    if lexical=="OBSERVED":
        totals={"commented":sum(b["kind"]=="COMMENTED" for b in blocks),
                "active":sum(b["kind"]=="ACTIVE" for b in blocks),
                "active_review":sum(b["kind"]=="ACTIVE" and b["review"] for b in blocks),
                "unknown":sum(b["kind"]=="UNKNOWN" for b in blocks)}
    selected_blocks=[b for b in blocks if not review_only or b["review"]]
    count=len(selected_blocks)
    if block_page*BLOCK_PAGE>=count and block_page!=0:
        raise SelectionError("Página de blocos fora do arquivo.")
    display=_display(text,tokens,start,end,physical)
    # Mark only the visible physical lines; never send a per-line map for the entire file.
    alerts={}
    for block in blocks:
        if block["review"]:
            for n in range(max(display[0][0],block["start_line"]),min(display[-1][0],block["end_line"])+1):
                alerts.setdefault(str(n),[]).append(block["ordinal"])
    return {**result,"source":"VERIFIED","encoding":encoding,"bom":bool(bom),
            "lexical":lexical,"totals":totals,"page":number,"has_next":end<len(text),
            "continued":start>0 and text[start-1] not in "\r\n",
            "continues":end<len(text) and text[end-1] not in "\r\n",
            "line_count":_line_count(text)+1,"lines":display,"alerts":alerts,"target_line":line,
            "blocks":selected_blocks[block_page*BLOCK_PAGE:(block_page+1)*BLOCK_PAGE],
            "block_page":block_page,"block_count":count,"review_only":review_only}
