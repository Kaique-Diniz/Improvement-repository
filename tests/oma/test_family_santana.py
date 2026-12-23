"""Edifício Family Santana (OMA): blocos 0-4, vagas VG, outro jurídico e cadastro por divisões (sintético)."""
from io import BytesIO
import json

import pytest
from fastapi.testclient import TestClient
from openpyxl import Workbook, load_workbook

from conversor.export.identifiers import PerfilIdentificadores
from conversor.readers.do_it_cadastro import CABECALHO
from conversor.readers.text_support import ErroLeitura
from conversor.web.ephemeral import criar_app_efemero
from conversor.web.service import PERFIS, PERFIS_SAIDA_PATH, PedidoDiagnostico, analisar, reconhecer
from tests.web.test_classic_local import ORIGIN, boot
from .fixtures import CPF, NOME, REF, financeiro, recibo

PERFIL = 'edificio_family_santana'
OUTRO = 'Outra Pessoa Ficticia'


def fin(grupos=None):
    # 1/000011: 61 dias (elegível) e 20 dias; 0/VG0087: vaga, 61 dias; 3/000071: outro jurídico na régua.
    grupos = grupos or [('1', '000011', NOME, [recibo('11000001 A', 61), recibo('11000002 A', 20)]),
                        ('0', 'VG0087', NOME, [recibo('11000003 A', 61)]),
                        ('2', '000214', OUTRO, [recibo('11000004 A', 62)]),
                        ('3', '000071', NOME, [recibo('11000005 A', 90)])]
    return financeiro(grupos, nome='FAMILY SANTANA')


def cad(linhas=None):
    linhas = linhas if linhas is not None else [
        (NOME, '(11) 98765-4321', 'ficticio@example.com', 'CANTAREIRA C', '11', '000.000.001-91', 'Proprietário'),
        ('Parente Ficticio', '(11) 91111-2222', 'parente@example.com', 'CANTAREIRA C', '11', '', 'Proprietário: Filho'),
        ('Terceiro Ficticio', '(11) 93333-4444', '', 'HORTO H', '214', '000.000.002-72', 'Proprietário'),
        (NOME, '', '', 'ANHEMBI A', '71', '', 'Proprietário'),
        (NOME, '', '', 'SANTANA S', '1', '', 'Proprietário'),
        (NOME, '', '', 'BLOCO 0', 'VG0232', '', 'Proprietário')]
    b = Workbook(); s = b.active; s.title = 'relatorio-unidades'
    s.append(list(CABECALHO))
    for nome, fone, email, divisao, unidade, doc, perfil in linhas:
        s.append([nome, fone, email, divisao, unidade, '', '', '', 'Não', perfil, '', doc, '', '', 'Ativo'])
    out = BytesIO(); b.save(out); b.close()
    return out.getvalue()


def dividas(tmp_path, inad, cadastro=None):
    r = analisar(inad, PedidoDiagnostico(data_ref=REF, modo='A'), cadastro=cadastro, processamento_id='fsa_ficticio',
                 destino=tmp_path, historico=(), estado_historico='nao_disponivel')
    assert r['perfil'] == PERFIL
    ws = load_workbook(tmp_path / 'TESTE_LOCAL_NAO_IMPORTAR.xlsx').active
    cab = [c.value for c in ws[1]]
    return r, sorted((d for d in (dict(zip(cab, [c.value for c in x])) for x in ws.iter_rows(min_row=2)) if d['VL_PARCELA']),
                     key=lambda d: d['CEDENTE'])


def test_perfil_prazo_60_linha_491_outro_juridico_e_mapa():
    p = PERFIS[PERFIL]
    assert (p['familia'], p['dias'], p['origem_regua']['linha'], p['oma_subcondominio']) == ('oma', 60, 491, {
        'nome_impresso': 'FAMILY SANTANA', 'blocos_inadimplencia': ['0', '1', '2', '3', '4'],
        'formato_unidade': 'seis_digitos_ou_vaga_vg'})
    (exclusao,) = p['exclusoes']
    unidades = {(c['bloco'], c['unidade']) for c in exclusao['condicoes']}
    assert len(unidades) == 12 and {('3', '000104'), ('3', '000071'), ('1', '000224'), ('2', '000054')} <= unidades
    assert p['cadastro_divisoes'] == {'mapa': {'CANTAREIRA C': '1', 'HORTO H': '2', 'ANHEMBI A': '3', 'SANTANA S': '4',
                                               'BLOCO 0': '0'}, 'blocos_dispensados': ['0']}
    (s,) = [x for x in json.loads(PERFIS_SAIDA_PATH.read_text(encoding='utf-8')) if x['condominio_id'] == p['condominio_id']]
    s = PerfilIdentificadores.model_validate(s)
    assert (s.sufixo_cedente, s.produto, s.rotulo_divida) == ('FAMILY SANTANA', 'EDIFICIO FAMILY SANTANA', 'vencimento_apresentacao')


