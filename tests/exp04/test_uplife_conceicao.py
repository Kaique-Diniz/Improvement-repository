"""Condomínio Uplife Conceição (GRAICHE, código 1829): Relação Analítica de Pendentes em PDF (leitor BBZ) e
Relatório de Unidades - Completo em PDF (cadastro BBZ), prazo 31 da régua. Fixtures inteiramente sintéticas."""
from datetime import date
import json

import pytest
from fastapi.testclient import TestClient

from conversor.domain.canonical import Origem, Unidade
from conversor.export.identifiers import PerfilIdentificadores
from conversor.readers.exp04_identity import PERFIS_EXP04
from conversor.readers.text_support import ErroLeitura
from conversor.web.ephemeral import criar_app_efemero
from conversor.web.service import PERFIS, PERFIS_SAIDA_PATH, PedidoDiagnostico, analisar, reconhecer
from tests.bbz.analitico_fixtures import fechamento, recibo, relatorio, total_unidade, unidade
from tests.bbz.analitico_fixtures import valores as v
from tests.bbz.cadastro_fixtures import cadastro, ficha
from tests.web.test_classic_local import ORIGIN, boot

PERFIL = 'uplife_conceicao'
REF = date(2026, 12, 1)
NOME = 'UPLIFE CONCEICAO'
TITULAR = 'TITULAR INTEGRALMENTE FICTICIO'
SUFIXO = 'UPLIFE CONCEICAO'


def _fin(codigo='1829', nome=NOME):
    # 31/10 tem 31 dias em 01/12 (não entra: atraso estritamente superior a 31); 30/10 tem 32 (entra).
    pagina = [unidade('0', '000022', TITULAR),
              recibo('123456', '30/10/2026', '1', 'COND.OUTUBRO/2026', v('300,00')),
              recibo('123457', '31/10/2026', '1', 'COND.OUTUBRO/2026', v('200,00')),
              total_unidade(v('500,00')),
              *fechamento(1, v('500,00'))]
    return relatorio([pagina], codigo=codigo, nome=nome)


def _cad(codigo='1829'):
    return cadastro([ficha('000022', bloco='0', nome=TITULAR)], codigo=codigo, nome=NOME)


def _perfil_saida():
    (p,) = [x for x in json.loads(PERFIS_SAIDA_PATH.read_text(encoding='utf-8'))
            if x['condominio_id'] == PERFIS[PERFIL]['condominio_id']]
    return PerfilIdentificadores.model_validate(p)


def _unidade(bloco, numero):
    o = Origem(arquivo_id='a', sha256='0' * 64, leitor_versao='x', identificador='i')
    return Unidade(id='u', condominio_id=PERFIS[PERFIL]['condominio_id'], administradora_id='adm_graiche',
                   bloco_original=bloco, unidade_original=numero, chave_normalizada='k', normalizador_versao='v', origem=o)


def test_perfil_exp04_graiche_prazo_31_da_regua():
    p = PERFIS[PERFIL]
    assert PERFIL in PERFIS_EXP04 and (p['familia'], p['administradora_id']) == ('bbz_exp04', 'adm_graiche')
    assert (p['codigo_origem_documentado'], p['dias'], p['origem_regua']['linha']) == ('1829', 31, 234)
    assert (p['politica_cobranca_status'], p['integracao_status']) == (
        'CONFIRMADA_PELO_RESPONSAVEL_DIAGNOSTICO', 'APROVADA')


def test_reconhece_relacao_analitica_e_cadastro_pelo_codigo_e_nome_impressos():
    perfil, codigo, leitor = reconhecer(_fin())
    assert (perfil['id'], codigo, leitor) == (PERFIL, '1829', 'bbz_inadimplencia_pdf_v1')
    perfil, _, leitor = reconhecer(_cad(), cadastro=True)
    assert (perfil['id'], leitor) == (PERFIL, 'bbz_cadastro_geral_pdf_v1')
    with pytest.raises(ErroLeitura):
        reconhecer(_fin(codigo='1830'))


@pytest.mark.parametrize('numero,complemento', [('000022', 'BL00-UNI0022'), ('000141', 'BL00-UNI0141')])
def test_codigos_do_template(numero, complemento):
    assert _perfil_saida().codificar(_unidade('0', numero), administradora_id='adm_graiche') == (
        f'{complemento}-{SUFIXO}', complemento)


@pytest.mark.parametrize('bloco,numero', [('1', '000022'), ('00', '000022'), ('0', '0012345'), ('0', 'LJ0001')])
def test_bloco_ou_unidade_sem_evidencia_nao_e_codificado(bloco, numero):
    with pytest.raises(ErroLeitura):
        _perfil_saida().codificar(_unidade(bloco, numero), administradora_id='adm_graiche')


def test_conversao_prazo_31_com_cadastro(tmp_path):
    r = analisar(_fin(), PedidoDiagnostico(data_ref=REF, modo='A'), processamento_id='uplife_ficticio', destino=tmp_path,
                 cadastro=_cad(), historico=(), estado_historico='nao_disponivel')
    assert r['perfil'] == PERFIL
    assert (r['resumo']['elegivel'], r['resumo']['nao_elegivel']) == (1, 1)
    assert r['cadastro_bbz']['resumo']['documentos_validos_vinculados'] == 1
    (u,) = r['codificacao_template']['unidades'].values()
    assert (u['unidade_original'], u['estado']) == ('000022', 'codificado_para_teste')


@pytest.mark.parametrize('condominio', ['auto', PERFIL])
def test_http_relacao_analitica_e_cadastro(tmp_path, condominio):
    with TestClient(criar_app_efemero(area_temporaria=tmp_path), base_url=ORIGIN) as c:
        boot(c)
        r = c.post('/api/conversoes', data={'data_ref': REF.isoformat(), 'modo': 'A', 'condominio': condominio},
                   files={'inadimplencia': ('a.pdf', _fin()), 'cadastro': ('u.pdf', _cad())})
        assert r.status_code == 200, r.text
    assert not list(tmp_path.iterdir())


def test_homologacao_diagnostica_registrada():
    h = PERFIS[PERFIL]['homologacao_diagnostico']
    assert (h['estado'], h['data'], h['importacao_easycollector']) == ('HOMOLOGADO_PELO_RESPONSAVEL', '2026-12-16', 'NAO_EXECUTADA')
