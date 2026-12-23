"""Edifício Mozaik Vila Sônia (GRAICHE, código 1477): inadimplência BBZ em XLSX, Relatório de Unidades - Completo
em PDF com contagem divergente aceita só para o arquivo aprovado e prazo 31 da régua. Fixtures sintéticas."""
from datetime import date
from hashlib import sha256
import json

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook

from conversor.domain.canonical import Origem, Unidade
from conversor.export.identifiers import PerfilIdentificadores
from conversor.readers.bbz_cadastro import LeitorCadastroBBZ
from conversor.readers.exp04_identity import PERFIS_EXP04
from conversor.readers.text_support import ContextoLeitura, ErroLeitura
from conversor.web.ephemeral import criar_app_efemero
from conversor.web.service import PERFIS, PERFIS_SAIDA_PATH, PedidoDiagnostico, analisar, reconhecer
from tests.bbz.cadastro_fixtures import CPF, NOME as NOME_TITULAR, cadastro, ficha
from tests.bbz.conftest import planilha, recibo, unidade
from tests.web.test_classic_local import ORIGIN, boot

PERFIL = 'mozaik_vila_sonia'
REF = date(2026, 10, 22)
NOME = 'MOZAIK VILA SONIA - RESIDENCIAL 1'
SUFIXO = 'EDIFICIO MOZAIK VILA SONIA'


def _fin(codigo='1477', nome=NOME):
    # 21/09 tem 31 dias em 22/10 (não entra: atraso estritamente superior a 31); 20/09 tem 32 (entra).
    return planilha([unidade('000013', bloco='0', recibos=[recibo('90000001', due=date(2026, 9, 20)),
                                                          recibo('90000002', due=date(2026, 9, 21))])],
                    codigo=codigo, nome=nome)


def _cad(fichas=('000013',), total=1, codigo='001477'):
    return cadastro([ficha(n, bloco='0') for n in fichas], total=total, codigo=codigo, nome=NOME)


def _ler(raw, aceitas=()):
    return LeitorCadastroBBZ(contagem_divergente_aceita=aceitas).ler(raw, contexto=ContextoLeitura(
        PERFIS[PERFIL]['condominio_id'], 'adm_graiche', 'x', 'cadastro', '1477'))


def _perfil_saida():
    (p,) = [x for x in json.loads(PERFIS_SAIDA_PATH.read_text(encoding='utf-8'))
            if x['condominio_id'] == PERFIS[PERFIL]['condominio_id']]
    return PerfilIdentificadores.model_validate(p)


def _unidade(bloco, numero):
    o = Origem(arquivo_id='a', sha256='0' * 64, leitor_versao='x', identificador='i')
    return Unidade(id='u', condominio_id=PERFIS[PERFIL]['condominio_id'], administradora_id='adm_graiche',
                   bloco_original=bloco, unidade_original=numero, chave_normalizada='k', normalizador_versao='v', origem=o)


def test_perfil_exp04_graiche_prazo_31_da_regua_e_excecao_de_contagem_de_um_arquivo():
    p = PERFIS[PERFIL]
    assert PERFIL in PERFIS_EXP04 and (p['familia'], p['administradora_id']) == ('bbz_exp04', 'adm_graiche')
    assert (p['codigo_origem_documentado'], p['dias'], p['origem_regua']['linha']) == ('1477', 31, 358)
    assert (p['politica_cobranca_status'], p['integracao_status']) == (
        'CONFIRMADA_PELO_RESPONSAVEL_DIAGNOSTICO', 'APROVADA')
    (e,) = p['cadastro_bbz_contagem_divergente_aceita']
    assert (e['sha256'], e['fichas'], e['resumo']) == (p['fontes_homologacao_sha256']['cadastro'], 272, 271)


def test_reconhece_inadimplencia_e_cadastro_pelo_codigo_e_nome_impressos():
    perfil, codigo, leitor = reconhecer(_fin())
    assert (perfil['id'], codigo, leitor) == (PERFIL, '1477', 'bbz_inadimplencia_xlsx_v1')
    perfil, _, leitor = reconhecer(_cad(), cadastro=True)
    assert (perfil['id'], leitor) == (PERFIL, 'bbz_cadastro_geral_pdf_v1')
    with pytest.raises(ErroLeitura) as erro:
        reconhecer(_fin(codigo='1478'))
    assert erro.value.codigo == 'IDENTIDADE_DOCUMENTAL_CONFLITANTE'


