"""Alto do Morumbi (Meta Contabilidade): relatório "INADIMPLENTES" e lista de pessoas, só fictícios."""
from datetime import date

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook

from conversor.application.meta_cadastro import associar
from conversor.readers.meta_inadimplentes_pdf import LeitorMetaInadimplentesPDF, identificar
from conversor.readers.meta_pessoas_pdf import LeitorMetaPessoasPDF, identificar as identificar_cadastro
from conversor.readers.text_support import ContextoLeitura, ErroLeitura
from conversor.web.ephemeral import criar_app_efemero
from conversor.web.service import PERFIS, PedidoDiagnostico, analisar, reconhecer
from tests.web.test_classic_local import ORIGIN, boot
from .fixtures import NOME, PERFIL, brl, cadastro, cota, pessoa, relatorio

BASE = date(2026, 10, 26)
CPF_UM = '111.444.777-35'
CPF_DOIS = '529.982.247-25'


def ctx():
    return ContextoLeitura('cond_meta_alto_do_morumbi', 'adm_meta_contabilidade', 'x', 'teste', PERFIL)


def financeiro(**kw):
    return relatorio([[('1', '022', 'PESSOA FICTICIA UM', [cota('10001', 'AGO 2026', '10/08/2026', '500.00'),
                                                           cota('10002 - 1/2', 'SET 2026', '10/09/2026', '400.00', situacao='Judicial'),
                                                           cota('10003', 'OUT 2026', '10/10/2026', '450.00')]),
                       ('2', '064', 'PESSOA FICTICIA OJ', [cota('10004', 'JUL 2026', '10/07/2026', '300.00', situacao='Judicial')]),
                       ('3', '101', ('PESSOA FICTICIA COM NOME', 'MUITO LONGO'), [cota('10005', 'AGO 2026', '10/08/2026', '250.00')])]],
                     **kw)


def pessoas():
    return cadastro([[pessoa('1', '022', 'PESSOA FICTICIA UM', doc=CPF_UM, emails=['um@exemplo.test'],
                             telefones=['(11) 91234-5678', '3333-4444']),
                      pessoa('1', '022', 'INQUILINO FICTICIO', 'Inquilino', doc=CPF_DOIS, emails=['inq@exemplo.test']),
                      ('resumo', '1'),
                      pessoa('2', '064', 'PESSOA FICTICIA OJ', doc=CPF_DOIS), ('resumo', '2'),
                      pessoa('3', '101', 'NOME CADASTRAL DIFERENTE', doc=CPF_DOIS, telefones=['(11) 4444-5555']),
                      ('resumo', '3')]])


def linhas(tmp):
    w = load_workbook(next(tmp.rglob('TESTE_LOCAL_NAO_IMPORTAR.xlsx')))
    try:
        valores = list(w['Dados'].values)
    finally:
        w.close()
    return [dict(zip(valores[0], v)) for v in valores[1:]]


def test_perfil_prazo_30_linha_300_e_outro_juridico():
    p = PERFIS[PERFIL]
    assert (p['familia'], p['dias'], p['origem_regua']['linha'], p['aliases']) == ('meta_pdf', 30, 300, [NOME])
    assert len(p['exclusoes'][0]['condicoes']) == 7


def test_relatorio_reconciliado_com_judicial_informativo_e_nome_longo():
    conteudo = financeiro()
    assert identificar(conteudo)[0] == NOME
    lote = LeitorMetaInadimplentesPDF(*identificar(conteudo)).ler(conteudo, contexto=ctx())
    assert [(u.bloco_original, u.unidade_original) for u in lote.unidades] == [('1', '022'), ('2', '064'), ('3', '101')]
    assert [b.competencia for b in lote.boletos] == ['2026-08', '2026-09', '2026-10', '2026-07', '2026-08']
    assert [p.nome for p in lote.pessoas][-1] == 'PESSOA FICTICIA COM NOME MUITO LONGO'
    codigos = [r.codigo for r in lote.ressalvas]
    assert codigos.count('META_COTA_EM_COBRANCA_JUDICIAL') == 2
    assert 'META_FECHAMENTO_RECONCILIADO' in codigos
    assert all(r.gravidade == 'informativo' for r in lote.ressalvas)


def test_total_final_divergente_bloqueia():
    errado = (3, [(622, brl('1.00')), (682, brl('1.00')), (731, brl('1.00')), (780, brl('3.00'))])
    conteudo = financeiro(final=errado)
    with pytest.raises(ErroLeitura):
        LeitorMetaInadimplentesPDF(*identificar(conteudo)).ler(conteudo, contexto=ctx())


def test_outro_condominio_nao_e_reconhecido():
    conteudo = financeiro(cnpj='11222333000181')
    with pytest.raises(Exception):
        reconhecer(conteudo, perfil_informado='auto')


def test_cadastro_com_contatos_continuados_na_pagina_seguinte():
    dono = pessoa('1', '011', 'PESSOA FICTICIA PAGINA', doc=CPF_UM, telefones=['(11) 90000-0001'])
    conteudo = cadastro([[dono], [pessoa('1', '012', 'OUTRA FICTICIA'), ('resumo', '1')]],
                        continuar={2: ['(11) 90000-0002', '(11) 90000-0003']})
    cad = LeitorMetaPessoasPDF(*identificar_cadastro(conteudo)).ler(conteudo, contexto=ctx())
    assert [len(r.telefones) for r in cad.registros] == [3, 0]


