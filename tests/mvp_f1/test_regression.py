"""MVP-F1: fontes e endereços integralmente sintéticos, sem porta de rede."""
from datetime import date, timedelta
from io import BytesIO
import asyncio
import json

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook

from conversor.domain.template import COLUNAS
from conversor.web import ephemeral as ep
from conversor.web.service import reconhecer
from conversor.readers.text_support import ErroLeitura
from tests.int02.fixtures import PERFIS, caso, homologar
from tests.int02.test_integracao import executar, ler_saida
from tests.web.test_classic_local import boot, ORIGIN, ADDRESS, identify


def app(tmp, store=None):
    kwargs = {'area_temporaria': tmp}
    if store is not None:
        kwargs['area_enderecos'] = store
        kwargs['area_temporaria'] = tmp/'temporarios'
        kwargs['area_temporaria'].mkdir(exist_ok=True)
    return ep.criar_app_efemero(**kwargs)


def config(client, raw, perfil='passaredo'):
    r = identify(client, raw, perfil)
    assert r.status_code == 200, r.text
    return '/api/contextos/' + r.json()['contexto'] + '/configuracao', r.json()


def save(client, url, current, address):
    return client.put(url, json={'revisao_esperada': current['revisao'],
        'endereco': address, 'mapeamentos': []})


def convert(client, c, modo='A'):
    r = client.post('/api/conversoes', data={'data_ref': str(c.ref), 'modo': modo,
        'condominio': c.perfil}, files={'inadimplencia': ('IGNORAR-NOME', c.financeiro),
        'cadastro': ('OUTRO-NOME', c.cadastro)})
    assert r.status_code == 200, r.text
    return r.json()


def rows(raw):
    w = load_workbook(BytesIO(raw))
    try:
        return list(w['Dados'].values)
    finally:
        w.close()


def test_endereco_recuperado_apos_reinicio_e_corrigido(tmp_path):
    store = tmp_path/'configuracao'
    raw = caso('passaredo').financeiro
    with TestClient(app(tmp_path, store), base_url=ORIGIN) as c:
        boot(c); url, data = config(c, raw)
        assert save(c, url, data, ADDRESS).status_code == 200
    with TestClient(app(tmp_path, store), base_url=ORIGIN) as c:
        boot(c); url, data = config(c, raw)
        assert data['endereco'] == ADDRESS and data['endereco_persistente']
        changed = ADDRESS | {'numero': '900'}
        assert save(c, url, data, changed).status_code == 200
        assert c.get(url).json()['endereco'] == changed
        assert save(c, url, data, ADDRESS).status_code == 409
    content = (store/'enderecos_condominios.json').read_text(encoding='utf-8')
    assert 'boletos' not in content and 'arquivo' not in content and 'documento' not in content
    assert set(p.name for p in store.iterdir()) <= {'enderecos_condominios.json', '.enderecos_condominios.lock'}


@pytest.mark.parametrize('ordem', [('passaredo', 'forest_hill'), ('forest_hill', 'passaredo')])
def test_mesma_administradora_ordens_identidades_enderecos_isolados(tmp_path, monkeypatch, ordem):
    cases = [caso(p) for p in ordem]; homologar(monkeypatch, cases)
    with TestClient(app(tmp_path, tmp_path/'configuracao'), base_url=ORIGIN) as client:
        boot(client)
        for i, c in enumerate(cases):
            url, current = config(client, c.financeiro, 'auto')
            assert current['perfil'] == c.perfil and current['endereco'] is None
            assert save(client, url, current, ADDRESS | {'numero': str(i+10)}).status_code == 200
            result = convert(client, c)
            detail = client.get(f"/api/conversoes/{result['id']}/detalhes").json()
            assert detail['perfil'] == c.perfil
            output = client.get(f"/api/conversoes/{result['id']}/excel")
            assert rows(output.content)[1][5] == str(i+10)
        for i, c in enumerate(cases):
            _, current = config(client, c.financeiro, 'auto')
            assert current['endereco']['numero'] == str(i+10)
        assert cases[0].financeiro != cases[1].financeiro
        with pytest.raises(ErroLeitura):
            reconhecer(cases[0].financeiro, perfil_informado=cases[1].perfil)


def test_layout_sem_identidade_exige_selecao_sem_reutilizar_anterior(tmp_path, monkeypatch):
    known = caso('forest_hill'); homologar(monkeypatch, [known])
    unknown = caso('passaredo', dias=(90,)).financeiro
    with TestClient(app(tmp_path), base_url=ORIGIN) as client:
        boot(client); config(client, known.financeiro, 'auto')
        r = identify(client, unknown)
        assert r.status_code == 409 and r.json()['confirmacao_necessaria']
        assert identify(client, unknown, 'passaredo').status_code == 200
        assert identify(client, unknown, 'forest_hill').status_code == 422


