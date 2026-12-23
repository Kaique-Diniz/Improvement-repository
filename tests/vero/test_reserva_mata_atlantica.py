"""Reserva Mata Atlântica (LELLO, mesmo relatório do Vero, torres 1 a 3 e vagas): somente documentos fictícios."""
from datetime import timedelta
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook

from conversor.readers.text_support import ContextoLeitura, ErroLeitura
from conversor.readers.vero_xlsx import LeitorVeroXLSX
from conversor.web.ephemeral import criar_app_efemero
from conversor.web.service import PERFIS, PedidoDiagnostico, analisar, reconhecer
from tests.web.test_classic_local import ORIGIN, boot
from .fixtures import NOME, REF, financeiro, recibo

PID = 'reserva_mata_atlantica'
CID = 'cond_lello_reserva_mata_atlantica'
REF_LELLO = '5894 - RESERVA MATA ATLANTICA RESIDENCIAL'
SUFIXO = 'RESERVA MATA ATLANTICA'


def mata(grupos=None):
    return financeiro(grupos if grupos is not None else [('100016', NOME, [recibo(dias=91)])], referencia=REF_LELLO)


def ler(raw, cid=CID):
    return LeitorVeroXLSX().ler(raw, contexto=ContextoLeitura(cid, 'lello', 'x', 'teste', PID))


def linhas_xlsx(tmp_path):
    ws = load_workbook(tmp_path / 'TESTE_LOCAL_NAO_IMPORTAR.xlsx').active
    cab = [c.value for c in ws[1]]
    return [dict(zip(cab, [c.value for c in r])) for r in ws.iter_rows(min_row=2) if r[29].value]


def executar(tmp_path, raw):
    return analisar(raw, PedidoDiagnostico(data_ref=REF, modo='A'), processamento_id='mata_ficticio', destino=tmp_path,
                    historico=(), estado_historico='nao_disponivel')


def test_perfil_lello_prazo_90_linha_285():
    p = PERFIS[PID]
    assert (p['familia'], p['administradora_id'], p['dias'], p['origem_regua']['linha'], p['referencia_lello']) == (
        'lello_vero', 'lello', 90, 285, REF_LELLO)
    assert p['exclusoes'] == []


def test_reconhecimento_pela_referencia_impressa():
    perfil, _, leitor = reconhecer(mata())
    assert (perfil['id'], leitor) == (PID, 'vero_inadimplencia_xlsx_v1')
    with pytest.raises(ErroLeitura):
        reconhecer(mata(), perfil_informado='diamond_office_tower')


def test_torre_e_vaga_textuais():
    lote = ler(mata([('100016', NOME, [recibo()]), ('VG0398', NOME + ' DOIS', [recibo(900002)])]))
    assert sorted((u.bloco_original, u.unidade_original) for u in lote.unidades) == [('', 'VG0398'), ('1', '00016')]


@pytest.mark.parametrize('unidade', ['400016', '110016', 'VG398', '10016'])
def test_unidade_fora_da_gramatica_bloqueia(unidade):
    with pytest.raises(ErroLeitura) as erro:
        ler(mata([(unidade, NOME, [recibo()])]))
    assert erro.value.codigo == 'VERO_UNIDADE_INVALIDA_OU_DUPLICADA'


def com_original(raw_grupos, referencia, original):
    """Relatório fictício cujo valor original impresso do recibo difere da soma bruta dos componentes."""
    def mutar(_, s):
        linha = next(r for r in s.iter_rows() if r[0].value == 900001)
        delta = Decimal(original) - Decimal(linha[2].value)
        total = next(r for r in s.iter_rows() if r[0].value == 'Total de Débitos')
        for celula in (linha[2], linha[5], total[2], total[5]):  # original, total do recibo e totais gerais coerentes
            celula.value = str(Decimal(celula.value) + delta)
    return financeiro(raw_grupos, referencia=referencia, mutar=mutar)


