"""Edifício Bahia (FA CONDOMINIAL, Superlógica XLSX, unidade "101 A"): somente documentos fictícios."""
from collections import Counter
from decimal import Decimal

import pytest
from openpyxl import load_workbook

from conversor.readers.superlogica_xlsx import LeitorSuperlogica003A, LeitorSuperlogica045A
from conversor.readers.text_support import ContextoLeitura, ErroLeitura
from conversor.web.service import PedidoDiagnostico, analisar, reconhecer
from .fixtures import BASE, CPF, NOME, contato, contatos, inadimplentes, lancamento

NOME_IMPRESSO, CODIGO = 'COND. BAHIA ', '73'


def bahia(unidades=None, **kw):
    unidades = unidades if unidades is not None else [('101 A', f'{NOME} (386 )', [lancamento()])]
    return inadimplentes(unidades, nome=NOME_IMPRESSO, codigo=CODIGO, **kw)


def cadastro(registros=None):
    return contatos(registros if registros is not None else [contato('101 A')], nome=NOME_IMPRESSO, codigo=CODIGO)


def ctx():
    return ContextoLeitura('condominio_edificio_bahia', 'fa_condominial', 'x', 'teste', 'edificio_bahia')


def executar(tmp_path, raw, cad=None, modo='A'):
    return analisar(raw, PedidoDiagnostico(data_ref=BASE, modo=modo), processamento_id='bahia_ficticio',
                    destino=tmp_path, cadastro=cad, historico=(), estado_historico='nao_disponivel')


def linhas_xlsx(tmp_path):
    ws = load_workbook(tmp_path / 'TESTE_LOCAL_NAO_IMPORTAR.xlsx').active
    cab = [c.value for c in ws[1]]
    return [dict(zip(cab, [c.value for c in r])) for r in ws.iter_rows(min_row=2)]


def test_unidade_numero_letra_com_codigo_interno_preservado_na_auditoria():
    lote = LeitorSuperlogica003A(NOME_IMPRESSO, CODIGO, 'numero_letra').ler(bahia(), contexto=ctx())
    u = lote.unidades[0]
    assert (u.bloco_original, u.unidade_original) == ('A', '101')
    assert lote.pessoas[0].nome == NOME
    original = next(r for r in lote.ressalvas if r.codigo == 'SL_UNIDADE_ORIGINAL')
    assert original.valores_originais == (f'101 A  - {NOME} (386 )',)


def test_unidade_fora_do_padrao_e_lida_como_texto_com_alerta_critico():
    lote = LeitorSuperlogica003A(NOME_IMPRESSO, CODIGO, 'numero_letra').ler(bahia([
        ('AL', 'CONDOMINIO FICTICIO (530 )', [lancamento()]),
        ('Vaga Garag 103-H', 'PESSOA FICTICIA', [lancamento('10/08/26', '08/2026', 9000002)])]), contexto=ctx())
    assert sorted((u.bloco_original, u.unidade_original) for u in lote.unidades) == [('', 'AL'), ('', 'Vaga Garag 103-H')]
    alertas = [r for r in lote.ressalvas if r.codigo == 'SL_UNIDADE_FORA_DO_PADRAO_DOCUMENTADO']
    assert len(alertas) == 2 and {r.gravidade for r in alertas} == {'critico'}


def test_formato_padrao_solar_nao_aceita_unidade_numero_letra():
    with pytest.raises(ErroLeitura) as erro:
        LeitorSuperlogica003A(NOME_IMPRESSO, CODIGO).ler(bahia(), contexto=ctx())
    assert erro.value.codigo == 'SL_LANCAMENTO_FORA_DE_SEQUENCIA'
    with pytest.raises(ErroLeitura) as erro:
        LeitorSuperlogica003A(NOME_IMPRESSO, CODIGO, 'inventado')
    assert erro.value.codigo == 'SL_FORMATO_DE_UNIDADE_NAO_CONFIGURADO'


