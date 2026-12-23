"""Smart Vila Madalena (HABITACIONAL 2, relatório Habita em PDF): somente documentos fictícios."""
import json
from datetime import date

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook

from conversor.domain.canonical import Origem, Unidade
from conversor.export.identifiers import PerfilIdentificadores
from conversor.readers.text_support import ErroLeitura
from conversor.web.ephemeral import criar_app_efemero
from conversor.web.service import PERFIS, PERFIS_SAIDA_PATH, PedidoDiagnostico, analisar, reconhecer
from tests.sinteticos.layouts_sinteticos import pdf_posicionado
from tests.habitacional.test_colors_alto_da_lapa_ii_liverpool import brl, pagina
from tests.web.test_classic_local import ORIGIN, boot

PERFIL = 'smart_vila_madalena'
REF = date(2026, 10, 23)
SUFIXO = 'SMART VILA MADALENA'
CAB = 'Condomínio: 2831 - SMART VILA MADALENA CNPJ: 00.000.000/0001-91'


def saida():
    (s,) = [x for x in json.loads(PERFIS_SAIDA_PATH.read_text(encoding='utf-8'))
            if x['condominio_id'] == PERFIS[PERFIL]['condominio_id']]
    return s


def unidade(numero, bloco='0'):
    p = PERFIS[PERFIL]
    o = Origem(arquivo_id='f', sha256='0' * 64, leitor_versao='t', pagina=1, linha=1, identificador='l1')
    return Unidade(id='u_' + numero, condominio_id=p['condominio_id'], administradora_id=p['administradora_id'],
                   bloco_original=bloco, unidade_original=numero, chave_normalizada=bloco + '/' + numero,
                   normalizador_versao='t', origem=o)


def unidades():
    # 22/09/26 tem 31 dias (dentro); 23/09/26 tem 30 (fora). 000210 e VG051M são outro jurídico na régua.
    return (('0', '000003', 'PESSOA FICTICIA UM', [('90000001', '22/09/26', 700, 'CONDOMINIO SETEMBRO/2026'),
                                                    ('90000002', '23/09/26', 710, 'CONDOMINIO SETEMBRO/2026')]),
            ('0', '000210', 'PESSOA FICTICIA DOIS', [('90000003', '10/05/26', 900, 'CONDOMINIO MAIO/2026')]),
            ('0', 'VG012M', 'PESSOA FICTICIA TRES', [('90000004', '10/08/26', 150.5, 'CONDOMINIO AGOSTO/2026')]),
            ('0', 'VG051M', 'PESSOA FICTICIA QUATRO', [('90000005', '10/08/26', 160, 'CONDOMINIO AGOSTO/2026')]))


def relatorio(apontamento=None, cabecalho=CAB):
    us = unidades()
    total = brl(sum(v for *_, bs in us for _, _, v, _ in bs))
    paginas = []
    for i, u in enumerate(us):
        rodape = (() if i < len(us) - 1 else
                  (f'Quantidade de unidades inadimplentes no condominio: {len(us)} Total Geral: {total} 0,00 0,00 0,00 {total}',))
        f, _ = pagina(*u, rodape=rodape)
        f = [(x, y, t.replace('Condomínio: 3274 - COLORS ALTO DA LAPA II - LIVERPOOL CNPJ: 00.000.000/0001-91', cabecalho))
             for x, y, t in f]
        if apontamento and u[1] == 'VG012M':
            f.append((75, 715, apontamento + ' '))
        paginas.append(f)
    return pdf_posicionado(paginas)


def converter(tmp_path, conteudo):
    r = analisar(conteudo, PedidoDiagnostico(data_ref=REF, modo='A'), processamento_id='svm_ficticio', destino=tmp_path,
                 historico=(), estado_historico='nao_disponivel')
    ws = load_workbook(next(tmp_path.rglob('*.xlsx'))).active
    cab = [c.value for c in ws[1]]
    return r, [d for d in (dict(zip(cab, [c.value for c in x])) for x in ws.iter_rows(min_row=2)) if d['VL_PARCELA']]


def test_perfil_prazo_30_regua_584_outro_juridico():
    p = PERFIS[PERFIL]
    assert (p['familia'], p['administradora_id'], p['aliases'], p['dias'], p['origem_regua']['linha']) == (
        'habita', 'adm_habita', ['SMART VILA MADALENA'], 30, 584)
    (exclusao,) = p['exclusoes']
    assert {(c['bloco'], c['unidade']) for c in exclusao['condicoes']} == {
        ('0', 'VG051M'), ('0', 'VG056P'), ('0', 'VG055P'), ('0', '000210')}
    s = PerfilIdentificadores.model_validate(saida())
    assert (s.nome_cedente, s.produto, s.sufixo_cedente, s.rotulo_divida) == (
        'HABITACIONAL_2', SUFIXO, SUFIXO, 'vencimento_apresentacao')


