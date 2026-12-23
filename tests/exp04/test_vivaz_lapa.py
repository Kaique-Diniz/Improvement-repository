"""Condomínio Vivaz Lapa (SELL, código 544): inadimplência BBZ em XLSX com cabeçalhos de unidade sem o nome do
devedor e Relação de Condôminos Simplificada em PDF. Fixtures inteiramente sintéticas."""
from datetime import date
import json

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook

from conversor.domain.canonical import Origem, Unidade
from conversor.export.identifiers import PerfilIdentificadores
from conversor.readers.bbz_xlsx import LeitorBBZXLSX
from conversor.readers.exp04_identity import PERFIS_EXP04
from conversor.readers.relacao_condominos_pdf import FonteRelacaoCondominos
from conversor.readers.text_support import ContextoLeitura, ErroLeitura
from conversor.web.ephemeral import criar_app_efemero
from conversor.web.service import PERFIS, PERFIS_SAIDA_PATH, PedidoDiagnostico, analisar, reconhecer
from tests.bbz.conftest import planilha, recibo, unidade
from tests.exp04.test_vibra_lapa import relacao
from tests.web.test_classic_local import ORIGIN, boot

PERFIL = 'vivaz_lapa'
REF = date(2026, 10, 8)
NOME = 'COND VIVAZ LAPA RESIDENCIAL (BOLETOS)'
TITULAR = 'TITULAR INTEGRALMENTE FICTICIO'


def _fin(codigo='544', numero='000208'):
    # 06/09 tem 32 dias em 08/10 (entra); 07/09 tem 31 (não entra: atraso estritamente superior a 31).
    u = unidade(numero, bloco='0', recibos=[recibo('90000001', due=date(2026, 9, 6)),
                                           recibo('90000002', due=date(2026, 9, 7))])
    return planilha([dict(u, nome='')], codigo=codigo, nome=NOME)


def _rel(numero='000208', extra=()):
    return relacao([('0', numero, '900001', TITULAR, [
        ('Cliente', ('E', '-', 'mail', ': ', 'titular', '@', 'exemplo', '.', 'invalid'))]), *extra], codigo='0544', nome=NOME)


def _perfil_saida():
    (p,) = [x for x in json.loads(PERFIS_SAIDA_PATH.read_text(encoding='utf-8'))
            if x['condominio_id'] == PERFIS[PERFIL]['condominio_id']]
    return PerfilIdentificadores.model_validate(p)


def _unidade(numero):
    o = Origem(arquivo_id='a', sha256='0' * 64, leitor_versao='x', identificador='i')
    return Unidade(id='u', condominio_id=PERFIS[PERFIL]['condominio_id'], administradora_id='adm_sell',
                   bloco_original='0', unidade_original=numero, chave_normalizada='k', normalizador_versao='v', origem=o)


def _linhas(tmp_path):
    ws = load_workbook(tmp_path / 'TESTE_LOCAL_NAO_IMPORTAR.xlsx').active
    cab = [c.value for c in ws[1]]
    return [dict(zip(cab, [c.value for c in x])) for x in ws.iter_rows(min_row=2) if x[29].value]


def test_perfil_exp04_sell_prazo_31_linha_257():
    p = PERFIS[PERFIL]
    assert PERFIL in PERFIS_EXP04 and (p['familia'], p['administradora_id']) == ('bbz_exp04', 'adm_sell')
    assert (p['codigo_origem_documentado'], p['dias'], p['origem_regua']['linha']) == ('544', 31, 257)
    assert p['cadastro_relacao_condominos'] is True and p['exclusoes'] == []
    assert p['integracao_status'] == 'APROVADA'


def test_reconhece_inadimplencia_e_relacao_pelo_codigo_e_nome_impressos():
    perfil, codigo, _ = reconhecer(_fin())
    assert (perfil['id'], codigo) == (PERFIL, '544')
    perfil, codigo, leitor = reconhecer(_rel(), cadastro=True)
    assert (perfil['id'], codigo, leitor) == (PERFIL, '0544', 'relacao_condominos_simplificada_pdf_v1')


