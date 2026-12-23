"""Condomínio Residencial Osório Franco (CONDOFY): relatório em páginas e cadastro do CRM Sila, só fictícios."""
import json

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook

from conversor.export.identifiers import FormatoTipoUnidade
from conversor.readers.condofy_devedores_pdf import LeitorCondofyDevedoresPDF
from conversor.readers.condofy_sila_pessoas_pdf import LeitorPessoasSilaCondofy
from conversor.readers.text_support import ContextoLeitura, ErroLeitura
from conversor.web.ephemeral import criar_app_efemero
from conversor.web.service import PERFIS, PedidoDiagnostico, analisar, reconhecer
from tests.web.test_classic_local import ORIGIN, boot
from .fixtures_osorio import (BASE_OF, CPF_OF, NEGOCIACAO, NOME_OF, NORMAIS, cota, pessoa, relatorio_paginado, sila)

PERFIL = 'residencial_osorio_franco'
CPF_B = '529.982.247-25'


def ctx():
    return ContextoLeitura('cond_condofy_residencial_osorio_franco', 'condofy', 'x', 'teste', PERFIL)


def cenario():
    return relatorio_paginado([
        (NORMAIS, [('Casa 02', NOME_OF, [cota('Normal', '11-10-2026')])]),
        (NEGOCIACAO, [('Casa 02', NOME_OF, [cota('Em Acordo', '11-03-2026'), cota('Jurídico', '19-12-2025', valor='50.00')]),
                      ('Casa 21', ('PESSOA FICTICIA', 'DUAS LINHAS'), [cota('Jurídico', '11-08-2026')]),
                      ('Casa 38', 'PESSOA FICTICIA TRES', [cota('Em Acordo', '11-04-2026'), cota('Jurídico', '11-09-2026')])])],
        por_pagina=9)


def cadastro():
    return sila([pessoa(NOME_OF, 'Casa 02'),
                 pessoa('OUTRA PESSOA USUARIA', 'Casa 02', documento=CPF_B),
                 pessoa('PESSOA FICTICIA DUAS', 'Casa 21', nome_truncado=True, documento=CPF_B),
                 pessoa('PESSOA FICTICIA TRES', 'Casa 38', email='tres@exam', email_truncado=True,
                        tipo='Proprietário e Usuário')])


def linhas(tmp):
    w = load_workbook(next(tmp.rglob('TESTE_LOCAL_NAO_IMPORTAR.xlsx')))
    try:
        valores = list(w['Dados'].values)
    finally:
        w.close()
    return [dict(zip(valores[0], v)) for v in valores[1:]]


def test_perfil_prazo_30_linha_459_e_codigo_sila():
    p = PERFIS[PERFIL]
    assert (p['familia'], p['dias'], p['origem_regua']['linha'], p['sila_codigo'], p['politica_cadastro_condofy']) == (
        'condofy_pdf', 30, 459, 'OFRANCO', 'nome_e_unidade')


def test_reconhece_relatorio_e_tela_do_crm():
    assert reconhecer(cenario())[0]['id'] == PERFIL
    assert reconhecer(cadastro(), cadastro=True)[1:] == (PERFIL, LeitorPessoasSilaCondofy.formato_id)


def test_relatorio_em_paginas_sem_topo_e_total_partido():
    lote = LeitorCondofyDevedoresPDF().ler(cenario(), contexto=ctx())
    assert sorted(u.unidade_original for u in lote.unidades) == ['Casa 02', 'Casa 21', 'Casa 38']
    assert {p.nome for p in lote.pessoas} >= {'PESSOA FICTICIA DUAS LINHAS'}
    f = json.loads(next(r for r in lote.ressalvas if r.codigo == 'CONDOFY_FECHAMENTO_RECONCILIADO').valores_originais[0])
    assert (f['cotas'], f['unidades']) == (6, 3)


def test_total_partido_sem_a_linha_total_falha():
    def mutar(pi, conteudo):
        return [p for p in conteudo if (p[0], p[2]) != (27, 'Total')]
    with pytest.raises(ErroLeitura) as e:
        LeitorCondofyDevedoresPDF().ler(relatorio_paginado([(NORMAIS, [('Casa 02', NOME_OF, [cota('Normal', '11-10-2026')])])],
                                                           mutar=mutar), contexto=ctx())
    assert e.value.codigo == 'CONDOFY_TOTAL_DA_UNIDADE_INCOMPLETO'


