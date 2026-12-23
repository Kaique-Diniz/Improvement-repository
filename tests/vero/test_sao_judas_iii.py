"""São Judas III (LELLO_2): relatório LELLO + cadastro impresso do portal; somente documentos fictícios."""
from datetime import timedelta
from decimal import Decimal

import pytest
from openpyxl import load_workbook

from conversor.readers.text_support import ContextoLeitura, ErroLeitura
from conversor.readers.vero_cadastro import LeitorCadastroVero
from conversor.readers.vero_xlsx import LeitorVeroXLSX
from conversor.web.service import PERFIS, PedidoDiagnostico, analisar, reconhecer
from .fixtures import CPF, NOME, OUTRO_CPF, REF, cadastro, ficha, financeiro, participante, recibo

PID = 'sao_judas_iii'
CID = 'cond_lello_sao_judas_iii'
EDIFICIOS = {'A': 'EDIFICIO PARIS', 'B': 'EDIFICIO MOSCOU', 'F': 'EDIFICIO LISBOA'}


def relatorio(grupos=None, **kw):
    return financeiro(grupos if grupos is not None else [('B00012', NOME, [recibo()])], referencia='6458 - SAO JUDAS III', **kw)


def portal(fichas, edificios=EDIFICIOS, cabecalho=True, rodape=True):
    def mutar(i, rows):
        rows = [(x, y, edificios[t[6]] if t.startswith('TORRE ') else t) for x, y, t in rows]
        if cabecalho:
            rows.append((20, 830, '09/10/2023, 16:44 Gpseg2'))
        if rodape:
            rows.append((20, 15, f'https://portal.lellocondominios.com.br/gpseg2/index.action {i + 1} / {len(fichas)}'))
        return rows
    return cadastro([ficha(c, p) for c, p in fichas], referencia='6458- 11', nome='SÃO JUDAS III', mutar=mutar)


def ler_cadastro(raw):
    return LeitorCadastroVero().ler(raw, contexto=ContextoLeitura(CID, 'lello_2', 'x', 'cadastro', PID))


def ler(raw):
    return LeitorVeroXLSX().ler(raw, contexto=ContextoLeitura(CID, 'lello_2', 'x', 'teste', PID))


def test_cadastro_do_portal_com_edificios_nomeados():
    lote = ler_cadastro(portal([('B00012', [participante()]), ('F00021', [participante(NOME + ' F', OUTRO_CPF)])]))
    assert sorted((u.bloco_original, u.unidade_original) for u in lote.unidades) == [('B', '00012'), ('F', '00021')]
    assert sorted(p.documento.valor for p in lote.pessoas) == sorted([CPF, OUTRO_CPF])


@pytest.mark.parametrize('falta', ['cabecalho', 'rodape'])
def test_impressao_do_portal_incompleta_bloqueia(falta):
    with pytest.raises(ErroLeitura) as erro:
        ler_cadastro(portal([('B00012', [participante()])], **{falta: False}))
    assert erro.value.codigo == 'VERO_CADASTRO_IMPRESSAO_DO_PORTAL_INCONSISTENTE'


@pytest.mark.parametrize('edificios', [
    {'A': 'EDIFICIO PARIS', 'B': 'EDIFICIO PARIS'},      # um edifício em duas letras
    {'A': 'EDIFICIO PARIS', 'B': 'TORRE B'}])           # rótulo de bloco fora do padrão
def test_edificio_ambiguo_ou_desconhecido_bloqueia(edificios):
    with pytest.raises(ErroLeitura) as erro:
        ler_cadastro(portal([('A00001', [participante()]), ('B00012', [participante(NOME + ' B', OUTRO_CPF)])], edificios))
    assert erro.value.codigo in ('VERO_CADASTRO_TORRE_DIVERGENTE', 'VERO_CADASTRO_UNIDADE_INVALIDA')


def test_mesma_letra_com_dois_edificios_bloqueia():
    fichas = [('A00001', [participante()]), ('A00002', [participante(NOME + ' 2', OUTRO_CPF)])]
    def mutar(i, rows):
        nome = 'EDIFICIO PARIS' if i == 0 else 'EDIFICIO ROMA'
        rows = [(x, y, nome if t.startswith('TORRE ') else t) for x, y, t in rows]
        return rows + [(20, 830, '09/10/2023, 16:44 Gpseg2'),
                       (20, 15, f'https://portal.lellocondominios.com.br/gpseg2/index.action {i + 1} / 2')]
    with pytest.raises(ErroLeitura) as erro:
        ler_cadastro(cadastro([ficha(c, p) for c, p in fichas], referencia='6458- 11', nome='SÃO JUDAS III', mutar=mutar))
    assert erro.value.codigo == 'VERO_CADASTRO_TORRE_DIVERGENTE'


