"""Start Jardim Sul (BBZ 0528, Manager): relação analítica de pendentes em PDF emitida por unidade sem fechamento do
condomínio; sem cadastro; prazo 60; apartamentos do bloco "0" sem "BL" (UNI####), depósitos e vagas literais.
Fixtures sintéticas."""
import json
from datetime import date

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook

from conversor.domain.canonical import Origem, Unidade
from conversor.export.identifiers import FormatoTipoUnidade, PerfilIdentificadores
from conversor.readers.exp04_identity import PERFIS_EXP04
from conversor.readers.text_support import ErroLeitura
from conversor.web.ephemeral import criar_app_efemero
from conversor.web.service import PERFIS, PERFIS_SAIDA_PATH, PedidoDiagnostico, analisar, reconhecer
from tests.bbz.analitico_fixtures import componente, recibo, relatorio, total_recibo, total_unidade, unidade, valores as v
from tests.web.test_classic_local import ORIGIN, boot

PERFIL = 'start_jardim_sul'
REF = date(2026, 10, 15)
NOME = 'CONDOMÍNIO START JARDIM SUL'
SAIDA = 'manager_start_jardim_sul_template_diagnostico'


def _fin(codigo='0528', nome=NOME):
    # 000002: cota de 12/08 (64 dias, entra) e de 12/09 (33 dias, fora). DEP006 e VAG02M: uma cota cada (J e AJ).
    return relatorio([
        [unidade('0', '000002'),
         recibo('9000001', '12/08/2026', '1', 'TX CONDOMINIAL AGOSTO/2026', v('300,00')),
         componente('10', 'FUNDO DE RESERVA', v('30,00')),
         total_recibo(v('330,00')),
         recibo('9000002', '12/09/2026', '1', 'TX CONDOMINIAL SETEMBRO/2026', v('300,00')),
         total_recibo(v('300,00')), total_unidade(v('630,00'))],
        [unidade('DEP', 'DEP006', 'OUTRO TITULAR FICTICIO', '000.000.002-72'),
         recibo('9000003', '12/07/2026', '1', 'TX CONDOMINIAL JULHO/2026', v('40,00'), marcador='J'),
         total_recibo(v('40,00')), total_unidade(v('40,00'))],
        [unidade('VG', 'VAG02M', 'TERCEIRO TITULAR FICTICIO', '000.000.003-53'),
         recibo('9000004', '12/06/2026', '1', 'TX CONDOMINIAL JUNHO/2026', v('50,00'), marcador='AJ'),
         total_recibo(v('50,00')),
         recibo('9000005', '12/07/2026', '1', 'TX CONDOMINIAL JULHO/2026', v('50,00')),
         total_recibo(v('50,00')), total_unidade(v('100,00'))]], codigo=codigo, nome=nome)


def _dados_saida():
    (p,) = [x for x in json.loads(PERFIS_SAIDA_PATH.read_text(encoding='utf-8')) if x['id'] == SAIDA]
    return p


def _saida():
    return PerfilIdentificadores.model_validate(_dados_saida())


def _unidade(bloco, numero):
    o = Origem(arquivo_id='a', sha256='0' * 64, leitor_versao='x', identificador='i')
    return Unidade(id='u', condominio_id=PERFIS[PERFIL]['condominio_id'], administradora_id='adm_manager',
                   bloco_original=bloco, unidade_original=numero, chave_normalizada='k', normalizador_versao='v', origem=o)


def test_perfil_exp04_manager_prazo_60_linha_348():
    p = PERFIS[PERFIL]
    assert PERFIL in PERFIS_EXP04
    assert (p['familia'], p['administradora_id'], p['dias'], p['origem_regua']['linha'], p['codigo_origem_documentado'],
            p['inadimplencia_bbz_sem_fechamento_condominio'], p['exclusoes']) == (
        'bbz_exp04', 'adm_manager', 60, 348, '528', True, [])


def test_reconhece_pelo_codigo_e_nome_sem_fechamento():
    assert reconhecer(_fin())[0]['id'] == PERFIL


def test_codigo_impresso_de_outro_condominio_bloqueia():
    with pytest.raises(ErroLeitura, match='IDENTIDADE_DOCUMENTAL_CONFLITANTE'):
        reconhecer(_fin(codigo='0529'))


