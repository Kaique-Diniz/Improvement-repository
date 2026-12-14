"""VN Millennium Faria Lima (BBZ 1019): identidade, prazo 30 da régua, códigos dos templates e
conversão aprovada pelo responsável. Fixtures sintéticas."""
from datetime import date
import json

import pytest

from conversor.domain.canonical import Origem, Unidade
from conversor.export.identifiers import PerfilIdentificadores
from conversor.readers.exp04_identity import PERFIS_EXP04
from conversor.readers.text_support import ErroLeitura
from conversor.web.service import PERFIS, PERFIS_SAIDA_PATH, PedidoDiagnostico, analisar, reconhecer
from tests.bbz.cadastro_fixtures import cadastro
from tests.bbz.conftest import planilha, recibo, unidade

PERFIL = 'vn_millennium_faria_lima'
REF = date(2026, 12, 14)
SUFIXO = 'VN MILLENNIUM FARIA LIMA'
NOME_IMPRESSO = 'CONDOMINIO VN MILLENNIUM FARIA LIMA'


def _fin(codigo='1019', nome=NOME_IMPRESSO):
    return planilha([unidade('001502', bloco='H', recibos=[recibo('90000001', due=date(2026, 10, 10))])], codigo=codigo, nome=nome)


def _perfil_saida():
    (p,) = [x for x in json.loads(PERFIS_SAIDA_PATH.read_text(encoding='utf-8'))
            if x['condominio_id'] == PERFIS[PERFIL]['condominio_id']]
    return PerfilIdentificadores.model_validate(p)


def _unidade(bloco, numero):
    o = Origem(arquivo_id='a', sha256='0' * 64, leitor_versao='x', identificador='i')
    return Unidade(id='u', condominio_id=PERFIS[PERFIL]['condominio_id'], administradora_id='adm_bbz',
                   bloco_original=bloco, unidade_original=numero, chave_normalizada='k', normalizador_versao='v', origem=o)


def test_perfil_exp04_bbz_prazo_30_da_regua_e_status_aprovados():
    p = PERFIS[PERFIL]
    assert PERFIL in PERFIS_EXP04 and (p['familia'], p['administradora_id']) == ('bbz_exp04', 'adm_bbz')
    assert (p['codigo_origem_documentado'], p['dias'], p['origem_regua']['linha']) == ('1019', 30, 244)
    assert (p['politica_cobranca_status'], p['integracao_status']) == ('CONFIRMADA_PELO_RESPONSAVEL_DIAGNOSTICO', 'APROVADA')


def test_reconhece_inadimplencia_e_cadastro_pelo_codigo_e_nome_impressos():
    perfil, codigo, leitor = reconhecer(_fin())
    assert (perfil['id'], codigo, leitor) == (PERFIL, '1019', 'bbz_inadimplencia_xlsx_v1')
    perfil, codigo, leitor = reconhecer(cadastro(codigo='001019', nome=NOME_IMPRESSO), cadastro=True)
    assert (perfil['id'], leitor) == (PERFIL, 'bbz_cadastro_geral_pdf_v1')
    with pytest.raises(ErroLeitura) as erro:
        reconhecer(_fin(codigo='1020'))
    assert erro.value.codigo == 'IDENTIDADE_DOCUMENTAL_CONFLITANTE'


@pytest.mark.parametrize('bloco,numero,complemento', [
    ('H', '001502', 'BLH-UNI1502'), ('H', '000302', 'BLH-UNI0302'), ('P', '002902', 'BLP-UNI2902'),
    ('LJ', 'LJ0001', 'BLLJ-UNI0001')])
def test_codigos_do_template(bloco, numero, complemento):
    assert _perfil_saida().codificar(_unidade(bloco, numero), administradora_id='adm_bbz') == (
        f'{complemento}-{SUFIXO}', complemento)


@pytest.mark.parametrize('bloco,numero', [('A', '001502'), ('H', 'LJ0001'), ('LJ', '000001'), ('LJ', 'LO0001'),
                                          ('P', '0012345')])
def test_bloco_ou_unidade_sem_evidencia_nao_e_codificado(bloco, numero):
    with pytest.raises(ErroLeitura):
        _perfil_saida().codificar(_unidade(bloco, numero), administradora_id='adm_bbz')


def test_conversao_aprovada_prazo_30_e_codigos(tmp_path):
    fin = planilha([unidade('001502', bloco='H', recibos=[recibo('90000001', due=date(2026, 11, 13)),
                                                          recibo('90000002', due=date(2026, 11, 14))]),
                    unidade('LJ0001', bloco='LJ', recibos=[recibo('90000003', due=date(2026, 9, 10))])],
                   codigo='1019', nome=NOME_IMPRESSO)
    r = analisar(fin, PedidoDiagnostico(data_ref=REF, modo='A'), processamento_id='vn_ficticio', destino=tmp_path)
    assert r['perfil'] == PERFIL
    unidades = r['codificacao_template']['unidades'].values()
    assert sorted(u['cedente'] for u in unidades) == [f'BLH-UNI1502-{SUFIXO}', f'BLLJ-UNI0001-{SUFIXO}']
    # 31 dias passa, 30 não (> 30).
    assert r['resumo']['elegivel'] == 2 and r['resumo']['nao_elegivel'] == 1
