"""Línea Tatuapé Setor Studio Torre 3 (BBZ 1770): cadastro emitido sob o código 576, ficha fora do
resumo, prazo 30 da régua e códigos do template de outubro/2026. Fixtures sintéticas."""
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
from tests.bbz.cadastro_fixtures import cadastro, ficha
from tests.bbz.conftest import planilha, recibo, unidade
from tests.web.test_classic_local import ORIGIN, boot

PERFIL = 'linea_tatuape_studio_torre_3'
REF = date(2026, 10, 14)
SUFIXO = 'CONDOMINIO LINEA TATUAPE STUDIO TORRE 3'
NOME_FIN = 'COND. LINEA TATUAPE SETOR STUDIO TORRE 3'
NOME_CAD = 'COND LINEA TATUAPE TORRE STUDIO'


def _fin(codigo='1770', nome=NOME_FIN, recibos=None):
    return planilha([unidade('000101', bloco='03', recibos=recibos or [recibo('90000001', due=date(2026, 9, 1))])],
                    codigo=codigo, nome=nome)


def _cad(fichas=None, *, total=1, codigo='000576', nome=NOME_CAD, protecao=None):
    # Uma ficha por página, como nas demais fixtures BBZ.
    return cadastro(fichas or [ficha('0101', bloco='3')], total=total, codigo=codigo, nome=nome, protecao=protecao)


def _perfil_saida():
    (p,) = [x for x in json.loads(PERFIS_SAIDA_PATH.read_text(encoding='utf-8'))
            if x['condominio_id'] == PERFIS[PERFIL]['condominio_id']]
    return PerfilIdentificadores.model_validate(p)


def _unidade(bloco, numero):
    o = Origem(arquivo_id='a', sha256='0' * 64, leitor_versao='x', identificador='i')
    return Unidade(id='u', condominio_id=PERFIS[PERFIL]['condominio_id'], administradora_id='adm_bbz',
                   bloco_original=bloco, unidade_original=numero, chave_normalizada='k', normalizador_versao='v', origem=o)


def test_perfil_exp04_bbz_prazo_30_e_cadastro_declarado():
    p = PERFIS[PERFIL]
    assert PERFIL in PERFIS_EXP04 and (p['familia'], p['administradora_id']) == ('bbz_exp04', 'adm_bbz')
    assert (p['codigo_origem_documentado'], p['dias'], p['origem_regua']['linha']) == ('1770', 30, 272)
    assert (p['cadastro_documentado']['codigo_origem'], p['cadastro_bbz_blocos_fora_do_resumo']) == ('576', ['0'])
    assert (p['politica_cobranca_status'], p['integracao_status']) == ('CONFIRMADA_PELO_RESPONSAVEL_DIAGNOSTICO', 'APROVADA')


def test_reconhece_financeiro_e_cadastro_pelos_codigos_e_nomes_impressos():
    perfil, codigo, leitor = reconhecer(_fin())
    assert (perfil['id'], codigo, leitor) == (PERFIL, '1770', 'bbz_inadimplencia_xlsx_v1')
    perfil, codigo, leitor = reconhecer(_cad(), cadastro=True)
    assert (perfil['id'], codigo, leitor) == (PERFIL, '576', 'bbz_cadastro_geral_pdf_v1')


@pytest.mark.parametrize('codigo,nome,cadastro_', [
    ('576', NOME_FIN, False),          # código do cadastro não vale para o financeiro
    ('1771', NOME_FIN, False),
    ('000577', NOME_CAD, True),        # nome do cadastro com outro código
    ('001770', NOME_CAD, True)])       # nome do cadastro só vale com o código declarado
def test_codigo_e_nome_precisam_ser_os_documentados(codigo, nome, cadastro_):
    conteudo = _cad(codigo=codigo, nome=nome) if cadastro_ else _fin(codigo=codigo, nome=nome)
    with pytest.raises(ErroLeitura) as erro:
        reconhecer(conteudo, cadastro=cadastro_)
    assert erro.value.codigo == 'IDENTIDADE_DOCUMENTAL_CONFLITANTE'