@pytest.mark.parametrize('numero, codigos', [
    ('000210', ('BL00-UNI0210-SMART VILA MADALENA', 'BL00-UNI0210')),
    ('001508', ('BL00-UNI1508-SMART VILA MADALENA', 'BL00-UNI1508')),
    ('VG051M', ('BL00-UNIVG51M-SMART VILA MADALENA', 'BL00-UNIVG51M')),
    ('VG005P', ('BL00-UNIVG05P-SMART VILA MADALENA', 'BL00-UNIVG05P')),
    ('VG012G', ('BL00-UNIVG12G-SMART VILA MADALENA', 'BL00-UNIVG12G')),
])
def test_codificacao_apartamento_e_vaga_no_mesmo_bloco(numero, codigos):
    s = PerfilIdentificadores.model_validate(saida())
    assert s.codificar(unidade(numero), administradora_id='adm_habita') == codigos


@pytest.mark.parametrize('numero', ['VG051X', 'VG0512M', 'LJ0001', '00021A'])
def test_vaga_fora_do_formato_nao_e_codificada(numero):
    s = PerfilIdentificadores.model_validate(saida())
    with pytest.raises(ErroLeitura):
        s.codificar(unidade(numero), administradora_id='adm_habita')


@pytest.mark.parametrize('mudanca', [
    {'prefixo_original': None},                      # dois numéricos sem prefixo
    {'prefixo_original': '0'},                        # prefixo que uma unidade só de dígitos pode ter
    {'prefixo_cedente': 'UNI', 'prefixo_complemento': 'UNI'},  # mesma saída do numérico sem prefixo
])
def test_numerico_sem_prefixo_ao_lado_de_prefixado_exige_formatos_exclusivos(mudanca):
    s = saida()
    s['formatos_unidade'][1] = {**s['formatos_unidade'][1], **mudanca}
    with pytest.raises(ValueError):
        PerfilIdentificadores.model_validate(s)


def test_reconhece_pelo_condominio_impresso():
    perfil, codigo, leitor = reconhecer(relatorio())
    assert (perfil['id'], codigo, leitor) == (PERFIL, '2831', 'habita_composicao_real_v1')


@pytest.mark.parametrize('apontamento', [None, 'A', 'AJ', 'J'])
def test_prazo_30_outro_juridico_excluido_e_marcas_incluidas(tmp_path, apontamento):
    r, dividas = converter(tmp_path, relatorio(apontamento))
    assert r['perfil'] == PERFIL
    assert not [o for o in r['ocorrencias'] if o.get('gravidade') == 'critico']
    assert sorted((d['CEDENTE'], d['COMPLEMENTO'], d['NM_DIVIDA_CEDENTE'], d['VL_PARCELA']) for d in dividas) == [
        (f'BL00-UNI0003-{SUFIXO}', 'BL00-UNI0003', 'COTA 09/2026 - 1', 700),
        (f'BL00-UNIVG12M-{SUFIXO}', 'BL00-UNIVG12M', 'COTA 08/2026 - 1', 150.5)]
    assert {(d['NM_CEDENTE_CEDENTE'], d['PRODUTO_CEDENTE']) for d in dividas} == {('HABITACIONAL_2', SUFIXO)}


@pytest.mark.parametrize('condominio', ['auto', PERFIL])
def test_http_sem_cadastro(tmp_path, condominio):
    with TestClient(criar_app_efemero(area_temporaria=tmp_path), base_url=ORIGIN) as c:
        boot(c)
        r = c.post('/api/conversoes', data={'data_ref': REF.isoformat(), 'modo': 'A', 'condominio': condominio},
                   files={'inadimplencia': ('i.pdf', relatorio())})
        assert r.status_code == 200, r.text
        assert r.json()['perfil'] == PERFIL
    assert not list(tmp_path.iterdir())


def test_homologacao_diagnostica_registrada():
    h = PERFIS[PERFIL]['homologacao_diagnostico']
    assert (h['estado'], h['data'], h['escopo'], h['data_referencia'], h['importacao_easycollector'], set(h['fontes'])) == (
        'HOMOLOGADO_PELO_RESPONSAVEL', '2026-12-23', 'conversao_diagnostica_A', '2026-10-23', 'NAO_EXECUTADA',
        {'inadimplencia', 'template'})
    assert any('homologada pelo responsável em 23/12/2026' in r for r in PERFIS[PERFIL]['ressalvas'])