def test_cabecalho_sem_nome_retido_na_leitura():
    lote = LeitorBBZXLSX().ler(_fin(), contexto=ContextoLeitura(PERFIS[PERFIL]['condominio_id'], 'adm_sell', 'x',
                                                                'inadimplencia', '544'))
    (u,), (p,) = lote.unidades, lote.pessoas
    assert (u.bloco_original, u.unidade_original, p.nome, p.relacao_unidade) == (
        '0', '000208', '', 'nome_ausente_no_cabecalho_financeiro')
    (r,) = [r for r in lote.ressalvas if r.codigo == 'BBZ_NOME_AUSENTE_NO_CABECALHO_FINANCEIRO']
    assert (r.gravidade, r.registro_id) == ('critico', u.id)


def test_relacao_preserva_unidade_textual_impressa():
    fonte = FonteRelacaoCondominos(_rel(extra=[('0', 'CONSTR', '900002', 'CONSTRUTORA FICTICIA', [])]))
    assert [r['unidade'] for r in fonte.registros] == ['000208', 'CONSTR']


@pytest.mark.parametrize('numero,codigo', [('000208', 'BLOT1-UNI0208'), ('000003', 'BLT1-UNI0003')])
def test_codigos_da_tabela_documental(numero, codigo):
    assert _perfil_saida().codificar(_unidade(numero), administradora_id='adm_sell') == (
        f'{codigo}-CONDOMINIO VIVAZ LAPA', codigo)


def test_unidade_fora_da_tabela_nao_e_codificada():
    with pytest.raises(ErroLeitura):
        _perfil_saida().codificar(_unidade('009999'), administradora_id='adm_sell')


def test_nome_vem_do_registro_unico_da_unidade_no_cadastro(tmp_path):
    r = analisar(_fin(), PedidoDiagnostico(data_ref=REF, modo='A'), processamento_id='vivaz_ficticio', destino=tmp_path,
                 cadastro=_rel(), historico=(), estado_historico='nao_disponivel')
    assert r['perfil'] == PERFIL
    assert (r['resumo']['elegivel'], r['resumo']['nao_elegivel']) == (1, 1)
    (linha,) = _linhas(tmp_path)
    assert (linha['NOME'], linha['EMAIL1'], linha['NM_CEDENTE_CEDENTE']) == (TITULAR, 'titular@exemplo.invalid', 'SELL')
    assert (linha['CEDENTE'], linha['COMPLEMENTO']) == ('BLOT1-UNI0208-CONDOMINIO VIVAZ LAPA', 'BLOT1-UNI0208')
    assert linha['NM_DIVIDA_CEDENTE'].startswith('COTA ') and linha['NM_DIVIDA_CEDENTE'].endswith(' - 1')


@pytest.mark.parametrize('cadastro', [None, 'outra_unidade'])
def test_sem_registro_da_unidade_fica_retida(tmp_path, cadastro):
    extra = {} if cadastro is None else {'cadastro': _rel(numero='000003')}
    r = analisar(_fin(), PedidoDiagnostico(data_ref=REF, modo='A'), processamento_id='vivaz_ficticio', destino=tmp_path,
                 historico=(), estado_historico='nao_disponivel', **extra)
    assert (r['resumo']['boletos_retidos'], r['resumo']['linhas_teste']) == (2, 0)
    assert not (tmp_path / 'TESTE_LOCAL_NAO_IMPORTAR.xlsx').exists()


@pytest.mark.parametrize('condominio', ['auto', PERFIL])
def test_http_inadimplencia_xlsx_e_relacao_pdf(tmp_path, condominio):
    with TestClient(criar_app_efemero(area_temporaria=tmp_path), base_url=ORIGIN) as c:
        boot(c)
        r = c.post('/api/conversoes', data={'data_ref': REF.isoformat(), 'modo': 'A', 'condominio': condominio},
                   files={'inadimplencia': ('r.xlsx', _fin()), 'cadastro': ('u.pdf', _rel())})
        assert r.status_code == 200, r.text
    assert not list(tmp_path.iterdir())


def test_homologacao_diagnostica_registrada():
    h = PERFIS[PERFIL]['homologacao_diagnostico']
    assert (h['estado'], h['data'], h['importacao_easycollector']) == ('HOMOLOGADO_PELO_RESPONSAVEL', '2026-12-18', 'NAO_EXECUTADA')
