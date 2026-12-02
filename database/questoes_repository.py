import json
from datetime import datetime
from functools import cache
from pathlib import Path

from database.conexao import conectar
from database.experiencia_repository import registrar_experiencia
from utils.classificacao_questoes import (
    classificacao, codigo_sem_area, normalizar_area, normalizar_lingua,
)


ARQUIVO_QUESTOES = Path(__file__).resolve().parents[1] / "dados" / "questoes" / "questoes.json"


@cache
def _catalogo_por_numero():
    # O catálogo acompanha a versão implantada e não recebe alterações em execução.
    with ARQUIVO_QUESTOES.open(encoding="utf-8") as arquivo:
        return {questao["numero"]: questao for questao in json.load(arquivo)}


def obter_questao(numero):
    return _catalogo_por_numero().get(numero)


def obter_total_questoes():
    return len(_catalogo_por_numero())


def registrar_resposta_questao(
    usuario_id,
    questao_numero,
    resposta,
    correta,
    tentativa,
    intervalo_revisao,
    data_resposta,
    proxima_tentativa,
    *,
    exp_decimos=0,
):

    with conectar() as conexao:
        conexao.execute("""
            INSERT INTO respostas_questoes (
                usuario_id,
                questao_numero,
                resposta,
                correta,
                tentativa,
                intervalo_revisao,
                data_resposta,
                proxima_tentativa
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
        """, (
            usuario_id,
            questao_numero,
            resposta,
            correta,
            tentativa,
            intervalo_revisao,
            data_resposta,
            proxima_tentativa
        ))
        registrar_experiencia(conexao, usuario_id, "estudos", questao_numero, exp_decimos)


def obter_ultima_resposta_questao(
    usuario_id,
    questao_numero
):

    conexao = conectar()

    cursor = conexao.cursor()

    cursor.execute("""
        SELECT
            resposta,
            correta,
            tentativa,
            intervalo_revisao,
            data_resposta,
            proxima_tentativa
        FROM respostas_questoes
        WHERE usuario_id = %s
        AND questao_numero = %s
        ORDER BY data_resposta DESC
        LIMIT 1
    """, (
        usuario_id,
        questao_numero
    ))

    resultado = cursor.fetchone()

    conexao.close()

    return resultado


# =====================================================
# ORDEM DAS QUESTÕES
# =====================================================

def obter_ordem_questoes(usuario_id, total_questoes=None):

    conexao = conectar()

    cursor = conexao.cursor()

    cursor.execute("""
        SELECT DISTINCT ON (questao_numero)
            questao_numero,
            proxima_tentativa
        FROM respostas_questoes
        WHERE usuario_id = %s
        ORDER BY
            questao_numero,
            data_resposta DESC
    """, (
        usuario_id,
    ))

    respostas = cursor.fetchall()

    conexao.close()

    agora = datetime.now()

    questoes_disponiveis = []

    # =====================================================
    # MAPEAR A ÚLTIMA RESPOSTA DE CADA QUESTÃO
    # =====================================================

    respostas_por_questao = {}

    for resposta in respostas:

        numero = resposta["questao_numero"]

        respostas_por_questao[numero] = (
            resposta["proxima_tentativa"]
        )

    # =====================================================
    # CLASSIFICAR AS QUESTÕES DO CATÁLOGO
    # =====================================================

    for numero in _catalogo_por_numero():
        if total_questoes is not None and numero > total_questoes:
            continue

        proxima_tentativa = (
            respostas_por_questao.get(numero)
        )

        # -------------------------------------------------
        # NUNCA RESPONDIDA
        # -------------------------------------------------

        if proxima_tentativa is None:

            questoes_disponiveis.append(numero)

            continue

        # -------------------------------------------------
        # VERIFICAR SE O BLOQUEIO JÁ TERMINOU
        # -------------------------------------------------

        if isinstance(
            proxima_tentativa,
            str
        ):

            proxima_tentativa = (
                datetime.fromisoformat(
                    proxima_tentativa
                )
            )

        if proxima_tentativa.tzinfo is not None:

            agora_com_fuso = datetime.now(
                proxima_tentativa.tzinfo
            )

        else:

            agora_com_fuso = agora

        # -------------------------------------------------
        # DISPONÍVEL NOVAMENTE
        # -------------------------------------------------

        if agora_com_fuso >= proxima_tentativa:

            questoes_disponiveis.append(numero)

    return questoes_disponiveis


