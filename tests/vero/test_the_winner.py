"""The Winner (LELLO_2): relatório de cotas Vero + Relatório de Unidades - Completo em XLSX. Só dados fictícios."""
from dataclasses import replace
from io import BytesIO

import pytest
from openpyxl import Workbook, load_workbook

from conversor.adapters.document_probe import LimitesSondagem, SondadorLocal
from conversor.readers.text_support import ContextoLeitura, ErroLeitura
from conversor.readers.unidades_completo_xlsx import FORMATO, LeitorUnidadesCompletoXLSX
from conversor.web.service import PERFIS, PedidoDiagnostico, analisar, reconhecer
from .fixtures import CPF, NOME, OUTRO_CPF, REF, financeiro, recibo

PID = 'the_winner'
REF_WINNER = '10665 - CONDOMINIO EDIFICIO THE WINNER'
COND = '1117 - CONDOMINIO EDIFICIO THE WINNER'
CNPJ_CONDOMINIO = '11.222.333/0001-81'


def winner(grupos=None, **kw):
    return financeiro(grupos if grupos is not None else [('000012', NOME, [recibo(dias=61)])], referencia=REF_WINNER, **kw)


def unidade(codigo='000012', nome=NOME, cpf=CPF, *, quebra=False, bloco='0'):
    """Ficha de uma unidade (lista de linhas {coluna: valor}); `quebra` reparte a ficha em duas páginas."""
    cab = {3: f'Bloco: {bloco}', 21: 'Unidade:', 24: f'{codigo} - {nome}', 130: 'Código do cliente: 900001'}
    linhas = [cab, {37: 'Endereço de cobrança'}, {5: 'A/C:', 126: 'Tipo de correspondência: Prédio'},
              {5: 'Endereço: Rua Ficticia 1 - Bairro Ficticio - Cidade - SP - CEP: 00000-000'},
              {36: 'Dados pessoais'}, {5: 'Tipo de pessoa: Física', 30: f'CPF: {cpf}', 126: 'Data de nascimento:'}]
    if quebra:
        linhas.append(None)  # quebra de página no meio de "Dados pessoais"
        linhas.append(cab)
    linhas += [{5: 'Tipo de identidade:', 30: 'Órgão emissor:'},
               {34: 'Telefone/e-mail da unidade'}, {6: 'E-mail - unidade@exemplo.invalid'},
               {34: 'Telefone/e-mail do cliente'},
               {6: 'Celular - 11-98765-4321', 61: 'E-mail - titular@exemplo.invalid'},
               {36: 'Dados gerais'},
               {5: 'Dados do pagador', 30: 'Tipo de pessoa: Física', 126: f'CPF: {OUTRO_CPF}'},
               {5: 'Observações:'}]
    return linhas


def cadastro(fichas=None, *, condominio=COND, total=None):
    fichas = fichas if fichas is not None else [unidade()]
    paginas, atual = [], []
    for ficha in fichas:
        for linha in ficha:
            if linha is None:
                paginas.append(atual)
                atual = []
            else:
                atual.append(linha)
    resumo = [{9: 'Quantidade de Unidade por tipo de endereçamento'},
              {8: 'Total de Unidade', 23: str(len(fichas) if total is None else total), 27: 'Total de Unidade', 92: '0'}]
    paginas.append(atual + resumo)
    wb = Workbook(); ws = wb.active; ws.title = 'Page 1'; n = 1
    for pagina in paginas:
        for linha in [{18: 'Relatório de Unidades - Completo'}, {3: f'Condomínio: {condominio}', 134: f'CNPJ: {CNPJ_CONDOMINIO}'},
                      {3: 'Endereço: Rua do Condominio Ficticio, 1 - Bairro - Cidade - SP - CEP: 00000-000'}] + pagina + [
                      {57: 'Emitido em 20/11/2026 10:00'}]:
            n += 2
            for coluna, valor in linha.items():
                ws.cell(n, coluna, valor)
    bio = BytesIO(); wb.save(bio)
    return bio.getvalue()


def ler(raw):
    return LeitorUnidadesCompletoXLSX().ler(raw, contexto=ContextoLeitura('cond_lello_the_winner', 'lello_2', FORMATO,
                                                                          'teste', PID))


def test_reconhecimento_financeiro_e_cadastro_e_prazo_da_regua():
    perfil, _, _ = reconhecer(winner())
    assert perfil['id'] == PID and perfil['identificacao_diagnostica'] == 'referencia_impressa_no_documento'
    assert perfil['dias'] == 60 and perfil['origem_regua']['linha'] == 666
    perfil, _, leitor = reconhecer(cadastro(), cadastro=True)
    assert (perfil['id'], leitor) == (PID, FORMATO)
    assert perfil['identificacao_diagnostica'] == 'condominio_impresso_no_cadastro'


