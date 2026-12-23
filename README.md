# Portal Organograma

Aplicação Django para consulta à estrutura hierárquica institucional, preparada para implantação em **Ubuntu Server 24.04 LTS**.

## Tecnologias

- Python 3.12 e Django 5.2;
- PostgreSQL como banco de dados da aplicação;
- SQL Server / Senior HCM via `pyodbc` para extração das fotografias da tabela `R034FOT`;
- Gunicorn como servidor WSGI;
- Nginx como proxy reverso e servidor de arquivos estáticos e de mídia.

## Estrutura da raiz

```text
portal-organograma/
├── config/
│   ├── __init__.py
│   ├── asgi.py
│   ├── settings.py
│   ├── urls.py
│   └── wsgi.py
├── organograma/
│   ├── migrations/
│   ├── templates/organograma/
│   │   ├── inicio.html
│   │   └── _posto.html
│   ├── static/organograma/
│   │   ├── temas.css
│   │   └── temas.js
│   ├── admin.py
│   ├── apps.py
│   ├── models.py
│   ├── tests.py
│   ├── urls.py
│   └── views.py
├── scripts/
│   ├── sincronizar_fotografias.py
│   └── testar_fotografia.py
├── .env.example
├── .gitignore
├── manage.py
├── requirements.txt
├── test_connection.py
└── README.md
```

Diretórios gerados na execução e que não devem ser versionados:

- `venv/`: ambiente virtual Python;
- `media/fotos/`: fotografias extraídas do Senior HCM;
- `staticfiles/`: arquivos estáticos coletados pelo Django;
- `logs/`: logs e relatórios operacionais, quando utilizados;
- `.env`: configurações locais e credenciais.

## Arquitetura e fotografias

O PostgreSQL é o banco consultado pelo portal. O SQL Server do Senior HCM é acessado diretamente pelo script `scripts/sincronizar_fotografias.py`, por ODBC, somente para extrair as imagens de `R034FOT`.

**O portal não usa a API Senior X para obter fotos, não consulta `listUsers` e não usa `getUserPhoto`.** As fotografias são gravadas localmente em `media/fotos/`, no padrão:

```text
NUMEMP_TIPCOL_NUMCAD.jpg
```

O template mostra as iniciais quando a fotografia não existe. A aplicação tenta localizar a imagem pelo caminho salvo no campo `foto` ou pelo identificador composto de empresa, tipo de colaborador e matrícula.

> **Importante sobre a carga dos dados:** o repositório contém os modelos e a tela que consultam os registros `Posto` e `Colaborador` no PostgreSQL e o extrator de fotografias. Não identifiquei neste repositório um processo completo que importe postos e colaboradores do Senior HCM para o PostgreSQL. A rotina que alimenta essas tabelas precisa continuar sendo executada pelo processo que já existe no ambiente, caso esteja fora deste projeto.

## Requisitos

- Ubuntu Server 24.04 LTS;
- usuário de serviço Linux (nos exemplos, `cipa`);
- Python 3.12, `venv` e ferramentas de compilação;
- PostgreSQL;
- Nginx e Gunicorn;
- acesso do servidor ao SQL Server do Senior HCM para executar a extração das fotografias;
- Microsoft ODBC Driver 18 e `unixODBC` para a conexão SQL Server.

## 1. Preparar o Ubuntu

```bash
sudo apt update
sudo apt upgrade -y

sudo apt install -y \
  git \
  python3 \
  python3-venv \
  python3-dev \
  build-essential \
  libpq-dev \
  postgresql \
  postgresql-contrib \
  nginx \
  curl \
  ca-certificates \
  unixodbc \
  unixodbc-dev
```

Conferir as versões:

```bash
python3 --version
psql --version
nginx -v
```

## 2. Instalar o ODBC Driver 18

Necessário apenas no servidor que executará os scripts de extração/teste das fotografias.

```bash
curl -fsSLO https://packages.microsoft.com/config/ubuntu/24.04/packages-microsoft-prod.deb
sudo dpkg -i packages-microsoft-prod.deb
rm packages-microsoft-prod.deb

sudo apt update
sudo ACCEPT_EULA=Y apt install -y msodbcsql18

odbcinst -q -d
```

