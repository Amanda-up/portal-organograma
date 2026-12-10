
import os
import sys
import pyodbc

from pathlib import Path
from collections import defaultdict
from dotenv import load_dotenv

# ==========================================================
# CONFIGURAÇÕES
# ==========================================================

BASE_DIR = Path(__file__).resolve().parent.parent

sys.path.insert(0, str(BASE_DIR))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

load_dotenv(BASE_DIR / ".env")

import django
django.setup()

from django.db import transaction
from organograma.models import Posto, Colaborador


# ==========================================================
# CONEXÃO COM O SENIOR
# ==========================================================

connection_string = (
    f"DRIVER={{{os.getenv('DB_DRIVER')}}};"
    f"SERVER={os.getenv('DB_HOST')},{os.getenv('DB_PORT')};"
    f"DATABASE={os.getenv('DB_NAME')};"
    f"UID={os.getenv('DB_USER')};"
    f"PWD={os.getenv('DB_PASSWORD')};"
    f"Encrypt={os.getenv('DB_ENCRYPT', 'yes')};"
    f"TrustServerCertificate={os.getenv('DB_TRUST_CERT', 'no')};"
    "Connection Timeout=10;"
)


# ==========================================================
# CONSULTA DOS POSTOS E HIERARQUIA
# ==========================================================

SQL_POSTOS = """
SELECT
    H.CODTHP,
    H.ESTPOS,
    H.REVHIE,
    H.POSTRA,
    H.POSPOS,
    H.IDEPOS,
    P.DESRED,
    P.DESPOS
FROM R017HIE H

LEFT JOIN R017POS P
    ON P.POSTRA = H.POSTRA
   AND P.ESTPOS = 3

WHERE H.CODTHP = 1
  AND H.ESTPOS = 3
  AND H.REVHIE = 1

ORDER BY H.POSPOS;
"""


# ==========================================================
# CONSULTA DOS COLABORADORES
# ==========================================================

SQL_COLABORADORES = """
SELECT
    C.NUMEMP,
    C.TIPCOL,
    C.NUMCAD,
    C.NOMFUN,
    C.SITAFA,
    C.POSTRA

FROM R034FUN C

INNER JOIN R017HIE H
    ON H.POSTRA = C.POSTRA
   AND H.CODTHP = 1
   AND H.ESTPOS = 3
   AND H.REVHIE = 1

WHERE C.NUMEMP = 1
  AND C.TIPCOL IN (1, 2)
  AND ISNULL(C.SITAFA, -1) <> 7

ORDER BY C.NOMFUN;
"""


# ==========================================================
# LEITURA DO SENIOR
# ==========================================================

def consultar_senior():

    print("\nConectando ao Senior...")

    with pyodbc.connect(connection_string) as conn:

        cursor = conn.cursor()

        print("Consultando postos...")
        cursor.execute(SQL_POSTOS)
        registros_postos = cursor.fetchall()

        print("Consultando colaboradores...")
        cursor.execute(SQL_COLABORADORES)
        registros_colaboradores = cursor.fetchall()

    return registros_postos, registros_colaboradores


# ==========================================================
# MONTAGEM DOS POSTOS EM MEMÓRIA
# ==========================================================

def preparar_postos(registros):

    postos = {}

    for row in registros:

        codthp = int(row[0])
        estpos = int(row[1])
        revhie = int(row[2])
        postra = str(row[3]).strip()
        pospos = str(row[4]).strip()
        idepos = int(row[5])

        descricao = str(row[6] or "").strip()
        descricao_completa = str(row[7] or "").strip()

        if postra in postos:
            raise ValueError(
                f"POSTRA duplicado na hierarquia: {postra}"
            )

        postos[postra] = {
            "codthp": codthp,
            "estpos": estpos,
            "revhie": revhie,
            "postra": postra,
            "pospos": pospos,
            "idepos": idepos,
            "descricao": descricao,
            "descricao_completa": descricao_completa,
        }

    if len(postos) != 493:
        raise ValueError(
            f"Esperados 493 postos, encontrados {len(postos)}. "
            "Sincronização cancelada."
        )

    posicoes = [p["pospos"] for p in postos.values()]

    if len(posicoes) != len(set(posicoes)):
        raise ValueError("Existem códigos POSPOS duplicados.")

    return postos


# ==========================================================
# IDENTIFICAÇÃO DOS SUPERIORES
# ==========================================================

def identificar_superiores(postos):

    por_posicao = {
        dados["pospos"]: dados
        for dados in postos.values()
    }

    superiores = {}
    raizes = 0

    for postra, atual in postos.items():

        pospos = atual["pospos"]
        nivel = atual["idepos"]

        candidatos = []

        for posicao_pai, dados_pai in por_posicao.items():

            if dados_pai["idepos"] != nivel - 1:
                continue

            if len(posicao_pai) >= len(pospos):
                continue

            if pospos.startswith(posicao_pai):
                candidatos.append(dados_pai)

        if candidatos:

            pai = max(
                candidatos,
                key=lambda item: len(item["pospos"])
            )

            superiores[postra] = pai["postra"]

        else:

            superiores[postra] = None

            if nivel == 1:
                raizes += 1
            else:
                raise ValueError(
                    f"Posto sem superior identificado: "
                    f"{pospos} - {atual['descricao']}"
                )

    if raizes != 4:
        raise ValueError(
            f"Esperadas 4 raízes, encontradas {raizes}."
        )

    return superiores


# ==========================================================
# PREPARAÇÃO DOS COLABORADORES
# ==========================================================

