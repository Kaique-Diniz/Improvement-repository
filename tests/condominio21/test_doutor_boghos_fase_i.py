"""Doutor Boghos Boghossian Fase I (AUTO GESTÃO, Condomínio21 A4): somente documentos fictícios."""
from datetime import date
from decimal import Decimal
import json

import pytest
from openpyxl import load_workbook

from conversor.application.condominio21 import associar_contatos
from conversor.domain.condominio21_rotulo import natureza_principal
from conversor.readers.condominio21_pdf import LeitorCondominio21PDF, identificar, originais
from conversor.readers.contatos_unidade_xlsx import LeitorContatosUnidade
from conversor.readers.text_support import ContextoLeitura, ErroLeitura
from conversor.web.service import PERFIS, PedidoDiagnostico, analisar, reconhecer
from .fixtures_a4 import NOME_COND, SACADO, acordo, contato, contatos, cota, financeiro, unidade

PID = 'doutor_boghos_boghossian_fase_i'
CPF = '11144477735'


def ctx():
    return ContextoLeitura('cond_c21_doutor_boghos_boghossian_fase_i', 'auto_gestao', 'x', 'teste', PID)


def ler(raw):
    return LeitorCondominio21PDF().ler(raw, contexto=ctx())


def ler_contatos(raw):
    return LeitorContatosUnidade().ler(raw, contexto=ctx())


def executar(tmp_path, raw=None, cad=None, ref=date(2026, 11, 13)):
    return analisar(raw if raw is not None else financeiro(), PedidoDiagnostico(data_ref=ref, modo='A'),
                    processamento_id='boghos_i_ficticio', destino=tmp_path, cadastro=cad, historico=(),
                    estado_historico='nao_disponivel')


def linhas_xlsx(tmp_path):
    ws = load_workbook(tmp_path / 'TESTE_LOCAL_NAO_IMPORTAR.xlsx').active
    cab = [c.value for c in ws[1]]
    return [dict(zip(cab, [c.value for c in r])) for r in ws.iter_rows(min_row=2)]


def test_paginacao_a4_sem_administradora_impressa_e_identificada_pelo_condominio():
    assert identificar(financeiro()) == ('', NOME_COND)
    perfil, _, leitor = reconhecer(financeiro())
    assert perfil['id'] == PID and leitor == 'condominio21_inadimplentes_pdf_v1'
    assert perfil['dias'] == 60 and perfil['origem_regua']['linha'] == 84


def test_condominio_nao_cadastrado_na_paginacao_a4_e_recusado():
    with pytest.raises(ErroLeitura):
        reconhecer(financeiro(condominio='Condomínio Fictício Diverso'))


def test_unidade_bloco_hifen_apartamento_e_boletos_por_mes_e_vencimento():
    lote = ler(financeiro([unidade('02-034', [(SACADO, [cota(), acordo(), cota(mes='09/2026', venc='08/10/2026')])])]))
    u, = lote.unidades
    assert (u.bloco_original, u.unidade_original) == ('02', '034')
    assert [(b.competencia, b.vencimento) for b in sorted(lote.boletos, key=lambda b: b.vencimento)] == [
        ('2026-08', date(2026, 9, 10)), ('2026-08', date(2026, 9, 12)), ('2026-09', date(2026, 10, 8))]
    fechamento = json.loads(next(r for r in lote.ressalvas if r.codigo == 'C21_FECHAMENTO_RECONCILIADO').valores_originais[0])
    assert fechamento['paginacao'] == 'a4_auto_gestao'


@pytest.mark.parametrize('cabecalho', ['0101 A', '1-011', '01-011, 01-012'])
def test_unidade_fora_da_gramatica_a4_bloqueia(cabecalho):
    with pytest.raises(ErroLeitura) as erro:
        ler(financeiro([unidade(cabecalho)]))
    assert erro.value.codigo == 'C21_UNIDADE_NAO_DOCUMENTADA'


def test_total_do_resumo_divergente_bloqueia():
    with pytest.raises(ErroLeitura) as erro:
        ler(financeiro(total_resumo=(Decimal('1.00'), Decimal('2.00'))))
    assert erro.value.codigo == 'C21_TOTAL_DO_RESUMO_DIVERGENTE'


def test_conteudo_apos_total_do_resumo_bloqueia():
    def mutar(pi, c):
        return c + [(37, 30, 'Total de Unidades Inadimplentes'), (300, 30, '1')]
    with pytest.raises(ErroLeitura) as erro:
        ler(financeiro(mutar=mutar))
    assert erro.value.codigo == 'C21_CONTEUDO_APOS_RESUMO'


