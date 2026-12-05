"""OP1 transfer reservations; browser display names never form storage paths."""
from pathlib import PureWindowsPath
import ntpath
import unicodedata
from uuid import uuid4
from .config import IngestLimits
from .sql_static import SqlLimits


def file_name(value):
    if (type(value) is not str or not value or len(value)>255
            or any(c in value for c in "/\\:\x00")
            or any(unicodedata.category(c).startswith("C") for c in value)
            or ntpath.isreserved(value) or value in (".","..")
            or PureWindowsPath(value).suffix.lower() not in (".zip",".sql")):
        raise ValueError("Nome de arquivo inválido.")
    return value


class UploadReservations:
    """Single-use, bounded identifiers for the operational session only."""
    def __init__(self,stage):
        self.stage=stage
        self.pending={}

    def reserve(self,name,size):
        name=file_name(name)
        limits=IngestLimits()
        maximum=limits.max_archive_bytes if name.lower().endswith(".zip") else SqlLimits().max_bytes
        if type(size) is not int or not 0<size<=maximum:
            raise ValueError("Tamanho fora do limite.")
        count=len(self.pending)+len(self.stage.entries)
        total=sum(v[1] for v in self.pending.values())+sum(v.expected_size for v in self.stage.entries.values())
        if count>=limits.max_files or total+size>limits.max_batch_bytes:
            raise ValueError("Limite de lote excedido.")
        key=uuid4().hex
        self.stage.budget(key,size)
        self.pending[key]=(name,size)
        return key

    def consume(self,key,size):
        reserved=self.pending.pop(key,None)
        if reserved is None or reserved[1]!=size:
            raise ValueError("Transferência não autorizada.")
        return reserved[0]

    def reset(self):
        self.pending.clear()
