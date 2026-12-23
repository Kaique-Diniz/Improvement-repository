"""Condomínio Imigrantes (CONDOFY): relatório de devedores e planilha de proprietários, somente fictícios."""
import json

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook

from conversor.readers.condofy_devedores_pdf import LeitorCondofyDevedoresPDF
from conversor.readers.proprietarios_unidade_xlsx import LeitorProprietariosUnidade
from conversor.readers.text_support import ContextoLeitura, ErroLeitura
from conversor.web.ephemeral import criar_app_efemero
from conversor.web.service import PERFIS, PedidoDiagnostico, analisar, reconhecer
from tests.web.test_classic_local import ORIGIN, boot
from .fixtures import BASE, CPF_A, NEGOCIACAO, NOME_A, NORMAIS, cenario, cota, planilha, relatorio

PERFIL = 'imigrantes'


def ctx():
    return ContextoLeitura('cond_condofy_imigrantes', 'condofy', 'x', 'teste', PERFIL)


def linhas(tmp):
    w = load_workbook(next(tmp.rglob('TESTE_LOCAL_NAO_IMPORTAR.xlsx')))
    try:
        valores = list(w['Dados'].values)
    finally:
        w.close()
    return [dict(zip(valores[0], v)) for v in valores[1:]]


def test_perfil_condofy_prazo_60_linha_256():
    p = PERFIS[PERFIL]
    assert (p['familia'], p['administradora_id'], p['dias'], p['origem_regua']['linha'], p['cnpj_impresso']) == (
        'condofy_pdf', 'condofy', 60, 256, '29205536000125')


def test_reconhece_pelo_nome_e_cnpj_impressos():
    assert reconhecer(cenario())[0]['id'] == PERFIL
    with pytest.raises(ErroLeitura) as e:
        reconhecer(relatorio([(NORMAIS, [('11', NOME_A, [cota('Normal', '08-08-2026')])])], cnpj='11222333000181'))
    assert e.value.codigo == 'CONDOMINIO_DESCONHECIDO_OU_AMBIGUO'


def test_planilha_sem_condominio_so_com_perfil_comprovado():
    with pytest.raises(ErroLeitura) as e:
        reconhecer(planilha(), cadastro=True)
    assert e.value.codigo == 'CONTATOS_SEM_CONDOMINIO_IMPRESSO_EXIGEM_PERFIL_COMPROVADO'
    assert reconhecer(planilha(), cadastro=True, perfil_informado=PERFIL)[1:] == (
        PERFIL, LeitorProprietariosUnidade.formato_id)


def test_leitura_secoes_unidades_e_marcas():
    lote = LeitorCondofyDevedoresPDF().ler(cenario(), contexto=ctx())
    assert sorted((u.bloco_original, u.unidade_original) for u in lote.unidades) == [('', '11'), ('', '24'), ('', '33')]
    assert {p.nome for p in lote.pessoas} == {NOME_A, 'PESSOA FICTICIA DOIS', 'PESSOA FICTICIA TRES'}
    assert len(lote.boletos) == 6 and all(b.competencia is None for b in lote.boletos)
    codigos = [r.codigo for r in lote.ressalvas]
    assert (codigos.count('CONDOFY_COTA_EM_ACORDO'), codigos.count('CONDOFY_COTA_EM_COBRANCA_JURIDICA')) == (2, 1)
    f = json.loads(next(r for r in lote.ressalvas if r.codigo == 'CONDOFY_FECHAMENTO_RECONCILIADO').valores_originais[0])
    assert (f['data_atualizacao'], [s['secao'] for s in f['secoes']]) == ('2026-10-14', ['normal', 'negociacao_ou_judicial'])


@pytest.mark.parametrize('de,para,codigo', [
    ('R$ 513,80', 'R$ 513,81', 'CONDOFY_TOTAL_DA_LINHA_DIVERGENTE'),
    ('Em Acordo', 'Normal', 'CONDOFY_SITUACAO_NAO_RECONHECIDA'),
    ('24 Total', '25 Total', 'CONDOFY_TOTAL_DA_UNIDADE_FORA_DE_LUGAR'),
])
def test_falhas_fechadas(de, para, codigo):
    def mutar(conteudo):
        primeiro = next(i for i, (_, _, t) in enumerate(conteudo) if t == de)
        return [(x, y, para) if i == primeiro else (x, y, t) for i, (x, y, t) in enumerate(conteudo)]
    with pytest.raises(ErroLeitura) as e:
        LeitorCondofyDevedoresPDF().ler(_cenario_mutado(mutar), contexto=ctx())
    assert e.value.codigo == codigo