COMPONENTES_1803 = [(1002, 'COTA FICTICIA', '120.00'), (1803, 'DIF.AGUA FICTICIA', '10.00'), (3002, 'FUNDO FICTICIO', None)]


def test_conta_1803_e_credito_quando_fecha_com_o_original():
    lote = ler(com_original([('100016', NOME, [recibo(componentes=COMPONENTES_1803)])], REF_LELLO, '110.00'))
    b = lote.boletos[0]
    assert b.composicao.total_original == Decimal('110.00')
    assert sorted(i.valor for i in b.composicao.itens if i.valor) == [Decimal('-10.00'), Decimal('120.00')]
    assert any(r.codigo == 'VERO_DESCONTO_IMPRESSO_POSITIVO_SUBTRAIDO' for r in lote.ressalvas)


def test_conta_1803_que_nao_fecha_continua_recusada():
    with pytest.raises(ErroLeitura) as erro:
        ler(com_original([('100016', NOME, [recibo(componentes=COMPONENTES_1803)])], REF_LELLO, '105.00'))
    assert erro.value.codigo == 'VERO_SOMA_COMPONENTES_DIVERGENTE'


def test_conta_1803_nao_e_credito_em_outro_condominio():
    raw = com_original([('000095', NOME, [recibo(componentes=COMPONENTES_1803)])], '2838 - DIAMOND OFFICE TOWER', '110.00')
    with pytest.raises(ErroLeitura) as erro:
        LeitorVeroXLSX().ler(raw, contexto=ContextoLeitura('cond_lello_diamond_office_tower', 'lello', 'x', 'teste',
                                                           'diamond_office_tower'))
    assert erro.value.codigo == 'VERO_SOMA_COMPONENTES_DIVERGENTE'


def test_conversao_prazo_90_codigos_e_multa(tmp_path):
    raw = mata([('100016', NOME, [recibo(900001, dias=120), recibo(900002, dias=91), recibo(900003, dias=90)]),
                ('VG0398', NOME + ' DOIS', [recibo(900004, dias=100, componentes=[(1, 'MULTA INFRACAO FICTICIA', '50.00')])])])
    assert executar(tmp_path, raw)['perfil'] == PID
    linhas = linhas_xlsx(tmp_path)
    assert sorted((l['CEDENTE'], l['COMPLEMENTO'], l['NM_DIVIDA_CEDENTE']) for l in linhas) == sorted([
        (f'BL01-UNI0016-{SUFIXO}', 'BL01-UNI0016', f'COTA {REF - timedelta(days=120):%m/%Y} - 1'),
        (f'BL01-UNI0016-{SUFIXO}', 'BL01-UNI0016', f'COTA {REF - timedelta(days=91):%m/%Y} - 2'),
        (f'VG0398-{SUFIXO}', 'VG0398', f'MULTA {REF - timedelta(days=100):%m/%Y} - 1')])
    assert {(l['NM_CEDENTE_CEDENTE'], l['PRODUTO_CEDENTE']) for l in linhas} == {('LELLO', 'CONDOMINIO RESERVA MATA ATLANTICA')}


@pytest.mark.parametrize('condominio', ['auto', PID])
def test_http(tmp_path, condominio):
    with TestClient(criar_app_efemero(area_temporaria=tmp_path), base_url=ORIGIN) as c:
        boot(c)
        r = c.post('/api/conversoes', data={'data_ref': REF.isoformat(), 'modo': 'A', 'condominio': condominio},
                   files={'inadimplencia': ('i.xlsx', mata())})
        assert r.status_code == 200, r.text
    assert not list(tmp_path.iterdir())


def test_homologacao_diagnostica_registrada():
    h = PERFIS[PID]['homologacao_diagnostico']
    assert (h['estado'], h['data'], h['importacao_easycollector']) == ('HOMOLOGADO_PELO_RESPONSAVEL', '2026-12-18', 'NAO_EXECUTADA')
