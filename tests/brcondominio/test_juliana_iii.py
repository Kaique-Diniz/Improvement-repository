"""Condomínio Residencial Juliana III - 2ª Etapa (BRCondomínio, ADICON): somente documentos fictícios.

Unidades impressas "101 BL D", proprietário com rótulo "Proprietário(a)", endereço de
correspondência no cadastro e títulos com pagamento e saldo residual (retidos)."""
from datetime import timedelta

import pytest
from openpyxl import load_workbook

from conversor.application.brcondominio import associar
from conversor.domain.juliana_iii import complemento_unidade
from conversor.readers.brcondominio_pdf import LeitorBRCondominioDebitos, LeitorBRCondominioUnidades
from conversor.readers.text_support import ContextoLeitura, ErroLeitura
from conversor.web.service import PERFIS, PedidoDiagnostico, analisar, reconhecer
from . import fixtures
from .fixtures import CPF, GERADO, OUTRO_CPF, debitos, pessoa, titulo, unidades

PERFIL = 'juliana_iii_2_etapa'
NOME = 'CONDOMINIO RESIDENCIAL JULIANA III'
UNIDADE = '101 BL D'


@pytest.fixture(autouse=True)
def nome_impresso(monkeypatch):
    monkeypatch.setattr(fixtures, 'NOME_COND', NOME)


def ctx():
    return ContextoLeitura('condominio_juliana_iii_2_etapa', 'adm_adicon', 'x', 'teste', PERFIL)


def com_endereco(p):
    return p + ['Endereço: RUA FICTICIA, 1 CENTRO CIDADE FICTICIA AM 69000000']


def cadastro():
    return unidades([(UNIDADE, [com_endereco(pessoa(tipo='Proprietário(a)')),
                                pessoa(nome='MORADOR FICTICIO', tipo='Morador', documento='529.982.247-25')])])


def linhas_xlsx(tmp_path):
    ws = load_workbook(tmp_path / 'TESTE_LOCAL_NAO_IMPORTAR.xlsx').active
    cab = [c.value for c in ws[1]]
    return [dict(zip(cab, [c.value for c in r])) for r in ws.iter_rows(min_row=2)]


def test_perfil_brcondominio_adicon_prazo_30():
    p = PERFIS[PERFIL]
    assert (p['familia'], p['administradora_id'], p['nome_impresso'], p['dias']) == (
        'brcondominio_pdf', 'adm_adicon', NOME, 30)
    assert p['brcondominio_tipos_proprietario'] == ['Proprietário(a)']


@pytest.mark.parametrize('unidade,esperado', [('101 BL D', 'BLD-UNI0101'), ('304 BL L', 'BLL-UNI0304'),
                                              ('203 BL H', 'BLH-UNI0203')])
def test_codificacao_do_template(unidade, esperado):
    assert complemento_unidade(unidade) == esperado


@pytest.mark.parametrize('unidade', ['101 BL C', '101 BL M', '105 BL D', '401 BL D', '101 BL DD', '101BL D',
                                     'Administracao Juliana', 'T1302'])
def test_unidade_fora_do_padrao_nao_e_codificada(unidade):
    with pytest.raises(ValueError):
        complemento_unidade(unidade)


def test_leitor_aceita_unidade_com_bloco_impresso():
    lote = LeitorBRCondominioDebitos(NOME).ler(debitos([[titulo(unidade=UNIDADE), titulo('10000002', unidade='204 BL J')]]),
                                               contexto=ctx())
    assert [u.unidade_original for u in lote.unidades] == [UNIDADE, '204 BL J']
    assert {u.bloco_original for u in lote.unidades} == {''}  # texto preservado, sem dividir bloco


def test_titulo_pago_com_saldo_residual_fica_retido_com_auditoria():
    pago = titulo('10000002', unidade=UNIDADE, valor='300.00', multa='0', juros='0', pagamento='30/11/2026',
                  pago='306.99', devido_pagamento='308.17')
    lote = LeitorBRCondominioDebitos(NOME).ler(debitos([[titulo(unidade=UNIDADE), pago]]), contexto=ctx())
    (nota,) = [r for r in lote.ressalvas if r.codigo == 'BRC_TITULO_PAGO_COM_SALDO_RESIDUAL']
    assert nota.gravidade == 'critico' and nota.registro_id == lote.boletos[1].id
    assert '"devido": "1.18"' in nota.valores_originais[0] and '"pago": "306.99"' in nota.valores_originais[0]
    assert lote.boletos[1].composicao.total_original == 300 and lote.boletos[1].juros == 0


