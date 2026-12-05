"""Read-only functional classification; no Skye evaluation or SQL rewriting."""
import re

PREFIXES=("%{{","%{","%(","(")


def expression_prefix(value):
    return next((prefix for prefix in PREFIXES if value.startswith(prefix)),None)


# Only infer from ASCII signed integers / decimals, not SQL types or coercion.
_NUMERIC = re.compile(r"[+-]?[0-9]+(?:[.,][0-9]+)?")
_SEPARATORS = re.compile(r"[+-]?[0-9]+(?:[.,][0-9]+){2,}")
_EXPONENT = re.compile(r"[+-]?[0-9]+(?:[.,][0-9]+)?[eE][+-]?[0-9]+")
_CLASSIFY_LIMIT = 4096


def classify_literal(value, *, complete=True):
    """The original is never modified; a trimmed view is evidence only."""
    core=value.strip(" \t\r\n")
    padded=value!=core
    result={"kind":"INDETERMINATE","prefix":None,"suggestion":None,
            "review":False,"outer_whitespace":padded if complete else None,"note":""}
    prefix=expression_prefix(core)
    if prefix:
        result.update(kind="FUNCTION",prefix=prefix,review=True,
                      note="Possível expressão Skye; revisão humana obrigatória.")
    elif not complete:
        result.update(review=True,note="Valor extenso; classificação integral não comprovada.")
    elif not value:
        result.update(kind="NOT_APPLICABLE",note="Valor vazio.")
    elif not core:
        result.update(kind="STRING",review=True,note="Somente espaços ou quebras de linha; não é vazio.")
    elif _NUMERIC.fullmatch(core):
        unsigned=core.lstrip("+-")
        integer=re.split(r"[.,]",unsigned,maxsplit=1)[0]
        if len(integer)>1 and integer.startswith("0"):
            result.update(kind="STRING",review=True,note="Zeros à esquerda; pode ser código textual.")
        else:
            result.update(kind="NUMERIC",note="Formato numérico provável; tipo SQL não confirmado.")
            if "," in core:
                result.update(suggestion=core.replace(",","."),review=True,
                              note="Possível vírgula decimal; confirmar antes de usar ponto.")
            # One separator with exactly three trailing digits may also be grouping.
            if re.fullmatch(r"[+-]?[0-9]{1,3}[.,][0-9]{3}",core):
                result.update(review=True,note=result["note"]+" Separador também pode indicar milhar.")
    elif _SEPARATORS.fullmatch(core) or _EXPONENT.fullmatch(core):
        result.update(review=True,note="Formato numérico não inequívoco; não converter.")
    else:
        result.update(kind="STRING",note="Conteúdo textual provável; preservar literal.")
    if complete and padded:
        result["review"]=True
        result["note"]+=" Espaços externos preservados; não remover automaticamente."
    elif not complete and prefix:
        result["note"]+=" Valor extenso; limites finais não avaliados."
    return result


def classify_default(db,state,node):
    if state!="PRESENT" or node is None:
        return {"kind":"NOT_APPLICABLE" if state in ("ABSENT","EMPTY") else "INDETERMINATE",
                "prefix":None,"suggestion":None,"review":state not in ("ABSENT","EMPTY"),
                "outer_whitespace":None,"note":"Sem valor direto preenchido e resolvido."}
    parts=[]
    remaining=_CLASSIFY_LIMIT
    # Bound both the returned text and Python allocation; stop at a partial fragment.
    for piece,length in db.execute("""SELECT substr(value,1,?),length(value) FROM xml_text
                                  WHERE node_id=? AND length(value)>0 ORDER BY seq""",(_CLASSIFY_LIMIT,node)):
        if length>remaining:
            parts.append(piece[:remaining])
            return classify_literal("".join(parts),complete=False)
        parts.append(piece)
        remaining-=length
    if not parts or not any(parts):
        return {"kind":"INDETERMINATE","prefix":None,"suggestion":None,"review":True,
                "outer_whitespace":None,"note":"Registro preenchido sem texto disponível."}
    return classify_literal("".join(parts))


def default_expression(db,node):
    # Default-only alert may consider external whitespace, never evaluate or rewrite.
    return classify_default(db,"PRESENT",node)["prefix"]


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
