from collections import defaultdict
from fractions import Fraction

from services.redacoes_service import PROPOSTAS_OFICIAIS_ITA, TEMAS


DISCIPLINAS = ("Matemática", "Física", "Química")
AREAS_ITA = (*DISCIPLINAS, "Inglês")

# Cortes para convocação à segunda fase e item 4.6.6.3.1 dos respectivos editais.
EDICOES = {
    2026: {"cortes_primeira": ("5,8333", "5,5555"), "minimo_redacao": 4},
    2025: {"cortes_primeira": ("6,3888", "5,0000"), "minimo_redacao": None},
    2024: {"cortes_primeira": (("Ativa", "6,0416", "5,0000"), ("Reserva", "5,8333", "5,0000")),
           "minimo_redacao": 4},
    2023: {
        "cortes_primeira": (("Optantes", "5,8333", "5,0000"), ("Não optantes", "5,8333", "5,2083")),
        "minimo_redacao": 4,
        "edital": "https://www.vestibular.ita.br/instrucoes/edital_2023_periodo2.pdf",
        "fonte_corte_primeira": "https://militares.estrategia.com/portal/noticias/ita-2023-sai-relacao-candidatos-segunda-fase/",
    },
}

# https://www.vestibular.ita.br/estatisticas.htm
CORTES_FINAIS = {
    2026: ("1ª chamada", (("Vagas unificadas", "7,1805", "6,4777"),)),
    2025: ("Todas as chamadas", (("Vagas unificadas", "7,2955", "6,2966"),)),
    2024: ("1ª chamada", (("Ativa", "6,0600", "5,6233"), ("Reserva", "6,1683", "5,5816"))),
    2023: ("1ª chamada", (("Optantes", "6,6883", "5,7916"), ("Não optantes", "6,8150", "6,2183"))),
    2022: ("1ª chamada", (("Optantes", "5,8466", "5,2566"), ("Não optantes", "5,9233", "5,4833"))),
    2021: ("1ª chamada", (("Optantes", "6,0000", "5,5766"), ("Não optantes", "6,0800", "5,3400"))),
    2020: ("1ª chamada", (("Optantes", "6,4666", "5,9233"), ("Não optantes", "6,4366", "5,9400"))),
}


def areas_primeira_fase(ano):
    if ano in (2023, 2024):
        return (*DISCIPLINAS, "Português", "Inglês")
    return AREAS_ITA


