"""TEG Corazza (BBZ 1881): relatório analítico de pendentes e Relatório de Unidades em PDF protegidos sem
senha, prazo 30 da régua e torres 01/02/03 -> BLT1/BLT2/BLT3 do template de outubro/2026. Fixtures sintéticas."""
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
from tests.bbz.analitico_fixtures import (fechamento, recibo, relatorio, total_recibo, total_unidade, unidade,
                                          valores as v)
from tests.bbz.cadastro_fixtures import cadastro, ficha
from tests.web.test_classic_local import ORIGIN, boot

PERFIL = 'teg_corazza'
REF = date(2026, 11, 10)
SUFIXO = 'CONDOMINIO TEG CORAZZA'
NOME = 'TEG CORAZZA'


def _fin(codigo='1881', nome=NOME, protecao='permitida'):
    # Torre 01: cota de 09/10 (32 dias) e de 10/10 (31 dias, > 30); torre 03: cota de 11/10 (30 dias).
    paginas = [[unidade('01', '000101'),
                recibo('90000001', '09/10/2026', '1', 'COND. OUT/26', v('100,00'), marcador='A'),
                total_recibo(v('100,00')),
                recibo('90000002', '10/10/2026', '1', 'COND. OUT/26', v('100,00')),
                total_recibo(v('100,00')), total_unidade(v('200,00')),
                unidade('03', '001204', 'OUTRO TITULAR FICTICIO', '000.000.002-72'),
                recibo('90000003', '11/10/2026', '1', 'COND. OUT/26', v('100,00')),
                total_recibo(v('100,00')), total_unidade(v('100,00')),
                *fechamento(2, v('300,00'), (('Acordo', '1', '100,00'),))]]
    return relatorio(paginas, codigo=codigo, nome=nome, protecao=protecao)


def _cad(protecao='permitida', codigo='001881', nome='TEG CORAZZA'):
    return cadastro([ficha('000101', bloco='01'), ficha('001204', bloco='03')], total=2, codigo=codigo, nome=nome,
                    protecao=protecao)


def _perfil_saida():
    (p,) = [x for x in json.loads(PERFIS_SAIDA_PATH.read_text(encoding='utf-8'))
            if x['condominio_id'] == PERFIS[PERFIL]['condominio_id']]
    return PerfilIdentificadores.model_validate(p)


def _unidade(bloco, numero):
    o = Origem(arquivo_id='a', sha256='0' * 64, leitor_versao='x', identificador='i')
    return Unidade(id='u', condominio_id=PERFIS[PERFIL]['condominio_id'], administradora_id='adm_bbz',
                   bloco_original=bloco, unidade_original=numero, chave_normalizada='k', normalizador_versao='v', origem=o)


def test_perfil_exp04_bbz_prazo_30_e_pdfs_protegidos_declarados():
    p = PERFIS[PERFIL]
    assert PERFIL in PERFIS_EXP04 and (p['familia'], p['administradora_id']) == ('bbz_exp04', 'adm_bbz')
    assert (p['codigo_origem_documentado'], p['dias'], p['origem_regua']['linha']) == ('1881', 30, 470)
    assert p['inadimplencia_pdf_protegido_sem_senha'] is True and p['cadastro_pdf_protegido_sem_senha'] is True
    assert (p['politica_cobranca_status'], p['integracao_status']) == (
        'CONFIRMADA_PELO_RESPONSAVEL_DIAGNOSTICO', 'APROVADA')


def test_reconhece_financeiro_protegido_e_cadastro_pelos_codigos_e_nomes_impressos():
    perfil, codigo, leitor = reconhecer(_fin())
    assert (perfil['id'], codigo, leitor) == (PERFIL, '1881', 'bbz_inadimplencia_pdf_v1')
    perfil, codigo, leitor = reconhecer(_cad(), cadastro=True)
    assert (perfil['id'], codigo, leitor) == (PERFIL, '1881', 'bbz_cadastro_geral_pdf_v1')
    # Também sem proteção o relatório analítico é aceito para este perfil.
    assert reconhecer(_fin(protecao=None))[0]['id'] == PERFIL


