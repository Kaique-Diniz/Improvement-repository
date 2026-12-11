"""Solar das Dunas (GRUPO SOLUÇÃO & CIA_2, Superlógica XLSX): somente documentos fictícios."""
from collections import Counter
from datetime import date
from decimal import Decimal
import json

import pytest
from openpyxl import load_workbook

from conversor.domain.solar_dunas import complemento_unidade
from conversor.readers.superlogica_xlsx import LeitorSuperlogica003A, LeitorSuperlogica045A
from conversor.readers.text_support import ContextoLeitura, ErroLeitura
from conversor.web.service import PedidoDiagnostico, analisar, reconhecer
from .fixtures import BASE, CPF, NOME, contato, contatos, inadimplentes, lancamento


def ctx():
    return ContextoLeitura('condominio_solar_das_dunas', 'grupo_solucao_2', 'x', 'teste', 'solar_das_dunas')


def ler(raw):
    return LeitorSuperlogica003A('Solar das Dunas', '1062').ler(raw, contexto=ctx())


def ler_contatos(raw):
    return LeitorSuperlogica045A('Solar das Dunas', '1062').ler(raw, contexto=ctx())


def executar(tmp_path, raw=None, cad=None, modo='A', ref=BASE):
    return analisar(raw if raw is not None else inadimplentes(), PedidoDiagnostico(data_ref=ref, modo=modo),
                    processamento_id='solar_ficticio', destino=tmp_path, cadastro=cad, historico=(),
                    estado_historico='nao_disponivel')


def linhas_xlsx(tmp_path):
    ws = load_workbook(tmp_path / 'TESTE_LOCAL_NAO_IMPORTAR.xlsx').active
    cab = [c.value for c in ws[1]]
    return [dict(zip(cab, [c.value for c in r])) for r in ws.iter_rows(min_row=2)]


def test_principal_e_valor_original_com_encargos_separados_e_competencia_comprovada():
    lote = ler(inadimplentes([('004-R BLOCO 01', NOME, [lancamento(), lancamento('10/08/26', '08/2026', 9000002)])]))
    u = lote.unidades[0]
    assert (u.bloco_original, u.unidade_original) == ('01', '004-R')
    b = next(b for b in lote.boletos if b.identificador == '9000001')
    assert b.composicao.total_original == Decimal('300.00') and b.competencia == '2026-09'
    assert (b.juros, b.multa, b.correcao) == (Decimal('3.00'), Decimal('6.00'), Decimal('0.50'))
    assert lote.pessoas[0].nome == NOME
    original = json.loads(next(r for r in lote.ressalvas if r.codigo == 'SL_LANCAMENTO_ORIGINAL'
                               and r.registro_id == b.id).valores_originais[0])
    assert original['Honorários'] == '0,00' and original['Total'] == '309,50'


@pytest.mark.parametrize('mutar,codigo', [
    (lambda s: s.cell(row=6, column=5, value='999,00'), 'SL_TOTAL_DO_LANCAMENTO_DIVERGENTE'),
    (lambda s: s.cell(row=7, column=5, value='1,00'), 'SL_TOTAL_UNIDADE_DIVERGENTE'),
    (lambda s: s.cell(row=8, column=3, value='1,00'), 'SL_FECHAMENTO_DIVERGENTE'),
    (lambda s: s.cell(row=1, column=1, value='003A Outro Condominio (1062)'), 'SL_IDENTIDADE_DIVERGENTE'),
    (lambda s: s.cell(row=7, column=4, value='Subtotal'), 'SL_VENCIMENTO_INVALIDO'),
    (lambda s: s.delete_rows(5), 'SL_LANCAMENTO_FORA_DE_SEQUENCIA'),
])
def test_divergencias_bloqueiam_a_leitura(mutar, codigo):
    with pytest.raises(ErroLeitura) as erro:
        ler(inadimplentes(mutar=mutar))
    assert erro.value.codigo == codigo


def test_codigo_de_boleto_repetido_bloqueia():
    with pytest.raises(ErroLeitura) as erro:
        ler(inadimplentes([('004 BLOCO 01', NOME, [lancamento(), lancamento('10/08/26', '08/2026')])]))
    assert erro.value.codigo == 'SL_CODIGO_REPETIDO'


@pytest.mark.parametrize('bloco,unidade,esperado', [
    ('01', '004', 'BL1-UNI0004'), ('05', '203', 'BL5-UNI0203'), ('01', '004-R', 'BL1-UNI004R')])
def test_codificacao_documental(bloco, unidade, esperado):
    assert complemento_unidade(bloco, unidade) == esperado