def test_bloco_nao_declarado_nao_e_family_santana():
    inad = fin([('5', '000011', NOME, [recibo('11000001 A', 61)])])
    try:
        perfil = reconhecer(inad)[0]['id']
    except ErroLeitura:
        perfil = None
    assert perfil != PERFIL


def test_conversao_sem_cadastro_codigos_vaga_e_outro_juridico(tmp_path):
    _, linhas = dividas(tmp_path, fin())
    assert [(d['CEDENTE'], d['COMPLEMENTO'], d['NM_DIVIDA_CEDENTE'], d['CPF']) for d in linhas] == [
        ('BLC-UNI0011-FAMILY SANTANA', 'BLC-UNI0011', 'COTA 08/2026 - 1', None),
        ('BLH-UNI0214-FAMILY SANTANA', 'BLH-UNI0214', 'COTA 08/2026 - 1', None),
        ('BLVG-UNI0087-FAMILY SANTANA', 'BLVG-UNI0087', 'COTA 08/2026 - 1', None)]


def test_cadastro_por_divisoes_associa_so_mesmo_nome_e_mantem_nome_financeiro(tmp_path):
    r, linhas = dividas(tmp_path, fin(), cad())
    c, h, vg = linhas
    assert (c['NOME'], c['CPF'], c['DDD1'], c['FONE1'], c['EMAIL1']) == (NOME, CPF, '11', '987654321', 'ficticio@example.com')
    assert not c['FONE2'] and not c['EMAIL2']  # parente com outro nome não é associado
    assert (h['NOME'], h['CPF'], h['FONE1']) == (OUTRO, None, None)  # nome divergente: associação retida
    assert (vg['CPF'], vg['FONE1']) == (None, None)  # vaga fora do cadastro, dispensada
    # 3/000071 (excluída: outro jurídico) tem o mesmo nome, mas nenhum documento válido.
    assert sorted((x['unidade'], x['motivo']) for x in r['revisao_cadastral_' + PERFIL]) == [
        ('2/000214', 'PASSAREDO_RESPONSAVEL_DIVERGENTE_CADASTRO'), ('3/000071', 'OMA_DOCUMENTO_AUSENTE_OU_INVALIDO_ASSOCIACAO_RETIDA')]
    assert r['resumo']['elegivel'] == 3


@pytest.mark.parametrize('linhas, codigo', [
    ([(NOME, '', '', 'CANTAREIRA C', '11', '', 'Proprietário'), (OUTRO, '', '', 'HORTO H', '214', '', 'Proprietário'),
      (NOME, '', '', 'OUTRA TORRE', '71', '', 'Proprietário')], 'OMA_CADASTRO_DIVISOES_INCOMPATIVEIS'),
    ([(NOME, '', '', d, '1', '', 'Proprietário') for d in ('CANTAREIRA C', 'HORTO H', 'ANHEMBI A', 'SANTANA S', 'BLOCO 0')],
     'OMA_CADASTRO_SEM_UNIDADE_DEVEDORA'),
])
def test_cadastro_de_estrutura_diferente_e_recusado(tmp_path, linhas, codigo):
    with pytest.raises(ErroLeitura) as e:
        dividas(tmp_path, fin(), cad(linhas))
    assert e.value.codigo == codigo


def test_cadastro_sem_condominio_impresso_nao_e_reconhecido_sozinho():
    with pytest.raises(ErroLeitura):
        reconhecer(cad(), cadastro=True)


def test_http_com_cadastro(tmp_path):
    with TestClient(criar_app_efemero(area_temporaria=tmp_path), base_url=ORIGIN) as c:
        boot(c)
        r = c.post('/api/conversoes', data={'data_ref': REF.isoformat(), 'modo': 'A', 'condominio': 'auto'},
                   files={'inadimplencia': ('i.xlsx', fin()), 'cadastro': ('c.xlsx', cad())})
        assert r.status_code == 200, r.text
        assert (r.json()['perfil'], r.json()['resumo']['elegivel']) == (PERFIL, 3)
    assert not list(tmp_path.iterdir())


def test_homologacao_diagnostica_registrada():
    h = PERFIS[PERFIL]['homologacao_diagnostico']
    assert (h['estado'], h['data'], h['escopo'], h['data_referencia'], h['importacao_easycollector'], set(h['fontes'])) == (
        'HOMOLOGADO_PELO_RESPONSAVEL', '2026-12-23', 'conversao_diagnostica_A', '2026-10-22', 'NAO_EXECUTADA',
        {'inadimplencia', 'cadastro', 'template'})
    assert any('homologada pelo responsável em 23/12/2026' in r for r in PERFIS[PERFIL]['ressalvas'])
