"""In Berrini (BBZ 2, código 128): inadimplência BBZ em XLSX e Relatório de Unidades em PDF protegido sob o código
0128, prazo 30 da régua e códigos por tabela documental dos templates. Inclui a variante de cadastro sem CNPJ e com
resumo em quadros, aceita só por sha256. Fixtures inteiramente sintéticas."""
from datetime import date
from hashlib import sha256
import json

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook

from conversor.domain.canonical import Origem, Unidade
from conversor.export.identifiers import PerfilIdentificadores
from conversor.readers.bbz_cadastro import identificar
from conversor.readers.exp04_identity import PERFIS_EXP04
from conversor.readers.text_support import ErroLeitura
from conversor.web.ephemeral import criar_app_efemero
from conversor.web.service import PERFIS, PERFIS_SAIDA_PATH, PedidoDiagnostico, analisar, reconhecer
from tests.bbz.cadastro_fixtures import CPF, NOME as NOME_TITULAR, cadastro, ficha
from tests.bbz.conftest import planilha, recibo, unidade
from tests.web.test_classic_local import ORIGIN, boot

PERFIL = 'in_berrini'
REF = date(2026, 10, 8)
NOME = 'CONDOMINIO IN BERRINI'


def _fin(codigo='128', numero='00052A'):
    # 07/09 tem 31 dias em 08/10 (entra); 08/09 tem 30 (não entra: atraso estritamente superior a 30).
    return planilha([unidade(numero, bloco='0', recibos=[recibo('90000001', due=date(2026, 9, 7)),
                                                          recibo('90000002', due=date(2026, 9, 8))])],
                    codigo=codigo, nome=NOME)


def _quadros(_, rows):
    rows = [r for r in rows if not str(r[2]).startswith(('CNPJ:', 'Total de Unidade'))]
    return rows + [(20, 70, 'Total de Unidade'), (20, 62, 'Total de Unidade'), (20, 54, 'Total de Unidade')]


def _cad(codigo='0128', quadros=False, protecao=None):
    return cadastro([ficha('00052A', bloco='0')], codigo=codigo, nome=NOME,
                    mutar=_quadros if quadros else None, protecao=protecao)


def _perfil_saida():
    (p,) = [x for x in json.loads(PERFIS_SAIDA_PATH.read_text(encoding='utf-8'))
            if x['condominio_id'] == PERFIS[PERFIL]['condominio_id']]
    return PerfilIdentificadores.model_validate(p)


def _unidade(bloco, numero):
    o = Origem(arquivo_id='a', sha256='0' * 64, leitor_versao='x', identificador='i')
    return Unidade(id='u', condominio_id=PERFIS[PERFIL]['condominio_id'], administradora_id='adm_bbz',
                   bloco_original=bloco, unidade_original=numero, chave_normalizada='k', normalizador_versao='v', origem=o)


def _aceita(conteudo):
    return [{'sha256': sha256(conteudo).hexdigest(), 'codigo_origem': '128'}]


def test_perfil_exp04_bbz2_prazo_30_tabela_e_cadastro_protegido():
    p = PERFIS[PERFIL]
    assert PERFIL in PERFIS_EXP04 and (p['familia'], p['administradora_id']) == ('bbz_exp04', 'adm_bbz')
    assert (p['codigo_origem_documentado'], p['dias'], p['origem_regua']['linha']) == ('128', 30, 171)
    assert p['cadastro_pdf_protegido_sem_senha'] is True
    assert p['integracao_status'] == 'APROVADA'
    (variante,) = p['cadastro_bbz_variante_sem_cnpj_aceita']
    assert variante['codigo_origem'] == '128' and len(variante['sha256']) == 64
    assert _perfil_saida().codificador == 'tabela_documental'


def test_reconhece_inadimplencia_e_cadastro_pelo_codigo():
    perfil, codigo, _ = reconhecer(_fin())
    assert (perfil['id'], codigo) == (PERFIL, '128')
    perfil, codigo, _ = reconhecer(_cad(), cadastro=True)
    assert (perfil['id'], codigo) == (PERFIL, '128')


@pytest.mark.parametrize('bloco,numero,cedente,complemento', [
    ('0', '00052A', '00052A000052A163', 'BLA-UNI0052'), ('0', '00055B', '00055B000055B163', 'BLB-UNI0055'),
    ('VG', '1S163M', '01S163M01S163163', 'BLVG-UNI1S163M'),
    # Conflito entre templates resolvido pelo mais recente (decisão do Host Paraíso).
    ('0', '00123B', '00123B000123B163', 'BLB-UNI0123')])
def test_codigos_da_tabela_dos_templates(bloco, numero, cedente, complemento):
    assert _perfil_saida().codificar(_unidade(bloco, numero), administradora_id='adm_bbz') == (cedente, complemento)


@pytest.mark.parametrize('bloco,numero', [('0', '00081B'), ('0', '00122A'), ('VG', '2S085M'), ('VG', 'TE247M'),
                                          ('1', '00052A'), ('0', '52A')])
