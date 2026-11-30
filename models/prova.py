from dataclasses import dataclass, field
from models.questao import Questao

@dataclass
class Prova:

    id: int

    tipo: str

    nome: str

    dia: str | None

    areas: list[str]

    tempo: str

    total_questoes: int

    questoes: list[Questao]

    questoes_anuladas: tuple[int, ...] = ()
    creditos_por_area: dict[str, int] = field(default_factory=dict)
