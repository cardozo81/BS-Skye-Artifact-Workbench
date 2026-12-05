"""Read-only functional classification; no Skye evaluation or SQL rewriting."""
PREFIXES=("%{{","%{","%(","(")


def expression_prefix(value):
    return next((prefix for prefix in PREFIXES if value.startswith(prefix)),None)


def default_expression(db,node):
    if node is None:
        return None
    fragments=db.execute("""SELECT substr(value,1,4) FROM xml_text
        WHERE node_id=? AND length(value)>0 ORDER BY seq LIMIT 4""",(node,))
    return expression_prefix("".join(row[0] for row in fragments)[:4])


def source_lines(raw,encoding,blocks):
    """Map lexer byte boundaries to physical 1-based lines; CRLF counts once.
    Decode disjoint slices, not entire prefixes once per block. Never guess encoding.
    """
    if not blocks:
        return {}
    offsets=set()
    for block in blocks:
        offsets.update((block.marker.start,block.observed.comment.end if block.observed else block.statement.end))
        if block.value_field is not None:
            offsets.add(block.value_field.start)
    previous=0
    line=1
    ended_cr=False
    result={}
    for offset in sorted(offsets):
        text=raw[previous:offset].decode(encoding,"strict")
        line+=text.count("\r")+text.count("\n")-text.count("\r\n")
        if ended_cr and text.startswith("\n"):
            line-=1
        if text:
            ended_cr=text.endswith("\r")
        result[offset]=line
        previous=offset
    return result


def sql_expression(raw,encoding,block):
    # Only a proven nonempty string literal from the recovered lexical form.
    if block.observed is None or block.observed.value_form!="NONEMPTY_LITERAL" or block.value_field is None:
        return None
    literal=raw[block.value_field.start:block.value_field.end].decode(encoding,"strict")
    if not literal.startswith("'") or not literal.endswith("'") or "\\" in literal:
        return None
    return expression_prefix(literal[1:-1].replace("''","'"))
