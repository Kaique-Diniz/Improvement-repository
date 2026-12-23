"""Square II (LELLO, relatório do Vero, CEDENTE numérico do template): somente documentos fictícios."""
from datetime import timedelta
import json

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook

from conversor.domain.canonical import Origem, Unidade
from conversor.export.identifiers import PerfilIdentificadores
from conversor.readers.text_support import ContextoLeitura, ErroLeitura
from conversor.readers.vero_xlsx import LeitorVeroXLSX
from conversor.web.ephemeral import criar_app_efemero
from conversor.web.service import PERFIS, PERFIS_SAIDA_PATH, PedidoDiagnostico, analisar, reconhecer
from tests.web.test_classic_local import ORIGIN, boot
from .fixtures import NOME, REF, financeiro, recibo

PID = 'square_ii'
CID = 'cond_lello_square_ii'
REF_LELLO = '3756 - SQUARE 2'


def square(grupos=None):
    return financeiro(grupos if grupos is not None else [('000415', NOME, [recibo(dias=32)])], referencia=REF_LELLO)


def saida():
    return next(p for p in json.loads(PERFIS_SAIDA_PATH.read_text(encoding='utf-8')) if p['condominio_id'] == CID)


def unidade(codigo, bloco=''):
    o = Origem(arquivo_id='a', sha256='0' * 64, leitor_versao='x', identificador='i')
    return Unidade(id='u', condominio_id=CID, administradora_id='lello', bloco_original=bloco, unidade_original=codigo,
                   chave_normalizada='k', normalizador_versao='v', origem=o)


def linhas_xlsx(tmp_path):
    ws = load_workbook(tmp_path / 'TESTE_LOCAL_NAO_IMPORTAR.xlsx').active
    cab = [c.value for c in ws[1]]
    return [dict(zip(cab, [c.value for c in r])) for r in ws.iter_rows(min_row=2) if r[29].value]


def test_perfil_lello_prazo_31_linha_46():
    p = PERFIS[PID]
    assert (p['familia'], p['administradora_id'], p['dias'], p['origem_regua']['linha'], p['referencia_lello']) == (
        'lello_vero', 'lello', 31, 46, REF_LELLO)
    assert 'cadastro_lello' not in p


def test_reconhecimento_pela_referencia_impressa():
    perfil, _, leitor = reconhecer(square())
    assert (perfil['id'], leitor) == (PID, 'vero_inadimplencia_xlsx_v1')


@pytest.mark.parametrize('codigo,esperado', [
    ('000415', ('0004150000415460', 'BL00-UNI0415')),
    ('001216', ('0012160001216460', 'BL00-UNI1216')),
    ('000005', ('0000050000005460', 'BL00-UNI0005')),
])
def test_cedente_numerico_do_template(codigo, esperado):
    assert PerfilIdentificadores.model_validate(saida()).codificar(unidade(codigo), administradora_id='lello') == esperado


@pytest.mark.parametrize('codigo,bloco,erro', [('012345', '', 'UNIDADE_FORA_DA_LARGURA_DOCUMENTADA'),
                                               ('00415', '', 'UNIDADE_SEM_CODIFICACAO_DOCUMENTAL'),
                                               ('000415', 'A', 'UNIDADE_SEM_CODIFICACAO_DOCUMENTAL')])
def test_unidade_fora_da_regra_nao_e_codificada(codigo, bloco, erro):
    with pytest.raises(ErroLeitura) as e:
        PerfilIdentificadores.model_validate(saida()).codificar(unidade(codigo, bloco), administradora_id='lello')
    assert e.value.codigo == erro


@pytest.mark.parametrize('ruim', [{'sufixo_cedente': '461'}, {'condominio_id': 'outro'}, {'largura_unidade': 5}])
def test_codificador_restrito_ao_square_ii(ruim):
    with pytest.raises(ValueError):
        PerfilIdentificadores.model_validate(dict(saida(), **ruim))


def test_unidade_fora_da_gramatica_bloqueia():
    with pytest.raises(ErroLeitura) as erro:
        LeitorVeroXLSX().ler(square([('A00415', NOME, [recibo()])]), contexto=ContextoLeitura(CID, 'lello', 'x', 'teste', PID))
    assert erro.value.codigo == 'VERO_UNIDADE_INVALIDA_OU_DUPLICADA'


def test_conversao_prazo_31(tmp_path):
    raw = square([('000415', NOME, [recibo(900001, dias=40), recibo(900002, dias=32), recibo(900003, dias=31)])])
    r = analisar(raw, PedidoDiagnostico(data_ref=REF, modo='A'), processamento_id='square_ficticio', destino=tmp_path,
                 historico=(), estado_historico='nao_disponivel')
    assert r['perfil'] == PID
    assert [(l['CEDENTE'], l['COMPLEMENTO'], l['NM_DIVIDA_CEDENTE'], l['NM_CEDENTE_CEDENTE'], l['PRODUTO_CEDENTE'])
            for l in linhas_xlsx(tmp_path)] == [
        ('0004150000415460', 'BL00-UNI0415', f'COTA {REF - timedelta(days=40):%m/%Y} - 1', 'LELLO', 'SQUARE II'),
        ('0004150000415460', 'BL00-UNI0415', f'COTA {REF - timedelta(days=32):%m/%Y} - 2', 'LELLO', 'SQUARE II')]


@pytest.mark.parametrize('condominio', ['auto', PID])
def test_http(tmp_path, condominio):
    with TestClient(criar_app_efemero(area_temporaria=tmp_path), base_url=ORIGIN) as c:
        boot(c)
        r = c.post('/api/conversoes', data={'data_ref': REF.isoformat(), 'modo': 'A', 'condominio': condominio},
                   files={'inadimplencia': ('i.xlsx', square())})
        assert r.status_code == 200, r.text
    assert not list(tmp_path.iterdir())


def test_homologacao_diagnostica_registrada():
    h = PERFIS[PID]['homologacao_diagnostico']
    assert (h['estado'], h['data'], h['importacao_easycollector']) == ('HOMOLOGADO_PELO_RESPONSAVEL', '2026-12-21', 'NAO_EXECUTADA')