def test_contagem_divergente_so_e_aceita_para_o_arquivo_e_o_par_declarados():
    raw = _cad(('000011', '000012'), total=1)
    digest = sha256(raw).hexdigest()
    with pytest.raises(ErroLeitura) as erro:
        _ler(raw)
    assert erro.value.codigo == 'BBZ_CADASTRO_CONTAGEM_UNIDADES_DIVERGENTE'
    for outra in ({'sha256': '0' * 64, 'fichas': 2, 'resumo': 1}, {'sha256': digest, 'fichas': 3, 'resumo': 1},
                  {'sha256': digest, 'fichas': 2, 'resumo': 2}):
        with pytest.raises(ErroLeitura):
            _ler(raw, [outra])
    lote = _ler(raw, [{'sha256': digest, 'fichas': 2, 'resumo': 1}])
    assert len(lote.unidades) == 2
    (alerta,) = [r for r in lote.ressalvas if r.codigo == 'BBZ_CADASTRO_CONTAGEM_DIVERGENTE_ACEITA']
    assert alerta.gravidade == 'alerta'
    assert json.loads(alerta.valores_originais[0]) == {'fichas': 2, 'resumo': 1, 'sha256': digest}


def test_contagem_exata_nao_gera_alerta():
    lote = _ler(_cad())
    assert not [r for r in lote.ressalvas if r.codigo == 'BBZ_CADASTRO_CONTAGEM_DIVERGENTE_ACEITA']


@pytest.mark.parametrize('numero,complemento', [('000013', 'BL00-UNI0013'), ('000348', 'BL00-UNI0348')])
def test_codigos_do_template(numero, complemento):
    assert _perfil_saida().codificar(_unidade('0', numero), administradora_id='adm_graiche') == (
        f'{complemento}-{SUFIXO}', complemento)


@pytest.mark.parametrize('bloco,numero', [('1', '000013'), ('00', '000013'), ('0', '0012345')])
def test_bloco_ou_unidade_sem_evidencia_nao_e_codificado(bloco, numero):
    with pytest.raises(ErroLeitura):
        _perfil_saida().codificar(_unidade(bloco, numero), administradora_id='adm_graiche')


def test_conversao_prazo_31_com_cpf_do_cadastro(tmp_path):
    r = analisar(_fin(), PedidoDiagnostico(data_ref=REF, modo='A'), processamento_id='mozaik_ficticio', destino=tmp_path,
                 cadastro=_cad(), historico=(), estado_historico='nao_disponivel')
    assert r['perfil'] == PERFIL
    assert (r['resumo']['elegivel'], r['resumo']['nao_elegivel']) == (1, 1)
    ws = load_workbook(tmp_path / 'TESTE_LOCAL_NAO_IMPORTAR.xlsx').active
    cab = [c.value for c in ws[1]]
    (linha,) = [dict(zip(cab, [c.value for c in x])) for x in ws.iter_rows(min_row=2)]
    assert (linha['NOME'], linha['CPF']) == (NOME_TITULAR, CPF)
    assert (linha['NM_CEDENTE_CEDENTE'], linha['PRODUTO_CEDENTE']) == ('GRAICHE', SUFIXO)
    assert (linha['CEDENTE'], linha['COMPLEMENTO']) == (f'BL00-UNI0013-{SUFIXO}', 'BL00-UNI0013')


@pytest.mark.parametrize('condominio', ['auto', PERFIL])
def test_http_inadimplencia_xlsx_e_cadastro_pdf(tmp_path, condominio):
    with TestClient(criar_app_efemero(area_temporaria=tmp_path), base_url=ORIGIN) as c:
        boot(c)
        r = c.post('/api/conversoes', data={'data_ref': REF.isoformat(), 'modo': 'A', 'condominio': condominio},
                   files={'inadimplencia': ('r.xlsx', _fin()), 'cadastro': ('u.pdf', _cad())})
        assert r.status_code == 200, r.text
    assert not list(tmp_path.iterdir())


def test_homologacao_diagnostica_registrada():
    h = PERFIS[PERFIL]['homologacao_diagnostico']
    assert (h['estado'], h['data'], h['importacao_easycollector']) == ('HOMOLOGADO_PELO_RESPONSAVEL', '2026-12-16', 'NAO_EXECUTADA')


def test_contagem_aceita_chega_ao_resultado_e_a_auditoria(tmp_path, monkeypatch):
    raw = _cad(('000013', '000014'), total=1)
    monkeypatch.setitem(PERFIS, PERFIL, dict(PERFIS[PERFIL], cadastro_bbz_contagem_divergente_aceita=[
        {'sha256': sha256(raw).hexdigest(), 'fichas': 2, 'resumo': 1}]))
    r = analisar(_fin(), PedidoDiagnostico(data_ref=REF, modo='A'), processamento_id='mozaik_contagem', destino=tmp_path,
                 cadastro=raw, historico=(), estado_historico='nao_disponivel')
    (o,) = [o for o in r['ocorrencias'] if o['codigo'] == 'BBZ_CADASTRO_CONTAGEM_DIVERGENTE_ACEITA']
    assert (o['gravidade'], o['escopo']) == ('alerta', 'arquivo')
    assert 'BBZ_CADASTRO_CONTAGEM_DIVERGENTE_ACEITA' in (tmp_path / 'auditoria.json').read_text(encoding='utf-8')
