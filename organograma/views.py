from pathlib import Path

from django.conf import settings
from django.shortcuts import render

from .models import Colaborador, Posto


EXTENSOES_FOTO = (".jpg", ".jpeg", ".png", ".webp")


def _iniciais_nome(nome: str) -> str:
    partes = [parte for parte in (nome or "").strip().split() if parte]
    if not partes:
        return "?"
    if len(partes) == 1:
        return partes[0][:2].upper()
    return (partes[0][0] + partes[-1][0]).upper()


def _url_foto_local(colaborador: Colaborador) -> str:
    """Resolve fotografias locais e bloqueia caminhos que escapem de MEDIA_ROOT."""
    media_root = Path(settings.MEDIA_ROOT).resolve()
    valor = (colaborador.foto or "").strip()
    if valor.startswith(("http://", "https://")):
        return ""

    candidatos = []
    if valor:
        relativo = valor.replace("\\", "/")
        media_url = settings.MEDIA_URL.rstrip("/")
        if relativo.startswith(media_url + "/"):
            relativo = relativo[len(media_url) + 1 :]
        elif relativo.startswith("/media/"):
            relativo = relativo[len("/media/") :]
        candidatos.append(media_root / relativo.lstrip("/"))

    identificador = f"{colaborador.numemp}_{colaborador.tipcol}_{colaborador.numcad}"
    candidatos.extend(media_root / "fotos" / f"{identificador}{ext}" for ext in EXTENSOES_FOTO)

    for candidato in candidatos:
        caminho = candidato.resolve()
        try:
            caminho.relative_to(media_root)
        except ValueError:
            continue
        if caminho.is_file():
            relativo = caminho.relative_to(media_root).as_posix()
            return f"{settings.MEDIA_URL.rstrip('/')}/{relativo}"
    return ""


def inicio(request):
    postos = list(Posto.objects.filter(codthp=1, estpos=3, revhie=1).order_by("pospos"))
    colaboradores = list(
        Colaborador.objects.filter(
            numemp=1,
            tipcol__in=[1, 2],
            posto__codthp=1,
            posto__estpos=3,
            posto__revhie=1,
        )
        .exclude(situacao=7)
        .select_related("posto")
        .order_by("nome")
    )

    total_fotos = 0
    for colaborador in colaboradores:
        colaborador.foto_render_url = _url_foto_local(colaborador)
        colaborador.iniciais = _iniciais_nome(colaborador.nome)
        total_fotos += bool(colaborador.foto_render_url)

    nos = {
        posto.id: {"posto": posto, "filhos": [], "colaboradores": [], "search_text": ""}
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
        descricao = (posto.descricao or "").lower()
        return "diretor" in descricao and "geral" in descricao

    no_diretor_geral = next((no for no in nos.values() if eh_diretor_geral(no["posto"])), None)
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

    for no in nos.values():
        partes = [no["posto"].pospos, no["posto"].postra, no["posto"].descricao, no["posto"].descricao_completa]
        for colaborador in no["colaboradores"]:
            partes.extend([colaborador.nome, str(colaborador.numcad)])
        no["search_text"] = " ".join(str(parte) for parte in partes if parte).lower()

    contexto = {
        "raizes": raizes,
        "total_postos": len(postos),
        "total_colaboradores": len(colaboradores),
        "total_fotos": total_fotos,
    }
    return render(request, "organograma/inicio.html", contexto)
