import os

import pyodbc
from dotenv import load_dotenv

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from organograma.models import Colaborador, Posto


class Command(BaseCommand):
    help = "Sincroniza postos e colaboradores do Senior HCM com o organograma."

    def add_arguments(self, parser):
        parser.add_argument(
            "--apply",
            action="store_true",
            help="Grava as alterações no PostgreSQL. Sem esta opção, apenas simula.",
        )

    def obter_conexao_senior(self):
        load_dotenv("/opt/portal-organograma/.env")

        variaveis = [
            "DB_DRIVER",
            "DB_HOST",
            "DB_NAME",
            "DB_USER",
            "DB_PASSWORD",
        ]

        ausentes = [v for v in variaveis if not os.getenv(v)]
        if ausentes:
            raise CommandError(
                "Variáveis ausentes no .env: " + ", ".join(ausentes)
            )

        servidor = os.getenv("DB_HOST")
        porta = os.getenv("DB_PORT", "1433")

        conexao = ";".join([
            "DRIVER={" + os.getenv("DB_DRIVER") + "}",
            "SERVER=" + servidor + "," + porta,
            "DATABASE=" + os.getenv("DB_NAME"),
            "UID=" + os.getenv("DB_USER"),
            "PWD={" + os.getenv("DB_PASSWORD") + "}",
            "Encrypt=" + os.getenv("DB_ENCRYPT", "yes"),
            "TrustServerCertificate=" + os.getenv("DB_TRUST_CERT", "no"),
        ])

        try:
            return pyodbc.connect(conexao)
        except Exception as exc:
            raise CommandError(
                f"Não foi possível conectar ao Senior: {exc}"
            )

    def buscar_dados_senior(self):
        sql_postos = """
            SELECT
                H.CODTHP,
                H.ESTPOS,
                H.REVHIE,
                H.POSTRA,
                H.POSPOS,
                H.IDEPOS,
                P.DESRED,
                P.DESPOS
            FROM R017HIE H
            LEFT JOIN R017POS P
                ON P.ESTPOS = H.ESTPOS
                AND P.POSTRA = H.POSTRA
            WHERE H.CODTHP = 1
              AND H.ESTPOS = 3
              AND H.REVHIE = 1
            ORDER BY H.POSPOS
        """

        sql_colaboradores = """
            SELECT
                NUMEMP,
                TIPCOL,
                NUMCAD,
                NOMFUN,
                SITAFA,
                POSTRA
            FROM R034FUN
            WHERE NUMEMP = 1
              AND TIPCOL IN (1, 2)
        """

        with self.obter_conexao_senior() as conexao:
            cursor = conexao.cursor()

            cursor.execute(sql_postos)
            postos = cursor.fetchall()

            cursor.execute(sql_colaboradores)
            colaboradores = cursor.fetchall()

        return postos, colaboradores

    def validar_hierarquia(self, postos):
        por_postra = {}
        por_pospos = {}

        for p in postos:
            postra = p.POSTRA.strip() if p.POSTRA else ""
            pospos = p.POSPOS.strip() if p.POSPOS else ""

            if not postra or not pospos:
                raise CommandError(
                    "Hierarquia contém posto ou posição sem código."
                )

            if postra in por_postra:
                raise CommandError(
                    f"POSTRA duplicado na hierarquia: {postra}"
                )

            if pospos in por_pospos:
                raise CommandError(
                    f"POSPOS duplicado na hierarquia: {pospos}"
                )

            if p.DESRED is None:
                raise CommandError(
                    f"Posto {postra} não encontrado na R017POS."
                )

            por_postra[postra] = p
            por_pospos[pospos] = p

        for pospos, p in por_pospos.items():
            if len(pospos) > 2:
                superior = pospos[:-2]

                if superior not in por_pospos:
                    raise CommandError(
                        f"Superior não encontrado para a posição {pospos}: "
                        f"{superior}"
                    )

        return por_postra, por_pospos

    def handle(self, *args, **options):
        aplicar = options["apply"]

        self.stdout.write("")
        self.stdout.write(
            self.style.WARNING(
                "MODO DE EXECUÇÃO: " +
                ("APLICAÇÃO" if aplicar else "SIMULAÇÃO")
            )
        )

        self.stdout.write("Consultando dados do Senior...")

        dados_postos, dados_colaboradores = self.buscar_dados_senior()

        por_postra, por_pospos = self.validar_hierarquia(dados_postos)

        self.stdout.write(
            f"Postos encontrados no Senior: {len(dados_postos)}"
        )

        colaboradores_senior = {}

        for c in dados_colaboradores:
            chave = (c.NUMEMP, c.TIPCOL, c.NUMCAD)

            colaboradores_senior[chave] = {
                "nome": (c.NOMFUN or "").strip(),
                "situacao": c.SITAFA,
                "postra": (c.POSTRA or "").strip(),
            }

        elegiveis = {
            chave: dados
            for chave, dados in colaboradores_senior.items()
            if dados["situacao"] != 7
            and dados["postra"] in por_postra
        }

        self.stdout.write(
            f"Colaboradores consultados no Senior: "
            f"{len(colaboradores_senior)}"
        )
        self.stdout.write(
            f"Colaboradores elegíveis para o organograma: {len(elegiveis)}"
        )

        postos_atuais = {
            (p.codthp, p.estpos, p.revhie, p.postra): p
            for p in Posto.objects.all()
        }

        colaboradores_atuais = {
            (c.numemp, c.tipcol, c.numcad): c
            for c in Colaborador.objects.filter(
                numemp=1,
                tipcol__in=[1, 2],
            ).select_related("posto")
        }

        novos_postos = 0
        postos_alterados = 0
        novos_colaboradores = 0
        colaboradores_alterados = 0
        colaboradores_desvinculados = 0

        # Verifica postos sem gravar alterações.
        for p in dados_postos:
            chave = (p.CODTHP, p.ESTPOS, p.REVHIE, p.POSTRA.strip())
            atual = postos_atuais.get(chave)

            superior_pospos = (
                p.POSPOS.strip()[:-2]
                if len(p.POSPOS.strip()) > 2
                else None
            )

            superior = (
                por_pospos[superior_pospos].POSTRA.strip()
                if superior_pospos
                else None
            )

            if atual is None:
                novos_postos += 1
            else:
                superior_atual = (
                    atual.superior.postra if atual.superior_id else None
                )

                mudou = (
                    atual.pospos != p.POSPOS.strip()
                    or atual.idepos != p.IDEPOS
                    or atual.descricao != (p.DESRED or "").strip()
                    or atual.descricao_completa != (p.DESPOS or "").strip()
                    or superior_atual != superior
                )

                if mudou:
                    postos_alterados += 1

        # Verifica colaboradores elegíveis.
        for chave, dados in elegiveis.items():
            atual = colaboradores_atuais.get(chave)

            if atual is None:
                novos_colaboradores += 1
                continue

            posto_atual = atual.posto.postra if atual.posto_id else None

            if (
                atual.nome != dados["nome"]
                or atual.situacao != dados["situacao"]
                or posto_atual != dados["postra"]
            ):
                colaboradores_alterados += 1

        # Verifica colaboradores que precisam ser desvinculados.
        for chave, atual in colaboradores_atuais.items():
            if chave in elegiveis:
                continue

            dados_senior = colaboradores_senior.get(chave)

            precisa_desvincular = atual.posto_id is not None

            precisa_atualizar = (
                dados_senior is not None
                and (
                    atual.nome != dados_senior["nome"]
                    or atual.situacao != dados_senior["situacao"]
                )
            )

            if precisa_desvincular or precisa_atualizar:
                colaboradores_desvinculados += int(precisa_desvincular)
                colaboradores_alterados += int(
                    not precisa_desvincular and precisa_atualizar
                )

        self.stdout.write("")
        self.stdout.write(self.style.SUCCESS("RESUMO DA SINCRONIZAÇÃO"))
        self.stdout.write(f"Postos novos: {novos_postos}")
        self.stdout.write(f"Postos com alterações: {postos_alterados}")
        self.stdout.write(
            f"Colaboradores novos: {novos_colaboradores}"
        )
        self.stdout.write(
            f"Colaboradores com alterações: {colaboradores_alterados}"
        )
        self.stdout.write(
            f"Colaboradores a desvincular: {colaboradores_desvinculados}"
        )

        if not aplicar:
            self.stdout.write("")
            self.stdout.write(
                self.style.WARNING(
                    "SIMULAÇÃO concluída. Nenhuma alteração foi gravada."
                )
            )
            self.stdout.write(
                "Para aplicar, execute novamente com --apply."
            )
            return

        self.stdout.write("")
        self.stdout.write("Gravando alterações no PostgreSQL...")

        with transaction.atomic():
            postos_por_postra = {}
            
            # Libera temporariamente os códigos POSPOS existentes.
            # Isso evita conflitos na restrição de unicidade durante
            # a reorganização simultânea de várias posições.

            postos_existentes = list(
                Posto.objects.filter(
                    codthp=1,
                    estpos=3,
                    revhie=1,
                )
            )

            posicoes_atuais = set(
                Posto.objects.values_list("pospos", flat=True)
            )

            posicoes_finais = {
                p.POSPOS.strip()
                for p in dados_postos
            }

            temporarias = []

            for posto_existente in postos_existentes:
                temporaria = f"__SYNC_TMP_{posto_existente.pk}__"

                if temporaria in posicoes_atuais or temporaria in posicoes_finais:
                    raise CommandError(
                        f"Conflito ao gerar posição temporária: {temporaria}"
                    )

                temporarias.append((posto_existente.pk, temporaria))

            for posto_id, temporaria in temporarias:
                Posto.objects.filter(pk=posto_id).update(
                    pospos=temporaria
                )
            # Insere ou atualiza os postos.
            for p in dados_postos:
                chave = (p.CODTHP, p.ESTPOS, p.REVHIE, p.POSTRA.strip())

                posto, _ = Posto.objects.update_or_create(
                    codthp=p.CODTHP,
                    estpos=p.ESTPOS,
                    revhie=p.REVHIE,
                    postra=p.POSTRA.strip(),
                    defaults={
                        "pospos": p.POSPOS.strip(),
                        "idepos": p.IDEPOS,
                        "descricao": (p.DESRED or "").strip(),
                        "descricao_completa": (p.DESPOS or "").strip(),
                    },
                )

                postos_por_postra[posto.postra] = posto

            # Atualiza os vínculos hierárquicos.
            for p in dados_postos:
                posto = postos_por_postra[p.POSTRA.strip()]

                superior_pospos = (
                    p.POSPOS.strip()[:-2]
                    if len(p.POSPOS.strip()) > 2
                    else None
                )

                superior = None

                if superior_pospos:
                    superior_postra = (
                        por_pospos[superior_pospos].POSTRA.strip()
                    )
                    superior = postos_por_postra[superior_postra]

                if posto.superior_id != (
                    superior.id if superior else None
                ):
                    posto.superior = superior
                    posto.save(update_fields=["superior", "atualizado_em"])

            # Insere ou atualiza colaboradores elegíveis.
            for chave, dados in elegiveis.items():
                posto = postos_por_postra[dados["postra"]]

                colaborador, criado = Colaborador.objects.get_or_create(
                    numemp=chave[0],
                    tipcol=chave[1],
                    numcad=chave[2],
                    defaults={
                        "nome": dados["nome"],
                        "situacao": dados["situacao"],
                        "posto": posto,
                    },
                )

                if not criado:
                    mudou = (
                        colaborador.nome != dados["nome"]
                        or colaborador.situacao != dados["situacao"]
                        or colaborador.posto_id != posto.id
                    )

                    if mudou:
                        colaborador.nome = dados["nome"]
                        colaborador.situacao = dados["situacao"]
                        colaborador.posto = posto
                        colaborador.save(
                            update_fields=[
                                "nome",
                                "situacao",
                                "posto",
                                "sincronizado_em",
                            ]
                        )

            # Desvincula colaboradores não elegíveis.
            for chave, colaborador in colaboradores_atuais.items():
                if chave in elegiveis:
                    continue

                dados_senior = colaboradores_senior.get(chave)
                mudou = False

                if colaborador.posto_id is not None:
                    colaborador.posto = None
                    mudou = True

                if dados_senior is not None:
                    if colaborador.nome != dados_senior["nome"]:
                        colaborador.nome = dados_senior["nome"]
                        mudou = True

                    if colaborador.situacao != dados_senior["situacao"]:
                        colaborador.situacao = dados_senior["situacao"]
                        mudou = True

                if mudou:
                    colaborador.save(
                        update_fields=[
                            "nome",
                            "situacao",
                            "posto",
                            "sincronizado_em",
                        ]
                    )

        self.stdout.write("")
        self.stdout.write(
            self.style.SUCCESS(
                "Sincronização aplicada com sucesso!"
            )
        )