def _com_desconto_impresso(valor):
    def mutar(_, s):
        for linha in s.iter_rows():
            if linha[2].value == '(DESCONTO REEMBOLSO) AGUA':
                linha[4].value = valor
    return relatorio([('B00012', NOME, [recibo(componentes=[(1002, 'COTA CONDOMINIAL', '200.00'),
                                                            (1803, '(DESCONTO REEMBOLSO) AGUA', '-50.00')])])], mutar=mutar)


def test_desconto_impresso_positivo_so_subtraido_quando_fecha_com_o_original():
    lote = ler(_com_desconto_impresso(50))
    boleto = lote.boletos[0]
    assert boleto.composicao.total_original == Decimal('150.00')
    assert [i.valor for i in boleto.composicao.itens] == [Decimal('200.00'), Decimal('-50.00')]
    assert [r.codigo for r in lote.ressalvas if r.codigo == 'VERO_DESCONTO_IMPRESSO_POSITIVO_SUBTRAIDO'] == [
        'VERO_DESCONTO_IMPRESSO_POSITIVO_SUBTRAIDO']
    with pytest.raises(ErroLeitura) as erro:
        ler(_com_desconto_impresso(40))
    assert erro.value.codigo == 'VERO_SOMA_COMPONENTES_DIVERGENTE'


def test_reconhecimento_e_prazo_da_regua():
    perfil, _, _ = reconhecer(relatorio())
    assert perfil['id'] == PID and perfil['dias'] == 15 and perfil['origem_regua']['linha'] == 216
    perfil, _, leitor = reconhecer(portal([('B00012', [participante()])]), cadastro=True)
    assert perfil['id'] == PID and leitor == LeitorCadastroVero.formato_id


def test_conversao_com_cadastro_somente_nome_concordante(tmp_path):
    raw = relatorio([('B00012', NOME, [recibo(900001, dias=16), recibo(900002, dias=15)]),
                     ('F00021', 'Outra Pessoa Ficticia', [recibo(900003, dias=20)])])
    cad = portal([('B00012', [participante()]), ('F00021', [participante(NOME + ' F', OUTRO_CPF)])])
    resultado = analisar(raw, PedidoDiagnostico(data_ref=REF, modo='A'), processamento_id='sj3_ficticio', destino=tmp_path,
                         cadastro=cad, historico=(), estado_historico='nao_disponivel')
    assert resultado['perfil'] == PID
    ws = load_workbook(tmp_path / 'TESTE_LOCAL_NAO_IMPORTAR.xlsx').active
    cab = [c.value for c in ws[1]]
    linhas = {r['COMPLEMENTO']: r for r in (dict(zip(cab, [c.value for c in x])) for x in ws.iter_rows(min_row=2))}
    sufixo = 'RESIDENCIAL SÃO JUDAS III'  # decisão do responsável; o produto mantém o nome completo
    assert set(linhas) == {'BLB-UNI0012', 'BLF-UNI0021'}
    b = linhas['BLB-UNI0012']
    assert b['CEDENTE'] == f'BLB-UNI0012-{sufixo}' and b['NM_DIVIDA_CEDENTE'] == f'COTA {REF - timedelta(days=16):%m/%Y} - 1'
    assert b['PRODUTO_CEDENTE'] == 'CONDOMÍNIO RESIDENCIAL SÃO JUDAS III'
    assert b['CPF'] == f'{CPF[:3]}.{CPF[3:6]}.{CPF[6:9]}-{CPF[9:]}' or b['CPF'] == CPF
    # Nome do cadastro diferente do financeiro: associação retida, documento vazio, dívida mantida.
    assert not linhas['BLF-UNI0021']['CPF']


def test_homologacao_diagnostica_registrada():
    h = PERFIS[PID]['homologacao_diagnostico']
    assert (h['estado'], h['data'], h['importacao_easycollector']) == ('HOMOLOGADO_PELO_RESPONSAVEL', '2026-12-16', 'NAO_EXECUTADA')