def calcular_intervalo_revisao(
    correta,
    ultima_resposta
):

    # =============================================
    # ERRO
    # =============================================

    if not correta:

        return 1

    # =============================================
    # PRIMEIRO ACERTO
    # =============================================

    if not ultima_resposta:

        return 3

    ultimo_intervalo = (
        ultima_resposta["intervalo_revisao"]
    )

    # =============================================
    # PROGRESSÃO
    # =============================================

    if ultimo_intervalo < 3:

        return 3

    if ultimo_intervalo < 7:

        return 7

    if ultimo_intervalo < 14:

        return 14

    return 30

def obter_numero_tentativa(
    usuario_id,
    questao_numero
):

    conexao = conectar()

    cursor = conexao.cursor()

    cursor.execute("""
        SELECT
            tentativa
        FROM respostas_questoes
        WHERE usuario_id = %s
        AND questao_numero = %s
        ORDER BY data_resposta DESC
        LIMIT 1
    """, (
        usuario_id,
        questao_numero
    ))

    resultado = cursor.fetchone()

    conexao.close()

    if not resultado:
        return 1

    return resultado["tentativa"] + 1

def obter_questoes_para_revisao(usuario_id):
    conexao = conectar()
    cursor = conexao.cursor()

    cursor.execute("""
        SELECT DISTINCT ON (questao_numero)
            questao_numero,
            proxima_tentativa,
            tentativa,
            intervalo_revisao,
            correta,
            data_resposta
        FROM respostas_questoes
        WHERE usuario_id = %s
        ORDER BY questao_numero, data_resposta DESC
    """, (usuario_id,))

    respostas = cursor.fetchall()
    conexao.close()

    agora = datetime.now()

    questoes_revisao = []

    for resposta in respostas:

        proxima_tentativa = resposta["proxima_tentativa"]

        if not proxima_tentativa:
            continue

        if isinstance(proxima_tentativa, str):
            proxima_tentativa = datetime.fromisoformat(
                proxima_tentativa
            )

        if proxima_tentativa.tzinfo is not None:
            agora_com_fuso = datetime.now(
                proxima_tentativa.tzinfo
            )
        else:
            agora_com_fuso = agora

        if agora_com_fuso >= proxima_tentativa:
            questoes_revisao.append(resposta)

    return questoes_revisao

_NORMALIZADORES = {"area": normalizar_area, "lingua": normalizar_lingua}
_CAMPOS_CLASSIFICACAO = {"competencia", "habilidade"}


def _corresponde_ao_filtro(questao, campo, valor):
    registro = questao.get(campo)
    if campo in _NORMALIZADORES:
        return _NORMALIZADORES[campo](registro) == valor
    if campo in _CAMPOS_CLASSIFICACAO:
        # Os links antigos usavam o código sem indicar a área.
        return registro == valor or classificacao(questao, campo)[0] == valor
    return registro == valor


def obter_questoes_filtradas(
    area=None,
    dificuldade=None,
    competencia=None,
    habilidade=None,
    lingua=None,
    prova=None,
):
    filtros = {
        campo: valor
        for campo, valor in {
            "area": normalizar_area(area),
            "dificuldade": dificuldade,
            "competencia": competencia,
            "habilidade": habilidade,
            "lingua": normalizar_lingua(lingua),
            "prova": prova,
        }.items()
        if valor
    }
    return [
        questao for questao in _catalogo_por_numero().values()
        if all(_corresponde_ao_filtro(questao, campo, valor) for campo, valor in filtros.items())
    ]


@cache
def _opcoes_de_filtro(campo):
    valores = {q[campo] for q in _catalogo_por_numero().values() if q.get(campo)}
    if campo in _NORMALIZADORES:
        valores = {_NORMALIZADORES[campo](valor) for valor in valores}
    return tuple(sorted(valores))


@cache
def _grupos_de_classificacao(campo):
    grupos = {}
    for questao in _catalogo_por_numero().values():
        valor, rotulo = classificacao(questao, campo)
        if valor:
            grupo = normalizar_area(questao["area"]) if valor != rotulo else "Assuntos do catálogo"
            grupos.setdefault(grupo, set()).add((valor, rotulo))
    return tuple(
        (grupo, tuple(sorted(opcoes, key=lambda opcao: opcao[1])))
        for grupo, opcoes in sorted(
            grupos.items(), key=lambda item: (item[0] == "Assuntos do catálogo", item[0])
        )
    )


def _opcoes_de_classificacao(campo, selecao):
    grupos = _grupos_de_classificacao(campo)
    if codigo_sem_area(campo, selecao):
        # Mantém a seleção de um link antigo que reúne classificações de áreas distintas.
        return (("Seleção anterior", ((selecao, "Manter seleção em todas as áreas"),)), *grupos)
    return grupos