@pytest.mark.parametrize('kwargs,esperado', [
    ({'codigo': '1882'}, 'IDENTIDADE_DOCUMENTAL_CONFLITANTE'),
    ({'protecao': 'senha'}, 'PDF_NAO_EXTRAIVEL_COM_SEGURANCA'),
    ({'protecao': 'proibida'}, 'PDF_NAO_EXTRAIVEL_COM_SEGURANCA')])
def test_financeiro_protegido_de_outra_identidade_ou_sem_extracao_falha(kwargs, esperado):
    with pytest.raises(ErroLeitura) as erro:
        reconhecer(_fin(**kwargs))
    assert erro.value.codigo == esperado


def test_financeiro_protegido_de_perfil_sem_a_excecao_falha():
    # Sublime Vila Prudente (1297) não declara relatório financeiro protegido.
    with pytest.raises(ErroLeitura) as erro:
        reconhecer(_fin(codigo='1297', nome='CONDOMINIO SUBLIME VILA PRUDENTE'))
    assert erro.value.codigo == 'INADIMPLENCIA_PROTEGIDA_NAO_HABILITADA_PARA_O_PERFIL'


@pytest.mark.parametrize('bloco,numero,complemento', [
    ('01', '000101', 'BLT1-UNI0101'), ('02', '000203', 'BLT2-UNI0203'), ('03', '001204', 'BLT3-UNI1204')])
def test_codigos_do_template(bloco, numero, complemento):
    assert _perfil_saida().codificar(_unidade(bloco, numero), administradora_id='adm_bbz') == (
        f'{complemento}-{SUFIXO}', complemento)


@pytest.mark.parametrize('bloco,numero', [('04', '000101'), ('00', '000101'), ('T1', '000101'), ('1', '000101'),
                                          ('01', '0012345'), ('01', 'LJ0001')])
def test_bloco_ou_unidade_sem_evidencia_nao_e_codificado(bloco, numero):
    with pytest.raises(ErroLeitura):
        _perfil_saida().codificar(_unidade(bloco, numero), administradora_id='adm_bbz')


def test_conversao_prazo_30_com_pdfs_protegidos(tmp_path):
    r = analisar(_fin(), PedidoDiagnostico(data_ref=REF, modo='A'), processamento_id='teg_ficticio',
                 destino=tmp_path, cadastro=_cad(), historico=(), estado_historico='nao_disponivel')
    assert r['perfil'] == PERFIL
    # 32 e 31 dias passam; 30 não (> 30). O acordo (A) não exclui neste perfil.
    assert r['resumo']['elegivel'] == 2 and r['resumo']['nao_elegivel'] == 1
    unidades = r['codificacao_template']['unidades'].values()
    assert sorted((u['bloco_original'], u['estado']) for u in unidades) == [
        ('01', 'codificado_para_teste'), ('03', 'codificado_para_teste')]


@pytest.mark.parametrize('protecao,esperado', [('permitida', 200), ('proibida', 422), ('senha', 422)])
def test_http_financeiro_e_cadastro_protegidos_sem_senha(tmp_path, protecao, esperado):
    with TestClient(criar_app_efemero(area_temporaria=tmp_path), base_url=ORIGIN) as c:
        boot(c)
        r = c.post('/api/conversoes', data={'data_ref': REF.isoformat(), 'modo': 'A', 'condominio': PERFIL},
                   files={'inadimplencia': ('p.pdf', _fin(protecao=protecao)), 'cadastro': ('c.pdf', _cad())})
        assert r.status_code == esperado, r.text
    assert not list(tmp_path.iterdir())


def test_http_financeiro_protegido_de_perfil_sem_a_excecao_e_recusado(tmp_path):
    with TestClient(criar_app_efemero(area_temporaria=tmp_path), base_url=ORIGIN) as c:
        boot(c)
        r = c.post('/api/conversoes', data={'data_ref': REF.isoformat(), 'modo': 'A', 'condominio': 'auto'},
                   files={'inadimplencia': ('p.pdf', _fin(codigo='1297', nome='CONDOMINIO SUBLIME VILA PRUDENTE'))})
        # O motivo detalhado fica fora da resposta HTTP.
        assert r.status_code == 422 and r.json()['detail'] == 'DOCUMENTO_NAO_CONVERTIDO_COM_SEGURANCA'
    assert not list(tmp_path.iterdir())
