"""Conferência pós-escrita real; corrupção exclusivamente neste módulo de teste."""
from io import BytesIO
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook

from conversor.web import ephemeral as ep, service
from tests.web.test_classic_local import boot, ORIGIN
from tests.web.test_ephemeral import Clock
from tests.test_conversion_validation import _cenario, _validar


@pytest.fixture
def client(tmp_path):
    app = ep.criar_app_efemero(area_temporaria=tmp_path, relogio=Clock())
    with TestClient(app, base_url=ORIGIN) as c:
        boot(c)
        yield c


def demo(c, modo='A', data='2026-10-21'):
    # A interface usa FormData multipart, inclusive no exemplo sem uploads.
    return c.post('/api/exemplo', files={'data_ref': (None, data), 'modo': (None, modo)})


def conferir(c, r):
    assert r.status_code == 200
    body = r.json()
    v = c.get('/api/conversoes/' + body['id'] + '/validacao')
    assert v.status_code == 200 and v.headers['cache-control'] == 'no-store'
    assert v.json() == body['validacao_conversao']
    assert not body['autoriza_cobranca'] and not body['permite_exportacao_operacional']
    return body, v.json()


@pytest.mark.parametrize('tipo,codigo', [
    ('cabecalho', 'CABECALHO_DIVERGENTE'), ('valor', 'SOMA_FINANCEIRA_DIVERGENTE'),
    ('formula', 'FORMULA_NO_XLSX'), ('documento', 'CELULA_DIVERGENTE'),
    ('contato', 'CELULA_DIVERGENTE'), ('excedente', 'LINHA_EXCEDENTE'),
    ('ilegivel', 'XLSX_ILEGIVEL')])
def test_corrupcoes_reais_bloqueiam_download_HTTP_e_expoem_so_codigos(client, monkeypatch, tipo, codigo):
    original = service.escrever_xlsx
    def adulterar(*args, **kwargs):
        original(*args, **kwargs)
        path = args[2]
        if tipo == 'ilegivel':
            Path(path).write_bytes(b'XLSX_SINTETICO_ILEGIVEL')
            return
        book = load_workbook(path); sh = book['Dados']
        if tipo == 'cabecalho': sh['A1'] = 'SENTINELA_PRIVADA'
        if tipo == 'valor': sh['AD2'] = 9876
        if tipo == 'formula': sh['AD2'] = '=1+2'
        if tipo == 'documento': sh['C2'] = 'DOCUMENTO_SINTETICO_PRIVADO'
        if tipo == 'contato': sh['L2'] = 'CONTATO_SINTETICO_PRIVADO'
        if tipo == 'excedente': sh.append(['SENTINELA_PRIVADA'] + [''] * 29)
        book.save(path); book.close()
    monkeypatch.setattr(service, 'escrever_xlsx', adulterar)
    body, v = conferir(client, demo(client))
    assert v['estado'] == 'erro_critico' and not v['excel_diagnostico_disponivel']
    assert codigo in {e['codigo'] for e in v['erros_criticos']}
    assert not body['arquivo_teste_disponivel']
    response = client.get('/api/conversoes/' + body['id'] + '/excel')
    assert response.status_code == 409 and response.json()['detail'] == 'EXCEL_BLOQUEADO_PELA_CONFERENCIA'
    assert 'PRIVADA' not in json.dumps(v) and 'PRIVADO' not in json.dumps(v)
    runtime = client.app.state.ciclo
    assert runtime.results[body['id']].excel is None and not list(runtime.root.iterdir())
    assert client.get('/api/conversoes/' + body['id'] + '/operacional.xlsx').status_code == 409