O nome configurado no `.env` deve ser `ODBC Driver 18 for SQL Server`.

## 3. Criar o banco PostgreSQL

```bash
sudo -u postgres psql
```

No console do PostgreSQL, crie uma conta exclusiva e o banco. Defina uma senha forte diretamente no servidor:

```sql
CREATE ROLE portal_organograma_app LOGIN PASSWORD 'DEFINA_UMA_SENHA_FORTE';
CREATE DATABASE portal_organograma OWNER portal_organograma_app;
\q
```

Não reutilize a senha de exemplo e não a salve no Git.

## 4. Baixar o projeto e criar o ambiente virtual

O exemplo abaixo usa `/opt/portal-organograma` e a conta de serviço `cipa`. Ajuste o usuário se a instalação utilizar outra conta.

```bash
sudo mkdir -p /opt/portal-organograma
sudo chown -R cipa:cipa /opt/portal-organograma
sudo -u cipa git clone https://github.com/Amanda-up/portal-organograma.git /opt/portal-organograma
cd /opt/portal-organograma

python3 -m venv venv
source venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
```

## 5. Configurar o ambiente

```bash
cp .env.example .env
nano .env
chmod 600 .env
```

Gere uma chave secreta Django:

```bash
python -c "import secrets; print(secrets.token_urlsafe(64))"
```

Preencha o `.env` com os valores reais do ambiente. O arquivo já está ignorado pelo Git. Principais variáveis:

| Variável | Finalidade |
|---|---|
| `DJANGO_SECRET_KEY` | Chave secreta exclusiva do Django |
| `DJANGO_DEBUG` | `False` em produção |
| `DJANGO_ALLOWED_HOSTS` | Hosts usados para acessar o portal, separados por vírgula |
| `DJANGO_CSRF_TRUSTED_ORIGINS` | Origens completas, incluindo `http://` ou `https://` |
| `PG_DB`, `PG_USER`, `PG_PASSWORD`, `PG_HOST`, `PG_PORT` | Conexão com PostgreSQL |
| `DB_DRIVER`, `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER`, `DB_PASSWORD` | Conexão SQL Server usada pelos scripts de fotografia |

Não coloque IPs internos ou senhas neste README. Informe os endereços reais apenas no `.env` privado do servidor.

## 6. Migrar e validar

Na raiz do projeto e com o ambiente virtual ativo:

```bash
python manage.py check
python manage.py migrate
python manage.py test
python manage.py collectstatic --noinput
python manage.py check --deploy
```

Revise os avisos de `check --deploy` para o cenário de publicação. Em ambiente interno HTTP, mantenha as opções de cookies seguros e redirecionamento HTTPS desativadas; ao publicar com HTTPS, configure-as corretamente após validar o proxy TLS.

Para um teste temporário de desenvolvimento:

```bash
python manage.py runserver 127.0.0.1:8000
```

Não use `runserver` em produção.

## 7. Executar com Gunicorn e systemd

Crie o serviço:

```bash
sudo nano /etc/systemd/system/portal-organograma.service
```

Conteúdo:

```ini
[Unit]
Description=Portal Organograma Django
After=network.target postgresql.service

[Service]
Type=simple
User=cipa
Group=www-data
WorkingDirectory=/opt/portal-organograma
EnvironmentFile=/opt/portal-organograma/.env
Environment="PATH=/opt/portal-organograma/venv/bin"
ExecStart=/opt/portal-organograma/venv/bin/gunicorn \
    --workers 3 \
    --bind 127.0.0.1:8001 \
    --access-logfile - \
    --error-logfile - \
    config.wsgi:application
Restart=on-failure
RestartSec=5

[Install]
WantedBy=multi-user.target
```