@pytest.mark.parametrize('kw', [dict(pagamento='30/11/2026'), dict(pago='306.99', devido_pagamento='308.17'),
                                dict(pagamento='30/11/2026', pago='308.17', devido_pagamento='306.99', devido='1.18')])
def test_pagamento_incompleto_ou_incoerente_bloqueia(kw):
    t = titulo(unidade=UNIDADE, multa='0', juros='0', **kw)
    with pytest.raises(ErroLeitura) as erro:
        LeitorBRCondominioDebitos(NOME).ler(debitos([[t]]), contexto=ctx())
    assert erro.value.codigo in ('BRC_TITULO_COM_PAGAMENTO_NAO_SUPORTADO', 'BRC_DEVIDO_DIVERGENTE')


def test_cadastro_preserva_endereco_de_correspondencia_so_na_auditoria():
    cad = LeitorBRCondominioUnidades(NOME).ler(cadastro(), contexto=ctx())
    assert [p.tipo for p in cad.pessoas] == ['Proprietário(a)', 'Morador']
    originais = [r.valores_originais[0] for r in cad.ressalvas if r.codigo == 'BRC_CADASTRO_ORIGINAL']
    assert 'RUA FICTICIA' in originais[0] and 'Endereço' not in originais[1]


def test_rotulo_de_proprietario_vem_do_perfil():
    lote = LeitorBRCondominioDebitos(NOME).ler(debitos([[titulo(unidade=UNIDADE)]]), contexto=ctx())
    cad = LeitorBRCondominioUnidades(NOME).ler(cadastro(), contexto=ctx())
    _, _, resumo, revisao = associar(lote, cad)  # padrão "Proprietário" não reconhece "Proprietário(a)"
    assert resumo['unidades_associadas'] == 0 and revisao[0]['motivo'] == 'BRC_PROPRIETARIO_AUSENTE'
    _, pessoas, resumo, _ = associar(lote, cad, tipos_proprietario=('Proprietário(a)',))
    assert resumo['unidades_associadas'] == 1 and next(iter(pessoas.values())).documento.valor == CPF != OUTRO_CPF


def test_reconhecimento_pelo_nome_impresso():
    assert reconhecer(debitos([[titulo(unidade=UNIDADE)]]))[0]['id'] == PERFIL
    assert reconhecer(cadastro(), cadastro=True)[0]['id'] == PERFIL


def test_conversao_prazo_30_codigos_proprietario_e_pago_retido(tmp_path):
    raw = debitos([[titulo('10000001', unidade=UNIDADE, dias=31), titulo('10000002', unidade=UNIDADE, dias=30),
                    titulo('10000003', unidade=UNIDADE, dias=40, valor='300.00', multa='0', juros='0',
                           pagamento='30/11/2026', pago='306.99', devido_pagamento='308.17')]])
    resultado = analisar(raw, PedidoDiagnostico(data_ref=GERADO, modo='A'), processamento_id='jl_ficticio',
                         destino=tmp_path, cadastro=cadastro(), historico=(), estado_historico='nao_disponivel')
    assert resultado['perfil'] == PERFIL
    (linha,) = linhas_xlsx(tmp_path)  # 30 dias exatos não passam (> 30); o pago fica retido
    venc = GERADO - timedelta(days=31)
    assert linha['NM_DIVIDA_CEDENTE'] == f'COTA {venc:%m/%Y} - 1'
    assert linha['CEDENTE'] == linha['NM_CONTRATO_CEDENTE'] == 'BLD-UNI0101-RESIDENCIAL JULIANA III'
    assert (linha['COMPLEMENTO'], linha['NM_CEDENTE_CEDENTE'], linha['PRODUTO_CEDENTE']) == (
        'BLD-UNI0101', 'ADICON', 'CONDOMINIO RESIDENCIAL JULIANA III - 2 ETAPA')
    assert (linha['NOME'], linha['CPF']) == ('PESSOA FICTICIA PROPRIETARIA', CPF)
    assert 'BRC_TITULO_PAGO_COM_SALDO_RESIDUAL' in {o['codigo'] for o in resultado['ocorrencias']}
