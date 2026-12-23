"""Residencial Independência (RENOVA GESTÃO CONDOMINIAL, Superlógica XLSX, código 30): somente documentos fictícios.

003A com unidade "101 01" (número e bloco), 045A com a unidade só na primeira linha do grupo. Prazo 60 da régua;
códigos BL1-UNI0101-1032 (bloco sem zero) e descrição COTA MM/AAAA - N pela competência impressa.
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

PERFIL = 'residencial_independencia'
NOME_IMPRESSO = 'RESIDENCIAL INDEPENDÊNCIA'


def venc(dias):
    return f'{BASE - timedelta(days=dias):%d/%m/%y}'


def comp(dias):
    return f'{BASE - timedelta(days=dias):%m/%Y}'


def inad(unidades=None, codigo='30'):
    unidades = unidades if unidades is not None else [('101 01', NOME, [lancamento(venc(90), comp(90))])]
    return inadimplentes(unidades, nome=NOME_IMPRESSO, codigo=codigo)


def cont(registros=None):
    return contatos(registros if registros is not None else [contato(unidade='101 01'), contato(unidade='403 14')],
                    nome=NOME_IMPRESSO, codigo='30')


def ctx():
    return ContextoLeitura(PERFIS[PERFIL]['condominio_id'], 'adm_renova', 'x', 'teste', PERFIL)


def linhas(tmp):
    w = load_workbook(tmp / 'TESTE_LOCAL_NAO_IMPORTAR.xlsx')
    try:
        valores = list(w['Dados'].values)
    finally:
        w.close()
    return [dict(zip(valores[0], v)) for v in valores[1:]]


def test_perfil_renova_prazo_60_linha_434():
    p = PERFIS[PERFIL]
    assert (p['familia'], p['administradora_id'], p['dias'], p['origem_regua']['linha']) == (
        'superlogica_xlsx', 'adm_renova', 60, 434)
    assert (p['nome_impresso'], p['codigo_relatorio'], p['superlogica_formato_unidade'],
            p['superlogica_proprietario_no_grupo']) == (NOME_IMPRESSO, '30', 'numero_bloco_curto', True)


def test_reconhece_pelo_relatorio_nome_e_codigo():
    assert reconhecer(inad())[0]['id'] == PERFIL
    assert reconhecer(cont(), cadastro=True)[0]['id'] == PERFIL
    with pytest.raises(ErroLeitura):
        reconhecer(inad(codigo='31'))


def test_unidade_numero_e_bloco_textuais():
    lote = leitor(PERFIS[PERFIL], False).ler(inad([('403 14', NOME, [lancamento(venc(90), comp(90))])]), contexto=ctx())
    u, = lote.unidades
    assert (u.bloco_original, u.unidade_original) == ('14', '403')


def test_conversao_prazo_60_bloco_sem_zero_e_cota_da_competencia(tmp_path):
    raw = inad([('101 01', NOME, [lancamento(venc(120), comp(60)), lancamento(venc(61), comp(61), codigo=9000002),
                                 lancamento(venc(60), comp(60), codigo=9000003)]),
                ('403 14', NOME, [lancamento(venc(90), comp(90), codigo=9000004)])])
    r = analisar(raw, PedidoDiagnostico(data_ref=BASE, modo='A'), processamento_id='independencia_ficticio',
                 destino=tmp_path, cadastro=cont(), historico=(), estado_historico='nao_disponivel')
    assert r['perfil'] == PERFIL
    dividas = [l for l in linhas(tmp_path) if l['VL_PARCELA']]
    # 60 dias exatos não passam (> 60); a descrição segue a competência impressa, não o mês do vencimento.
    assert sorted((l['CEDENTE'], l['COMPLEMENTO'], l['NM_DIVIDA_CEDENTE'], l['NU_PARCELA']) for l in dividas) == [
        ('BL1-UNI0101-1032', 'BL1-UNI0101', f'COTA {comp(60)} - 1', 1),
        ('BL1-UNI0101-1032', 'BL1-UNI0101', f'COTA {comp(61)} - 2', 2),
        ('BL14-UNI0403-1032', 'BL14-UNI0403', f'COTA {comp(90)} - 1', 1)]
    d = dividas[0]
    assert (d['NM_CEDENTE_CEDENTE'], d['PRODUTO_CEDENTE'], d['NOME'], d['CPF']) == (
        'RENOVA GESTAO CONDOMINIAL LTDA', 'CONDOMÍNIO INDEPENDÊNCIA', NOME, CPF)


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
    assert (h['estado'], h['data'], h['importacao_easycollector']) == ('HOMOLOGADO_PELO_RESPONSAVEL', '2026-12-18', 'NAO_EXECUTADA')
