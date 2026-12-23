"""Nattur Nova Klabin (OMA): somente documentos fictícios."""
from collections import Counter
from decimal import Decimal

import pytest
from openpyxl import load_workbook

from conversor.application.nova_klabin import associar
from conversor.domain.nova_klabin import complemento_unidade
from conversor.readers.nova_klabin_cadastro import LeitorCadastroNovaKlabin
from conversor.readers.oma_xlsx import LeitorOMAXLSX
from conversor.readers.text_support import ContextoLeitura, ErroLeitura
from conversor.web.service import PedidoDiagnostico, analisar, reconhecer
from tests.oma.fixtures import financeiro as financeiro_psm
from .fixtures import CPF, NOME, OUTRO_CPF, REF, cadastro, financeiro, pessoa, recibo


def ctx():
    return ContextoLeitura('condominio_nattur_nova_klabin', 'oma', 'x', 'teste', 'nattur_nova_klabin')


def ler(raw):
    return LeitorOMAXLSX().ler(raw, contexto=ctx())


def ler_cadastro(raw):
    return LeitorCadastroNovaKlabin().ler(raw, contexto=ctx())


def executar(tmp_path, raw=None, cad=None, modo='A'):
    return analisar(raw if raw is not None else financeiro(), PedidoDiagnostico(data_ref=REF, modo=modo),
                    processamento_id='nova_klabin_ficticio', destino=tmp_path, cadastro=cad, historico=(),
                    estado_historico='nao_disponivel')


def linhas_xlsx(tmp_path):
    ws = load_workbook(tmp_path / 'TESTE_LOCAL_NAO_IMPORTAR.xlsx').active
    cab = [c.value for c in ws[1]]
    return [dict(zip(cab, [c.value for c in r])) for r in ws.iter_rows(min_row=2)]


def test_leitor_oma_le_unidades_do_nova_klabin_e_recusa_formato_de_outro_condominio():
    lote = ler(financeiro())
    u = lote.unidades[0]
    assert (u.bloco_original, u.unidade_original) == ('A', 'B00011')
    assert lote.boletos[0].composicao.total_original == Decimal('100.10')
    with pytest.raises(ErroLeitura) as erro:
        ler(financeiro([('01', '000001', NOME, [recibo()])]))
    assert erro.value.codigo == 'OMA_COMPONENTE_FORA_DE_CONTEXTO'
    with pytest.raises(ErroLeitura) as erro:
        ler(financeiro_psm())
    assert erro.value.codigo == 'OMA_IDENTIDADE_DIVERGENTE'


@pytest.mark.parametrize('bloco,unidade,esperado', [('A', 'B00011', 'BLA-UNIB011'), ('B', 'A00104', 'BLB-UNIA104')])
def test_codificacao_documental(bloco, unidade, esperado):
    assert complemento_unidade(bloco, unidade) == esperado


@pytest.mark.parametrize('bloco,unidade', [('C', 'B00011'), ('A', 'B01011'), ('A', 'C00011'), ('PRAÇA', 'B00011')])
def test_unidade_fora_do_padrao_nao_e_codificada(bloco, unidade):
    with pytest.raises(ValueError):
        complemento_unidade(bloco, unidade)


def test_cadastro_exige_cabecalho_e_preserva_registros():
    cad = ler_cadastro(cadastro([pessoa(), pessoa(funcao='Inquilino', nome='INQUILINO FICTICIO', documento='Não informado')]))
    assert len(cad.registros) == 2 and cad.registros[0].documento.valor == CPF
    assert [(t.ddd, t.numero) for t in cad.registros[0].telefones] == [('11', '999990001')]
    assert Counter(r.codigo for r in cad.ressalvas)['NK_CADASTRO_DOCUMENTO_INVALIDO_NAO_ATRIBUIDO'] == 1
    with pytest.raises(ErroLeitura) as erro:
        ler_cadastro(cadastro(cabecalho=('Outro',) * 21))
    assert erro.value.codigo == 'NK_CADASTRO_CABECALHO_INVALIDO'


