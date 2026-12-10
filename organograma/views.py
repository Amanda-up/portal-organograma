from django.shortcuts import render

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
        ).order_by("nome")
    )

    # Cria um nó para cada posto, já no formato usado pela tela.
    nos = {}

    for posto in postos:
        nos[posto.id] = {
            "id": posto.id,
            "nome": posto.descricao or posto.postra,
            "detalhe": posto.descricao_completa,
            "codigo": posto.postra,
            "nivel": posto.idepos,
            "superior": None,
            "filhos": [],
            "pessoas": [],
        }

    # Associa os colaboradores (já ordenados por nome) aos respectivos postos.
    for colaborador in colaboradores:
        if colaborador.posto_id in nos:
            nos[colaborador.posto_id]["pessoas"].append({
                "nome": colaborador.nome,
                "matricula": colaborador.numcad,
                "vinculo": colaborador.tipo_vinculo,
                "foto": colaborador.foto_url,
            })

    # Monta os relacionamentos entre os postos. Como a lista vem ordenada
    # por pospos, os filhos de cada posto também ficam nessa ordem.
    raizes = []

    for posto in postos:
        if posto.superior_id and posto.superior_id in nos:
            nos[posto.id]["superior"] = posto.superior_id
            nos[posto.superior_id]["filhos"].append(posto.id)
        else:
            raizes.append(posto.id)

    contexto = {
        "arvore": {"raizes": raizes, "postos": nos},
        "total_postos": len(postos),
        "total_colaboradores": len(colaboradores),
        "total_fotos": sum(1 for c in colaboradores if c.foto),
    }

    return render(request, "organograma/inicio.html", contexto)
