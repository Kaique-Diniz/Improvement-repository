"""Edifício Mirante Araucária (SPAVIER, Superlógica XLSX, código 97): somente documentos fictícios.

003A de 10 colunas com unidade só pelo número ("101", sem bloco), 045A com a unidade só na primeira linha do grupo.
Prazo 61 da régua; códigos BL00-UNI####-MIRANTE ARAUCARIA e descrição COTA MM/AAAA do vencimento sem número.
Unidades textuais (MOTO, DEPÓSITO) não são codificadas por presunção.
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

PERFIL = 'mirante_araucaria'
NOME_IMPRESSO = 'EDIFÍCIO MIRANTE ARAUCÁRIA'


def venc(dias):
    return f'{BASE - timedelta(days=dias):%d/%m/%y}'


def comp(dias):
    return f'{BASE - timedelta(days=dias):%m/%Y}'


def inad(unidades=None, codigo='97'):
    unidades = unidades if unidades is not None else [('101', NOME, [lancamento(venc(90), comp(90))])]
    return inadimplentes(unidades, nome=NOME_IMPRESSO, codigo=codigo)


def cont(registros=None):
    return contatos(registros if registros is not None else [contato(unidade='101')], nome=NOME_IMPRESSO, codigo='97')


def ctx():
    return ContextoLeitura(PERFIS[PERFIL]['condominio_id'], 'adm_spavier', 'x', 'teste', PERFIL)


def linhas(tmp):
    w = load_workbook(tmp / 'TESTE_LOCAL_NAO_IMPORTAR.xlsx')
    try:
        valores = list(w['Dados'].values)
    finally:
        w.close()
    return [dict(zip(valores[0], v)) for v in valores[1:]]


def test_perfil_spavier_prazo_61_linha_641():
    p = PERFIS[PERFIL]
    assert (p['familia'], p['administradora_id'], p['dias'], p['origem_regua']['linha']) == (
        'superlogica_xlsx', 'adm_spavier', 61, 641)
    assert (p['nome_impresso'], p['codigo_relatorio'], p['superlogica_formato_unidade'],
            p['superlogica_proprietario_no_grupo']) == (NOME_IMPRESSO, '97', 'numero_sem_bloco', True)


def test_reconhece_pelo_relatorio_nome_e_codigo():
    assert reconhecer(inad())[0]['id'] == PERFIL
    assert reconhecer(cont(), cadastro=True)[0]['id'] == PERFIL
    with pytest.raises(ErroLeitura):
        reconhecer(inad(codigo='98'))


def test_unidade_textual_fica_retida_sem_codigo():
    lote = leitor(PERFIS[PERFIL], False).ler(inad([('MOTO', NOME, [lancamento(venc(90), comp(90))])]), contexto=ctx())
    assert 'SL_UNIDADE_FORA_DO_PADRAO_DOCUMENTADO' in {r.codigo for r in lote.ressalvas}


def test_conversao_prazo_61_codigo_sem_bloco_e_cota_sem_numero(tmp_path):
    raw = inad([('101', NOME, [lancamento(venc(90), comp(90)), lancamento(venc(62), comp(62), codigo=9000002),
                               lancamento(venc(61), comp(61), codigo=9000003)])])
    r = analisar(raw, PedidoDiagnostico(data_ref=BASE, modo='A'), processamento_id='mirante_ficticio', destino=tmp_path,
                 cadastro=cont(), historico=(), estado_historico='nao_disponivel')
    assert r['perfil'] == PERFIL
    dividas = [l for l in linhas(tmp_path) if l['VL_PARCELA']]
    v = lambda d: BASE - timedelta(days=d)
    # 61 dias exatos não passam (> 61); o número da dívida fica só em NU_PARCELA.
    assert [(l['CEDENTE'], l['COMPLEMENTO'], l['NM_DIVIDA_CEDENTE'], l['NU_PARCELA']) for l in dividas] == [
        ('BL00-UNI0101-MIRANTE ARAUCARIA', 'BL00-UNI0101', f'COTA {v(90):%m/%Y}', 1),
        ('BL00-UNI0101-MIRANTE ARAUCARIA', 'BL00-UNI0101', f'COTA {v(62):%m/%Y}', 2)]
    d = dividas[0]
    assert (d['NM_CEDENTE_CEDENTE'], d['PRODUTO_CEDENTE'], d['NOME'], d['CPF']) == (
        'SPAVIER', 'EDIFICIO MIRANTE ARAUCARIA', NOME, CPF)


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