@pytest.mark.parametrize('coluna', ['C2', 'L2', 'V2'])
def test_contato_documento_retido_exposto_detectado_pelo_motor_existente(tmp_path, coluna):
    arq, registros, infos, decisoes = _cenario(tmp_path)
    book = load_workbook(arq); book.active[coluna] = 'SENTINELA_PRIVADA'
    # Também iguala a linha planejada: a proteção específica não depende só de CELULA_DIVERGENTE.
    registros[0][book.active[coluna].column - 1] = 'SENTINELA_PRIVADA'
    book.save(arq); book.close()
    real = _validar(arq, registros, infos, decisoes, unidades_contato_retido={'u1'})
    from conversor.web.validation_view import projetar_validacao
    v = projetar_validacao(real, arquivo_disponivel=False)
    assert 'CONTATO_RETIDO_EXPOSTO' in {e['codigo'] for e in v['erros_criticos']}
    assert 'SENTINELA_PRIVADA' not in json.dumps(v)


def test_servico_conferido_uma_vez_e_painel_reflete_relatorio_real(client, monkeypatch):
    original = service.validar_conversao; observados = []
    def observar(*args, **kwargs):
        r = original(*args, **kwargs); observados.append(r)
        return r
    monkeypatch.setattr(service, 'validar_conversao', observar)
    body, v = conferir(client, demo(client))
    assert len(observados) == 1 and v['estado'] == observados[0]['estado']
    assert all(v['indicadores'][k] == observados[0]['indicadores'][k] for k in v['indicadores'])
    assert v['excel_diagnostico_disponivel'] == body['arquivo_teste_disponivel']


def test_sem_linhas_e_sem_arquivo_nao_viram_falha_tecnica(client):
    body, v = conferir(client, demo(client, data='2026-01-01'))
    assert v['estado'] == 'sem_arquivo' and not v['erros_criticos']
    assert v['indicadores']['linhas_lidas_xlsx'] == v['indicadores']['linhas_divida'] == 0
    assert client.get('/api/conversoes/' + body['id'] + '/excel').status_code == 409


@pytest.mark.parametrize('fim', ['expiracao', 'descarte', 'download', 'sessao'])
def test_validacao_desaparece_com_resultado(client, fim):
    body, v = conferir(client, demo(client)); id_ = body['id']; url = '/api/conversoes/' + id_
    runtime = client.app.state.ciclo
    if fim == 'expiracao': runtime.relogio.now += ep.RETENCAO + 1
    if fim == 'descarte': assert client.delete(url).status_code == 200
    if fim == 'download': assert client.get(url + '/excel').status_code == 200
    if fim == 'sessao': assert client.delete('/api/sessao').status_code == 200
    runtime.limpar()
    assert id_ not in runtime.results
    assert client.get(url + '/validacao').status_code == (401 if fim == 'sessao' else 404)
    assert not list(runtime.root.iterdir())


def test_encerramento_limpa_conferencia(tmp_path):
    app = ep.criar_app_efemero(area_temporaria=tmp_path)
    with TestClient(app, base_url=ORIGIN) as c:
        boot(c); body, _ = conferir(c, demo(c)); runtime = app.state.ciclo
        assert body['id'] in runtime.results
    assert not runtime.results and not runtime.root.exists()


def test_sessoes_distintas_nao_consultam_mesma_validacao(client):
    body, v = conferir(client, demo(client)); url = '/api/conversoes/' + body['id'] + '/validacao'
    owner = client.cookies.get('conversor_session')
    client.cookies.clear(); boot(client)
    assert client.get(url).status_code == 404
    other, _ = conferir(client, demo(client))
    assert other['id'] != body['id']
    client.cookies.clear(); client.cookies.set('conversor_session', owner)
    assert client.get(url).json() == v


@pytest.mark.parametrize('headers,status', [({'origin': 'http://outro.invalid'}, 403),
    ({'sec-fetch-site': 'cross-site'}, 403), ({'host': 'outro.invalid'}, 400)])
def test_validacao_respeita_protecao_origem_host(client, headers, status):
    body, _ = conferir(client, demo(client))
    assert client.get('/api/conversoes/' + body['id'] + '/validacao', headers=headers).status_code == status


