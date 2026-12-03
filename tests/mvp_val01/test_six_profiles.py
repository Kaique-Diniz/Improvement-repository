"""Seis perfis A/B reais do serviço, com fixtures de documentos fictícios INT-02."""
from datetime import timedelta
from decimal import Decimal
from io import BytesIO
import json

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook

from conversor.domain.template import COLUNAS
from conversor.web import ephemeral as ep
from tests.int02.fixtures import PERFIS, CPF, NOME, caso, homologar
from tests.web.test_classic_local import boot, ORIGIN, ADDRESS
from tests.web.test_ephemeral import Clock


@pytest.mark.parametrize('perfil', PERFIS)
@pytest.mark.parametrize('modo', ['A', 'B'])
def test_seis_perfis_AB_painel_valores_endereco_e_descarte(tmp_path, monkeypatch, perfil, modo):
    c = caso(perfil); homologar(monkeypatch, [c])
    app = ep.criar_app_efemero(area_temporaria=tmp_path, relogio=Clock())
    with TestClient(app, base_url=ORIGIN) as client:
        boot(client)
        identified = client.post('/api/identificar', files={'inadimplencia': ('ficticio.' + c.ext, c.financeiro)})
        assert identified.status_code == 200 and identified.json()['perfil'] == perfil
        ctx = identified.json()['contexto']
        assert client.put('/api/contextos/' + ctx + '/configuracao', json={
            'revisao_esperada': 0, 'endereco': ADDRESS, 'mapeamentos': []}).status_code == 200
        r = client.post('/api/conversoes', data={'data_ref': str(c.ref), 'modo': modo,
                'condominio': perfil, 'contexto': ctx}, files={
                'inadimplencia': ('ficticio.' + c.ext, c.financeiro),
                'cadastro': ('ficticio.' + c.ext_cad, c.cadastro)})
        assert r.status_code == 200; body = r.json(); v = body['validacao_conversao']
        assert body['perfil'] == perfil and body['data_ref'] == str(c.ref) and body['modo'] == modo
        assert v['estado'] == 'conforme' and v['excel_diagnostico_disponivel']
        assert v['indicadores'] == {'boletos_analisados': 3, 'boletos_elegiveis': 1,
            'boletos_em_revisao': 0, 'linhas_divida': 1, 'linhas_cadastrais': int(modo == 'B'),
            'linhas_lidas_xlsx': 1 + int(modo == 'B')}
        assert CPF not in json.dumps(v) and NOME not in json.dumps(v)
        url = '/api/conversoes/' + body['id']
        assert client.get(url + '/validacao').json() == v
        assert client.get(url + '/operacional.xlsx').status_code == 409
        assert not body['autoriza_cobranca'] and not body['permite_exportacao_operacional']
        data = client.get(url + '/excel'); assert data.status_code == 200
        book = load_workbook(BytesIO(data.content)); rows = list(book['Dados'].values); book.close()
        assert rows[0] == COLUNAS and len(rows) == 2 + int(modo == 'B')
        assert all(len(row) == 30 for row in rows)
        financial = [row for row in rows[1:] if row[29] is not None]
        assert len(financial) == 1 and Decimal(str(financial[0][29])) == Decimal(c.valor)
        assert financial[0][28].date() == c.ref - timedelta(days=c.prazo + 1)
        assert financial[0][2] == CPF and financial[0][3] == NOME
        assert all(row[3] == NOME for row in rows[1:])
        if modo == 'B':
            # A linha antecipada AUTO GESTÃO preserva a retenção documental
            # própria do contrato B; não promover CPF de dívida à linha extra.
            assert rows[-1][2] == (None if perfil in ('passaredo', 'forest_hill') else CPF)
        for row in rows[1:]:
            assert tuple(row[i] for i in (4, 5, 7, 8, 9, 10)) == tuple(ADDRESS[n] for n in ('logradouro', 'numero', 'cep', 'bairro', 'cidade', 'uf'))
        if modo == 'B': assert all(value is None for value in rows[-1][24:30])
        assert client.get(url + '/validacao').status_code == 404 and not app.state.ciclo.results
        assert not list(app.state.ciclo.root.iterdir())
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize('perfil', PERFIS)
@pytest.mark.parametrize('modo', ['A', 'B'])
def test_retencao_cadastral_nao_exclui_financeiro_e_estado_reflete_motor(tmp_path, monkeypatch, perfil, modo):
    c = caso(perfil, nome_cad='Outra Pessoa Integralmente Ficticia'); homologar(monkeypatch, [c])
    app = ep.criar_app_efemero(area_temporaria=tmp_path, relogio=Clock())
    with TestClient(app, base_url=ORIGIN) as client:
        boot(client)
        r = client.post('/api/conversoes', data={'data_ref': str(c.ref), 'modo': modo, 'condominio': perfil},
            files={'inadimplencia': ('ficticio.' + c.ext, c.financeiro), 'cadastro': ('ficticio.' + c.ext_cad, c.cadastro)})
        assert r.status_code == 200; body = r.json(); v = body['validacao_conversao']
        assert body['cadastro_' + perfil]['associacoes_retidas'] >= 1
        assert v['indicadores']['linhas_divida'] == body['resumo']['dividas_efetivamente_geradas'] == 1
        assert v['estado'] in ('conforme', 'conforme_com_ressalvas')
        # A conferência existente observa a planilha planejada; não inventamos
        # avisos do motor para cobrir toda a revisão cadastral (documentada à parte).
        assert not v['erros_criticos'] and v['excel_diagnostico_disponivel']
        url = '/api/conversoes/' + body['id']
        out = client.get(url + '/excel'); assert out.status_code == 200
        book = load_workbook(BytesIO(out.content)); rows = list(book['Dados'].values); book.close()
        financial = [row for row in rows[1:] if row[29] is not None]
        assert len(financial) == 1 and Decimal(str(financial[0][29])) == Decimal(c.valor)
        assert all(not row[2] and not any(row[11:24]) for row in rows[1:])
        assert not body['autoriza_cobranca'] and not body['permite_exportacao_operacional']


