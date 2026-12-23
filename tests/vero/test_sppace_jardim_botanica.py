"""Sppace Jardim Botânica (LELLO_2): relatório LELLO + cadastro impresso do portal; somente documentos fictícios."""
from decimal import Decimal

import pytest
from openpyxl import load_workbook

from conversor.readers.text_support import ContextoLeitura, ErroLeitura
from conversor.readers.vero_cadastro import LeitorCadastroVero
from conversor.readers.vero_xlsx import LeitorVeroXLSX
from conversor.web.service import PedidoDiagnostico, analisar, reconhecer
from .fixtures import CPF, NOME, OUTRO_CPF, REF, cadastro, ficha, financeiro, participante, recibo

PID = 'sppace_jardim_botanica'
CID = 'cond_lello_sppace_jardim_botanica'


def relatorio(grupos=None, **kw):
    return financeiro(grupos if grupos is not None else [('A00006', NOME, [recibo()])],
                      referencia='10233 - SPPACE JARDIM BOTANICO', **kw)


def portal(fichas, x_valor=385, participacao_vazia=False):
    def mutar(i, rows):
        rows = [(x_valor if x == 394 else x, y, t) for x, y, t in rows]
        if participacao_vazia:
            rows = [r for r in rows if not (r[0] == x_valor and r[2] == '100,00')]
        return rows + [(20, 830, '28/07/2026, 11:19 Gpseg2'),
                       (20, 15, f'https://portal.lellocondominios.com.br/gpseg2/index.action {i + 1} / {len(fichas)}')]
    return cadastro([ficha(c, p, torre=t) for c, p, t in fichas], referencia='10233- 49', nome='SPPACE JARDIM BOTANICO',
                    mutar=mutar)


def ler_cadastro(raw):
    return LeitorCadastroVero().ler(raw, contexto=ContextoLeitura(CID, 'lello_2', 'x', 'cadastro', PID))


def test_cadastro_com_coluna_de_valores_em_385_e_registro_do_sindico():
    lote = ler_cadastro(portal([('A00006', [participante()], None), ('SINDPR', [participante(NOME + ' S', OUTRO_CPF)], 'A')]))
    assert sorted((u.bloco_original, u.unidade_original) for u in lote.unidades) == [('A', '00006'), ('A', 'SINDPR')]
    assert {p.documento.valor for p in lote.pessoas} == {CPF, OUTRO_CPF}
    assert [r.codigo for r in lote.ressalvas if r.codigo == 'VERO_REGISTRO_CADASTRAL_SEM_CODIFICACAO_FINANCEIRA'] == [
        'VERO_REGISTRO_CADASTRAL_SEM_CODIFICACAO_FINANCEIRA']


def test_torre_divergente_do_codigo_bloqueia():
    with pytest.raises(ErroLeitura) as erro:
        ler_cadastro(portal([('A00006', [participante()], 'B')]))
    assert erro.value.codigo == 'VERO_CADASTRO_TORRE_DIVERGENTE'


def test_participacao_impressa_vazia_aceita_somente_neste_condominio():
    lote = ler_cadastro(portal([('A00006', [participante()], None)], participacao_vazia=True))
    assert len(lote.pessoas) == 1
    # O Vero continua exigindo a participação.
    def sem_participacao(_, rows):
        return [r for r in rows if r[2] != '100,00']
    with pytest.raises(ErroLeitura):
        LeitorCadastroVero().ler(cadastro(mutar=sem_participacao), contexto=ContextoLeitura(
            'condominio_vero_encanto', 'lello_2', 'x', 'cadastro', 'vero_encanto'))


def test_desconto_sem_parenteses_subtraido_somente_quando_fecha():
    def impresso_positivo(_, s):
        for linha in s.iter_rows():
            if linha[2].value == 'DESCONTO':
                linha[4].value = 30
    raw = relatorio([('A00006', NOME, [recibo(componentes=[(1, 'COTAS CONDOMINIAIS', '130.00'), (2, 'DESCONTO', '-30.00')])])],
                    mutar=impresso_positivo)
    boleto = LeitorVeroXLSX().ler(raw, contexto=ContextoLeitura(CID, 'lello_2', 'x', 'teste', PID)).boletos[0]
    assert boleto.composicao.total_original == Decimal('100.00')


def test_conversao_com_cadastro(tmp_path):
    perfil, _, _ = reconhecer(relatorio())
    assert perfil['id'] == PID and perfil['dias'] == 30 and perfil['origem_regua']['linha'] == 279
    raw = relatorio([('A00006', NOME, [recibo(900001, dias=31), recibo(900002, dias=30)]),
                     ('E00608', NOME + ' E', [recibo(900003, dias=40)])])
    cad = portal([('A00006', [participante()], None), ('E00608', [participante(NOME + ' E', OUTRO_CPF)], None)])
    analisar(raw, PedidoDiagnostico(data_ref=REF, modo='A'), processamento_id='spp_ficticio', destino=tmp_path,
             cadastro=cad, historico=(), estado_historico='nao_disponivel')
    ws = load_workbook(tmp_path / 'TESTE_LOCAL_NAO_IMPORTAR.xlsx').active
    cab = [c.value for c in ws[1]]
    linhas = {r['COMPLEMENTO']: r for r in (dict(zip(cab, [c.value for c in x])) for x in ws.iter_rows(min_row=2))}
    assert set(linhas) == {'BLA-UNI0006', 'BLE-UNI0608'}
    a = linhas['BLA-UNI0006']
    assert a['CEDENTE'] == 'BLA-UNI0006-SPPACE JARDIM BOTANICA'
    assert a['PRODUTO_CEDENTE'] == 'CONDOMINIO RESIDENCIAL SPPACE JARDIM BOTANICA'
    assert a['CPF'].replace('.', '').replace('-', '') == CPF
    # Contatos "aos cuidados de" (terceiros) não são transferidos.
    assert not any(str(r[k] or '').endswith(('900000002', '900000003')) for r in linhas.values() for k in ('FONE1', 'FONE2', 'FONE3'))


def test_homologacao_diagnostica_registrada():
    from conversor.web.service import PERFIS
    h = PERFIS[PID]['homologacao_diagnostico']
    assert (h['estado'], h['data'], h['importacao_easycollector']) == ('HOMOLOGADO_PELO_RESPONSAVEL', '2026-12-16', 'NAO_EXECUTADA')
