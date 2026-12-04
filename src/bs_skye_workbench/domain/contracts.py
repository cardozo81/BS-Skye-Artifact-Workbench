from dataclasses import dataclass
from enum import StrEnum


class Environment(StrEnum):
    DEV = "DEV"
    UAT = "UAT"
    SIT = "SIT"
    HF = "HF"
    PRD = "PRD"


class LoadMode(StrEnum):
    CATALOG = "CATALOG"
    CORRELATION = "CORRELATION"


@dataclass(frozen=True, slots=True)
class LoadContext:
    mode: LoadMode
    definition_origin: Environment
    sql_destination: Environment | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.mode, LoadMode):
            raise ValueError("Selecione um modo de carga válido.")
        if not isinstance(self.definition_origin, Environment):
            raise ValueError("Selecione o ambiente de origem das Definitions.")
        if self.mode is LoadMode.CATALOG:
            if self.sql_destination is not None:
                raise ValueError("Destino SQL não se aplica ao Catálogo.")
        elif not isinstance(self.sql_destination, Environment):
            raise ValueError("Selecione o ambiente de destino do SQL.")
