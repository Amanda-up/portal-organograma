from django.shortcuts import render
from django.db.models import Prefetch

from .models import Posto, Colaborador


def inicio(request):
    postos = list(
        Posto.objects.filter(
            codthp=1,
            estpos=3,
            revhie=1
        ).order_by("pospos")
    )

    colaboradores = list(
        Colaborador.objects.filter(
            numemp=1,
            tipcol__in=[1, 2]
        ).select_related("posto").order_by("nome")
    )

    # Cria um nó para cada posto.
    nos = {}

    for posto in postos:
        nos[posto.id] = {
            "posto": posto,
            "filhos": [],
            "colaboradores": [],
            "search_text": "",
        }

    # Associa os colaboradores aos respectivos postos.
    for colaborador in colaboradores:
        if colaborador.posto_id in nos:
            nos[colaborador.posto_id]["colaboradores"].append(
                colaborador
            )

    # Monta os relacionamentos entre os postos.
    raizes = []

    for posto in postos:
        no = nos[posto.id]

        if posto.superior_id and posto.superior_id in nos:
            nos[posto.superior_id]["filhos"].append(no)
        else:
            raizes.append(no)

    # Ordena os colaboradores e os postos filhos.
    def ordenar(no):
        no["filhos"].sort(
            key=lambda filho: filho["posto"].pospos
        )

        for filho in no["filhos"]:
            ordenar(filho)

    for raiz in raizes:
        ordenar(raiz)

    # Texto agregado para permitir pesquisa na árvore inteira.
    def preparar_busca(no):
        partes = [
            no["posto"].pospos,
            no["posto"].postra,
            no["posto"].descricao,
            no["posto"].descricao_completa,
        ]

        for colaborador in no["colaboradores"]:
            partes.extend([
                colaborador.nome,
                str(colaborador.numcad),
                colaborador.tipo_vinculo,
            ])

        for filho in no["filhos"]:
            partes.append(preparar_busca(filho))

        no["search_text"] = " ".join(
            str(parte) for parte in partes if parte
        ).lower()

        return no["search_text"]

    for raiz in raizes:
        preparar_busca(raiz)

    contexto = {
        "raizes": raizes,
        "total_postos": len(postos),
        "total_colaboradores": len(colaboradores),
        "total_fotos": sum(1 for c in colaboradores if c.foto),
    }

    return render(request, "organograma/inicio.html", contexto)