def test_conversao_prazo_60_codigos_e_rotulo_numerado(tmp_path):
    r = analisar(_fin(), PedidoDiagnostico(data_ref=REF, modo='A'), processamento_id='sjs_ficticio', destino=tmp_path,
                 historico=(), estado_historico='nao_disponivel')
    assert r['perfil'] == PERFIL
    ws = load_workbook(next(tmp_path.rglob('*.xlsx'))).active
    cab = [c.value for c in ws[1]]
    dividas = [d for d in (dict(zip(cab, [c.value for c in x])) for x in ws.iter_rows(min_row=2)) if d['VL_PARCELA']]
    assert sorted((d['CEDENTE'], d['COMPLEMENTO'], d['VENCIMENTO'].strftime('%Y-%m-%d'), d['NM_DIVIDA_CEDENTE'])
                  for d in dividas) == [
        ('DEP006-200', 'DEP006', '2026-07-12', 'COTA 07/2026 - 1'),
        ('UNI0002-200', 'UNI0002', '2026-08-12', 'COTA 08/2026 - 1'),
        ('VAG02M-200', 'VAG02M', '2026-06-12', 'COTA 06/2026 - 1'),
        ('VAG02M-200', 'VAG02M', '2026-07-12', 'COTA 07/2026 - 2')]
    assert {(d['NM_CEDENTE_CEDENTE'], d['PRODUTO_CEDENTE']) for d in dividas} == {('MANAGER', 'START JARDIM SUL')}
    assert all(not d['CPF'] for d in dividas)


@pytest.mark.parametrize('bloco,numero,esperado', [
    ('0', '000002', ('UNI0002-200', 'UNI0002')), ('0', '000154', ('UNI0154-200', 'UNI0154')),
    ('DEP', 'DEP006', ('DEP006-200', 'DEP006')), ('VG', 'VAG04M', ('VAG04M-200', 'VAG04M'))])
def test_codigos_do_template(bloco, numero, esperado):
    assert _saida().codificar(_unidade(bloco, numero), administradora_id='adm_manager') == esperado


@pytest.mark.parametrize('bloco,numero', [('0', 'VAG02M'), ('0', '12345A'), ('DEP', 'DEP06'), ('VG', 'VAG02'),
                                          ('VG', 'VG02M'), ('1', '000002')])
def test_unidade_fora_do_formato_documentado_nao_e_codificada(bloco, numero):
    with pytest.raises(ErroLeitura):
        _saida().codificar(_unidade(bloco, numero), administradora_id='adm_manager')


@pytest.mark.parametrize('kw', [
    {'prefixo_cedente': 'UNI'},  # prefixo de complemento ausente
    {'prefixo_cedente': 'UNI', 'prefixo_complemento': 'UNI', 'letras_sufixo': 'A'},
    {'prefixo_cedente': 'UNI', 'prefixo_complemento': 'UNI', 'literais_adicionais': ('ESTAC',)},
    {'prefixo_cedente': 'Uni', 'prefixo_complemento': 'Uni'}])
def test_numerico_sem_bl_e_sem_prefixo_na_fonte_exige_prefixo_de_saida_em_letras(kw):
    with pytest.raises(ValueError, match='SEM_PREFIXO_DE_BLOCO_EXIGE_PADRAO_LITERAL'):
        FormatoTipoUnidade(bloco_original='0', tipo='numerica', bloco_cedente='00', bloco_complemento='00',
                           sem_prefixo_bloco=True, largura_cedente=4, largura_complemento=4, **kw)


def test_dois_blocos_numericos_sem_bl_com_o_mesmo_prefixo_colidiriam():
    dados = _dados_saida()
    outro = dict(dados['formatos_unidade'][0], bloco_original='1', bloco_cedente='01', bloco_complemento='01')
    with pytest.raises(ValueError, match='SEM_PREFIXO_DE_BLOCO_AMBIGUO'):
        PerfilIdentificadores.model_validate(dict(dados, formatos_unidade=dados['formatos_unidade'] + [outro]))


def test_http(tmp_path):
    with TestClient(criar_app_efemero(area_temporaria=tmp_path), base_url=ORIGIN) as c:
        boot(c)
        r = c.post('/api/conversoes', data={'data_ref': REF.isoformat(), 'modo': 'A', 'condominio': 'auto'},
                   files={'inadimplencia': ('i.pdf', _fin())})
        assert r.status_code == 200, r.text
        assert r.json()['perfil'] == PERFIL
    assert not list(tmp_path.iterdir())


def test_homologacao_diagnostica_registrada():
    h = PERFIS[PERFIL]['homologacao_diagnostico']
    assert (h['estado'], h['data'], h['escopo'], h['data_referencia'], h['importacao_easycollector']) == (
        'HOMOLOGADO_PELO_RESPONSAVEL', '2026-12-23', 'conversao_diagnostica_A', '2026-10-15', 'NAO_EXECUTADA')
    assert h['fontes']['inadimplencia'] == PERFIS[PERFIL]['fontes_homologacao_sha256']['inadimplencia']
    assert any('homologada pelo responsável em 23/12/2026' in r for r in PERFIS[PERFIL]['ressalvas'])
