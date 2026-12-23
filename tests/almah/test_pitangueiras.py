"""Condomínio Edifício Pitangueiras (ALTERNATIVA ADM, AlmahCondos em PDF): somente documentos fictícios.

Variantes sem encargos e "PROPRIETÁRIOS" (colunas em outras posições). Boleto sem referência impressa e parcela de
acordo (retida). Prazo 30 da régua; BL00-UNI1001-PITANGUEIRAS; COTA MM/AAAA do vencimento, sem número.
"""
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook

from conversor.readers.almah_pdf import LeitorAlmahInadimplenciaSemEncargos, LeitorAlmahProprietarios
from conversor.readers.text_support import ContextoLeitura
from conversor.web.ephemeral import criar_app_efemero
from conversor.web.service import PERFIS, PedidoDiagnostico, analisar, reconhecer
from tests.web.test_classic_local import ORIGIN, boot
from .fixtures import (EMISSAO, NOME_PIT, NOME_PIT_CADASTRO, boleto_simples, inadimplencia_sem_encargos,
                       proprietario, proprietarios, venc)

PID = 'pitangueiras'


def ctx():
    return ContextoLeitura(PERFIS[PID]['condominio_id'], 'adm_alternativa', 'x', 'teste', PID)


def linhas(tmp):
    w = load_workbook(tmp / 'TESTE_LOCAL_NAO_IMPORTAR.xlsx')
    try:
        valores = list(w['Dados'].values)
    finally:
        w.close()
    return [dict(zip(valores[0], v)) for v in valores[1:]]


def completo():
    return inadimplencia_sem_encargos([[[boleto_simples('1001', '400001', 3000, referencia='sem'),
                                         boleto_simples('1001', '400002', 40),
                                         boleto_simples('1001', '400003', 90, referencia='acordo')]]], nome=NOME_PIT)


def cad():
    return proprietarios([proprietario('1001')], nome=NOME_PIT_CADASTRO, desloc=7.0)


def test_perfil_alternativa_prazo_30_linha_424():
    p = PERFIS[PID]
    assert (p['familia'], p['dias'], p['origem_regua']['linha'], p['nome_impresso'], p['nome_impresso_cadastro'],
            p['almah_variantes']) == ('almah_pdf', 30, 424, NOME_PIT, NOME_PIT_CADASTRO,
                                      {'inadimplencia': 'sem_encargos', 'cadastro': 'proprietarios'})
    assert reconhecer(completo())[1] == PID and reconhecer(cad(), cadastro=True)[1] == PID


def test_sem_referencia_e_acordo():
    lote = LeitorAlmahInadimplenciaSemEncargos(NOME_PIT).ler(completo(), contexto=ctx())
    sem, mes, acordo = lote.boletos
    codigos = {(r.registro_id, r.codigo) for r in lote.ressalvas}
    assert (sem.competencia, mes.competencia, acordo.competencia) == (None, f'{venc(40):%Y-%m}', None)
    assert (sem.id, 'ALMAH_BOLETO_SEM_REFERENCIA_IMPRESSA') in codigos
    assert (acordo.id, 'ALMAH_PARCELA_DE_ACORDO_RETIDA') in codigos
    assert all(b.multa is None and b.composicao.total_original == Decimal('500.00') for b in lote.boletos)


def test_colunas_do_cadastro_pelas_posicoes_do_cabecalho():
    c = LeitorAlmahProprietarios(NOME_PIT_CADASTRO).ler(cad(), contexto=ctx())
    p, = c.pessoas
    assert (p.unidade, p.nome, p.documento.valor, [(t.ddd, t.numero) for t in p.telefones]) == (
        '1001', 'PESSOA FICTICIA PROPRIETARIA', '11144477735', [('67', '999990001')])


def test_conversao_sem_referencia_entra_e_acordo_fica_retido(tmp_path):
    r = analisar(completo(), PedidoDiagnostico(data_ref=EMISSAO, modo='A'), processamento_id='pitangueiras_ficticio',
                 destino=tmp_path, cadastro=cad(), historico=(), estado_historico='nao_disponivel')
    assert r['perfil'] == PID
    dividas = sorted([l['CEDENTE'], l['NM_DIVIDA_CEDENTE'], l['VL_PARCELA'], l['PRODUTO_CEDENTE']]
                     for l in linhas(tmp_path) if l['VL_PARCELA'])
    assert dividas == sorted([
        ['BL00-UNI1001-PITANGUEIRAS', f'COTA {venc(3000):%m/%Y}', 500.0, 'CONDOMINIO EDIFICIO PITANGUEIRAS'],
        ['BL00-UNI1001-PITANGUEIRAS', f'COTA {venc(40):%m/%Y}', 500.0, 'CONDOMINIO EDIFICIO PITANGUEIRAS']])


@pytest.mark.parametrize('condominio', ['auto', PID])
def test_http_inadimplencia_e_cadastro(tmp_path, condominio):
    with TestClient(criar_app_efemero(area_temporaria=tmp_path), base_url=ORIGIN) as c:
        boot(c)
        r = c.post('/api/conversoes', data={'data_ref': EMISSAO.isoformat(), 'modo': 'A', 'condominio': condominio},
                   files={'inadimplencia': ('i.pdf', completo()), 'cadastro': ('c.pdf', cad())})
        assert r.status_code == 200, r.text
    assert not list(tmp_path.iterdir())


def test_homologacao_diagnostica_registrada():
    h = PERFIS[PID]['homologacao_diagnostico']
    assert (h['estado'], h['data'], h['importacao_easycollector']) == ('HOMOLOGADO_PELO_RESPONSAVEL', '2026-12-18', 'NAO_EXECUTADA')