def test_somente_titular_e_lido_sem_terceiros_nem_cnpj_do_condominio():
    lote = ler(cadastro())
    [u], [p] = lote.unidades, lote.pessoas
    assert (u.bloco_original, u.unidade_original) == ('', '000012') and p.nome == NOME
    assert (p.documento.tipo, p.documento.valor) == ('cpf', CPF)
    assert [(t.ddd, t.numero) for t in p.contato.telefones] == [('11', '987654321')]
    assert p.contato.emails == ('titular@exemplo.invalid',)  # e-mail da unidade e CPF do pagador não entram
    assert [e.documento.valor for e in p.evidencias_documentais] == [CPF]


def test_ficha_que_continua_na_pagina_seguinte_preserva_a_secao():
    lote = ler(cadastro([unidade(quebra=True), unidade('000064', 'Outra Pessoa Ficticia', OUTRO_CPF)]))
    assert [(p.nome, p.documento.valor, p.contato.emails) for p in lote.pessoas] == [
        (NOME, CPF, ('titular@exemplo.invalid',)), ('Outra Pessoa Ficticia', OUTRO_CPF, ('titular@exemplo.invalid',))]


@pytest.mark.parametrize(('raw', 'codigo'), [
    (lambda: cadastro(condominio='1118 - CONDOMINIO EDIFICIO OUTRO'), 'UNIDADES_XLSX_IDENTIDADE_DIVERGENTE'),
    (lambda: cadastro(total=2), 'UNIDADES_XLSX_CONTAGEM_UNIDADES_DIVERGENTE'),
    (lambda: cadastro([unidade(bloco='1')]), 'UNIDADES_XLSX_BLOCO_SEM_CORRESPONDENCIA_DOCUMENTAL'),
    (lambda: cadastro([unidade(), unidade()]), 'UNIDADES_XLSX_UNIDADE_DUPLICADA'),
])
def test_bloqueios_estruturais(raw, codigo):
    with pytest.raises(ErroLeitura) as erro:
        ler(raw())
    assert erro.value.codigo == codigo


def test_planilha_diagramada_larga_e_quase_vazia_passa_na_sondagem():
    wb = Workbook(); ws = wb.active
    ws.cell(1, 1, 'Relatório de Unidades - Completo'); ws.cell(1500, 150, 'fim')  # grade 225 mil, 2 preenchidas
    bio = BytesIO(); wb.save(bio)
    assert not SondadorLocal().sondar(bio.getvalue(), arquivo_id='cadastro').bloqueios
    limitada = SondadorLocal(replace(LimitesSondagem(), celulas=1)).sondar(bio.getvalue(), arquivo_id='cadastro')
    assert limitada.bloqueios


def _linhas(tmp_path):
    ws = load_workbook(tmp_path / 'TESTE_LOCAL_NAO_IMPORTAR.xlsx').active
    cab = [c.value for c in ws[1]]
    return [dict(zip(cab, [c.value for c in r])) for r in ws.iter_rows(min_row=2)]


def test_conversao_associa_somente_nome_concordante(tmp_path):
    raw = winner([('000012', NOME, [recibo(900001, dias=61), recibo(900002, dias=60)]),
                  ('000064', 'Nome Financeiro Ficticio', [recibo(900003, dias=90)])])
    cad = cadastro([unidade(), unidade('000064', 'Nome Cadastral Diferente', OUTRO_CPF)])
    resultado = analisar(raw, PedidoDiagnostico(data_ref=REF, modo='A'), processamento_id='winner_ficticio',
                         destino=tmp_path, cadastro=cad, historico=(), estado_historico='nao_disponivel')
    assert resultado['perfil'] == PID
    linhas = _linhas(tmp_path)
    assert [(r['CEDENTE'], r['NOME'], r['CPF'], r['EMAIL1']) for r in linhas] == [
        ('BL00-UNI0012-THE WINNER', NOME, CPF, 'titular@exemplo.invalid'),
        ('BL00-UNI0064-THE WINNER', 'Nome Financeiro Ficticio', None, None)]
    assert linhas[0]['NM_DIVIDA_CEDENTE'].startswith('COTA ') and linhas[0]['NM_DIVIDA_CEDENTE'].endswith(' - 1')
    assert {(r['NM_CEDENTE_CEDENTE'], r['PRODUTO_CEDENTE']) for r in linhas} == {('LELLO_2', 'THE WINNER')}


def test_homologacao_diagnostica_registrada():
    h = PERFIS[PID]['homologacao_diagnostico']
    assert (h['estado'], h['data'], h['importacao_easycollector']) == ('HOMOLOGADO_PELO_RESPONSAVEL', '2026-12-16', 'NAO_EXECUTADA')