def test_associacao_so_de_proprietario_com_nome_identico_e_bloco_equivalente():
    lote = ler(financeiro([('A', 'B00011', NOME, [recibo('10000001', dias=45)]),
                           ('B', 'B00011', 'SOMENTE INQUILINO FICTICIO', [recibo('10000002', dias=45)]),
                           ('A', 'A00012', 'HOMONIMO FICTICIO', [recibo('10000003', dias=45)])]))
    cad = ler_cadastro(cadastro([
        pessoa('PRAÇA', 'B00011'), pessoa('AQUÁRIO', 'B00011', nome=NOME, documento=OUTRO_CPF),  # outro bloco
        pessoa('AQUÁRIO', 'B00011', nome='SOMENTE INQUILINO FICTICIO', funcao='Inquilino'),
        pessoa('PRAÇA', 'A00012', nome='HOMONIMO FICTICIO'),
        pessoa('PRAÇA', 'A00012', nome='HOMONIMO FICTICIO', documento=OUTRO_CPF)]))
    _, pessoas, resumo, revisao = associar(lote, cad)
    por_nome = {p.nome: p for p in pessoas.values()}
    assert por_nome[NOME].documento.valor == CPF  # bloco A = PRAÇA; AQUÁRIO não é misturado
    assert por_nome[NOME].contato.emails == ('titular@example.invalid',)
    assert por_nome['SOMENTE INQUILINO FICTICIO'].documento is None
    assert por_nome['HOMONIMO FICTICIO'].documento is None
    assert resumo['associacoes_concordantes'] == 1 and resumo['associacoes_retidas'] == 2
    assert sorted(r['motivo'] for r in revisao) == ['NK_DOCUMENTOS_CONFLITANTES_NO_CADASTRO',
                                                    'NK_RESPONSAVEL_NAO_E_PROPRIETARIO_COM_NOME_IDENTICO']


def test_reconhecimento_inadimplencia_pelo_nome_e_cadastro_so_com_o_perfil():
    perfil, codigo, leitor = reconhecer(financeiro())
    assert (perfil['id'], leitor) == ('nattur_nova_klabin', 'oma_inadimplencia_xlsx_v1')
    perfil, _, leitor = reconhecer(cadastro(), cadastro=True, perfil_informado='nattur_nova_klabin')
    assert (perfil['id'], leitor) == ('nattur_nova_klabin', 'nova_klabin_cadastro_xlsx_v1')
    with pytest.raises(ErroLeitura) as erro:
        reconhecer(cadastro(), cadastro=True)
    assert erro.value.codigo == 'NK_CADASTRO_SEM_INADIMPLENCIA_DO_CONDOMINIO'
    with pytest.raises(ErroLeitura) as erro:  # Parque Santa Mônica segue exigindo confirmação
        reconhecer(financeiro_psm())
    assert erro.value.codigo == 'OMA_IDENTIDADE_PROVAVEL_CONFIRME_PERFIL'


def test_conversao_a_prazo_30_descricao_pelo_vencimento_e_cadastro(tmp_path):
    raw = financeiro([('A', 'B00011', NOME, [recibo('10000001', dias=45), recibo('10000002', dias=30)])])
    resultado = executar(tmp_path, raw, cadastro())
    assert resultado['perfil'] == 'nattur_nova_klabin'
    assert resultado['cadastro_nattur_nova_klabin']['associacoes_concordantes'] == 2
    linhas = linhas_xlsx(tmp_path)
    assert len(linhas) == 1  # 30 dias: não selecionado (regra estritamente > 30)
    r = linhas[0]
    venc = REF.fromordinal(REF.toordinal() - 45)
    assert r['NM_DIVIDA_CEDENTE'] == f'COTA {venc:%m/%Y} - 1' and r['NU_PARCELA'] == 1
    assert r['CEDENTE'] == r['NM_CONTRATO_CEDENTE'] == 'BLA-UNIB011-NATTUR NOVA KLABIN'
    assert r['NM_CEDENTE_CEDENTE'] == 'OMA' and r['PRODUTO_CEDENTE'] == 'NATTUR NOVA KLABIN'
    assert r['NOME'] == NOME and r['CPF'] == CPF and r['EMAIL1'] == 'titular@example.invalid'
    assert (r['DDD1'], r['FONE1']) == ('11', '999990001')


def test_conversao_b_gera_linha_cadastral_com_contatos_do_proprietario(tmp_path):
    raw = financeiro([('A', 'B00011', NOME, [recibo('10000002', dias=10)])])
    executar(tmp_path, raw, cadastro(), modo='B')
    linhas = linhas_xlsx(tmp_path)
    assert [(r['COMPLEMENTO'], bool(r['VL_PARCELA']), r['CPF']) for r in linhas] == [('BLA-UNIB011', False, CPF)]
