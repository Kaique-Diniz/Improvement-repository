"""Ibirapuera Park - Studios (layout OMA, VERTI): somente fontes fictícias.

Os subcondomínios do Ibirapuera Park só diferem pelo nome em "Condomínio:" e pelos blocos;
cada um é um perfil próprio em perfis.json (régua, endereço, códigos), sem código novo.
"""
import copy
from datetime import timedelta

import pytest
from openpyxl import load_workbook

from conversor.readers.oma_xlsx import LeitorOMAXLSX, configuracao_subcondominio
from conversor.readers.text_support import ContextoLeitura, ErroLeitura
from conversor.web.service import PERFIS, PedidoDiagnostico, analisar, reconhecer
from .fixtures import CPF, NOME, REF, cadastro, ficha, financeiro, recibo

PERFIL = 'ibirapuera_park_studios'
NOME_INAD = 'IBIRAPUERA PARK - STUDIOS'


def fin(grupos=None, nome=NOME_INAD):
    return financeiro(grupos if grupos is not None else [('NR', '000103', NOME, [recibo()])], nome=nome)


def cad(fichas=None, total=None, codigo='0854', nome='IBIRAPUERA PARK - STUDIO'):
    fichas = fichas if fichas is not None else [ficha(bloco='NR', numero='000103', nome=NOME, documento=CPF)]
    # Uma ficha por página (cada página tem a mesma geometria de cabeçalho).
    return cadastro(fichas, total=total or len(fichas), codigo=codigo, nome=nome)


def linhas(tmp):
    w = load_workbook(tmp / 'TESTE_LOCAL_NAO_IMPORTAR.xlsx')
    try:
        valores = list(w['Dados'].values)
    finally:
        w.close()
    return [dict(zip(valores[0], v)) for v in valores[1:]]


def test_reconhece_inadimplencia_e_cadastro_pela_identidade_impressa():
    perfil, _, leitor = reconhecer(fin())
    assert (perfil['id'], perfil['identificacao_diagnostica'], leitor) == (
        PERFIL, 'nome_impresso_no_documento', 'oma_inadimplencia_xlsx_v1')
    perfil, _, leitor = reconhecer(cad(), cadastro=True)
    assert (perfil['id'], perfil['identificacao_diagnostica'], leitor) == (
        PERFIL, 'codigo_e_nome_impressos_no_cadastro', 'oma_cadastro_pdf_v1')
    with pytest.raises(ErroLeitura, match='CONFLITANTE'):
        reconhecer(fin(), perfil_informado='parque_santa_monica')


def test_subcondominio_sem_perfil_nao_e_lido_como_outro():
    with pytest.raises(ErroLeitura) as erro:
        reconhecer(fin(nome='IBIRAPUERA PARK - RESIDENCIAL'))
    assert erro.value.codigo == 'OMA_CONDOMINIO_NAO_CONFIGURADO'


def test_novo_subcondominio_e_so_um_perfil(monkeypatch):
    novo = copy.deepcopy(PERFIS[PERFIL])
    novo.update(id='ibirapuera_park_residencial_teste', condominio_id='cond_teste_ibirapuera_park_residencial',
                administradora_id='oma')
    novo['oma_subcondominio'] = {'nome_impresso': 'IBIRAPUERA PARK - RESIDENCIAL', 'blocos_inadimplencia': ['A'],
                                 'cadastro': {'codigo': '0999', 'nome': 'ibirapuera park - residencial'}}
    monkeypatch.setitem(PERFIS, novo['id'], novo)
    raw = fin([('A', '000101', NOME, [recibo()])], nome='IBIRAPUERA PARK - RESIDENCIAL')
    assert reconhecer(raw)[0]['id'] == novo['id']
    assert reconhecer(fin())[0]['id'] == PERFIL
    # Blocos são do perfil: o bloco do Studios não é aceito no Residencial.
    with pytest.raises(ErroLeitura):
        reconhecer(fin([('NR', '000103', NOME, [recibo()])], nome='IBIRAPUERA PARK - RESIDENCIAL'))