def test_resultado_repetido_e_deterministico_sem_comparar_timestamps_zip(client):
    first, a = conferir(client, demo(client, 'B'))
    output1 = client.get('/api/conversoes/' + first['id'] + '/excel').content
    second, b = conferir(client, demo(client, 'B'))
    output2 = client.get('/api/conversoes/' + second['id'] + '/excel').content
    assert a == b and first['resumo'] == second['resumo']
    def rows(data):
        book = load_workbook(BytesIO(data)); values = list(book['Dados'].values); book.close()
        return values
    assert rows(output1) == rows(output2)


def test_projecao_incompativel_bloqueia_mesmo_se_servico_declarar_download(client, monkeypatch):
    original = ep.analisar
    def invalida(*args, **kwargs):
        r = original(*args, **kwargs); r['validacao_conversao']['versao'] = 'NAO_COMPATIVEL'
        assert r['arquivo_teste_disponivel']
        return r
    monkeypatch.setattr(ep, 'analisar', invalida)
    body, v = conferir(client, demo(client))
    assert v['erros_criticos'][0]['codigo'] == 'VALIDACAO_INDISPONIVEL'
    assert not body['arquivo_teste_disponivel']
    assert client.get('/api/conversoes/' + body['id'] + '/excel').status_code == 409


@pytest.mark.parametrize('coluna', ['C2', 'L2', 'V2'])
def test_erro_de_contato_protegido_tambem_bloqueia_HTTP(client, monkeypatch, coluna):
    original_writer = service.escrever_xlsx
    original_validator = service.validar_conversao
    def adulterar(*args, **kwargs):
        original_writer(*args, **kwargs)
        book = load_workbook(args[2]); book['Dados'][coluna] = 'CONTATO_PROTEGIDO_SINTETICO'
        book.save(args[2]); book.close()
    def conferir_retencao(*args, **kwargs):
        # Contexto de retenção artificial só no teste; o conferidor é o existente.
        kwargs['unidades_contato_retido'] = {kwargs['linhas_info'][0]['unidade_id']}
        return original_validator(*args, **kwargs)
    monkeypatch.setattr(service, 'escrever_xlsx', adulterar)
    monkeypatch.setattr(service, 'validar_conversao', conferir_retencao)
    body, v = conferir(client, demo(client))
    assert 'CONTATO_RETIDO_EXPOSTO' in {e['codigo'] for e in v['erros_criticos']}
    assert 'CONTATO_PROTEGIDO_SINTETICO' not in json.dumps(v)
    assert client.get('/api/conversoes/' + body['id'] + '/excel').status_code == 409


def test_ressalva_real_do_conferidor_nao_bloqueia_download(client, monkeypatch):
    original = service.validar_conversao
    def incluir_revisao(*args, **kwargs):
        kwargs['decisoes'] = (*kwargs['decisoes'], {'id': 'BOLETO_SINTETICO_RETIDO',
            'situacao': 'revisao', 'bloqueios': ['PENDENCIA_DOCUMENTAL_SINTETICA']})
        return original(*args, **kwargs)
    monkeypatch.setattr(service, 'validar_conversao', incluir_revisao)
    body, v = conferir(client, demo(client))
    assert v['estado'] == 'conforme_com_ressalvas'
    assert v['ressalvas'][0]['codigo'] == 'BOLETOS_EM_REVISAO'
    assert v['indicadores']['linhas_divida'] == 2 and v['indicadores']['boletos_em_revisao'] == 1
    assert v['excel_diagnostico_disponivel'] and body['arquivo_teste_disponivel']
    assert client.get('/api/conversoes/' + body['id'] + '/excel').status_code == 200


def test_consulta_sem_sessao_e_recusada(client):
    body, _ = conferir(client, demo(client))
    client.cookies.clear()
    assert client.get('/api/conversoes/' + body['id'] + '/validacao').status_code == 401
