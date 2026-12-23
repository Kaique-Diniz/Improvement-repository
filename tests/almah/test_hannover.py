"""Condomínio Edifício Hannover (ALTERNATIVA ADM, AlmahCondos em PDF): somente documentos fictícios.

Variantes: inadimplência emitida com "Multas e Juros: Não" (sem colunas de encargos) e cadastro "PROPRIETÁRIOS".
Prazo 60 da régua; unidade "1001" -> BL00-UNI1001-HANNOVER; descrição COTA MM/AAAA do vencimento, sem número.
"""
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook

from conversor.readers.almah_pdf import (FORMATO_PROPRIETARIOS, FORMATO_SEM_ENCARGOS, LeitorAlmahInadimplenciaSemEncargos,
                                         LeitorAlmahProprietarios, identificar)
from conversor.readers.text_support import ContextoLeitura, ErroLeitura
from conversor.web.ephemeral import criar_app_efemero
from conversor.web.service import PERFIS, PedidoDiagnostico, analisar, reconhecer
from tests.web.test_classic_local import ORIGIN, boot
from .fixtures import (EMISSAO, NOME_CADASTRO, NOME_CURTO, boleto_simples, inadimplencia, inadimplencia_sem_encargos,
                       proprietario, proprietarios, venc)

PID = 'hannover'


def ctx():
    return ContextoLeitura(PERFIS[PID]['condominio_id'], 'adm_alternativa', 'x', 'teste', PID)


def ler(raw):
    return LeitorAlmahInadimplenciaSemEncargos(NOME_CURTO).ler(raw, contexto=ctx())


def linhas(tmp):
    w = load_workbook(tmp / 'TESTE_LOCAL_NAO_IMPORTAR.xlsx')
    try:
        valores = list(w['Dados'].values)
    finally:
        w.close()
    return [dict(zip(valores[0], v)) for v in valores[1:]]


def test_perfil_alternativa_prazo_60_linha_421():
    p = PERFIS[PID]
    assert (p['familia'], p['dias'], p['origem_regua']['linha'], p['nome_impresso'], p['nome_impresso_cadastro'],
            p['almah_variantes']) == ('almah_pdf', 60, 421, NOME_CURTO, NOME_CADASTRO,
                                      {'inadimplencia': 'sem_encargos', 'cadastro': 'proprietarios'})


def test_reconhece_nome_curto_e_nome_do_cadastro():
    assert identificar(inadimplencia_sem_encargos()) == (NOME_CURTO, 'inadimplencia')
    assert identificar(proprietarios()) == (NOME_CADASTRO, 'cadastro')
    perfil, pid, formato = reconhecer(inadimplencia_sem_encargos())
    assert (pid, formato) == (PID, FORMATO_SEM_ENCARGOS)
    assert reconhecer(proprietarios(), cadastro=True)[1:] == (PID, FORMATO_PROPRIETARIOS)


def test_sem_encargos_multa_e_juros_ausentes_e_competencia():
    b, = ler(inadimplencia_sem_encargos()).boletos
    assert (b.identificador, b.composicao.total_original, b.multa, b.juros, b.competencia) == (
        '400001', Decimal('500.00'), None, None, f'{venc(70):%Y-%m}')


def test_segunda_pagina_sem_cabecalho_de_colunas_e_subtotais():
    raw = inadimplencia_sem_encargos([[[boleto_simples('1001', '400001'), boleto_simples('1001', '400002', 100)]],
                                      [[boleto_simples('1002', '400003')]]])
    lote = ler(raw)
    assert [b.identificador for b in lote.boletos] == ['400001', '400002', '400003']
    with pytest.raises(ErroLeitura) as e:
        ler(inadimplencia_sem_encargos([[[boleto_simples()]], [[boleto_simples('1002', '400003')]]],
                                       admin_pagina2=((299.5, 820.2, 'OUTRA ADMINISTRADORA'),)))
    assert e.value.codigo == 'ALMAH_CABECALHO_DE_PAGINA_INVALIDO'