def obter_areas_questoes():
    return list(_opcoes_de_filtro("area"))


def obter_dificuldades_questoes():
    return list(_opcoes_de_filtro("dificuldade"))


def obter_competencias_questoes(selecao=None):
    return _opcoes_de_classificacao("competencia", selecao)


def obter_habilidades_questoes(selecao=None):
    return _opcoes_de_classificacao("habilidade", selecao)


def obter_linguas_questoes():
    return list(_opcoes_de_filtro("lingua"))


def obter_provas_questoes():
    return list(_opcoes_de_filtro("prova"))


def obter_desempenho_questoes_por_area(usuario_id):

    # =============================================
    # CARREGAR QUESTÕES DO CATÁLOGO
    # =============================================

    questoes_por_numero = _catalogo_por_numero()

    # =============================================
    # BUSCAR HISTÓRICO DE RESPOSTAS DO USUÁRIO
    # =============================================

    conexao = conectar()
    cursor = conexao.cursor()

    try:

        cursor.execute("""
            SELECT
                questao_numero,
                correta
            FROM respostas_questoes
            WHERE usuario_id = %s
            ORDER BY data_resposta
        """, (usuario_id,))

        respostas = cursor.fetchall()

    finally:

        cursor.close()
        conexao.close()

    # =============================================
    # AGRUPAR RESULTADOS POR ÁREA
    # =============================================

    desempenho = {}

    for resposta in respostas:

        numero = resposta["questao_numero"]

        questao = questoes_por_numero.get(numero)

        # Ignorar questões que não existem mais no catálogo.
        if questao is None:
            continue

        area = questao.get("area")

        # Ignorar questões sem área definida.
        if not area:
            continue

        if area not in desempenho:

            desempenho[area] = {
                "questoes": 0,
                "acertos": 0,
                "erros": 0,
                "porcentagem": 0
            }

        desempenho[area]["questoes"] += 1

        if resposta["correta"]:

            desempenho[area]["acertos"] += 1

        else:

            desempenho[area]["erros"] += 1

    # =============================================
    # CALCULAR APROVEITAMENTO
    # =============================================

    for area, dados in desempenho.items():

        total = dados["questoes"]

        dados["porcentagem"] = round(
            dados["acertos"] / total * 100,
            1
        )

    return desempenho


def obter_desempenho_questoes(usuario_id, criterio="area"):

    criterios_permitidos = {
        "area",
        "dificuldade",
        "competencia",
        "habilidade",
        "lingua"
    }

    if criterio not in criterios_permitidos:
        raise ValueError("Critério de desempenho inválido.")

    # =============================================
    # CARREGAR QUESTÕES DO CATÁLOGO
    # =============================================

    questoes_por_numero = _catalogo_por_numero()

    # =============================================
    # BUSCAR HISTÓRICO DE RESPOSTAS
    # =============================================

    conexao = conectar()
    cursor = conexao.cursor()

    try:

        cursor.execute("""
            SELECT
                questao_numero,
                correta
            FROM respostas_questoes
            WHERE usuario_id = %s
            ORDER BY data_resposta
        """, (usuario_id,))

        respostas = cursor.fetchall()

    finally:

        cursor.close()
        conexao.close()

    # =============================================
    # AGRUPAR RESPOSTAS PELO CRITÉRIO ESCOLHIDO
    # =============================================

    desempenho = {}

    for resposta in respostas:

        numero = resposta["questao_numero"]

        questao = questoes_por_numero.get(numero)

        if questao is None:
            continue

        valor = questao.get(criterio)

        # Questões sem o critério não entram na análise.
        if valor is None or valor == "":
            continue

        # Padronizar o idioma para facilitar a exibição.
        if criterio == "lingua":

            idiomas = {
                "ingles": "Inglês",
                "espanhol": "Espanhol"
            }

            valor = idiomas.get(
                str(valor).lower(),
                str(valor).capitalize()
            )

        if valor not in desempenho:

            desempenho[valor] = {
                "questoes": 0,
                "acertos": 0,
                "erros": 0,
                "porcentagem": 0
            }

        desempenho[valor]["questoes"] += 1

        if resposta["correta"]:

            desempenho[valor]["acertos"] += 1

        else:

            desempenho[valor]["erros"] += 1

    # =============================================
    # CALCULAR PERCENTUAIS
    # =============================================

    for dados in desempenho.values():

        total = dados["questoes"]

        dados["porcentagem"] = round(
            dados["acertos"] / total * 100,
            1
        )

    return desempenho

