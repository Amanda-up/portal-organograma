
import os
import csv
import pyodbc

from pathlib import Path
from datetime import datetime
from dotenv import load_dotenv

# --------------------------------------------------
# CONFIGURAÇÕES
# --------------------------------------------------

BASE_DIR = Path(__file__).resolve().parent.parent

load_dotenv(BASE_DIR / ".env")

PASTA_FOTOS = BASE_DIR / "media" / "fotos"
PASTA_LOGS = BASE_DIR / "logs"

PASTA_FOTOS.mkdir(parents=True, exist_ok=True)
PASTA_LOGS.mkdir(parents=True, exist_ok=True)

DATA_EXECUCAO = datetime.now().strftime("%Y%m%d_%H%M%S")

ARQUIVO_SEM_FOTO = (
    PASTA_LOGS / f"colaboradores_sem_foto_{DATA_EXECUCAO}.csv"
)

# --------------------------------------------------
# CONEXÃO COM O SENIOR
# --------------------------------------------------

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

# --------------------------------------------------
# CONSULTA DOS COLABORADORES E FOTOGRAFIAS
# --------------------------------------------------

SQL = """
SELECT
    C.NumEmp,
    C.TipCol,
    C.NumCad,
    C.NomFun,
    C.SitAfa,
    C.Postra,
    F.FotEmp
FROM R034FUN C

INNER JOIN R017HIE H
    ON H.Postra = C.Postra
   AND H.CodThp = 1
   AND H.EstPos = 3
   AND H.RevHie = 1

LEFT JOIN R034FOT F
    ON F.NumEmp = C.NumEmp
   AND F.TipCol = C.TipCol
   AND F.NumCad = C.NumCad

WHERE C.NumEmp = 1
  AND C.TipCol IN (1, 2)
  AND ISNULL(C.SitAfa, -1) <> 7

ORDER BY C.TipCol, C.NumCad;
"""

# --------------------------------------------------
# CONTADORES
# --------------------------------------------------

total = 0
com_foto = 0
sem_foto = 0
novas = 0
atualizadas = 0
inalteradas = 0
invalidas = 0

registros_sem_foto = []

# --------------------------------------------------
# PROCESSAMENTO
# --------------------------------------------------

print("=" * 55)
print("SINCRONIZAÇÃO DE FOTOGRAFIAS - SENIOR HCM")
print("=" * 55)

try:
    with pyodbc.connect(connection_string) as conn:

        cursor = conn.cursor()
        cursor.execute(SQL)

        for registro in cursor:

            total += 1

            numemp = registro.NumEmp
            tipcol = registro.TipCol
            numcad = registro.NumCad

            nome = registro.NomFun
            sitafa = registro.SitAfa
            postra = registro.Postra

            imagem = registro.FotEmp

            identificador = f"{numemp}_{tipcol}_{numcad}"
            arquivo = PASTA_FOTOS / f"{identificador}.jpg"

            # --------------------------------------
            # COLABORADOR SEM FOTOGRAFIA
            # --------------------------------------

            if imagem is None:

                sem_foto += 1

                registros_sem_foto.append([
                    numemp,
                    tipcol,
                    numcad,
                    nome,
                    sitafa,
                    postra
                ])

                continue

            imagem = bytes(imagem)

            # --------------------------------------
            # VALIDAR JPEG
            # --------------------------------------

            if not imagem.startswith(b"\xFF\xD8\xFF"):

                invalidas += 1
                print(f"[INVÁLIDA] {identificador}")
                continue

            com_foto += 1

            # --------------------------------------
            # VERIFICAR SE A FOTO MUDOU
            # --------------------------------------

            if arquivo.exists():

                if arquivo.read_bytes() == imagem:

                    inalteradas += 1
                    continue

                atualizadas += 1

            else:

                novas += 1

            # --------------------------------------
            # GRAVAÇÃO SEGURA
            # --------------------------------------

            arquivo_temporario = arquivo.with_suffix(".tmp")

            arquivo_temporario.write_bytes(imagem)
            arquivo_temporario.replace(arquivo)

            print(f"[OK] {identificador} - {nome}")

    # ----------------------------------------------
    # RELATÓRIO DE COLABORADORES SEM FOTO
    # ----------------------------------------------

    with open(
        ARQUIVO_SEM_FOTO,
        "w",
        newline="",
        encoding="utf-8-sig"
    ) as csvfile:

        writer = csv.writer(csvfile, delimiter=";")

        writer.writerow([
            "NUMEMP",
            "TIPCOL",
            "NUMCAD",
            "NOME",
            "SITAFA",
            "POSTRA"
        ])

        writer.writerows(registros_sem_foto)

    # ----------------------------------------------
    # RESUMO
    # ----------------------------------------------

    print("\n" + "=" * 55)
    print("RESULTADO DA SINCRONIZAÇÃO")
    print("=" * 55)

    print(f"Total de colaboradores: {total}")
    print(f"Com fotografia:         {com_foto}")
    print(f"Sem fotografia:         {sem_foto}")
    print(f"Fotografias novas:      {novas}")
    print(f"Fotografias atualizadas:{atualizadas}")
    print(f"Fotografias iguais:     {inalteradas}")
    print(f"Fotografias inválidas:  {invalidas}")

    print("\nPasta das fotografias:")
    print(PASTA_FOTOS)

    print("\nRelatório de ausências:")
    print(ARQUIVO_SEM_FOTO)

    print("\nSINCRONIZAÇÃO CONCLUÍDA!")

except Exception as erro:

    print("\nERRO NA SINCRONIZAÇÃO:")
    print(erro)

    raise