@pytest.mark.parametrize('perfil', PERFIS)
def test_resultado_validacao_seis_expira(tmp_path, monkeypatch, perfil):
    c = caso(perfil); homologar(monkeypatch, [c])
    app = ep.criar_app_efemero(area_temporaria=tmp_path, relogio=Clock())
    with TestClient(app, base_url=ORIGIN) as client:
        boot(client)
        r = client.post('/api/conversoes', data={'data_ref': str(c.ref), 'modo': 'B', 'condominio': perfil},
            files={'inadimplencia': ('ficticio.' + c.ext, c.financeiro), 'cadastro': ('ficticio.' + c.ext_cad, c.cadastro)})
        assert r.status_code == 200; id_ = r.json()['id']
        app.state.ciclo.relogio.now += ep.RETENCAO + 1
        assert client.get('/api/conversoes/' + id_ + '/validacao').status_code == 404
        assert not app.state.ciclo.results


def test_itajuba_sem_proveniencia_nao_obtem_validacao_nem_arquivo(tmp_path):
    c = caso('itajuba')
    app = ep.criar_app_efemero(area_temporaria=tmp_path)
    with TestClient(app, base_url=ORIGIN) as client:
        boot(client)
        r = client.post('/api/conversoes', data={'data_ref': str(c.ref), 'modo': 'A', 'condominio': 'itajuba'},
            files={'inadimplencia': ('ficticio.pdf', c.financeiro), 'cadastro': ('ficticio.xlsx', c.cadastro)})
        assert r.status_code == 422 and r.json()['detail'] == 'ITAJUBA_CADASTRO_IDENTIDADE_NAO_COMPROVADA'
        assert not app.state.ciclo.results and not list(app.state.ciclo.root.iterdir())
