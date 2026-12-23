from datetime import datetime, timezone as dt_timezone
import json
import logging

from django.conf import settings
from django.core.cache import cache
from django.http import HttpResponse
from django.shortcuts import render
import requests

from .models import Posto, Colaborador

logger = logging.getLogger(__name__)

CACHE_KEY_PLATFORM_TOKEN = "organograma_senior_platform_token_v1"
CACHE_KEY_FOTOS_PLATAFORMA = "organograma_fotos_plataforma_v1"
CACHE_TTL_SEGUNDOS = int(getattr(settings, "SENIOR_PLATFORM_CACHE_TTL", 600))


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


def _detectar_mime(data: bytes) -> str:
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data.startswith(b"RIFF") and data[8:12] == b"WEBP":
        return "image/webp"
    return "image/png"


def _obter_token_plataforma():
    token_fixo = getattr(settings, "SENIOR_PLATFORM_TOKEN", "").strip()
    if token_fixo:
        return token_fixo

    cached_token = cache.get(CACHE_KEY_PLATFORM_TOKEN)
    if cached_token:
        return cached_token

    token_url = getattr(settings, "SENIOR_PLATFORM_TOKEN_URL", "").strip()
    username = getattr(settings, "SENIOR_PLATFORM_USERNAME", "").strip()
    password = getattr(settings, "SENIOR_PLATFORM_PASSWORD", "").strip()
    timeout = int(getattr(settings, "SENIOR_PLATFORM_TIMEOUT", 10))

    if not token_url or not username or not password:
        return ""

    try:
        resp = requests.post(
            token_url,
            json={"username": username, "password": password},
            timeout=timeout,
        )
        resp.raise_for_status()
        data = resp.json()
    except Exception as exc:
        logger.warning("Falha ao autenticar na Senior X Platform: %s", exc)
        return ""

    raw_json_token = data.get("jsonToken")
    token_info = {}
    if isinstance(raw_json_token, str):
        try:
            token_info = json.loads(raw_json_token)
        except ValueError:
            token_info = {}
    elif isinstance(raw_json_token, dict):
        token_info = raw_json_token

    token = token_info.get("access_token") or data.get("access_token") or ""
    expires_in = int(token_info.get("expires_in") or data.get("expires_in") or 900)

    if token:
        cache.set(CACHE_KEY_PLATFORM_TOKEN, token, max(60, expires_in - 60))

    return token


def _buscar_mapa_fotos_plataforma():
    """Usa apenas cache em memória/Redis; não dispara varredura pesada no request."""
    cached = cache.get(CACHE_KEY_FOTOS_PLATAFORMA)
    return cached if isinstance(cached, dict) else {}


def foto_plataforma_proxy(request, numcad: int):
    colab = (
        Colaborador.objects.filter(numemp=1, tipcol__in=[1, 2], numcad=numcad)
        .only("numemp", "tipcol", "numcad", "foto_plataforma", "foto_plataforma_expira_em")
        .first()
    )
    if not colab:
        return HttpResponse(status=204)

    agora = datetime.now(dt_timezone.utc)
    url_foto = (colab.foto_plataforma or "").strip()
    exp_ok = bool(colab.foto_plataforma_expira_em and colab.foto_plataforma_expira_em > agora)
    if not url_foto or not exp_ok:
        return HttpResponse(status=204)

    cache_key = f"organograma_img_proxy_{colab.numemp}_{colab.tipcol}_{colab.numcad}"
    cached = cache.get(cache_key)
    if cached:
        mime, content = cached
        response = HttpResponse(content, content_type=mime)
        response["Cache-Control"] = "public, max-age=900"
        return response

    try:
        resp = requests.get(url_foto, timeout=10)
        resp.raise_for_status()
    except Exception:
        return HttpResponse(status=204)

    content = resp.content
    if not content:
        return HttpResponse(status=204)

    mime = _detectar_mime(content)
    cache.set(cache_key, (mime, content), 60 * 15)

    response = HttpResponse(content, content_type=mime)
    response["Cache-Control"] = "public, max-age=900"
    return response


