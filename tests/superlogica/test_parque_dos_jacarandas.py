"""Residencial Parque dos Jacarandás (SPAVIER, Superlógica XLSX, código 86): somente documentos fictícios.

003A de 10 colunas com unidade só pelo número ("1001", sem bloco), 045A com a unidade só na primeira linha do grupo.
Prazo 31 da régua; códigos BL00-UNI####-RESIDENCIAL PARQUE DOS JACARANDAS e descrição COTA MM/AAAA - N pelo mês do
vencimento.
"""
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook

from conversor.readers.superlogica_identity import leitor
from conversor.readers.text_support import ContextoLeitura, ErroLeitura
from conversor.web.ephemeral import criar_app_efemero
from conversor.web.service import PERFIS, PedidoDiagnostico, analisar, reconhecer
from tests.web.test_classic_local import ORIGIN, boot
from .fixtures import BASE, CPF, NOME, contato, contatos, inadimplentes, lancamento

PERFIL = 'parque_dos_jacarandas'
NOME_IMPRESSO = 'RESIDENCIAL PARQUE DOS JACARANDÁS'


def venc(dias):
    return f'{BASE - timedelta(days=dias):%d/%m/%y}'


def comp(dias):
    return f'{BASE - timedelta(days=dias):%m/%Y}'


def inad(unidades=None, codigo='86'):
    unidades = unidades if unidades is not None else [('1001', NOME, [lancamento(venc(90), comp(90))])]
    return inadimplentes(unidades, nome=NOME_IMPRESSO, codigo=codigo)


def cont(registros=None):
    return contatos(registros if registros is not None else [contato(unidade='1001')], nome=NOME_IMPRESSO, codigo='86')


def ctx():
    return ContextoLeitura(PERFIS[PERFIL]['condominio_id'], 'adm_spavier', 'x', 'teste', PERFIL)


def linhas(tmp):
    w = load_workbook(tmp / 'TESTE_LOCAL_NAO_IMPORTAR.xlsx')
    try:
        valores = list(w['Dados'].values)
    finally:
        w.close()
    return [dict(zip(valores[0], v)) for v in valores[1:]]


def test_perfil_spavier_prazo_31_linha_685():
    p = PERFIS[PERFIL]
    assert (p['familia'], p['administradora_id'], p['dias'], p['origem_regua']['linha']) == (
        'superlogica_xlsx', 'adm_spavier', 31, 685)
    assert (p['nome_impresso'], p['codigo_relatorio'], p['superlogica_formato_unidade'],
            p['superlogica_proprietario_no_grupo']) == (NOME_IMPRESSO, '86', 'numero_sem_bloco', True)


def test_reconhece_pelo_relatorio_nome_e_codigo():
    assert reconhecer(inad())[0]['id'] == PERFIL
    assert reconhecer(cont(), cadastro=True)[0]['id'] == PERFIL
    with pytest.raises(ErroLeitura):
        reconhecer(inad(codigo='97'))


def test_unidade_fora_do_padrao_fica_retida_sem_codigo():
    lote = leitor(PERFIS[PERFIL], False).ler(inad([('LOJA 1', NOME, [lancamento(venc(90), comp(90))])]), contexto=ctx())
    assert 'SL_UNIDADE_FORA_DO_PADRAO_DOCUMENTADO' in {r.codigo for r in lote.ressalvas}


def test_conversao_prazo_31_codigo_sem_bloco_e_cota_do_vencimento(tmp_path):
    raw = inad([('1001', NOME, [lancamento(venc(90), comp(150)), lancamento(venc(32), comp(32), codigo=9000002),
                               lancamento(venc(31), comp(31), codigo=9000003)])])
    r = analisar(raw, PedidoDiagnostico(data_ref=BASE, modo='A'), processamento_id='jacarandas_ficticio', destino=tmp_path,
                 cadastro=cont(), historico=(), estado_historico='nao_disponivel')
    assert r['perfil'] == PERFIL
    dividas = [l for l in linhas(tmp_path) if l['VL_PARCELA']]
    v = lambda d: BASE - timedelta(days=d)
    # 31 dias exatos não passam (> 31); a descrição segue o mês do vencimento, não a competência impressa.
    assert [(l['CEDENTE'], l['COMPLEMENTO'], l['NM_DIVIDA_CEDENTE'], l['NU_PARCELA']) for l in dividas] == [
        ('BL00-UNI1001-RESIDENCIAL PARQUE DOS JACARANDAS', 'BL00-UNI1001', f'COTA {v(90):%m/%Y} - 1', 1),
        ('BL00-UNI1001-RESIDENCIAL PARQUE DOS JACARANDAS', 'BL00-UNI1001', f'COTA {v(32):%m/%Y} - 2', 2)]
    d = dividas[0]
    assert (d['NM_CEDENTE_CEDENTE'], d['PRODUTO_CEDENTE'], d['NOME'], d['CPF']) == (
        'SPAVIER', 'RESIDENCIAL PARQUE DOS JACARANDAS', NOME, CPF)


@pytest.mark.parametrize('condominio', ['auto', PERFIL])
def test_http_inadimplencia_e_contatos(tmp_path, condominio):
    with TestClient(criar_app_efemero(area_temporaria=tmp_path), base_url=ORIGIN) as c:
        boot(c)
        r = c.post('/api/conversoes', data={'data_ref': BASE.isoformat(), 'modo': 'A', 'condominio': condominio},
                   files={'inadimplencia': ('i.xlsx', inad()), 'cadastro': ('c.xlsx', cont())})
        assert r.status_code == 200, r.text
    assert not list(tmp_path.iterdir())


def test_homologacao_diagnostica_registrada():
    h = PERFIS[PERFIL]['homologacao_diagnostico']
    assert (h['estado'], h['data'], h['importacao_easycollector']) == ('HOMOLOGADO_PELO_RESPONSAVEL', '2026-12-17', 'NAO_EXECUTADA')