@pytest.mark.parametrize('perfil', PERFIS)
@pytest.mark.parametrize('modo', ['A', 'B'])
def test_endereco_persistente_seis_campos_financeiro_cadastral_sem_outros_efeitos(tmp_path, monkeypatch, perfil, modo):
    c = caso(perfil); homologar(monkeypatch, [c])
    executar(tmp_path/'baseline', c, modo=modo)
    original = ler_saida(tmp_path/'baseline')
    with TestClient(app(tmp_path, tmp_path/'configuracao'), base_url=ORIGIN) as client:
        boot(client); url, current = config(client, c.financeiro, perfil)
        assert save(client, url, current, ADDRESS).status_code == 200
        result = convert(client, c, modo)
        details = client.get(f"/api/conversoes/{result['id']}/detalhes").json()
        assert details['endereco_condominio']['configuracao']['evidencia']['tipo'] == 'configuracao_fornecida_pelo_usuario'
        actual = rows(client.get(f"/api/conversoes/{result['id']}/excel").content)
    assert actual[0] == original[0] == COLUNAS
    assert len(actual) == len(original) == 2 + int(modo == 'B')
    indexes = (4, 5, 7, 8, 9, 10)
    for new, old in zip(actual[1:], original[1:]):
        assert tuple(new[i] for i in indexes) == tuple(ADDRESS[k] for k in ('logradouro', 'numero', 'cep', 'bairro', 'cidade', 'uf'))
        assert tuple(v for i, v in enumerate(new) if i not in indexes) == tuple(v for i, v in enumerate(old) if i not in indexes)
    assert result['resumo']['dividas_efetivamente_geradas'] == 1
    assert result['resumo']['cadastros_adicionais'] == int(modo == 'B')
    assert not result['autoriza_cobranca'] and not result['permite_exportacao_operacional']
    if modo == 'B':
        assert all(v is None for v in actual[-1][24:30])


@pytest.mark.parametrize('perfil', PERFIS)
def test_referencia_explicita_determinismo_e_modos(tmp_path, monkeypatch, perfil):
    c = caso(perfil); homologar(monkeypatch, [c])
    ref = date(2026, 10, 13) if perfil == 'parque_santa_monica' else date(2026, 10, 7) if perfil in ('passaredo', 'forest_hill') else c.ref
    a = executar(tmp_path/'a', c, ref=ref)
    again = executar(tmp_path/'a2', c, ref=ref)
    b = executar(tmp_path/'b', c, ref=ref, modo='B')
    assert a['data_ref'] == again['data_ref'] == b['data_ref'] == str(ref)
    assert ler_saida(tmp_path/'a') == ler_saida(tmp_path/'a2')
    financial_a = [r for r in ler_saida(tmp_path/'a')[1:] if r[29] is not None]
    financial_b = [r for r in ler_saida(tmp_path/'b')[1:] if r[29] is not None]
    assert financial_a == financial_b
    later = executar(tmp_path/'later', c, ref=date(2026, 11, 9))
    # A elegibilidade é calculada por vencimento, não pelo contador de dias da fonte.
    expected = sum((date(2026, 11, 9) - (c.ref-timedelta(days=d))).days > c.prazo
        for d in (c.prazo+1, c.prazo, c.prazo-1))
    assert later['resumo']['dividas_efetivamente_geradas'] == expected
    assert [r[29] for r in ler_saida(tmp_path/'later')[1:]] == [float(c.valor)] * expected


def test_download_integral_descarte_e_copia_local_independente(tmp_path, monkeypatch):
    c = caso('passaredo'); homologar(monkeypatch, [c]); runtime = None
    with TestClient(app(tmp_path), base_url=ORIGIN) as client:
        boot(client); result = convert(client, c); runtime = client.app.state.ciclo
        url = f"/api/conversoes/{result['id']}/excel"
        expected = runtime.results[result['id']].excel
        response = client.get(url)
        assert response.content == expected
        assert int(response.headers['content-length']) == len(expected)
        assert 'filename="DIAGNOSTICO_NAO_IMPORTAR.xlsx"' in response.headers['content-disposition']
        assert response.headers['cache-control'] == 'no-store'
        saved = tmp_path/'COPIA_SINTETICA_USUARIO.xlsx'; saved.write_bytes(response.content)
        assert client.get(url).status_code == 404
        assert not runtime.results and not list(runtime.root.iterdir())
        assert client.delete('/api/sessao').status_code == 200
        assert saved.read_bytes() == expected and rows(expected)[0] == COLUNAS
        root = runtime.root
    assert not root.exists() and saved.read_bytes() == expected


@pytest.mark.parametrize('falha', [False, True])
def test_download_em_andamento_preserva_bytes_ate_finally(tmp_path, monkeypatch, falha):
    c = caso('passaredo'); homologar(monkeypatch, [c])
    with TestClient(app(tmp_path), base_url=ORIGIN) as client:
        boot(client); result = convert(client, c); runtime = client.app.state.ciclo
        owner = client.cookies.get('conversor_session'); id_ = result['id']
        content = runtime.adquirir_download(id_, owner)
        response = ep.DownloadTemporario(runtime, id_, content)
        async def receive():
            return {'type': 'http.request', 'body': b''}
        async def send(message):
            if message['type'] == 'http.response.body':
                assert message['body'] == content and runtime.apagar(id_, owner)
                assert id_ in runtime.results
                if falha:
                    raise OSError('FALHA_SINTETICA')
        if falha:
            with pytest.raises(OSError):
                asyncio.run(response({'type': 'http'}, receive, send))
        else:
            asyncio.run(response({'type': 'http'}, receive, send))
        assert response.body == b'' and id_ not in runtime.results
