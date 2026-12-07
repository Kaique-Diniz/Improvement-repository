"""Regressão sintética: metadados ZIP não podem invalidar a própria fixture."""
from copy import copy
from dataclasses import replace
from hashlib import sha256
from io import BytesIO
from zipfile import ZipFile

import pytest

from tests.mvp_cpf import test_revisao as revisao


def _com_timestamp_zip(conteudo, segundo):
    destino = BytesIO()
    with ZipFile(BytesIO(conteudo)) as origem, ZipFile(destino, 'w') as saida:
        for entrada in origem.infolist():
            info = copy(entrada)
            info.date_time = (2000, 1, 1, 0, 0, segundo)
            saida.writestr(info, origem.read(entrada.filename))
    return destino.getvalue()


@pytest.mark.parametrize('segundos', [(0, 2), (2, 0)], ids=['timestamp-crescente', 'timestamp-decrescente'])
def test_mesmo_perfil_independe_do_timestamp_de_geracao(tmp_path, monkeypatch, segundos):
    base = revisao.caso('itajuba')
    fontes = [replace(base, cadastro=_com_timestamp_zip(base.cadastro, segundo)) for segundo in segundos]
    assert fontes[0].cadastro != fontes[1].cadastro
    assert sha256(fontes[0].cadastro).digest() != sha256(fontes[1].cadastro).digest()
    with ZipFile(BytesIO(fontes[0].cadastro)) as primeiro, ZipFile(BytesIO(fontes[1].cadastro)) as segundo:
        assert primeiro.namelist() == segundo.namelist()
        assert all(primeiro.read(nome) == segundo.read(nome) for nome in primeiro.namelist())
        assert all(a.date_time != b.date_time for a, b in zip(primeiro.infolist(), segundo.infolist()))

    chamadas = []

    def gerar(perfil):
        assert perfil == 'itajuba'
        fonte = fontes[len(chamadas)]
        chamadas.append(fonte)
        return fonte

    # Cada chamada independente forneceria outro hash para o MESMO conteúdo
    # lógico. Executamos o teste real, com homologar/reconhecer inalterados.
    monkeypatch.setattr(revisao, 'caso', gerar)
    revisao.test_perfil_cadastral_nao_se_transfere_por_unidade(
        tmp_path, monkeypatch, financeiro='itajuba', cadastral='itajuba')
    assert len(chamadas) == 1
