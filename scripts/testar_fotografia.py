from pathlib import Path
import os
import sys

import pyodbc
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")


def main():
    if len(sys.argv) != 4:
        print("Uso: python scripts_testar_fotografia.py NUMEMP TIPCOL NUMCAD")
        raise SystemExit(2)

    numemp, tipcol, numcad = map(int, sys.argv[1:])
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

    with pyodbc.connect(connection_string) as connection:
        cursor = connection.cursor()
        cursor.execute(
            """
            SELECT FotEmp
            FROM R034FOT
            WHERE NumEmp = ? AND TipCol = ? AND NumCad = ?
              AND FotEmp IS NOT NULL
            """,
            numemp,
            tipcol,
            numcad,
        )
        record = cursor.fetchone()

    if not record:
        print("Fotografia não encontrada.")
        raise SystemExit(1)

    image = bytes(record.FotEmp)
    signatures = {
        b"\xff\xd8\xff": "jpg",
        b"\x89PNG\r\n\x1a\n": "png",
        b"RIFF": "webp",
    }
    extension = None
    for signature, candidate in signatures.items():
        if image.startswith(signature):
            if candidate != "webp" or image[8:12] == b"WEBP":
                extension = candidate
                break
    if not extension:
        print("Formato de fotografia não reconhecido.")
        raise SystemExit(1)

    destination = BASE_DIR / "media" / "fotos"
    destination.mkdir(parents=True, exist_ok=True)
    output = destination / f"{numemp}_{tipcol}_{numcad}.{extension}"
    output.write_bytes(image)
    print("Fotografia extraída:", output)
    print("Tamanho:", len(image), "bytes")


if __name__ == "__main__":
    main()