def test_quebra_de_pagina_preserva_lancamentos():
    unidades = [unidade(f'01-{n:03d}', [(f'{SACADO} {n}', [cota(), acordo()])]) for n in range(11, 31)]
    lote = ler(financeiro(unidades, por_pagina=17))
    assert len(lote.unidades) == 20 and len(lote.boletos) == 40
    assert sum(b.composicao.total_original for b in lote.boletos) == Decimal('16000.00')


@pytest.mark.parametrize('naturezas,esperado', [
    (['COTA CONDOMÍNIAL'], 'COTA CONDOMINIAL'), (['ACORDO (03/12)'], 'ACORDO (03/12)'),
    (['COTA CONDOMÍNIAL', 'FUNDO DE RESERVA'], 'COTA CONDOMINIAL'),
    (['COTA CONDOMÍNIAL', 'COTA CONDOMÍNIAL'], None), (['ACORDO (01/02)', 'ACORDO (02/02)'], None),
    (['COTA CONDOMÍNIAL', 'ACORDO (01/02)'], None), (['MULTA'], None)])
def test_natureza_principal_somente_com_composicao_comprovada(naturezas, esperado):
    assert natureza_principal(naturezas) == esperado


def test_contatos_leem_unidade_documento_telefones_e_emails():
    cad = ler_contatos(contatos([contato(), contato('01-012', 'OUTRA PESSOA FICTICIA', '', '3333-4444', ''),
                                 contato('01-013', 'TERCEIRA PESSOA FICTICIA', '123', '', 'invalido')]))
    a, b, c = cad.registros
    assert a.unidade == '01-011' and a.documento.valor == CPF and a.emails == ('titular@example.invalid',)
    assert [(t.ddd, t.numero) for t in a.telefones] == [('11', '999990001')]
    assert b.documento is None and [(t.ddd, t.numero) for t in b.telefones] == [('', '33334444')]
    codigos = {r.codigo for r in cad.ressalvas}
    assert {'CONTATOS_DOCUMENTO_INVALIDO_NAO_ATRIBUIDO', 'CONTATOS_EMAIL_INVALIDO_NAO_ATRIBUIDO'} <= codigos


@pytest.mark.parametrize('kwargs,codigo', [
    ({'titulo': 'Outro relatório'}, 'FORMATO_DESCONHECIDO'),
    ({'extra': ('G5', 'conteudo fora')}, 'CONTATOS_COLUNA_NAO_RECONHECIDA'),
    ({'extra': ('A5', '1-11')}, 'CONTATOS_UNIDADE_NAO_RECONHECIDA')])
def test_contatos_fora_da_estrutura_bloqueiam(kwargs, codigo):
    with pytest.raises(ErroLeitura) as erro:
        ler_contatos(contatos(**kwargs))
    assert erro.value.codigo == codigo


def test_contatos_sem_condominio_exigem_perfil_comprovado():
    with pytest.raises(ErroLeitura) as erro:
        reconhecer(contatos(), cadastro=True)
    assert erro.value.codigo == 'CONTATOS_SEM_CONDOMINIO_IMPRESSO_EXIGEM_PERFIL_COMPROVADO'
    with pytest.raises(ErroLeitura):
        reconhecer(contatos(), cadastro=True, perfil_informado='wish_passeio_castanheiras')
    perfil, _, leitor = reconhecer(contatos(), cadastro=True, perfil_informado=PID)
    assert perfil['id'] == PID and leitor == 'contatos_unidade_xlsx_v1'


def test_associacao_por_unidade_preserva_sacado_e_retem_documentos_distintos():
    lote = ler(financeiro([unidade('01-011', [('NOME FINANCEIRO FICTICIO', [cota()])]),
                           unidade('01-012', [(SACADO, [cota()])]),
                           unidade('01-013', [(SACADO + ' SEM CONTATO', [cota()])])]))
    cad = ler_contatos(contatos([contato(), contato('01-012', SACADO, '111.444.777-35'),
                                 contato('01-012', 'OUTRA PESSOA FICTICIA', '529.982.247-25')]))
    lote2, pessoas, resumo, revisao = associar_contatos(lote, cad)
    por_unidade = {originais(lote)[b.id]['unidade_cabecalho']: pessoas[b.id] for b in lote.boletos}
    p = por_unidade['01-011']
    assert p.nome == 'NOME FINANCEIRO FICTICIO' and p.documento.valor == CPF
    assert p.contato.emails == ('titular@example.invalid',)
    assert por_unidade['01-012'].documento is None and por_unidade['01-013'].documento is None
    assert resumo['associacoes_concordantes'] == 1 and resumo['associacoes_retidas'] == 1
    assert resumo['lancamentos_sem_cadastro'] == 1 and resumo['nomes_divergentes_informativos'] == 1
    assert [r['motivo'] for r in revisao] == ['C21_CONTATOS_DOCUMENTOS_DISTINTOS_NA_UNIDADE']
    informativo = next(r for r in lote2.ressalvas if r.codigo == 'C21_CONTATOS_NOME_DIFERENTE_DO_SACADO')
    assert informativo.gravidade == 'informativo'