def formatar_nota(nota):
    if nota is None:
        return None
    inteira, decimal = divmod(nota * 10_000 // 1, 10_000)
    return f"{inteira},{decimal:04d}"


def nota_em_dez(nota, maxima):
    if nota is None or maxima is None:
        return None
    try:
        pontos, limite = Fraction(str(nota)), Fraction(str(maxima))
    except (ValueError, ZeroDivisionError):
        return None
    if limite > 0 and 0 <= pontos <= limite:
        return 10 * pontos / limite
    return None


def componente(nome, tentativas, obter_nota, pendencia, acao, parametros):
    nota = None
    tentativa = next(iter(tentativas), None)
    for registro in tentativas:
        nota = obter_nota(registro)
        if nota is not None:
            tentativa = registro
            break
    return {
        "nome": nome, "tentativa": tentativa, "nota": nota, "valor": formatar_nota(nota),
        "pendencia": pendencia(tentativa) if tentativa and nota is None else None,
        "acao": acao, "parametros": parametros,
    }


def nota_primeira(tentativa):
    if tentativa["avaliacao"] is not None:
        avaliacao = tentativa["avaliacao"]
        return Fraction(avaliacao["ciencias"] * 10, avaliacao["total_classificatorias"])
    return None


def nota_portugues(tentativa):
    if tentativa["total"] == 15 and 0 <= tentativa["acertos"] <= 15:
        return Fraction(tentativa["acertos"] * 10, 15)
    return None


def nota_discursiva(tentativa):
    if tentativa["situacao"] == "Corrigida":
        return nota_em_dez(tentativa["nota_total"], tentativa["nota_maxima"])
    return None


def nota_redacao(tentativa):
    if not tentativa["correcao_falhou"]:
        return nota_em_dez(tentativa["nota"], 100)
    return None


def pendencia_redacao(tentativa):
    return "Correção indisponível" if tentativa["correcao_falhou"] else "Aguardando correção"


def comparar_cortes(nota, cortes, avaliar):
    return [
        {"categoria": categoria, "corte": corte,
         "atingiu": nota >= Fraction(corte.replace(",", ".")) if avaliar else None}
        for categoria, corte in zip(("Ampla concorrência", "Cota racial"), cortes)
    ]


def cortes_por_modalidade(nota, grupos, avaliar):
    return [
        {"grupo": grupo, "itens": comparar_cortes(nota, (ampla, cota), avaliar)}
        for grupo, ampla, cota in grupos
    ]


def resumir_edicao(ano, primeira, disciplinas, objetiva, redacao):
    regra = EDICOES[ano]
    avisos_primeira = []
    if primeira["nota"] is not None:
        avaliacao = primeira["tentativa"]["avaliacao"]
        abaixo = avaliacao["disciplinas_abaixo"]
        if abaixo:
            avisos_primeira.append(f"Mínimo de 5 acertos por disciplina. Abaixo do mínimo em {', '.join(abaixo)}.")
        if primeira["nota"] < 5:
            minimo = avaliacao["total_classificatorias"] // 2
            disciplinas_classificatorias = ", ".join(areas_primeira_fase(ano)[:-1])
            avisos_primeira.append(f"Mínimo de {minimo} acertos somados em {disciplinas_classificatorias} na 1ª fase.")

    avisos = list(avisos_primeira)
    notas_segunda = {parte["nome"]: parte["nota"] for parte in disciplinas}
    segunda = [{**parte, "tipo": "discursiva"} for parte in disciplinas]
    portugues = None
    if objetiva is None:
        notas_segunda["Redação"] = redacao["nota"]
    else:
        segunda.append({**objetiva, "tipo": "objetiva"})
        if objetiva["nota"] is not None and redacao["nota"] is not None:
            portugues = (objetiva["nota"] + redacao["nota"]) / 2
        notas_segunda["Português (objetiva + redação)"] = portugues
        if objetiva["nota"] is not None and objetiva["tentativa"]["acertos"] < 6:
            avisos.append("Português objetivo exige pelo menos 6 acertos.")
        if redacao["nota"] is not None:
            minimo = regra["minimo_redacao"]
            if minimo is None and redacao["nota"] == 0:
                avisos.append("A redação exige nota superior a zero.")
            elif minimo is not None and redacao["nota"] < minimo:
                avisos.append("A redação ficou abaixo de 4,0000.")

    for nome, nota in notas_segunda.items():
        if nota is not None and nota < 4:
            avisos.append(f"{nome} ficou abaixo de 4,0000 na 2ª fase.")

    segunda.append({**redacao, "tipo": "redacao"})
    componentes = [primeira, *segunda]
    concluidas = sum(parte["nota"] is not None for parte in componentes)
    media = None
    if concluidas == len(componentes):
        media = (primeira["nota"] + sum(notas_segunda.values())) / 5
        if media < 5:
            avisos.append("A média geral ficou abaixo de 5,0000.")

    chamada, grupos = CORTES_FINAIS[ano]
    cortes_primeira = regra["cortes_primeira"]
    if objetiva is not None:
        cortes_primeira = (("Vagas unificadas", *cortes_primeira),)
    return {
        "ano": ano, "primeira": primeira, "segunda": segunda,
        "concluidas": concluidas, "total": len(componentes),
        "tem_portugues_segunda": objetiva is not None, "portugues": formatar_nota(portugues),
        "media": formatar_nota(media), "avisos": avisos, "chamada": chamada,
        "edital": regra.get("edital"),
        "fonte_corte_primeira": regra.get("fonte_corte_primeira"),
        "cortes_primeira": cortes_por_modalidade(primeira["nota"], cortes_primeira,
                                                primeira["nota"] is not None and not avisos_primeira),
        "cortes_finais": cortes_por_modalidade(media, grupos, media is not None and not avisos),
    }


def carregar_edicoes_ita(catalogo, objetivas, discursivas, redacoes):
    provas = {(p["ano"], p["dia"]): p["id"] for p in catalogo if p["tipo"] == "ITA"}
    por_prova, por_disciplina, por_tema = defaultdict(list), defaultdict(list), defaultdict(list)
    for tentativa in sorted(objetivas, key=lambda t: (t["_data_ordem"], t["id"]), reverse=True):
        por_prova[tentativa["prova_id"]].append(tentativa)
    for tentativa in sorted(discursivas, key=lambda t: (t["data_finalizacao"] or t["data_inicio"], t["id"]), reverse=True):
        if tentativa["fase"] == "Segunda Fase":
            por_disciplina[tentativa["ano"], tentativa["disciplina"]].append(tentativa)
    for tentativa in sorted(redacoes, key=lambda t: (t["criado_em"], t["id"]), reverse=True):
        if tentativa["instituicao"] == "ITA":
            por_tema[tentativa["ano"], tentativa["tema"]].append(tentativa)

    edicoes = []
    for ano in EDICOES:
        primeira_id = provas[ano, "Primeira Fase"]
        portugues_id = provas.get((ano, "Português"))
        tema_id = PROPOSTAS_OFICIAIS_ITA[ano]
        titulo = TEMAS[tema_id]["titulo"]
        primeira = componente("Prova objetiva da 1ª fase", por_prova[primeira_id], nota_primeira,
                              lambda _: "Histórico sem acertos por disciplina", "visualizar_prova", {"id_prova": primeira_id})
        objetiva = None
        if portugues_id is not None:
            objetiva = componente("Português objetivo", por_prova[portugues_id], nota_portugues,
                                  lambda _: "Histórico sem as 15 questões da prova", "visualizar_prova",
                                  {"id_prova": portugues_id})
        disciplinas = [
            componente(nome, por_disciplina[ano, nome], nota_discursiva, lambda t: t["situacao"],
                       "selecionar_provas_ita_segunda_fase", {"ano": ano})
            for nome in DISCIPLINAS
        ]
        redacao = componente("Redação da edição", por_tema[ano, titulo], nota_redacao,
                             pendencia_redacao, "redacoes.escrever", {"tema_id": tema_id})
        edicoes.append(resumir_edicao(ano, primeira, disciplinas, objetiva, redacao))
    return edicoes