@pytest.mark.parametrize('kwargs,codigo', [
    (dict(filtro='Sim'), 'ALMAH_FILTRO_DE_ENCARGOS_INCOMPATIVEL'),
    (dict(registros=3), 'ALMAH_CONTAGEM_DE_REGISTROS_DIVERGENTE'),
    (dict(paginas=[[[boleto_simples(pagto='10.00', total='490.00')]]]), 'ALMAH_BOLETO_COM_PAGAMENTO_NAO_SUPORTADO'),
    (dict(paginas=[[[boleto_simples(total='510.00')]]]), 'ALMAH_TOTAL_DO_BOLETO_DIVERGENTE'),
])
def test_falha_fechada(kwargs, codigo):
    with pytest.raises(ErroLeitura) as e:
        ler(inadimplencia_sem_encargos(**kwargs))
    assert e.value.codigo == codigo


def test_variante_com_encargos_nao_e_lida_como_sem_encargos():
    with pytest.raises(ErroLeitura):
        ler(inadimplencia(nome=NOME_CURTO))


def test_proprietarios_nome_quebrado_documento_telefone_com_espaco():
    cad = LeitorAlmahProprietarios(NOME_CADASTRO).ler(
        proprietarios([proprietario(), proprietario('1002', ('OUTRA PESSOA',), '11.222.333/0001-81', fone='', email='')]),
        contexto=ctx())
    assert cad.unidades_lidas == ('1001', '1002')
    a, b = cad.pessoas
    assert (a.nome, a.documento.valor, [(t.ddd, t.numero) for t in a.telefones], a.emails) == (
        'PESSOA FICTICIA PROPRIETARIA', '11144477735', [('67', '999990001')], ('pessoa.ficticia@example.invalid',))
    assert (b.nome, b.documento.tipo, b.documento.valor, b.telefones, b.emails) == (
        'OUTRA PESSOA', 'cnpj', '11222333000181', (), ())
    with pytest.raises(ErroLeitura) as e:
        LeitorAlmahProprietarios(NOME_CADASTRO).ler(proprietarios(registros=2), contexto=ctx())
    assert e.value.codigo == 'ALMAH_CADASTRO_CONTAGEM_DIVERGENTE'


def test_conversao_prazo_60_e_cota_do_vencimento(tmp_path):
    raw = inadimplencia_sem_encargos([[[boleto_simples('1001', '400001', 61), boleto_simples('1001', '400002', 60),
                                        boleto_simples('1001', '400003', 120, orig='450.00')]]])
    r = analisar(raw, PedidoDiagnostico(data_ref=EMISSAO, modo='A'), processamento_id='hannover_ficticio',
                 destino=tmp_path, cadastro=proprietarios(), historico=(), estado_historico='nao_disponivel')
    assert r['perfil'] == PID
    dividas = [[l['CEDENTE'], l['COMPLEMENTO'], l['NM_DIVIDA_CEDENTE'], l['VL_PARCELA'], l['NOME'], l['CPF'],
                l['NM_CEDENTE_CEDENTE'], l['PRODUTO_CEDENTE']] for l in linhas(tmp_path) if l['VL_PARCELA']]
    # 60 dias exatos não passam (> 60).
    comum = ['PESSOA FICTICIA PROPRIETARIA', '11144477735', 'ALTERNATIVA ADM', 'CONDOMINIO EDIFICIO HANNOVER']
    assert sorted(dividas, key=lambda d: d[2][-4:] + d[2][5:7]) == [
        ['BL00-UNI1001-HANNOVER', 'BL00-UNI1001', f'COTA {venc(120):%m/%Y}', 450.0, *comum],
        ['BL00-UNI1001-HANNOVER', 'BL00-UNI1001', f'COTA {venc(61):%m/%Y}', 500.0, *comum]]


@pytest.mark.parametrize('condominio', ['auto', PID])
def test_http_inadimplencia_e_cadastro(tmp_path, condominio):
    with TestClient(criar_app_efemero(area_temporaria=tmp_path), base_url=ORIGIN) as c:
        boot(c)
        r = c.post('/api/conversoes', data={'data_ref': EMISSAO.isoformat(), 'modo': 'A', 'condominio': condominio},
                   files={'inadimplencia': ('i.pdf', inadimplencia_sem_encargos()), 'cadastro': ('c.pdf', proprietarios())})
        assert r.status_code == 200, r.text
    assert not list(tmp_path.iterdir())


def test_homologacao_diagnostica_registrada():
    h = PERFIS[PID]['homologacao_diagnostico']
    assert (h['estado'], h['data'], h['importacao_easycollector']) == ('HOMOLOGADO_PELO_RESPONSAVEL', '2026-12-18', 'NAO_EXECUTADA')