def test_conversao_prazo_60_codigos_do_template_descricao_e_contatos(tmp_path):
    raw = financeiro([
        unidade('01-011', [(SACADO, [cota(mes='08/2026', venc='08/09/2026'), acordo(parcela='02/05', venc='12/09/2026'),
                                     cota(mes='09/2026', venc='08/10/2026')])]),
        unidade('12-124', [('PESSOA FICTICIA DOIS', [cota(mes='08/2026', venc='08/09/2026', valor='450.00')])])])
    resultado = executar(tmp_path, raw, contatos([contato()]))
    assert resultado['perfil'] == PID
    linhas = linhas_xlsx(tmp_path)
    # 08/10 + 60 dias ainda não venceu para cobrança em 13/11/2026.
    assert [(r['COMPLEMENTO'], r['NM_DIVIDA_CEDENTE'], r['NU_PARCELA']) for r in linhas] == [
        ('BL01-UNI0011', 'COTA CONDOMINIAL (08/2026) - 1', 1), ('BL01-UNI0011', 'ACORDO (02/05) (08/2026) - 2', 2),
        ('BL12-UNI0124', 'COTA CONDOMINIAL (08/2026) - 1', 1)]
    r = linhas[0]
    assert r['CEDENTE'] == r['NM_CONTRATO_CEDENTE'] == 'BL01-UNI0011-DOUTOR BOGHOS BOGHOSSIAN'
    assert r['NM_CEDENTE_CEDENTE'] == 'AUTO GESTAO' and r['PRODUTO_CEDENTE'] == 'DOUTOR BOGHOS BOGHOSSIAN FASE I'
    assert r['NOME'] == SACADO and r['CPF'] == CPF and r['EMAIL1'] == 'titular@example.invalid'
    assert linhas[2]['CPF'] in (None, '')
    auditoria = json.dumps(json.loads((tmp_path / 'auditoria.json').read_text(encoding='utf-8')), ensure_ascii=False)
    assert 'natureza_c21_competencia' in auditoria and 'condominio21_contatos_por_bloco_apartamento@1' in auditoria


def test_perfil_e_vinculado_a_regua_e_ao_codificador_do_template():
    perfil = PERFIS[PID]
    assert perfil['familia'] == 'condominio21' and perfil['administradora_id'] == 'auto_gestao'
    assert perfil['origem_regua']['identificador'] == 'aba_REGUA_DE_COBRANCA_linha84_extrajudicial'
    assert perfil['cadastro_contatos_unidade_xlsx'] is True


@pytest.mark.parametrize('condominio', ['auto', PID])
def test_http_relatorio_a4_e_planilha_de_contatos(tmp_path, condominio):
    from fastapi.testclient import TestClient
    from conversor.web.ephemeral import criar_app_efemero
    from tests.web.test_classic_local import ORIGIN, boot
    with TestClient(criar_app_efemero(area_temporaria=tmp_path), base_url=ORIGIN) as c:
        boot(c)
        r = c.post('/api/conversoes', data={'data_ref': '2026-11-13', 'modo': 'A', 'condominio': condominio},
                   files={'inadimplencia': ('r.pdf', financeiro()), 'cadastro': ('c.xlsx', contatos())})
        assert r.status_code == 200, r.text
        assert r.json()['cadastro_' + PID]['politica'] == 'condominio21_contatos_por_bloco_apartamento@1'
    assert not list(tmp_path.iterdir())


def test_homologacao_diagnostica_registrada():
    h = PERFIS[PID]['homologacao_diagnostico']
    assert (h['estado'], h['data'], h['importacao_easycollector']) == ('HOMOLOGADO_PELO_RESPONSAVEL', '2026-12-16', 'NAO_EXECUTADA')