def _iniciais_nome(nome: str) -> str:
    partes = [p for p in (nome or "").strip().split() if p]
    if not partes:
        return "?"
    if len(partes) == 1:
        return partes[0][:2].upper()
    return (partes[0][0] + partes[-1][0]).upper()


def inicio(request):
    postos = list(
        Posto.objects.filter(codthp=1, estpos=3, revhie=1).order_by("pospos")
    )

    colaboradores = list(
        Colaborador.objects.filter(numemp=1, tipcol__in=[1, 2])
        .select_related("posto")
        .order_by("nome")
    )

    agora = datetime.now(dt_timezone.utc)
    mapa_runtime = _buscar_mapa_fotos_plataforma()

    total_fotos_banco = 0
    total_fotos_plataforma = 0

    for colaborador in colaboradores:
        foto_banco = (colaborador.foto_banco_url or "").strip()
        foto_plat_db = (colaborador.foto_plataforma or "").strip()
        exp_ok = bool(
            colaborador.foto_plataforma_expira_em
            and colaborador.foto_plataforma_expira_em > agora
        )

        if foto_banco:
            colaborador.foto_render_url = foto_banco
            colaborador.foto_origem_efetiva = "banco"
            total_fotos_banco += 1
        elif foto_plat_db and exp_ok:
            colaborador.foto_render_url = f"/foto-plataforma/{colaborador.numcad}/"
            colaborador.foto_origem_efetiva = "plataforma"
            total_fotos_plataforma += 1
        else:
            item = mapa_runtime.get(str(colaborador.codusu or "").strip())
            if item and item.get("url"):
                colaborador.foto_render_url = f"/foto-plataforma/{colaborador.numcad}/"
                colaborador.foto_origem_efetiva = "plataforma"
                total_fotos_plataforma += 1
            else:
                colaborador.foto_render_url = ""
                colaborador.foto_origem_efetiva = "nenhuma"

        colaborador.iniciais = _iniciais_nome(colaborador.nome)

    nos = {
        posto.id: {
            "posto": posto,
            "filhos": [],
            "colaboradores": [],
            "search_text": "",
        }
        for posto in postos
    }

    for colaborador in colaboradores:
        if colaborador.posto_id in nos:
            nos[colaborador.posto_id]["colaboradores"].append(colaborador)

    raizes = []
    for posto in postos:
        no = nos[posto.id]
        if posto.superior_id and posto.superior_id in nos:
            nos[posto.superior_id]["filhos"].append(no)
        else:
            raizes.append(no)

    def eh_diretor_geral(posto):
        desc = (posto.descricao or "").lower()
        return "diretor" in desc and "geral" in desc

    no_diretor_geral = next(
        (no for no in nos.values() if eh_diretor_geral(no["posto"])),
        None,
    )
    if no_diretor_geral:
        if no_diretor_geral in raizes:
            raizes.remove(no_diretor_geral)
        for outro_no in nos.values():
            if no_diretor_geral in outro_no["filhos"]:
                outro_no["filhos"].remove(no_diretor_geral)
        raizes.insert(0, no_diretor_geral)

    def ordenar(no):
        no["filhos"].sort(key=lambda filho: filho["posto"].pospos)
        for filho in no["filhos"]:
            ordenar(filho)

    for raiz in raizes:
        ordenar(raiz)

    # Apenas dados diretos do nó (evita repetir subárvore inteira e inflar HTML)
    for no in nos.values():
        partes = [
            no["posto"].pospos,
            no["posto"].postra,
            no["posto"].descricao,
            getattr(no["posto"], "descricao_completa", ""),
        ]
        for c in no["colaboradores"]:
            partes.extend([c.nome, str(c.numcad)])
        no["search_text"] = " ".join(str(p) for p in partes if p).lower()

    contexto = {
        "raizes": raizes,
        "total_postos": len(postos),
        "total_colaboradores": len(colaboradores),
        "total_fotos": total_fotos_banco + total_fotos_plataforma,
        "total_fotos_banco": total_fotos_banco,
        "total_fotos_plataforma": total_fotos_plataforma,
    }
    return render(request, "organograma/inicio.html", contexto)