def preparar_colaboradores(registros, postos):

    colaboradores = {}
    sem_foto = 0

    pasta_fotos = BASE_DIR / "media" / "fotos"

    for row in registros:

        numemp = int(row[0])
        tipcol = int(row[1])
        numcad = int(row[2])

        nome = str(row[3] or "").strip()
        situacao = int(row[4]) if row[4] is not None else None
        postra = str(row[5]).strip()

        chave = (numemp, tipcol, numcad)

        if chave in colaboradores:
            raise ValueError(
                f"Colaborador duplicado na origem: {chave}"
            )

        if postra not in postos:
            raise ValueError(
                f"Colaborador {chave} vinculado a posto inexistente: "
                f"{postra}"
            )

        identificador = f"{numemp}_{tipcol}_{numcad}"
        arquivo_foto = pasta_fotos / f"{identificador}.jpg"

        foto = ""

        if arquivo_foto.is_file():
            foto = f"fotos/{identificador}.jpg"
        else:
            sem_foto += 1

        colaboradores[chave] = {
            "numemp": numemp,
            "tipcol": tipcol,
            "numcad": numcad,
            "nome": nome,
            "situacao": situacao,
            "postra": postra,
            "foto": foto,
        }

    return colaboradores, sem_foto


# ==========================================================
# GRAVAÇÃO NO POSTGRESQL
# ==========================================================

def sincronizar(postos, superiores, colaboradores):

    postos_por_postra = {}

    total_postos_novos = 0
    total_postos_atualizados = 0

    total_colaboradores_novos = 0
    total_colaboradores_atualizados = 0

    print("\nGravando dados no PostgreSQL...")

    with transaction.atomic():

        # ----------------------------------------------
        # 1. CADASTRAR / ATUALIZAR POSTOS
        # ----------------------------------------------

        for postra, dados in postos.items():

            objeto, criado = Posto.objects.update_or_create(

                codthp=dados["codthp"],
                estpos=dados["estpos"],
                revhie=dados["revhie"],
                postra=postra,

                defaults={
                    "pospos": dados["pospos"],
                    "idepos": dados["idepos"],
                    "descricao": dados["descricao"],
                    "descricao_completa": dados[
                        "descricao_completa"
                    ],
                }
            )

            postos_por_postra[postra] = objeto

            if criado:
                total_postos_novos += 1
            else:
                total_postos_atualizados += 1

        # ----------------------------------------------
        # 2. ATUALIZAR RELACIONAMENTOS HIERÁRQUICOS
        # ----------------------------------------------

        for postra, postra_pai in superiores.items():

            objeto = postos_por_postra[postra]

            objeto.superior = (
                postos_por_postra[postra_pai]
                if postra_pai
                else None
            )

            objeto.save(update_fields=["superior"])

        # ----------------------------------------------
        # 3. CADASTRAR / ATUALIZAR COLABORADORES
        # ----------------------------------------------

        for chave, dados in colaboradores.items():

            objeto, criado = Colaborador.objects.update_or_create(

                numemp=dados["numemp"],
                tipcol=dados["tipcol"],
                numcad=dados["numcad"],

                defaults={
                    "nome": dados["nome"],
                    "situacao": dados["situacao"],
                    "posto": postos_por_postra[dados["postra"]],
                    "foto": dados["foto"],
                }
            )

            if criado:
                total_colaboradores_novos += 1
            else:
                total_colaboradores_atualizados += 1

    return {
        "postos_novos": total_postos_novos,
        "postos_atualizados": total_postos_atualizados,
        "colaboradores_novos": total_colaboradores_novos,
        "colaboradores_atualizados": total_colaboradores_atualizados,
    }


# ==========================================================
# EXECUÇÃO
# ==========================================================

def main():

    print("=" * 60)
    print("SINCRONIZAÇÃO DO ORGANOGRAMA - SENIOR HCM")
    print("=" * 60)

    registros_postos, registros_colaboradores = consultar_senior()

    print(f"\nPostos retornados pelo Senior: {len(registros_postos)}")
    print(
        "Colaboradores retornados pelo Senior: "
        f"{len(registros_colaboradores)}"
    )

    postos = preparar_postos(registros_postos)

    superiores = identificar_superiores(postos)

    colaboradores, sem_foto = preparar_colaboradores(
        registros_colaboradores,
        postos
    )

    print(f"\nPostos preparados: {len(postos)}")
    print(f"Raízes hierárquicas: {sum(1 for p in superiores.values() if p is None)}")
    print(f"Relacionamentos hierárquicos: {sum(1 for p in superiores.values() if p is not None)}")
    print(f"Colaboradores preparados: {len(colaboradores)}")
    print(f"Colaboradores sem fotografia local: {sem_foto}")

    resultado = sincronizar(
        postos,
        superiores,
        colaboradores
    )

    print("\n" + "=" * 60)
    print("RESULTADO DA SINCRONIZAÇÃO")
    print("=" * 60)

    print(f"Postos novos:                  {resultado['postos_novos']}")
    print(f"Postos atualizados:            {resultado['postos_atualizados']}")
    print(f"Colaboradores novos:           {resultado['colaboradores_novos']}")
    print(f"Colaboradores atualizados:     {resultado['colaboradores_atualizados']}")

    print("\nTotais atuais no PostgreSQL:")

    print(
        "Postos da hierarquia: ",
        Posto.objects.filter(
            codthp=1,
            estpos=3,
            revhie=1
        ).count()
    )

    print(
        "Colaboradores: ",
        Colaborador.objects.filter(
            numemp=1,
            tipcol__in=[1, 2]
        ).count()
    )

    print("\nSINCRONIZAÇÃO CONCLUÍDA!")


if __name__ == "__main__":

    try:
        main()

    except Exception as erro:

        print("\nERRO NA SINCRONIZAÇÃO:")
        print(erro)

        raise
