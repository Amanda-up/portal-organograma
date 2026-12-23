import csv
import hashlib
import os
from datetime import datetime
from pathlib import Path
import tempfile

from dotenv import load_dotenv
import pyodbc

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
ARQUIVO_SEM_FOTO = PASTA_LOGS / f"colaboradores_sem_foto_{DATA_EXECUCAO}.csv"

REQUIRED_ENV = ["DB_DRIVER", "DB_HOST", "DB_NAME", "DB_USER", "DB_PASSWORD"]
faltando = [k for k in REQUIRED_ENV if not os.getenv(k)]
if faltando:
    raise RuntimeError(f"Variáveis ausentes no .env: {', '.join(faltando)}")

# --------------------------------------------------
# CONEXÃO COM O SENIOR
# --------------------------------------------------

connection_string = (
    f"DRIVER={{{os.getenv('DB_DRIVER')}}};"
    f"SERVER={os.getenv('DB_HOST')},{os.getenv('DB_PORT', '1433')};"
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
LEFT JOIN R034FOT F
    ON F.NumEmp = C.NumEmp
   AND F.TipCol = C.TipCol
   AND F.NumCad = C.NumCad
WHERE C.NumEmp = 1
  AND C.TipCol IN (1, 2)
  AND ISNULL(C.SitAfa, -1) <> 7
  AND EXISTS (
      SELECT 1
      FROM R017HIE H
      WHERE H.Postra = C.Postra
        AND H.CodThp = 1
        AND H.EstPos = 3
        AND H.RevHie = 1
  )
ORDER BY C.TipCol, C.NumCad;
"""


def detectar_formato_imagem(data: bytes) -> str | None:
    if data.startswith(b"\xFF\xD8\xFF"):
        return "jpg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if data.startswith(b"RIFF") and len(data) >= 12 and data[8:12] == b"WEBP":
        return "webp"
    return None


def gravar_atomico(destino: Path, conteudo: bytes) -> None:
    fd, tmp_name = tempfile.mkstemp(prefix=".tmp_", dir=str(destino.parent))
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(conteudo)
        os.replace(tmp_path, destino)
    except Exception:
        if tmp_path.exists():
            tmp_path.unlink(missing_ok=True)
        raise


def main() -> None:
    total = 0
    com_foto = 0
    sem_foto = 0
    novas = 0
    atualizadas = 0
    inalteradas = 0
    invalidas = 0

    registros_sem_foto = []
    vistos = set()

    print("=" * 55)
    print("SINCRONIZAÇÃO DE FOTOGRAFIAS - SENIOR HCM")
    print("=" * 55)

    with pyodbc.connect(connection_string) as conn:
        cursor = conn.cursor()
        cursor.execute(SQL)

        for registro in cursor:
            chave = (registro.NumEmp, registro.TipCol, registro.NumCad)
            if chave in vistos:
                continue
            vistos.add(chave)

            total += 1
            numemp, tipcol, numcad = chave
            nome = registro.NomFun
            sitafa = registro.SitAfa
            postra = registro.Postra
            imagem_raw = registro.FotEmp

            identificador = f"{numemp}_{tipcol}_{numcad}"

            if imagem_raw is None:
                sem_foto += 1
                registros_sem_foto.append([numemp, tipcol, numcad, nome, sitafa, postra])
                continue

            imagem = bytes(imagem_raw)
            ext = detectar_formato_imagem(imagem)
            if not ext:
                invalidas += 1
                print(f"[INVÁLIDA] {identificador}")
                continue

            com_foto += 1
            arquivo = PASTA_FOTOS / f"{identificador}.{ext}"
            novo_hash = hashlib.sha256(imagem).hexdigest()

            if arquivo.exists():
                hash_atual = hashlib.sha256(arquivo.read_bytes()).hexdigest()
                if hash_atual == novo_hash:
                    inalteradas += 1
                    continue
                atualizadas += 1
            else:
                novas += 1

            gravar_atomico(arquivo, imagem)
            print(f"[OK] {identificador} - {nome}")

    with open(ARQUIVO_SEM_FOTO, "w", newline="", encoding="utf-8-sig") as csvfile:
        writer = csv.writer(csvfile, delimiter=";")
        writer.writerow(["NUMEMP", "TIPCOL", "NUMCAD", "NOME", "SITAFA", "POSTRA"])
        writer.writerows(registros_sem_foto)

    print("\n" + "=" * 55)
    print("RESULTADO DA SINCRONIZAÇÃO")
    print("=" * 55)
    print(f"Total de colaboradores:  {total}")
    print(f"Com fotografia:          {com_foto}")
    print(f"Sem fotografia:          {sem_foto}")
    print(f"Fotografias novas:       {novas}")
    print(f"Fotografias atualizadas: {atualizadas}")
    print(f"Fotografias iguais:      {inalteradas}")
    print(f"Fotografias inválidas:   {invalidas}")
    print("\nPasta das fotografias:", PASTA_FOTOS)
    print("Relatório de ausências:", ARQUIVO_SEM_FOTO)
    print("\nSINCRONIZAÇÃO CONCLUÍDA!")


if __name__ == "__main__":
    try:
        main()
    except Exception as erro:
        print("\nERRO NA SINCRONIZAÇÃO:")
        print(erro)
        raise