def test_contatos_associam_somente_proprietario_com_unidade_no_padrao():
    cad = LeitorSuperlogica045A(NOME_IMPRESSO, CODIGO, 'numero_letra').ler(cadastro([
        contato('101 A'), contato('102 A', 'DEPENDENTE FICTICIO', tipo='Dependente'),
        contato('Vaga Garag 103-H', 'OUTRA PESSOA FICTICIA'), contato('AL', 'CONDOMINIO FICTICIO')]), contexto=ctx())
    assert [(u.bloco_original, u.unidade_original) for u in cad.unidades] == [('A', '101')]
    assert cad.pessoas[0].evidencias_documentais[0].documento.valor == CPF
    assert Counter(r.codigo for r in cad.ressalvas)['SL_CONTATO_NAO_ASSOCIAVEL'] == 3


def test_reconhecimento_pelo_nome_e_codigo_impressos():
    perfil, codigo, leitor = reconhecer(bahia())
    assert (perfil['id'], codigo, leitor) == ('edificio_bahia', '73', 'superlogica_inadimplentes_xlsx_v1')
    perfil, _, leitor = reconhecer(cadastro(), cadastro=True)
    assert (perfil['id'], leitor) == ('edificio_bahia', 'superlogica_contatos_xlsx_v1')


def test_conversao_a_codifica_blo_uni_e_retem_unidade_fora_do_padrao(tmp_path):
    raw = bahia([
        ('101 A', f'{NOME} (386 )', [lancamento('10/08/26', '08/2026', 9000002), lancamento('22/09/26', '09/2026', 9000003),
                                     lancamento('10/07/26', '07/2026', 9000001)]),
        ('AL', 'CONDOMINIO FICTICIO (530 )', [lancamento('10/07/26', '07/2026', 9000004)])])
    resultado = executar(tmp_path, raw, cadastro())
    assert resultado['perfil'] == 'edificio_bahia'
    linhas = linhas_xlsx(tmp_path)
    # 22/09 com 30 dias na data de referência 22/10: não selecionado (regra estritamente > 30); AL retida.
    assert [(r['NM_DIVIDA_CEDENTE'], r['NU_PARCELA']) for r in linhas] == [('COTA 07/2026 - 1', 1), ('COTA 08/2026 - 2', 2)]
    r = linhas[0]
    assert r['CEDENTE'] == r['NM_CONTRATO_CEDENTE'] == 'BLOA-UNI0101-CONDOMINIO EDIFICIO BAHIA'
    assert r['COMPLEMENTO'] == 'BLOA-UNI0101'
    assert r['NM_CEDENTE_CEDENTE'] == 'FA CONDOMINIAL' and r['PRODUTO_CEDENTE'] == 'CONDOMINIO EDIFICIO BAHIA'
    assert r['CPF'] == CPF and Decimal(str(r['VL_PARCELA'])) == Decimal('300.00')
    assert not any('AL' == str(x['COMPLEMENTO']).rsplit('/', 1)[-1] for x in linhas)


def test_conversao_b_gera_linha_cadastral_para_unidade_sem_divida_no_prazo(tmp_path):
    raw = bahia([('101 A', NOME, [lancamento()]),
                 ('204 J', 'OUTRA PESSOA FICTICIA', [lancamento('10/10/26', '10/2026', 9000009)])])
    executar(tmp_path, raw, modo='B')
    linhas = linhas_xlsx(tmp_path)
    assert Counter((r['COMPLEMENTO'], bool(r['VL_PARCELA'])) for r in linhas) == Counter({
        ('BLOA-UNI0101', True): 1, ('BLOJ-UNI0204', False): 1})


def test_anotacao_de_ordem_apos_telefone_nao_vira_digito_nem_ddd():
    cad = LeitorSuperlogica045A(NOME_IMPRESSO, CODIGO, 'numero_letra').ler(cadastro([
        contato('101 A', telefone='', celular='9 9999-0001(1)'),
        contato('102 A', 'OUTRA PESSOA FICTICIA', telefone='(92) 3333-4444 (2)', celular='9999-0002 (3)')]), contexto=ctx())
    a, b = cad.pessoas
    assert [(t.ddd, t.numero) for t in a.contato.telefones] == [('', '999990001')]
    assert [(t.ddd, t.numero) for t in b.contato.telefones] == [('92', '33334444'), ('', '99990002')]
    codigos = Counter(r.codigo for r in cad.ressalvas)
    assert codigos['SL_ANOTACAO_DE_TELEFONE_SEPARADA'] == 2 and codigos['TELEFONE_INVALIDO_OU_SEM_DDD'] == 0
