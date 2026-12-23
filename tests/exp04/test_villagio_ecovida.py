"""Condomínio Villagio Ecovida (BBZ 2, código 1489 nas duas fontes): inadimplência BBZ em XLSX e Relatório de
Unidades em PDF, prazo 30 da régua, códigos BL01/BL02-UNI#### e descrição COTA MM/AAAA - N. Fixtures sintéticas."""
from datetime import date
import json

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook

from conversor.domain.canonical import Origem, Unidade
from conversor.export.identifiers import PerfilIdentificadores
from conversor.readers.exp04_identity import PERFIS_EXP04
from conversor.readers.text_support import ErroLeitura
from conversor.web.ephemeral import criar_app_efemero
from conversor.web.service import PERFIS, PERFIS_SAIDA_PATH, PedidoDiagnostico, analisar, reconhecer
from tests.bbz.cadastro_fixtures import CPF, NOME as NOME_TITULAR, cadastro, ficha
from tests.bbz.conftest import planilha, recibo, unidade
from tests.web.test_classic_local import ORIGIN, boot

PERFIL = 'villagio_ecovida'
REF = date(2026, 10, 22)
NOME = 'CONDOMINIO VILLAGIO ECOVIDA'
SUFIXO = 'VILLAGIO ECOVIDA'
PRODUTO = 'CONDOMINIO VILLAGIO ECOVIDA'


def _fin(codigo='1489', nome=NOME):
    # 21/09 tem 31 dias em 22/10 (entra); 22/09 tem 30 (não entra: atraso estritamente superior a 30).
    return planilha([unidade('000025', bloco='01', recibos=[
        recibo('90000001', due=date(2026, 9, 21), componentes=[('COTA CONDOMINIAL SET/2026', '300.00')]),
        recibo('90000002', due=date(2026, 9, 22), componentes=[('COTA CONDOMINIAL SET/2026', '300.00')])])],
        codigo=codigo, nome=nome)


def _cad(codigo='1489'):
    return cadastro([ficha('000025', bloco='01')], codigo=codigo, nome=NOME)


def _perfil_saida():
    (p,) = [x for x in json.loads(PERFIS_SAIDA_PATH.read_text(encoding='utf-8'))
            if x['condominio_id'] == PERFIS[PERFIL]['condominio_id']]
    return PerfilIdentificadores.model_validate(p)


def _unidade(bloco, numero):
    o = Origem(arquivo_id='a', sha256='0' * 64, leitor_versao='x', identificador='i')
    return Unidade(id='u', condominio_id=PERFIS[PERFIL]['condominio_id'], administradora_id='adm_bbz',
                   bloco_original=bloco, unidade_original=numero, chave_normalizada='k', normalizador_versao='v', origem=o)


def test_perfil_exp04_bbz2_prazo_30_e_numero_na_descricao():
    p = PERFIS[PERFIL]
    assert PERFIL in PERFIS_EXP04 and (p['familia'], p['administradora_id']) == ('bbz_exp04', 'adm_bbz')
    assert (p['codigo_origem_documentado'], p['dias'], p['origem_regua']['linha']) == ('1489', 30, 475)
    assert (p['politica_cobranca_status'], p['integracao_status']) == (
        'CONFIRMADA_PELO_RESPONSAVEL_DIAGNOSTICO', 'APROVADA')
    assert _perfil_saida().sufixo_parcela_bbz is True


def test_reconhece_inadimplencia_e_cadastro_pelo_codigo_e_nome_impressos():
    perfil, codigo, _ = reconhecer(_fin())
    assert (perfil['id'], codigo) == (PERFIL, '1489')
    perfil, codigo, _ = reconhecer(_cad(), cadastro=True)
    assert (perfil['id'], codigo) == (PERFIL, '1489')
    with pytest.raises(ErroLeitura):
        reconhecer(_fin(codigo='1490'), perfil_informado=PERFIL)


@pytest.mark.parametrize('bloco,numero,complemento', [
    ('01', '000025', 'BL01-UNI0025'), ('02', '000166', 'BL02-UNI0166'), ('01', '000006', 'BL01-UNI0006')])
def test_codigos_do_template(bloco, numero, complemento):
    assert _perfil_saida().codificar(_unidade(bloco, numero), administradora_id='adm_bbz') == (
        f'{complemento}-{SUFIXO}', complemento)


@pytest.mark.parametrize('bloco,numero', [('1', '000025'), ('03', '000025'), ('0', '000025'), ('01', '0012345'),
                                          ('01', 'VG0025')])
def test_bloco_ou_unidade_sem_evidencia_nao_e_codificado(bloco, numero):
    with pytest.raises(ErroLeitura):
        _perfil_saida().codificar(_unidade(bloco, numero), administradora_id='adm_bbz')


def test_conversao_prazo_30_com_cpf_e_numero_da_cota(tmp_path):
    r = analisar(_fin(), PedidoDiagnostico(data_ref=REF, modo='A'), processamento_id='eco_ficticio', destino=tmp_path,
                 cadastro=_cad(), historico=(), estado_historico='nao_disponivel')
    assert r['perfil'] == PERFIL and (r['resumo']['elegivel'], r['resumo']['nao_elegivel']) == (1, 1)
    ws = load_workbook(tmp_path / 'TESTE_LOCAL_NAO_IMPORTAR.xlsx').active
    cab = [c.value for c in ws[1]]
    (linha,) = [dict(zip(cab, [c.value for c in x])) for x in ws.iter_rows(min_row=2)]
    assert (linha['NOME'], linha['CPF']) == (NOME_TITULAR, CPF)
    assert (linha['NM_CEDENTE_CEDENTE'], linha['PRODUTO_CEDENTE']) == ('BBZ2', PRODUTO)
    assert linha['NM_DIVIDA_CEDENTE'] == 'COTA 09/2026 - 1'
    assert (linha['CEDENTE'], linha['NM_CONTRATO_CEDENTE'], linha['COMPLEMENTO']) == (
        f'BL01-UNI0025-{SUFIXO}', f'BL01-UNI0025-{SUFIXO}', 'BL01-UNI0025')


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
    assert (h['estado'], h['data'], h['importacao_easycollector']) == ('HOMOLOGADO_PELO_RESPONSAVEL', '2026-12-17', 'NAO_EXECUTADA')
