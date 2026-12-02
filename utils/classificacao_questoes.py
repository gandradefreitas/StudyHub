import re
from unicodedata import combining, normalize


AREAS = {
    "Linguagens": "linguagens",
    "Matemática": "matematica",
    "Ciências da Natureza": "natureza",
    "Ciências Humanas": "humanas",
}
IDIOMAS = {"ingles": "Inglês", "espanhol": "Espanhol", "portugues": "Português"}


def _chave(texto):
    return "".join(letra for letra in normalize("NFD", texto.casefold()) if not combining(letra))


def normalizar_area(valor):
    if not valor:
        return valor
    chave = _chave(valor.strip())
    for area in AREAS:
        nome = _chave(area)
        if chave in (nome, f"{nome} e suas tecnologias"):
            return area
    if chave == "linguagens, codigos e suas tecnologias":
        return "Linguagens"
    return valor


def normalizar_lingua(valor):
    if not valor:
        return valor
    chave = _chave(valor.strip())
    if chave in {"", "none", "null"}:
        return None
    return IDIOMAS.get(chave, valor)


# Rótulos resumidos da Matriz de Referência do Enem (Inep).
# Cada área tem sua própria numeração. As listas seguem a ordem dos códigos.
COMPETENCIAS = {
    "Linguagens": (
        "Comunicação e uso de tecnologias da informação",
        "Uso de línguas estrangeiras",
        "Linguagem corporal e identidade",
        "Arte, cultura e identidade",
        "Interpretação de textos e seus contextos",
        "Organização dos sentidos e das linguagens",
        "Pontos de vista e argumentação",
        "Usos sociais da língua portuguesa",
        "Tecnologias da comunicação e seus impactos",
    ),
    "Matemática": (
        "Números e operações",
        "Geometria e representação do espaço",
        "Grandezas, unidades e medidas",
        "Variação e proporcionalidade",
        "Modelagem algébrica",
        "Interpretação de gráficos e tabelas",
        "Estatística e probabilidade",
    ),
    "Ciências da Natureza": (
        "Ciência, tecnologia e sociedade",
        "Aplicações das tecnologias no cotidiano",
        "Produção, tecnologia e conservação ambiental",
        "Seres vivos, ambiente e saúde",
        "Métodos e representações científicas",
        "Física aplicada",
        "Química aplicada",
        "Biologia aplicada",
    ),
    "Ciências Humanas": (
        "Cultura e construção de identidades",
        "Espaço geográfico e relações de poder",
        "Instituições, conflitos e movimentos sociais",
        "Tecnologia, produção e vida social",
        "Cidadania e democracia",
        "Relações entre sociedade e natureza",
    ),
}
HABILIDADES = {
    "Linguagens": (
        "Linguagens e recursos expressivos na comunicação",
        "Comunicação para resolver problemas sociais",
        "Relação entre informações e sua função social",
        "Crítica aos usos sociais da comunicação",
        "Vocabulário e tema em língua estrangeira",
        "Leitura em língua estrangeira para obter informações",
        "Estrutura e função social de textos em língua estrangeira",
        "Diversidade cultural em língua estrangeira",
        "Práticas corporais e necessidades do cotidiano",
        "Adaptação de hábitos corporais",
        "Linguagem corporal, interação e acessibilidade",
        "Funções da arte em seu contexto cultural",
        "Produção artística, padrões estéticos e preconceitos",
        "Diversidade nas manifestações artísticas",
        "Literatura e contexto histórico",
        "Recursos de construção do texto literário",
        "Valores sociais e humanos na literatura",
        "Organização e progressão das ideias no texto",
        "Funções da linguagem em situações de comunicação",
        "Patrimônio linguístico, memória e identidade",
        "Recursos de linguagem para influenciar comportamentos",
        "Comparação de opiniões, temas e recursos entre textos",
        "Intenção do texto e público-alvo",
        "Estratégias de argumentação e persuasão",
        "Marcas de variação linguística",
        "Variedades linguísticas e contextos de uso",
        "Norma-padrão do português",
        "Impacto social das tecnologias de comunicação",
        "Identificação de tecnologias por suas linguagens",
        "Tecnologias da comunicação e produção de conhecimento",
    ),
    "Matemática": (
        "Representação de números e operações no cotidiano",
        "Padrões numéricos e princípios de contagem",
        "Resolução de problemas com números e operações",
        "Avaliação de resultados numéricos",
        "Avaliação de propostas com base em cálculos",
        "Localização e representação no espaço",
        "Características de figuras planas e espaciais",
        "Resolução de problemas de geometria",
        "Argumentação com conhecimentos geométricos",
        "Relação entre grandezas e unidades de medida",
        "Escalas em mapas, desenhos e modelos",
        "Resolução de problemas de medidas",
        "Avaliação de resultados de medições",
        "Avaliação de propostas com geometria e medidas",
        "Dependência entre grandezas",
        "Proporcionalidade direta e inversa (regra de três)",
        "Análise da variação de grandezas para argumentar",
        "Avaliação de propostas envolvendo variação de grandezas",
        "Expressões algébricas que relacionam grandezas",
        "Leitura de gráficos cartesianos",
        "Resolução de problemas por modelagem algébrica",
        "Argumentação com álgebra e geometria",
        "Avaliação de propostas com conhecimentos algébricos",
        "Inferências a partir de gráficos e tabelas",
        "Resolução de problemas com gráficos e tabelas",
        "Argumentação com dados de gráficos e tabelas",
        "Cálculo de medidas de tendência central e dispersão",
        "Resolução de problemas de estatística e probabilidade",
        "Argumentação com estatística e probabilidade",
        "Avaliação de propostas com estatística e probabilidade",
    ),
    "Ciências da Natureza": (
        "Ondas, oscilações e suas aplicações",
        "Soluções de problemas por ciência e tecnologia",
        "Comparação entre explicações científicas e senso comum",
        "Avaliação de ações de conservação da biodiversidade",
        "Dimensionamento de circuitos e aparelhos elétricos",
        "Interpretação de manuais de aparelhos e sistemas",
        "Testes de qualidade de materiais e produtos",
        "Obtenção, transformação e reciclagem de recursos",
        "Ciclos biogeoquímicos e fluxo de energia",
        "Fontes, transporte e efeitos da poluição",
        "Benefícios, limites e ética da biotecnologia",
        "Impactos ambientais de atividades sociais e econômicas",
        "Hereditariedade e transmissão de características",
        "Processos vitais e equilíbrio dos organismos",
        "Modelos e experimentos em biologia",
        "Evolução e classificação dos seres vivos",
        "Leitura de dados e representações científicas",
        "Propriedades de produtos e sistemas e suas aplicações",
        "Avaliação de métodos científicos para resolver problemas",
        "Causas e efeitos do movimento",
        "Termodinâmica e eletromagnetismo em processos naturais e tecnológicos",
        "Interações entre radiação e matéria",
        "Geração, uso e transformação de energia",
        "Símbolos, fórmulas e nomenclatura química",
        "Materiais, substâncias e seus processos de produção",
        "Impactos da produção e do consumo de energia e minérios",
        "Riscos e benefícios de intervenções químicas no ambiente",
        "Adaptações e distribuição dos seres vivos",
        "Experimentos e técnicas que usam seres vivos",
        "Avaliação de propostas para saúde e ambiente",
    ),
    "Ciências Humanas": (
        "Interpretação de fontes históricas e culturais",
        "Construção da memória coletiva",
        "Manifestações culturais e sua origem histórica",
        "Comparação de pontos de vista sobre a cultura",
        "Diversidade do patrimônio cultural e artístico",
        "Leitura de mapas e representações geográficas",
        "Relações de poder entre países",
        "Ação do Estado, migrações e questões socioeconômicas",
        "Comparação de organizações políticas e econômicas",
        "Movimentos sociais e participação coletiva",
        "Registros de práticas sociais no tempo e no espaço",
        "Papel da justiça na organização das sociedades",
        "Movimentos sociais e mudanças nas relações de poder",
        "Comparação de interpretações sobre instituições",
        "Análise crítica de conflitos históricos e sociais",
        "Técnicas e tecnologias na organização do trabalho",
        "Tecnologia e distribuição territorial da produção",
        "Produção e circulação de riquezas e efeitos no território",
        "Tecnologia e uso dos espaços rurais e urbanos",
        "Impactos da tecnologia na vida social e no trabalho",
        "Papel dos meios de comunicação na vida social",
        "Lutas sociais, legislação e políticas públicas",
        "Ética e organização política",
        "Relação entre cidadania e democracia",
        "Estratégias de inclusão social",
        "Ocupação do espaço e relação com a paisagem",
        "Análise das interações entre sociedade e meio físico",
        "Tecnologia e impactos socioambientais",
        "Recursos naturais e transformação do espaço geográfico",
        "Preservação e degradação ambiental em diferentes escalas",
    ),
}

_MAPAS = {
    campo: {
        area: {f"{prefixo}{numero}": nome for numero, nome in enumerate(nomes, 1)}
        for area, nomes in areas.items()
    }
    for campo, (prefixo, areas) in {
        "competencia": ("C", COMPETENCIAS),
        "habilidade": ("H", HABILIDADES),
    }.items()
}


def classificacao(questao, campo):
    """Retorna o valor do filtro e o rótulo correspondente à área da questão."""
    area = normalizar_area(questao.get("area"))
    valor = questao.get(campo)
    rotulo = _MAPAS[campo].get(area, {}).get(valor)
    if rotulo is None:
        return valor, valor
    return f"{AREAS[area]}:{valor}", rotulo


def codigo_sem_area(campo, valor):
    prefixo = "C" if campo == "competencia" else "H"
    return valor and re.fullmatch(rf"{prefixo}[0-9]+", valor) is not None
