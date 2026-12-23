"""Maxhaus Mobi (BBZ 65): prazo 30 da régua, CEDENTE "{bloco}{unidade}" e vagas "VG###M/P/G" sem sufixo,
como no template de outubro/2026. Fixtures sintéticas."""
from datetime import date
import json

import pytest

from conversor.domain.canonical import Origem, Unidade
from conversor.export.identifiers import PerfilIdentificadores
from conversor.readers.exp04_identity import PERFIS_EXP04
from conversor.readers.text_support import ErroLeitura
from conversor.web.service import PERFIS, PERFIS_SAIDA_PATH, PedidoDiagnostico, analisar, reconhecer
from tests.bbz.conftest import planilha, recibo, unidade

PERFIL = 'maxhaus_mobi'
REF = date(2026, 10, 29)
NOME_IMPRESSO = 'CONDOMINIO MAXHAUS MOBI'


def _fin(unidades=None, codigo='65', nome=NOME_IMPRESSO):
    return planilha(unidades or [unidade('000101', bloco='I', recibos=[recibo('90000001', due=date(2026, 9, 1))])],
                    codigo=codigo, nome=nome)


def _perfil_saida():
    (p,) = [x for x in json.loads(PERFIS_SAIDA_PATH.read_text(encoding='utf-8'))
            if x['condominio_id'] == PERFIS[PERFIL]['condominio_id']]
    return p


def _unidade(bloco, numero):
    o = Origem(arquivo_id='a', sha256='0' * 64, leitor_versao='x', identificador='i')
    return Unidade(id='u', condominio_id=PERFIS[PERFIL]['condominio_id'], administradora_id='adm_bbz',
                   bloco_original=bloco, unidade_original=numero, chave_normalizada='k', normalizador_versao='v', origem=o)


def _codificar(bloco, numero):
    return PerfilIdentificadores.model_validate(_perfil_saida()).codificar(_unidade(bloco, numero), administradora_id='adm_bbz')


def test_perfil_exp04_bbz_prazo_30_da_regua():
    p = PERFIS[PERFIL]
    assert PERFIL in PERFIS_EXP04 and (p['familia'], p['administradora_id']) == ('bbz_exp04', 'adm_bbz')
    assert (p['codigo_origem_documentado'], p['dias'], p['origem_regua']['linha']) == ('65', 30, 644)
    assert (p['politica_cobranca_status'], p['integracao_status']) == (
        'CONFIRMADA_PELO_RESPONSAVEL_DIAGNOSTICO', 'APROVADA')


def test_reconhece_pelo_codigo_e_nome_impressos():
    perfil, codigo, leitor = reconhecer(_fin())
    assert (perfil['id'], codigo, leitor) == (PERFIL, '65', 'bbz_inadimplencia_xlsx_v1')
    with pytest.raises(ErroLeitura) as erro:
        reconhecer(_fin(codigo='66'))
    assert erro.value.codigo == 'IDENTIDADE_DOCUMENTAL_CONFLITANTE'


@pytest.mark.parametrize('bloco,numero,codigo', [
    ('I', '000101', 'I000101'), ('M', '001502', 'M001502'), ('O', '000304', 'O000304'), ('B', '002201', 'B002201'),
    ('0', 'VG001M', 'VG001M'), ('0', 'VG012P', 'VG012P'), ('0', 'VG103G', 'VG103G')])
def test_cedente_igual_ao_complemento_sem_sufixo(bloco, numero, codigo):
    assert _codificar(bloco, numero) == (codigo, codigo)


@pytest.mark.parametrize('bloco,numero', [('I', '00101'), ('I', '0000101'), ('I', 'VG001M'), ('A', '000101'),
                                          ('0', '000101'), ('0', 'CONSTR'), ('0', 'VG01M'), ('0', 'VG001X')])
def test_formato_sem_evidencia_nao_e_codificado(bloco, numero):
    with pytest.raises(ErroLeitura):
        _codificar(bloco, numero)


def test_cedente_sem_sufixo_exige_codificador_e_codigos_iguais():
    base = _perfil_saida()
    with pytest.raises(ValueError, match='CEDENTE_SEM_SUFIXO_INCOMPATIVEL'):
        PerfilIdentificadores.model_validate(dict(base, sufixo_cedente='MAXHAUS MOBI'))
    formatos = [dict(base['formatos_unidade'][0], prefixo_complemento='X')] + base['formatos_unidade'][1:]
    with pytest.raises(ValueError, match='CEDENTE_SEM_SUFIXO_INCOMPATIVEL'):
        PerfilIdentificadores.model_validate(dict(base, formatos_unidade=formatos))
    with pytest.raises(ValueError, match='FORMATOS_DE_UNIDADE_AMBIGUOS_OU_INCOMPLETOS'):
        PerfilIdentificadores.model_validate(dict(base, cedente_sem_sufixo=False))


def test_conversao_prazo_30_e_codigos_do_template(tmp_path):
    fin = _fin([unidade('000101', bloco='I', recibos=[recibo('90000001', due=date(2026, 9, 28)),
                                                      recibo('90000002', due=date(2026, 9, 29))]),
                unidade('VG001M', bloco='0', recibos=[recibo('90000003', due=date(2026, 9, 15))])])
    r = analisar(fin, PedidoDiagnostico(data_ref=REF, modo='A'), processamento_id='maxhaus_ficticio', destino=tmp_path)
    assert r['perfil'] == PERFIL
    # 31 dias passa, 30 não (> 30).
    assert r['resumo']['elegivel'] == 2 and r['resumo']['nao_elegivel'] == 1
    estados = sorted((u['bloco_original'], u['estado']) for u in r['codificacao_template']['unidades'].values())
    assert estados == [('0', 'codificado_para_teste'), ('I', 'codificado_para_teste')]


def test_sem_aprovacao_de_integracao_saida_usa_identificadores_sinteticos(tmp_path, monkeypatch):
    monkeypatch.setitem(PERFIS, PERFIL, dict(PERFIS[PERFIL], integracao_status='PENDENTE_COMPROVACAO'))
    r = analisar(_fin(), PedidoDiagnostico(data_ref=REF, modo='A'), processamento_id='maxhaus_pendente', destino=tmp_path)
    assert r['perfil'] == PERFIL
    assert all(u['estado'] != 'codificado_para_teste' for u in r['codificacao_template']['unidades'].values())