def test_sila_registros_truncamentos_e_contagem():
    c = LeitorPessoasSilaCondofy('OFRANCO').ler(cadastro(), contexto=ctx())
    assert [(r.unidade, r.original['tipo'], r.original['nome_truncado'], bool(r.emails)) for r in c.registros] == [
        ('Casa 02', 'Usuário', False, True), ('Casa 02', 'Usuário', False, True),
        ('Casa 21', 'Usuário', True, True), ('Casa 38', 'Proprietário e Usuário', False, False)]
    assert [r.codigo for r in c.ressalvas].count('SILA_EMAIL_TRUNCADO_NAO_ATRIBUIDO') == 1
    with pytest.raises(ErroLeitura) as e:
        LeitorPessoasSilaCondofy('OFRANCO').ler(sila([pessoa(NOME_OF, 'Casa 02')], contagem=2), contexto=ctx())
    assert e.value.codigo == 'SILA_CONTAGEM_DE_PESSOAS_DIVERGENTE'


def test_sila_lista_paginada_no_sistema_falha():
    with pytest.raises(ErroLeitura) as e:
        LeitorPessoasSilaCondofy('OFRANCO').ler(sila([pessoa(NOME_OF, 'Casa 02')], paginas_crm=(1, 2)), contexto=ctx())
    assert e.value.codigo == 'SILA_LISTA_PAGINADA_NO_SISTEMA'


def test_sila_varias_paginas_impressas():
    pessoas = [pessoa(f'PESSOA {i:02d}', f'Casa {i:02d}') for i in range(1, 26)]
    c = LeitorPessoasSilaCondofy('OFRANCO').ler(sila(pessoas, por_pagina=12), contexto=ctx())
    assert len(c.registros) == 25


def test_prefixo_textual_sem_bloco_so_com_prefixos_explicitos():
    base = dict(bloco_original='', tipo='numerica', bloco_cedente='00', bloco_complemento='00', sem_prefixo_bloco=True)
    with pytest.raises(ValueError):
        FormatoTipoUnidade(**base)
    with pytest.raises(ValueError):
        FormatoTipoUnidade(**base, prefixo_original='casa ', prefixo_cedente='CASA', prefixo_complemento='CASA')
    FormatoTipoUnidade(**base, prefixo_original='Casa ', prefixo_cedente='CASA', prefixo_complemento='CASA')


def test_conversao_codigo_casa_e_documento_so_com_nome_igual(tmp_path):
    r = analisar(cenario(), PedidoDiagnostico(data_ref=BASE_OF, modo='A'), processamento_id='osorio_ficticio',
                 destino=tmp_path, cadastro=cadastro(), historico=(), estado_historico='nao_disponivel')
    assert r['perfil'] == PERFIL
    dividas = [l for l in linhas(tmp_path) if l['VL_PARCELA']]
    # 15/10: > 30 dias; 11-10 (4 dias) fica fora; 11-09-2026 tem 34 dias e entra.
    assert sorted((l['CEDENTE'], l['COMPLEMENTO'], l['NM_DIVIDA_CEDENTE'], l['CPF']) for l in dividas) == [
        ('CASA02-RESIDENCIAL OSORIO FRANCO', 'CASA02', 'COTA 03/2026', CPF_OF.replace('.', '').replace('-', '')),
        ('CASA02-RESIDENCIAL OSORIO FRANCO', 'CASA02', 'COTA 12/2025', CPF_OF.replace('.', '').replace('-', '')),
        ('CASA21-RESIDENCIAL OSORIO FRANCO', 'CASA21', 'COTA 08/2026', None),   # nome truncado: sem vínculo
        ('CASA38-RESIDENCIAL OSORIO FRANCO', 'CASA38', 'COTA 04/2026', CPF_OF.replace('.', '').replace('-', '')),
        ('CASA38-RESIDENCIAL OSORIO FRANCO', 'CASA38', 'COTA 09/2026', CPF_OF.replace('.', '').replace('-', ''))]
    assert {l['EMAIL1'] for l in dividas if l['COMPLEMENTO'] == 'CASA38'} == {None}   # e-mail truncado descartado


@pytest.mark.parametrize('condominio', ['auto', PERFIL])
def test_http_relatorio_e_crm(tmp_path, condominio):
    with TestClient(criar_app_efemero(area_temporaria=tmp_path), base_url=ORIGIN) as c:
        boot(c)
        r = c.post('/api/conversoes', data={'data_ref': BASE_OF.isoformat(), 'modo': 'A', 'condominio': condominio},
                   files={'inadimplencia': ('i.pdf', cenario()), 'cadastro': ('c.pdf', cadastro())})
        assert r.status_code == 200, r.text
    assert not list(tmp_path.iterdir())


def test_homologacao_diagnostica_registrada():
    h = PERFIS[PERFIL]['homologacao_diagnostico']
    assert (h['estado'], h['data'], h['importacao_easycollector']) == ('HOMOLOGADO_PELO_RESPONSAVEL', '2026-12-18', 'NAO_EXECUTADA')