@pytest.mark.parametrize('numero,complemento', [('000101', 'BL03-UNI0101'), ('002315', 'BL03-UNI2315')])
def test_codigos_do_template(numero, complemento):
    assert _perfil_saida().codificar(_unidade('03', numero), administradora_id='adm_bbz') == (
        f'{complemento}-{SUFIXO}', complemento)


@pytest.mark.parametrize('bloco,numero', [('3', '000101'), ('02', '000101'), ('0', '000101'), ('03', 'LJ0001')])
def test_bloco_ou_unidade_sem_evidencia_nao_e_codificado(bloco, numero):
    with pytest.raises(ErroLeitura):
        _perfil_saida().codificar(_unidade(bloco, numero), administradora_id='adm_bbz')


def test_conversao_associa_cadastro_576_e_descarta_ficha_fora_do_resumo(tmp_path):
    fin = _fin(recibos=[recibo('90000001', due=date(2026, 9, 13)), recibo('90000002', due=date(2026, 9, 14))])
    cad = _cad([ficha('0001', bloco='0', documento='00000000000191'), ficha('0101', bloco='3')], total=1)
    r = analisar(fin, PedidoDiagnostico(data_ref=REF, modo='A'), processamento_id='linea_ficticio', destino=tmp_path,
                 cadastro=cad)
    assert r['perfil'] == PERFIL
    # 31 dias passa, 30 não (> 30).
    assert r['resumo']['elegivel'] == 1 and r['resumo']['nao_elegivel'] == 1
    assert r['cadastro_bbz']['resumo']['documentos_validos_vinculados'] == 1
    original = next(tmp_path.rglob('cadastro_bbz_original.json')).read_text(encoding='utf-8')
    assert original.count('BBZ_CADASTRO_FICHA_FORA_DO_RESUMO_DESCARTADA') == 1
    assert r['cadastro_bbz']['resumo']['unidades_cadastrais_lidas'] == 1
    assert [u['cedente'] for u in r['codificacao_template']['unidades'].values()] == [f'BL03-UNI0101-{SUFIXO}']


def test_ficha_fora_do_resumo_so_e_descartada_no_bloco_declarado(tmp_path):
    cad = _cad([ficha('0001', bloco='5'), ficha('0101', bloco='3')], total=1)
    with pytest.raises(ErroLeitura) as erro:
        analisar(_fin(), PedidoDiagnostico(data_ref=REF, modo='A'), processamento_id='linea_bloco', destino=tmp_path,
                 cadastro=cad)
    assert erro.value.codigo == 'BBZ_CADASTRO_CONTAGEM_UNIDADES_DIVERGENTE'


def test_outro_perfil_continua_exigindo_o_mesmo_codigo(tmp_path):
    fin = planilha([unidade('000113', bloco='R')], codigo='1704', nome='CITZY PAULISTA')
    cad = cadastro([ficha('000113', bloco='R')], codigo='000576', nome=NOME_CAD)
    with pytest.raises(ErroLeitura) as erro:
        analisar(fin, PedidoDiagnostico(data_ref=REF, modo='A'), processamento_id='citzy_576', destino=tmp_path,
                 cadastro=cad)
    assert erro.value.codigo == 'CADASTRO_DE_OUTRO_CONDOMINIO'


@pytest.mark.parametrize('protecao,esperado', [('permitida', 200), ('proibida', 422), ('senha', 422)])
def test_http_cadastro_576_protegido_sem_senha(tmp_path, protecao, esperado):
    with TestClient(criar_app_efemero(area_temporaria=tmp_path), base_url=ORIGIN) as c:
        boot(c)
        r = c.post('/api/conversoes', data={'data_ref': REF.isoformat(), 'modo': 'A', 'condominio': PERFIL},
                   files={'inadimplencia': ('a.xlsx', _fin()), 'cadastro': ('c.pdf', _cad(protecao=protecao))})
        assert r.status_code == esperado, r.text
    assert not list(tmp_path.iterdir())
