from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone as dt_timezone
import json
import logging
import os
import random
import sys
import time

import django
import requests

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "portal_organograma.settings")
django.setup()

from django.conf import settings
from organograma.models import Colaborador

logger = logging.getLogger(__name__)


def _parse_iso_datetime(value):
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=dt_timezone.utc)
        return dt
    except ValueError:
        return None


def _obter_token_plataforma_sync():
    token_fixo = str(getattr(settings, "SENIOR_PLATFORM_TOKEN", "") or "").strip()
    if token_fixo:
        return token_fixo

    token_url = str(getattr(settings, "SENIOR_PLATFORM_TOKEN_URL", "") or "").strip()
    username = str(getattr(settings, "SENIOR_PLATFORM_USERNAME", "") or "").strip()
    password = str(getattr(settings, "SENIOR_PLATFORM_PASSWORD", "") or "").strip()
    timeout = int(getattr(settings, "SENIOR_PLATFORM_TIMEOUT", 15))

    if not token_url or not username or not password:
        return ""

    resp = requests.post(
        token_url,
        json={"username": username, "password": password},
        timeout=timeout,
    )
    resp.raise_for_status()
    data = resp.json()

    raw_json_token = data.get("jsonToken")
    token_info = {}
    if isinstance(raw_json_token, str):
        try:
            token_info = json.loads(raw_json_token)
        except ValueError:
            token_info = {}
    elif isinstance(raw_json_token, dict):
        token_info = raw_json_token

    return token_info.get("access_token") or data.get("access_token") or ""


def _mapear_codusu_para_userid(users_url, headers, alvos_codusu, timeout=15, page_size=100):
    mapa_id = {}
    page = 0

    while True:
        resp = requests.post(
            users_url,
            headers=headers,
            json={"pagination": {"pageNumber": page, "pageSize": page_size}},
            timeout=timeout,
        )
        if not resp.ok:
            resp = requests.get(
                users_url,
                headers=headers,
                params={"offset": page, "size": page_size},
                timeout=timeout,
            )
        resp.raise_for_status()
        data = resp.json()

        users = data.get("users") or []
        if not users:
            break

        for user in users:
            if not isinstance(user, dict):
                continue
            integ = user.get("integration") or {}
            cod = str(integ.get("integrationCode") or "").strip()
            uid = str(user.get("id") or "").strip()
            if cod in alvos_codusu and uid:
                mapa_id[cod] = uid

        info = data.get("listInformation") or {}
        total_pages = info.get("totalPages")
        page += 1

        if len(mapa_id) >= len(alvos_codusu):
            break
        if total_pages is not None and page >= int(total_pages):
            break
        if len(users) < page_size and total_pages is None:
            break

    return mapa_id


def _buscar_foto_usuario(
    base_url,
    headers,
    codusu,
    user_id,
    timeout=10,
    max_retries=3,
    backoff_base=0.5,
    backoff_max=8.0,
):
    last_exc = None
    for attempt in range(max_retries + 1):
        try:
            resp = requests.get(
                f"{base_url}/queries/getUserPhoto",
                headers=headers,
                params={"userId": user_id},
                timeout=timeout,
            )
            if resp.status_code == 429 or resp.status_code >= 500:
                if attempt == max_retries:
                    resp.raise_for_status()
                retry_after = resp.headers.get("Retry-After")
                if retry_after and retry_after.isdigit():
                    delay = min(backoff_max, float(retry_after))
                else:
                    delay = min(backoff_max, backoff_base * (2**attempt))
                delay += random.uniform(0.0, 0.25)
                logger.warning(
                    "HTTP %s em getUserPhoto (codusu=%s, tentativa %s/%s); aguardando %.2fs.",
                    resp.status_code,
                    codusu,
                    attempt + 1,
                    max_retries + 1,
                    delay,
                )
                time.sleep(delay)
                continue

            resp.raise_for_status()
            payload = resp.json()
            url_foto = str(payload.get("url") or "").strip()
            exp_dt = _parse_iso_datetime(payload.get("urlExpirationDate"))
            return codusu, url_foto, exp_dt
        except (requests.exceptions.Timeout, requests.exceptions.ConnectionError) as exc:
            last_exc = exc
            if attempt == max_retries:
                raise
            delay = min(backoff_max, backoff_base * (2**attempt)) + random.uniform(0.0, 0.25)
            logger.warning(
                "Erro transitório em getUserPhoto (codusu=%s, tentativa %s/%s): %s; aguardando %.2fs.",
                codusu,
                attempt + 1,
                max_retries + 1,
                exc,
                delay,
            )
            time.sleep(delay)

    if last_exc:
        raise last_exc
    return codusu, "", None


def sincronizar_fotos_plataforma(max_workers=8):
    inicio_ts = time.monotonic()
    users_url = str(getattr(settings, "SENIOR_PLATFORM_USERS_URL", "") or "").strip()
    if not users_url:
        logger.warning("SENIOR_PLATFORM_USERS_URL não configurada; pulando sync de fotos.")
        return 0

    token = _obter_token_plataforma_sync()
    if not token:
        logger.warning("Token da Senior X Platform indisponível; pulando sync de fotos.")
        return 0

    headers = {"Authorization": f"Bearer {token}", "Accept": "application/json"}
    base_url = users_url.rsplit("/queries/", 1)[0]
    timeout = int(getattr(settings, "SENIOR_PLATFORM_TIMEOUT", 15))

    agora = datetime.now(dt_timezone.utc)
    alvos = {}

    queryset = Colaborador.objects.filter(numemp=1, tipcol__in=[1, 2]).exclude(codusu__isnull=True)
    for colab in queryset:
        if colab.foto_banco_url:
            continue
        if (
            colab.foto_plataforma
            and colab.foto_plataforma_expira_em
            and colab.foto_plataforma_expira_em > agora
        ):
            continue
        alvos.setdefault(str(colab.codusu).strip(), []).append(colab)

    if not alvos:
        logger.info("Nenhuma foto da plataforma pendente de atualização.")
        return 0

    mapa_id = _mapear_codusu_para_userid(users_url, headers, set(alvos.keys()), timeout=timeout)
    if not mapa_id:
        logger.warning("Nenhum integrationCode correspondente encontrado no listUsers.")
        return 0

    resultados = {}
    falhas = 0
    sem_foto = 0

    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        futuros = {
            pool.submit(_buscar_foto_usuario, base_url, headers, cod, uid, 10): cod
            for cod, uid in mapa_id.items()
        }
        for futuro in as_completed(futuros):
            cod = futuros[futuro]
            try:
                _, url_foto, exp_dt = futuro.result()
                if url_foto:
                    resultados[cod] = (url_foto, exp_dt)
                else:
                    sem_foto += 1
            except Exception as exc:
                falhas += 1
                logger.warning("Falha ao buscar foto codusu=%s: %s", cod, exc)

    para_atualizar = []
    for cod, (url_foto, exp_dt) in resultados.items():
        for colab in alvos.get(cod, []):
            colab.foto_plataforma = url_foto
            colab.foto_plataforma_expira_em = exp_dt
            para_atualizar.append(colab)

    if para_atualizar:
        Colaborador.objects.bulk_update(
            para_atualizar,
            ["foto_plataforma", "foto_plataforma_expira_em"],
            batch_size=200,
        )

    duracao = time.monotonic() - inicio_ts
    logger.info(
        "Sync fotos plataforma: salvos=%s sem_foto=%s falhas=%s tempo=%.2fs",
        len(para_atualizar),
        sem_foto,
        falhas,
        duracao,
    )
    return len(para_atualizar)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
    sincronizar_fotos_plataforma(max_workers=8)