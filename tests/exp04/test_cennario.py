"""Edifício Cennario (GRAICHE, código 1944): inadimplência BBZ em XLSX, Relação de Condôminos Simplificada em PDF,
prazo 31 da régua e códigos BL-UNI####-800 (sem código de bloco) dos templates. Fixtures sintéticas."""
from datetime import date
import json

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook
from pydantic import ValidationError

from conversor.domain.canonical import Origem, Unidade
from conversor.export.identifiers import FormatoTipoUnidade, PerfilIdentificadores
from conversor.readers.exp04_identity import PERFIS_EXP04
from conversor.readers.text_support import ErroLeitura
from conversor.web.ephemeral import criar_app_efemero
from conversor.web.service import PERFIS, PERFIS_SAIDA_PATH, PedidoDiagnostico, analisar, reconhecer
from tests.bbz.conftest import planilha, recibo, unidade
from tests.exp04.test_vibra_lapa import relacao
from tests.web.test_classic_local import ORIGIN, boot

PERFIL = 'cennario'
REF = date(2026, 10, 7)
NOME = 'CENNARIO'
TITULAR = 'TITULAR INTEGRALMENTE FICTICIO'


def _fin(codigo='1944', nome=NOME):
    # 05/09 tem 32 dias em 07/10 (entra); 06/09 tem 31 (não entra: atraso estritamente superior a 31).
    u = unidade('000031', bloco='0', recibos=[recibo('90000001', due=date(2026, 9, 5)),
                                             recibo('90000002', due=date(2026, 9, 6))])
    return planilha([dict(u, nome=TITULAR)], codigo=codigo, nome=nome)


def _rel(codigo='1944'):
    return relacao([('0', '000031', '900001', TITULAR, [
        ('Cliente', ('E', '-', 'mail', ': ', 'titular', '@', 'exemplo', '.', 'invalid'))])], codigo=codigo, nome=NOME)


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
    assert (p['codigo_origem_documentado'], p['dias'], p['origem_regua']['linha']) == ('1944', 31, 71)
    assert (p['politica_cobranca_status'], p['integracao_status']) == (
        'CONFIRMADA_PELO_RESPONSAVEL_DIAGNOSTICO', 'APROVADA')


def test_reconhece_inadimplencia_e_relacao_pelo_codigo_e_nome_impressos():
    perfil, codigo, leitor = reconhecer(_fin())
    assert (perfil['id'], codigo, leitor) == (PERFIL, '1944', 'bbz_inadimplencia_xlsx_v1')
    perfil, codigo, leitor = reconhecer(_rel(), cadastro=True)
    assert (perfil['id'], codigo, leitor) == (PERFIL, '1944', 'relacao_condominos_simplificada_pdf_v1')
    with pytest.raises(ErroLeitura) as erro:
        reconhecer(_fin(codigo='1945'))
    assert erro.value.codigo == 'IDENTIDADE_DOCUMENTAL_CONFLITANTE'


@pytest.mark.parametrize('numero,complemento', [('000031', 'BL-UNI0031'), ('000212', 'BL-UNI0212')])
def test_codigos_do_template_sem_codigo_de_bloco(numero, complemento):
    assert _perfil_saida().codificar(_unidade('0', numero), administradora_id='adm_graiche') == (
        f'{complemento}-800', complemento)


@pytest.mark.parametrize('bloco,numero', [('1', '000031'), ('00', '000031'), ('0', '0012345')])
def test_bloco_ou_unidade_sem_evidencia_nao_e_codificado(bloco, numero):
    with pytest.raises(ErroLeitura):
        _perfil_saida().codificar(_unidade(bloco, numero), administradora_id='adm_graiche')


BASE = dict(bloco_original='0', tipo='numerica', prefixo_cedente='UNI', prefixo_complemento='UNI')


def test_bloco_de_saida_vazio_so_quando_declarado():
    f = FormatoTipoUnidade(**BASE, bloco_cedente='', bloco_complemento='', bloco_saida_vazio=True)
    assert (f.bloco_cedente, f.bloco_complemento) == ('', '')
    assert FormatoTipoUnidade.model_validate(f.model_dump()) == f
    for kw in (dict(bloco_cedente='', bloco_complemento=''),
               dict(bloco_cedente='00', bloco_complemento='', bloco_saida_vazio=True),
               dict(bloco_cedente='\x00', bloco_complemento='\x00')):
        with pytest.raises(ValidationError):
            FormatoTipoUnidade(**BASE, **kw)
    with pytest.raises(ValidationError):
        FormatoTipoUnidade(**dict(BASE, tipo='literal'), padrao_literal='[0-9]{4}', bloco_cedente='',
                           bloco_complemento='', bloco_saida_vazio=True)


def test_conversao_prazo_31_com_contatos_da_relacao(tmp_path):
    r = analisar(_fin(), PedidoDiagnostico(data_ref=REF, modo='A'), processamento_id='cennario_ficticio', destino=tmp_path,
                 cadastro=_rel(), historico=(), estado_historico='nao_disponivel')
    assert r['perfil'] == PERFIL
    assert (r['resumo']['elegivel'], r['resumo']['nao_elegivel']) == (1, 1)
    ws = load_workbook(tmp_path / 'TESTE_LOCAL_NAO_IMPORTAR.xlsx').active
    cab = [c.value for c in ws[1]]
    (linha,) = [dict(zip(cab, [c.value for c in x])) for x in ws.iter_rows(min_row=2)]
    assert (linha['EMAIL1'], linha['NM_CEDENTE_CEDENTE'], linha['PRODUTO_CEDENTE']) == (
        'titular@exemplo.invalid', 'GRAICHE', 'EDIFICIO CENNARIO')
    assert (linha['CEDENTE'], linha['COMPLEMENTO']) == ('BL-UNI0031-800', 'BL-UNI0031')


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
    assert (h['estado'], h['data'], h['importacao_easycollector']) == ('HOMOLOGADO_PELO_RESPONSAVEL', '2026-12-16', 'NAO_EXECUTADA')
