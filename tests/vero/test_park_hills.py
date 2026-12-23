"""Park Hills (LELLO, mesmo relatório do Vero, unidade com letra impressa): somente documentos fictícios."""
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook

from conversor.readers.text_support import ContextoLeitura, ErroLeitura
from conversor.readers.vero_xlsx import LeitorVeroXLSX
from conversor.web.ephemeral import criar_app_efemero
from conversor.web.service import PERFIS, PedidoDiagnostico, analisar, reconhecer
from tests.web.test_classic_local import ORIGIN, boot
from .fixtures import NOME, REF, financeiro, recibo

PID = 'park_hills'
CID = 'cond_lello_park_hills'
REF_LELLO = '7625 - PARK HILLS'


def park(grupos=None):
    return financeiro(grupos if grupos is not None else [('A00105', NOME, [recibo(dias=47)])], referencia=REF_LELLO)


def ler(raw):
    return LeitorVeroXLSX().ler(raw, contexto=ContextoLeitura(CID, 'lello', 'x', 'teste', PID))


def linhas_xlsx(tmp_path):
    ws = load_workbook(tmp_path / 'TESTE_LOCAL_NAO_IMPORTAR.xlsx').active
    cab = [c.value for c in ws[1]]
    return [dict(zip(cab, [c.value for c in r])) for r in ws.iter_rows(min_row=2)]


def executar(tmp_path, raw):
    return analisar(raw, PedidoDiagnostico(data_ref=REF, modo='A'), processamento_id='park_ficticio', destino=tmp_path,
                    historico=(), estado_historico='nao_disponivel')


def test_perfil_lello_prazo_46_linha_616():
    p = PERFIS[PID]
    assert (p['familia'], p['administradora_id'], p['dias'], p['origem_regua']['linha'], p['referencia_lello']) == (
        'lello_vero', 'lello', 46, 616, REF_LELLO)


def test_reconhecimento_pela_referencia_impressa():
    perfil, _, leitor = reconhecer(park())
    assert (perfil['id'], leitor) == (PID, 'vero_inadimplencia_xlsx_v1')
    with pytest.raises(ErroLeitura):
        reconhecer(park(), perfil_informado='reserva_mata_atlantica')


def test_letra_e_numero_textuais():
    lote = ler(park([('A00105', NOME, [recibo()]), ('N00012', NOME + ' DOIS', [recibo(900002)])]))
    assert sorted((u.bloco_original, u.unidade_original) for u in lote.unidades) == [('A', '00105'), ('N', '00012')]


@pytest.mark.parametrize('unidade', ['O00105', 'A10105', '100105', 'A0105'])
def test_unidade_fora_da_gramatica_bloqueia(unidade):
    with pytest.raises(ErroLeitura) as erro:
        ler(park([(unidade, NOME, [recibo()])]))
    assert erro.value.codigo == 'VERO_UNIDADE_INVALIDA_OU_DUPLICADA'


def test_conversao_prazo_46_codigos(tmp_path):
    raw = park([('A00105', NOME, [recibo(900001, dias=60), recibo(900002, dias=47), recibo(900003, dias=46)]),
                ('C00007', NOME + ' DOIS', [recibo(900004, dias=60)])])
    resultado = executar(tmp_path, raw)
    assert resultado['perfil'] == PID
    linhas = [l for l in linhas_xlsx(tmp_path) if l['COMPLEMENTO'] == 'BL00-UNIA0105']
    assert [(l['CEDENTE'], l['NM_DIVIDA_CEDENTE']) for l in linhas] == [
        ('BL00-UNIA0105-PARK HILLS', f'COTA {REF - timedelta(days=60):%m/%Y} - 1'),
        ('BL00-UNIA0105-PARK HILLS', f'COTA {REF - timedelta(days=47):%m/%Y} - 2')]
    assert {(l['NM_CEDENTE_CEDENTE'], l['PRODUTO_CEDENTE']) for l in linhas} == {('LELLO', 'CONDOMINIO RESIDENCIAL PARK HILLS')}
    # Letra "C" sem evidência documental: nunca recebe código presumido.
    assert not any('UNIC' in str(l['COMPLEMENTO']) for l in linhas_xlsx(tmp_path))
    estados = {u['unidade_original']: u['estado'] for u in resultado['codificacao_template']['unidades'].values()}
    assert estados['00105'] == 'codificado_para_teste' and estados['00007'] != 'codificado_para_teste'


@pytest.mark.parametrize('condominio', ['auto', PID])
def test_http(tmp_path, condominio):
    with TestClient(criar_app_efemero(area_temporaria=tmp_path), base_url=ORIGIN) as c:
        boot(c)
        r = c.post('/api/conversoes', data={'data_ref': REF.isoformat(), 'modo': 'A', 'condominio': condominio},
                   files={'inadimplencia': ('i.xlsx', park())})
        assert r.status_code == 200, r.text
    assert not list(tmp_path.iterdir())


def test_homologacao_diagnostica_registrada():
    h = PERFIS[PID]['homologacao_diagnostico']
    assert (h['estado'], h['data'], h['importacao_easycollector']) == ('HOMOLOGADO_PELO_RESPONSAVEL', '2026-12-18', 'NAO_EXECUTADA')