def test_unidade_fora_da_tabela_nao_e_codificada(bloco, numero):
    with pytest.raises(ErroLeitura) as erro:
        _perfil_saida().codificar(_unidade(bloco, numero), administradora_id='adm_bbz')
    assert erro.value.codigo == 'UNIDADE_SEM_CODIFICACAO_DOCUMENTAL'


def test_conversao_prazo_30_com_cpf_do_cadastro(tmp_path):
    r = analisar(_fin(), PedidoDiagnostico(data_ref=REF, modo='A'), processamento_id='berrini_ficticio',
                 destino=tmp_path, cadastro=_cad(), historico=(), estado_historico='nao_disponivel')
    assert r['perfil'] == PERFIL and (r['resumo']['elegivel'], r['resumo']['nao_elegivel']) == (1, 1)
    ws = load_workbook(tmp_path / 'TESTE_LOCAL_NAO_IMPORTAR.xlsx').active
    cab = [c.value for c in ws[1]]
    (linha,) = [dict(zip(cab, [c.value for c in x])) for x in ws.iter_rows(min_row=2)]
    assert (linha['CEDENTE'], linha['NM_CONTRATO_CEDENTE'], linha['COMPLEMENTO']) == ('00052A000052A163', '00052A000052A163', 'BLA-UNI0052')
    assert (linha['NOME'], linha['CPF'], linha['NM_CEDENTE_CEDENTE'], linha['PRODUTO_CEDENTE']) == (
        NOME_TITULAR, CPF, 'BBZ2', 'IN BERRINI')


def test_variante_em_quadros_so_e_aceita_pelo_hash_e_codigo_declarados():
    conteudo = _cad(quadros=True)
    with pytest.raises(ErroLeitura):
        identificar(conteudo)
    with pytest.raises(ErroLeitura):
        identificar(conteudo, [{'sha256': '0' * 64, 'codigo_origem': '128'}])
    with pytest.raises(ErroLeitura):
        identificar(conteudo, [{'sha256': sha256(conteudo).hexdigest(), 'codigo_origem': '129'}])
    ident = identificar(conteudo, _aceita(conteudo))
    assert (ident['codigo'], ident['cnpj'], ident['unidades_resumo']) == ('128', None, None)


def test_quadros_com_cnpj_continuam_ambiguos():
    def quadros_com_cnpj(_, rows):
        rows = [r for r in rows if not str(r[2]).startswith('Total de Unidade')]
        return rows + [(20, 70, 'Total de Unidade 1'), (20, 62, 'Total de Unidade 0')]
    conteudo = cadastro([ficha('00052A', bloco='0')], codigo='0128', nome=NOME, mutar=quadros_com_cnpj)
    with pytest.raises(ErroLeitura) as erro:
        identificar(conteudo, _aceita(conteudo))
    assert erro.value.codigo == 'BBZ_CADASTRO_RESUMO_AMBIGUO'


def test_variante_aceita_protegida_passa_pelo_http_com_alerta(tmp_path, monkeypatch):
    conteudo = _cad(quadros=True, protecao='permitida')
    monkeypatch.setitem(PERFIS, PERFIL, dict(PERFIS[PERFIL], cadastro_bbz_variante_sem_cnpj_aceita=_aceita(conteudo)))
    (tmp_path / 'http').mkdir()
    with TestClient(criar_app_efemero(area_temporaria=tmp_path / 'http'), base_url=ORIGIN) as c:
        boot(c)
        r = c.post('/api/conversoes', data={'data_ref': REF.isoformat(), 'modo': 'A', 'condominio': PERFIL},
                   files={'inadimplencia': ('r.xlsx', _fin()), 'cadastro': ('u.pdf', conteudo)})
        assert r.status_code == 200, r.text
    r = analisar(_fin(), PedidoDiagnostico(data_ref=REF, modo='A'), processamento_id='berrini_variante',
                 destino=tmp_path, cadastro=conteudo, historico=(), estado_historico='nao_disponivel')
    (o,) = [o for o in r['ocorrencias'] if o['codigo'] == 'BBZ_CADASTRO_VARIANTE_SEM_CNPJ_ACEITA']
    assert o['gravidade'] == 'alerta'


@pytest.mark.parametrize('condominio', ['auto', PERFIL])
def test_http_inadimplencia_xlsx_e_cadastro_protegido(tmp_path, condominio):
    with TestClient(criar_app_efemero(area_temporaria=tmp_path), base_url=ORIGIN) as c:
        boot(c)
        r = c.post('/api/conversoes', data={'data_ref': REF.isoformat(), 'modo': 'A', 'condominio': condominio},
                   files={'inadimplencia': ('r.xlsx', _fin()), 'cadastro': ('u.pdf', _cad(protecao='permitida'))})
        assert r.status_code == 200, r.text
    assert not list(tmp_path.iterdir())


def test_homologacao_diagnostica_registrada():
    h = PERFIS[PERFIL]['homologacao_diagnostico']
    assert (h['estado'], h['data'], h['importacao_easycollector']) == ('HOMOLOGADO_PELO_RESPONSAVEL', '2026-12-17', 'NAO_EXECUTADA')