def test_cadastro_telefone_sem_ddd_preservado():
    conteudo = pessoas()
    cad = LeitorMetaPessoasPDF(*identificar_cadastro(conteudo)).ler(conteudo, contexto=ctx())
    tel = cad.registros[0].telefones
    assert (tel[0].ddd, tel[1].ddd, tel[1].numero) == ('11', '', '33334444')
    assert 'TELEFONE_SEM_DDD' in [r.codigo for r in cad.ressalvas]


def test_so_proprietario_fornece_documento_e_contatos():
    lote = LeitorMetaInadimplentesPDF(NOME, PERFIS[PERFIL]['cnpj_impresso']).ler(financeiro(), contexto=ctx())
    cad = LeitorMetaPessoasPDF(NOME, PERFIS[PERFIL]['cnpj_impresso']).ler(pessoas(), contexto=ctx())
    lote, _, resumo, revisao = associar(lote, cad)
    por = {u.unidade_original: next(p for p in lote.pessoas if p.unidade_id == u.id) for u in lote.unidades}
    assert por['022'].documento.valor == '11144477735' and por['022'].contato.emails == ('um@exemplo.test',)
    assert por['101'].nome == 'PESSOA FICTICIA COM NOME MUITO LONGO'
    assert por['101'].documento.valor == '52998224725'
    assert [r.codigo for r in lote.ressalvas].count('META_NOME_DIFERENTE_NO_CADASTRO') == 1
    assert (resumo['unidades_associadas'], resumo['associacoes_retidas'], revisao) == (3, 0, [])


def test_documentos_distintos_de_proprietarios_retem_associacao():
    cad_conteudo = cadastro([[pessoa('1', '022', 'PESSOA FICTICIA UM', doc=CPF_UM),
                              pessoa('1', '022', 'PESSOA FICTICIA UM', doc=CPF_DOIS), ('resumo', '1')]],
                            resumos={'1': {'Proprietário': 1}})
    lote = LeitorMetaInadimplentesPDF(NOME, PERFIS[PERFIL]['cnpj_impresso']).ler(financeiro(), contexto=ctx())
    cad = LeitorMetaPessoasPDF(NOME, PERFIS[PERFIL]['cnpj_impresso']).ler(cad_conteudo, contexto=ctx())
    lote, _, resumo, revisao = associar(lote, cad)
    assert resumo['associacoes_retidas'] == 1 and revisao[0]['unidade'] == '1-022'
    assert next(p for p in lote.pessoas if p.unidade_id == lote.unidades[0].id).documento is None
    criticos = [r for r in lote.ressalvas if r.codigo == 'META_CADASTRO_DOCUMENTOS_DISTINTOS']
    assert len(criticos) == 3 and all(r.gravidade != 'informativo' for r in criticos)


def test_conversao_prazo_30_outro_juridico_e_rotulo_pela_competencia(tmp_path):
    r = analisar(financeiro(), PedidoDiagnostico(data_ref=BASE, modo='A'), processamento_id='adm_ficticio',
                 destino=tmp_path, cadastro=pessoas(), historico=(), estado_historico='nao_disponivel')
    assert r['perfil'] == PERFIL
    dividas = [l for l in linhas(tmp_path) if l['VL_PARCELA']]
    # 26/10, > 30 dias: 10/08 e 10/09 entram, 10/10 fica fora; 2/064 é outro jurídico na régua.
    assert sorted((l['CEDENTE'], l['COMPLEMENTO'], l['NM_DIVIDA_CEDENTE'], l['CPF'] or '') for l in dividas) == [
        ('BL01-UNI0022-CONDOMINIO ALTO DO MORUMBI', 'BL01-UNI0022', 'COTA 08/2026 - 1', '11144477735'),
        ('BL01-UNI0022-CONDOMINIO ALTO DO MORUMBI', 'BL01-UNI0022', 'COTA 09/2026 - 2', '11144477735'),
        ('BL03-UNI0101-CONDOMINIO ALTO DO MORUMBI', 'BL03-UNI0101', 'COTA 08/2026 - 1', '52998224725')]
    assert {l['NM_CEDENTE_CEDENTE'] for l in dividas} == {'META CONTABILIDADE'}


@pytest.mark.parametrize('condominio', ['auto', PERFIL])
def test_http(tmp_path, condominio):
    with TestClient(criar_app_efemero(area_temporaria=tmp_path), base_url=ORIGIN) as c:
        boot(c)
        r = c.post('/api/conversoes', data={'data_ref': BASE.isoformat(), 'modo': 'A', 'condominio': condominio},
                   files={'inadimplencia': ('i.pdf', financeiro()), 'cadastro': ('c.pdf', pessoas())})
        assert r.status_code == 200, r.text
        r = c.post('/api/conversoes', data={'data_ref': BASE.isoformat(), 'modo': 'A', 'condominio': condominio},
                   files={'inadimplencia': ('c.pdf', pessoas())})
        assert r.status_code == 422
    assert not list(tmp_path.iterdir())


def test_homologacao_diagnostica_registrada():
    h = PERFIS[PERFIL]['homologacao_diagnostico']
    assert (h['estado'], h['data'], h['data_referencia'], h['importacao_easycollector']) == (
        'HOMOLOGADO_PELO_RESPONSAVEL', '2026-12-23', '2026-10-26', 'NAO_EXECUTADA')
