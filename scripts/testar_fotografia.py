
import os
import pyodbc
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

# Configuração da conexão com o Senior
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

# Colaborador utilizado no teste
NUMEMP = 1
TIPCOL = 1
NUMCAD = 280

DESTINO = BASE_DIR / "media" / "fotos"
DESTINO.mkdir(parents=True, exist_ok=True)

try:
    with pyodbc.connect(connection_string) as conn:
        cursor = conn.cursor()

        cursor.execute("""
            SELECT
                NumEmp,
                TipCol,
                NumCad,
                FotEmp
            FROM R034FOT
            WHERE NumEmp = ?
              AND TipCol = ?
              AND NumCad = ?
              AND FotEmp IS NOT NULL
        """, NUMEMP, TIPCOL, NUMCAD)

        registro = cursor.fetchone()

        if not registro:
            print("Fotografia não encontrada.")
            raise SystemExit(1)

        imagem = bytes(registro.FotEmp)

        if not imagem.startswith(b"\xFF\xD8\xFF"):
            print("O conteúdo não possui cabeçalho JPEG esperado.")
            raise SystemExit(1)

        arquivo = DESTINO / f"{NUMEMP}_{TIPCOL}_{NUMCAD}.jpg"
        arquivo.write_bytes(imagem)

        print("FOTOGRAFIA EXTRAÍDA COM SUCESSO!")
        print("Colaborador:", NUMEMP, TIPCOL, NUMCAD)
        print("Tamanho:", len(imagem), "bytes")
        print("Arquivo:", arquivo)

except Exception as erro:
    print("ERRO AO EXTRAIR FOTOGRAFIA:")
    print(erro)