def test_bloco_nao_configurado_bloqueia_leitura():
    perfil = PERFIS[PERFIL]
    contexto = ContextoLeitura(perfil['condominio_id'], perfil['administradora_id'], 'x', 'teste', PERFIL)
    lote = LeitorOMAXLSX(configuracao_subcondominio(perfil)).ler(
        fin([('R', '000906', NOME, [recibo()]), ('NR', '000906', NOME, [recibo()])]), contexto=contexto)
    assert [u.bloco_original for u in lote.unidades] == ['R', 'NR'] and len({u.id for u in lote.unidades}) == 2
    with pytest.raises(ErroLeitura):
        LeitorOMAXLSX(configuracao_subcondominio(perfil)).ler(fin([('L', '000103', NOME, [recibo()])]), contexto=contexto)


@pytest.mark.parametrize('cfg', [{'nome_impresso': 'X', 'blocos_inadimplencia': []},
                                 {'nome_impresso': 'X', 'blocos_inadimplencia': ['R', 'R']},
                                 {'nome_impresso': 'X', 'blocos_inadimplencia': ['R.*']},
                                 {'nome_impresso': '', 'blocos_inadimplencia': ['R']}])
def test_configuracao_invalida_e_recusada(cfg):
    with pytest.raises(ErroLeitura, match='CONFIGURACAO_INVALIDA'):
        configuracao_subcondominio({'oma_subcondominio': cfg})


def test_cadastro_de_outro_condominio_oma_nao_e_aceito(tmp_path):
    with pytest.raises(ErroLeitura):
        analisar(fin(), PedidoDiagnostico(data_ref=REF, modo='A'), processamento_id='ibp_outro', destino=tmp_path,
                 cadastro=cad(codigo='0566', nome='COND. EDIF. PQ RESIDENCIAL SANTA MONICA'), historico=(),
                 estado_historico='nao_disponivel')


def test_conversao_prazo_30_codigos_por_bloco_e_associacao(tmp_path):
    raw = fin([('NR', '000103', NOME, [recibo('2000001 J', 61), recibo('2000002', 31), recibo('2000003', 30)]),
               ('R', '001302', NOME, [recibo('2000004', 45)])])
    cadastro_ = cad([ficha(bloco='NR', numero='000103', nome=NOME, documento=CPF),
                     ficha(bloco='R', numero='001302', nome=NOME, documento=CPF)])
    resultado = analisar(raw, PedidoDiagnostico(data_ref=REF, modo='A'), processamento_id='ibp_ficticio',
                         destino=tmp_path, cadastro=cadastro_, historico=(), estado_historico='nao_disponivel')
    assert resultado['perfil'] == PERFIL
    dividas = [l for l in linhas(tmp_path) if l['VL_PARCELA']]
    venc = lambda d: REF - timedelta(days=d)
    # 30 dias exatos não passam (> 30); a marca J do recibo não altera a elegibilidade.
    assert [(l['CEDENTE'], l['COMPLEMENTO'], l['NM_DIVIDA_CEDENTE']) for l in dividas] == [
        ('BLNR-UNI0103-IBIRAPUERA PARK - STUDIOS', 'BLNR-UNI0103', f'COTA {venc(61):%m/%Y} - 1'),
        ('BLNR-UNI0103-IBIRAPUERA PARK - STUDIOS', 'BLNR-UNI0103', f'COTA {venc(31):%m/%Y} - 2'),
        ('BLR-UNI1302-IBIRAPUERA PARK - STUDIOS', 'BLR-UNI1302', f'COTA {venc(45):%m/%Y} - 1')]
    r = dividas[0]
    assert (r['NM_CEDENTE_CEDENTE'], r['PRODUTO_CEDENTE']) == ('VERTI ADMINISTRAÇÃO LTDA', 'CONDOMINIO IBIRAPUERA PARK - STUDIOS')
    assert (r['NOME'], r['CPF']) == (NOME, CPF)
    assert resultado['cadastro_' + PERFIL]['associacoes_retidas'] == 0


def test_homologacao_diagnostica_registrada():
    from conversor.web.service import PERFIS as _PERFIS
    h = _PERFIS['ibirapuera_park_studios']['homologacao_diagnostico']
    assert (h['estado'], h['data'], h['importacao_easycollector']) == ('HOMOLOGADO_PELO_RESPONSAVEL', '2026-12-21', 'NAO_EXECUTADA')