@pytest.mark.parametrize('bloco,unidade', [('06', '004'), ('01', '0004'), ('01', '004-A'), ('1', '004')])
def test_formato_nao_documentado_nao_e_codificado(bloco, unidade):
    with pytest.raises(ValueError):
        complemento_unidade(bloco, unidade)


def test_contatos_por_unidade_telefones_e_documento_como_evidencia():
    cad = ler_contatos(contatos([contato(), contato('005 BLOCO 01', 'OUTRA PESSOA FICTICIA', telefone='3333-4444',
                                                    celular='sem numero', documento=1144477735),
                                 contato('00 00', 'LINHA SEM UNIDADE')]))
    assert len(cad.unidades) == 2
    a, b = cad.pessoas
    assert [(t.ddd, t.numero) for t in a.contato.telefones] == [('71', '33334444'), ('71', '999990001')]
    assert a.evidencias_documentais[0].documento.valor == CPF and a.documento is None
    assert [(t.ddd, t.numero) for t in b.contato.telefones] == [('', '33334444')]
    codigos = Counter(r.codigo for r in cad.ressalvas)
    assert codigos['SL_CONTATO_NAO_ASSOCIAVEL'] == 1 and codigos['SL_DOCUMENTO_INVALIDO_NAO_ATRIBUIDO'] == 1
    assert codigos['TELEFONE_INVALIDO_OU_SEM_DDD'] == 1
    with pytest.raises(ErroLeitura) as erro:
        ler_contatos(contatos(total=5))
    assert erro.value.codigo == 'SL_TOTAL_DIVERGENTE'


def test_reconhecimento_pelo_titulo_impresso_e_papel_do_relatorio():
    perfil, codigo, leitor = reconhecer(inadimplentes())
    assert (perfil['id'], codigo, leitor) == ('solar_das_dunas', '1062', 'superlogica_inadimplentes_xlsx_v1')
    perfil, _, leitor = reconhecer(contatos(), cadastro=True)
    assert (perfil['id'], leitor) == ('solar_das_dunas', 'superlogica_contatos_xlsx_v1')
    with pytest.raises(ErroLeitura) as erro:
        reconhecer(contatos())
    assert erro.value.codigo == 'CADASTRO_NO_CAMPO_DE_INADIMPLENCIA'
    with pytest.raises(ErroLeitura) as erro:
        reconhecer(inadimplentes(codigo='9999'))
    assert erro.value.codigo == 'CONDOMINIO_DESCONHECIDO_OU_AMBIGUO'


def test_conversao_a_prazo_30_cota_por_competencia_e_contatos_do_cadastro(tmp_path):
    raw = inadimplentes([('004 BLOCO 01', NOME, [
        lancamento('10/08/26', '08/2026', 9000002), lancamento('22/09/26', '09/2026', 9000003),
        lancamento('10/07/26', '07/2026', 9000001)])])
    resultado = executar(tmp_path, raw, contatos())
    assert resultado['perfil'] == 'solar_das_dunas'
    linhas = linhas_xlsx(tmp_path)
    # 22/09 com 30 dias na data de referência 22/10: não selecionado (regra estritamente > 30).
    assert [(r['NM_DIVIDA_CEDENTE'], r['NU_PARCELA']) for r in linhas] == [('COTA 07/2026 - 1', 1), ('COTA 08/2026 - 2', 2)]
    r = linhas[0]
    assert r['CEDENTE'] == r['NM_CONTRATO_CEDENTE'] == 'BL1-UNI0004-1060' and r['COMPLEMENTO'] == 'BL1-UNI0004'
    assert r['NM_CEDENTE_CEDENTE'] == 'GRUPO SOLUÇÃO & CIA_2' and r['PRODUTO_CEDENTE'] == 'SOLAR DAS DUNAS'
    assert r['CPF'] == CPF and r['EMAIL1'] == 'titular@example.invalid' and (r['DDD1'], r['FONE1']) == ('71', '33334444')
    assert Decimal(str(r['VL_PARCELA'])) == Decimal('300.00')


def test_conversao_b_gera_linha_cadastral_para_unidade_sem_divida_no_prazo(tmp_path):
    raw = inadimplentes([('004 BLOCO 01', NOME, [lancamento()]),
                         ('005 BLOCO 02', 'OUTRA PESSOA FICTICIA', [lancamento('10/10/26', '10/2026', 9000009)])])
    executar(tmp_path, raw, modo='B')
    linhas = linhas_xlsx(tmp_path)
    assert Counter((r['COMPLEMENTO'], bool(r['VL_PARCELA'])) for r in linhas) == Counter({
        ('BL1-UNI0004', True): 1, ('BL2-UNI0005', False): 1})