Ative e confira:

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now portal-organograma
sudo systemctl status portal-organograma
sudo journalctl -u portal-organograma -f
```

## 8. Configurar o Nginx

Crie `/etc/nginx/sites-available/portal-organograma`:

```nginx
server {
    listen 80;
    server_name _;

    client_max_body_size 10M;

    location /static/ {
        alias /opt/portal-organograma/staticfiles/;
    }

    location /media/ {
        alias /opt/portal-organograma/media/;
    }

    location / {
        proxy_pass http://127.0.0.1:8001;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
}
```

Habilite e teste:

```bash
sudo ln -s /etc/nginx/sites-available/portal-organograma /etc/nginx/sites-enabled/portal-organograma
sudo nginx -t
sudo systemctl reload nginx
```

O Gunicorn fica acessível apenas pelo loopback; o Nginx recebe as requisições HTTP. Garanta que `www-data` tenha permissão de leitura nos diretórios `staticfiles/` e `media/` sem conceder permissão de escrita desnecessária.

## 9. Extrair fotografias do Senior HCM

Configure as variáveis `DB_*` no `.env`, confirme a conectividade e execute:

```bash
source venv/bin/activate
python test_connection.py
python scripts/sincronizar_fotografias.py
```

O script consulta a tabela `R034FOT` e grava as imagens identificadas em `media/fotos/`. O padrão de nome é `NUMEMP_TIPCOL_NUMCAD.ext`.

Para extrair/testar uma imagem individual:

```bash
python scripts/testar_fotografia.py NUMEMP TIPCOL NUMCAD
```

As fotos são servidas pelo Nginx como arquivos locais. A tela não faz chamadas à API Senior X.

## 10. Temas da interface

O pacote de alterações inclui `temas.css` e `temas.js`. Para ativá-los no template `organograma/templates/organograma/inicio.html`:

1. Na primeira linha do template, inclua `{% load static %}`.
2. Dentro de `<head>`, depois do bloco `<style>` atual, inclua:

   ```django
   <link rel="stylesheet" href="{% static 'organograma/temas.css' %}">
   ```

3. Troque `<body>` por `<body data-theme="auto">`.
4. Dentro de `.header-content`, adicione o seletor:

   ```html
   <label class="theme-control" for="theme-select">
       <span>Tema</span>
       <select id="theme-select" aria-label="Selecionar tema">
           <option value="light">Claro</option>
           <option value="dark">Escuro</option>
           <option value="auto">Automático</option>
       </select>
   </label>
   ```

5. Antes de `</body>`, depois do script atual, inclua:

   ```django
   <script src="{% static 'organograma/temas.js' %}" defer></script>
   ```

A escolha é salva no navegador. O modo automático acompanha `prefers-color-scheme` do sistema operacional.

## 11. Atualizar a aplicação

```bash
cd /opt/portal-organograma
git pull --ff-only origin main
source venv/bin/activate
pip install -r requirements.txt
python manage.py migrate
python manage.py collectstatic --noinput
sudo systemctl restart portal-organograma
```

Não sobrescreva o `.env`. Faça backup do PostgreSQL e de `media/` antes de atualizações que alterem estrutura ou arquivos.

## 12. Comandos úteis

```bash
# serviços
sudo systemctl status portal-organograma
sudo systemctl status nginx
sudo systemctl status postgresql

# logs da aplicação
sudo journalctl -u portal-organograma -n 100 --no-pager

# reiniciar aplicação
sudo systemctl restart portal-organograma

# validar Nginx
sudo nginx -t

# diagnósticos Django
cd /opt/portal-organograma
source venv/bin/activate
python manage.py check
python manage.py showmigrations
```

## Segurança

- Não versione `.env`, senhas, tokens, chaves ou fotografias de colaboradores.
- Use contas PostgreSQL e SQL Server com privilégios mínimos.
- Restrinja a conta SQL Server à leitura necessária para a extração.
- Mantenha Gunicorn no loopback e publique a aplicação pelo Nginx.
- Mantenha `DJANGO_DEBUG=False` em produção.
- Faça backups do banco PostgreSQL e das mídias locais.
- Prefira HTTPS sempre que possível, principalmente em redes não confiáveis.

## Referências

- [Django 5.2 — Deployment checklist](https://docs.djangoproject.com/en/5.2/howto/deployment/checklist/)
- [Microsoft — Instalação do ODBC Driver para SQL Server no Linux](https://learn.microsoft.com/sql/connect/odbc/linux-mac/installing-the-microsoft-odbc-driver-for-sql-server)
