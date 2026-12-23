from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

from django.test import SimpleTestCase, override_settings

from .views import _iniciais_nome, _url_foto_local


class IniciaisNomeTests(SimpleTestCase):
    def test_nome_completo(self):
        self.assertEqual(_iniciais_nome("Amanda Rafaela de Oliveira"), "AO")

    def test_nome_vazio(self):
        self.assertEqual(_iniciais_nome(""), "?")


class FotoLocalTests(SimpleTestCase):
    def test_localiza_foto_por_identificador_senior(self):
        with TemporaryDirectory() as diretorio:
            raiz = Path(diretorio)
            pasta = raiz / "fotos"
            pasta.mkdir()
            (pasta / "1_1_280.jpg").write_bytes(b"imagem-de-teste")
            colaborador = SimpleNamespace(foto="", numemp=1, tipcol=1, numcad=280)
            with override_settings(MEDIA_ROOT=raiz, MEDIA_URL="/media/"):
                self.assertEqual(_url_foto_local(colaborador), "/media/fotos/1_1_280.jpg")

    def test_nao_retorna_foto_inexistente(self):
        with TemporaryDirectory() as diretorio:
            colaborador = SimpleNamespace(foto="", numemp=1, tipcol=1, numcad=999)
            with override_settings(MEDIA_ROOT=Path(diretorio), MEDIA_URL="/media/"):
                self.assertEqual(_url_foto_local(colaborador), "")

    def test_bloqueia_caminho_fora_da_pasta_media(self):
        with TemporaryDirectory() as diretorio:
            colaborador = SimpleNamespace(foto="../../segredo.txt", numemp=1, tipcol=1, numcad=999)
            with override_settings(MEDIA_ROOT=Path(diretorio), MEDIA_URL="/media/"):
                self.assertEqual(_url_foto_local(colaborador), "")