def _cenario_mutado(mutar):
    return relatorio([(NORMAIS, [('11', NOME_A, [cota('Normal', '08-08-2026'), cota('Normal', '08-09-2026')]),
                                 ('24', ('PESSOA FICTICIA', 'DOIS'), [cota('Normal', '08-10-2026')])]),
                      (NEGOCIACAO, [('33', 'PESSOA FICTICIA TRES', [cota('Em Acordo', '08-03-2026')])])], mutar=mutar)


def test_total_geral_divergente():
    def mutar(conteudo):
        ultimo = max(i for i, (_, _, t) in enumerate(conteudo) if t == 'Total geral')
        return [(x, y, 'R$ 9,99') if i == ultimo + 1 else (x, y, t) for i, (x, y, t) in enumerate(conteudo)]
    with pytest.raises(ErroLeitura) as e:
        LeitorCondofyDevedoresPDF().ler(_cenario_mutado(mutar), contexto=ctx())
    assert e.value.codigo in ('CONDOFY_TOTAL_DA_LINHA_DIVERGENTE', 'CONDOFY_TOTAL_GERAL_DIVERGENTE')


def test_planilha_unidade_repetida_falha():
    with pytest.raises(ErroLeitura) as e:
        LeitorProprietariosUnidade().ler(planilha([(11.0, 'A', None, None, None), (11.0, 'B', None, None, None)]),
                                         contexto=ctx())
    assert e.value.codigo == 'PROPRIETARIOS_UNIDADE_REPETIDA'


def test_conversao_prazo_60_rotulo_e_documento_da_planilha(tmp_path):
    r = analisar(cenario(), PedidoDiagnostico(data_ref=BASE, modo='A'), processamento_id='imigrantes_ficticio',
                 destino=tmp_path, cadastro=planilha(), historico=(), estado_historico='nao_disponivel')
    assert r['perfil'] == PERFIL
    dividas = [l for l in linhas(tmp_path) if l['VL_PARCELA']]
    # 14/10: 08-08 (67 dias), 08-05, 08-03 entram; 14-08 tem exatamente 61 dias e entra; 08-09 e 08-10 ficam fora.
    assert sorted((l['CEDENTE'], l['NM_DIVIDA_CEDENTE'], l['CPF']) for l in dividas) == [
        ('BL00-UNI0011-CONDOMINIO IMIGRANTES', 'COTA 05/2026', CPF_A.replace('.', '').replace('-', '')),
        ('BL00-UNI0011-CONDOMINIO IMIGRANTES', 'COTA 08/2026', CPF_A.replace('.', '').replace('-', '')),
        ('BL00-UNI0033-CONDOMINIO IMIGRANTES', 'COTA 03/2026', None),
        ('BL00-UNI0033-CONDOMINIO IMIGRANTES', 'COTA 08/2026', None)]
    assert {(l['NM_CEDENTE_CEDENTE'], l['PRODUTO_CEDENTE'], l['COMPLEMENTO'][:6]) for l in dividas} == {
        ('CONDOFY ADMINISTRADORA DE CONDOMINIOS', 'CONDOMINIO IMIGRANTES', 'BL00-U')}
    assert {l['NOME'] for l in dividas} == {NOME_A, 'PESSOA FICTICIA TRES'}   # nome financeiro preservado


@pytest.mark.parametrize('condominio', ['auto', PERFIL])
def test_http_relatorio_e_planilha(tmp_path, condominio):
    with TestClient(criar_app_efemero(area_temporaria=tmp_path), base_url=ORIGIN) as c:
        boot(c)
        r = c.post('/api/conversoes', data={'data_ref': BASE.isoformat(), 'modo': 'A', 'condominio': condominio},
                   files={'inadimplencia': ('i.pdf', cenario()), 'cadastro': ('c.xlsx', planilha())})
        assert r.status_code == 200, r.text
    assert not list(tmp_path.iterdir())


def test_homologacao_diagnostica_registrada():
    h = PERFIS[PERFIL]['homologacao_diagnostico']
    assert (h['estado'], h['data'], h['importacao_easycollector']) == ('HOMOLOGADO_PELO_RESPONSAVEL', '2026-12-18', 'NAO_EXECUTADA')
