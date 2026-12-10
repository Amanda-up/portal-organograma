
import os
import pyodbc
from dotenv import load_dotenv

load_dotenv()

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

try:
    with pyodbc.connect(connection_string) as conn:
        cursor = conn.cursor()

        cursor.execute("""
            SELECT
                @@SERVERNAME AS SERVIDOR,
                DB_NAME() AS BANCO,
                GETDATE() AS DATA_CONEXAO
        """)

        row = cursor.fetchone()

        print("CONEXÃO REALIZADA COM SUCESSO!")
        print("Servidor:", row.SERVIDOR)
        print("Banco:", row.BANCO)
        print("Data:", row.DATA_CONEXAO)

except Exception as e:
    print("ERRO NA CONEXÃO:")
    print(e)
