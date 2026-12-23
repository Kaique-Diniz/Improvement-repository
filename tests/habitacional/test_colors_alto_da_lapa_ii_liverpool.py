"""Colors Alto da Lapa II - Cond Liverpool (HABITACIONAL, relatório Habita em PDF): somente documentos fictícios."""
from datetime import date

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook

from conversor.application.habita_subtotal import aceitar_subtotal_repetido
from conversor.domain.canonical import Unidade
from conversor.export.identifiers import PerfilIdentificadores
from conversor.readers.habita_real import LeitorHabitaReal
from conversor.readers.text_support import ContextoLeitura
from conversor.web.ephemeral import criar_app_efemero
import json

from conversor.web.service import PERFIS, PERFIS_SAIDA_PATH, PedidoDiagnostico, analisar, reconhecer
from tests.sinteticos.layouts_sinteticos import pdf_posicionado
from tests.web.test_classic_local import ORIGIN, boot

PERFIL = 'colors_alto_da_lapa_ii_liverpool'
REF = date(2026, 10, 15)
SUFIXO = 'COLORS ALTO DA LAPA II-COND LIVERPOOL'
ROTULOS = [('Boleto', 31), ('Vencimento', 100), ('Emissão', 150), ('Conta', 210), ('Histórico', 260), ('Valor', 560),
           ('Multa', 620), ('Juros', 747), ('Total', 810)]


def brl(v):
    return f'{v:.2f}'.replace('.', ',')


def pagina(bloco, numero, nome, boletos, rodape=()):
    """Uma unidade por página, com os rótulos de coluna posicionados (âncoras do campo de apontamento)."""
    f = [('Inadimplência Atualizada', 31, 820), ('Condomínio: 3274 - COLORS ALTO DA LAPA II - LIVERPOOL CNPJ: 00.000.000/0001-91', 31, 800),
         (f'Bloco: {bloco} • Unidade: {numero} {nome} CPF: 529.982.247-25', 31, 780),
         ('Celular: (11) 90000-0001 E-mail: ficticio@example.invalid', 31, 770)]
    f += [(t, x, 750) for t, x in ROTULOS] + [('Atualização', 665, 755), ('Monetária', 669, 745)]
    y, soma = 715, 0
    for recibo, venc, valor, historico in boletos:
        f += [(recibo, 31, y), (venc, 100, y), ('090926', 150, y), ('94', 210, y), (historico, 260, y),
              (f'{brl(valor)} 0,00 0,00 0,00 {brl(valor)}', 560, y),
              (f'Total do boleto: {brl(valor)} 0,00 0,00 0,00 {brl(valor)}', 31, y - 14)]
        y -= 30
        soma += valor
    f.append((f'Total da Unidade: {brl(soma)} 0,00 0,00 0,00 {brl(soma)}', 31, y))
    f += [(t, 31, y - 20 - 20 * k) for k, t in enumerate(rodape)]
    return [(x, yy, t + ' ') for t, x, yy in sorted(f, key=lambda t: (-t[2], t[1]))], soma


UNIDADES = (('01', '00031A', 'PESSOA FICTICIA UM', [('90000001', '10/08/26', 900, 'COTA CONDOMINIAL AGO/2026'),
                                                     ('90000002', '10/10/26', 905, 'COTA CONDOMINIAL OUT/2026')]),
            ('02', '00081B', 'PESSOA FICTICIA DOIS', [('90000003', '14/08/26', 1830.68, 'CONDOMINIO AGOSTO/2026')]),
            ('VG', 'VG0028', 'PESSOA FICTICIA TRES', [('90000004', '10/07/26', 134.11, 'COTA CONDOMINIAL JUL/2026')]))


def relatorio(*, subtotal_vg=None):
    total = sum(v for *_, bs in UNIDADES for _, _, v, _ in bs)
    t = brl(total)
    paginas = [pagina(*u)[0] for u in UNIDADES[:-1]]
    paginas.append(pagina(*UNIDADES[-1], rodape=(
        f'Total do Bloco VG: {subtotal_vg or t} 0,00 0,00 0,00 {subtotal_vg or t}',
        f'Quantidade de unidades inadimplentes no condominio: 3 Total Geral: {t} 0,00 0,00 0,00 {t}'))[0])
    return pdf_posicionado(paginas)


def ler(conteudo):
    p = PERFIS[PERFIL]
    return LeitorHabitaReal().ler(conteudo, contexto=ContextoLeitura(p['condominio_id'], p['administradora_id'],
                                                                      'habita_composicao_real_v1', 'x', '3274'))


def test_perfil_prazo_30_regua_398_sem_exclusoes():
    p = PERFIS[PERFIL]
    assert (p['familia'], p['administradora_id'], p['aliases'], p['dias'], p['exclusoes'], p['origem_regua']['linha'],
            p['habita_subtotal_repete_total_geral_aceito']) == (
        'habita', 'adm_habitacional', ['COLORS ALTO DA LAPA II - LIVERPOOL'], 30, [], 398, True)
    assert 'habita_subtotal_repete_total_geral_aceito' not in PERFIS['tree']


def test_reconhece_pelo_condominio_impresso():
    perfil, codigo, leitor = reconhecer(relatorio())
    assert (perfil['id'], codigo, leitor) == (PERFIL, '3274', 'habita_composicao_real_v1')


def test_subtotal_que_repete_o_geral_continua_critico_no_leitor_e_so_o_perfil_aceita():
    lote = ler(relatorio())
    codigos = [(r.codigo, r.gravidade) for r in lote.ressalvas if r.codigo.startswith('SUBTOTAL')]
    assert codigos == [('SUBTOTAL_BLOCO_DIVERGENTE', 'critico'), ('SUBTOTAL_BLOCO_REPETE_TOTAL_GERAL', 'informativo')]
    aceito = aceitar_subtotal_repetido(lote)
    assert [r.codigo for r in aceito.ressalvas if r.codigo.startswith('SUBTOTAL')] == ['SUBTOTAL_BLOCO_REPETE_TOTAL_GERAL']


def test_subtotal_com_outro_valor_nao_e_aceito():
    lote = aceitar_subtotal_repetido(ler(relatorio(subtotal_vg='999,99')))
    assert [(r.codigo, r.gravidade) for r in lote.ressalvas if r.codigo.startswith('SUBTOTAL')] == [
        ('SUBTOTAL_BLOCO_DIVERGENTE', 'critico')]


@pytest.mark.parametrize('bloco,numero,esperado', [
    ('01', '00031A', 'BL01-UNIA031'), ('01', '00074A', 'BL01-UNIA074'), ('02', '00054B', 'BL02-UNIB054'),
    ('02', '00081B', 'BL02-UNIB81'), ('03', '00086C', 'BL03-UNIC86'), ('03', '00014C', 'BL03-UNIC014'),
    ('VG', 'VG0028', 'BLVG-UNI0028')])
def test_codigo_letra_antes_do_numero_e_legados_do_template(bloco, numero, esperado):
    s = PerfilIdentificadores.model_validate(next(p for p in json.loads(PERFIS_SAIDA_PATH.read_text(encoding='utf-8')) if p['condominio_id'] == PERFIS[PERFIL]['condominio_id']))
    u = Unidade(id='u1', condominio_id=PERFIS[PERFIL]['condominio_id'], administradora_id='adm_habitacional', bloco_original=bloco, unidade_original=numero,
                chave_normalizada='k', normalizador_versao='v', origem=ler(relatorio()).unidades[0].origem)
    assert s.codificar(u, administradora_id='adm_habitacional') == (f'{esperado}-{SUFIXO}', esperado)


def test_letra_errada_no_bloco_nao_e_codificada():
    s = PerfilIdentificadores.model_validate(next(p for p in json.loads(PERFIS_SAIDA_PATH.read_text(encoding='utf-8')) if p['condominio_id'] == PERFIS[PERFIL]['condominio_id']))
    u = Unidade(id='u1', condominio_id=PERFIS[PERFIL]['condominio_id'], administradora_id='adm_habitacional', bloco_original='01', unidade_original='00031B',
                chave_normalizada='k', normalizador_versao='v', origem=ler(relatorio()).unidades[0].origem)
    with pytest.raises(Exception):
        s.codificar(u, administradora_id='adm_habitacional')


def test_conversao_prazo_30_cota_pelo_vencimento(tmp_path):
    r = analisar(relatorio(), PedidoDiagnostico(data_ref=REF, modo='A'), processamento_id='lvp_ficticio', destino=tmp_path,
                 historico=(), estado_historico='nao_disponivel')
    assert r['perfil'] == PERFIL
    ws = load_workbook(next(tmp_path.rglob('*.xlsx'))).active
    cab = [c.value for c in ws[1]]
    dividas = [d for d in (dict(zip(cab, [c.value for c in x])) for x in ws.iter_rows(min_row=2)) if d['VL_PARCELA']]
    # 10/10/26 tem 5 dias (fora); demais acima de 30.
    assert sorted((d['CEDENTE'], d['COMPLEMENTO'], d['NM_DIVIDA_CEDENTE'], d['VL_PARCELA']) for d in dividas) == [
        (f'BL01-UNIA031-{SUFIXO}', 'BL01-UNIA031', 'COTA 08/2026 - 1', 900),
        (f'BL02-UNIB81-{SUFIXO}', 'BL02-UNIB81', 'COTA 08/2026 - 1', 1830.68),
        (f'BLVG-UNI0028-{SUFIXO}', 'BLVG-UNI0028', 'COTA 07/2026 - 1', 134.11)]
    assert {(d['NM_CEDENTE_CEDENTE'], d['PRODUTO_CEDENTE'], d['CPF']) for d in dividas} == {('HABITACIONAL', SUFIXO, '52998224725')}


@pytest.mark.parametrize('condominio', ['auto', PERFIL])
def test_http_sem_cadastro(tmp_path, condominio):
    with TestClient(criar_app_efemero(area_temporaria=tmp_path), base_url=ORIGIN) as c:
        boot(c)
        r = c.post('/api/conversoes', data={'data_ref': REF.isoformat(), 'modo': 'A', 'condominio': condominio},
                   files={'inadimplencia': ('i.pdf', relatorio())})
        assert r.status_code == 200, r.text
    assert not list(tmp_path.iterdir())


def test_homologacao_diagnostica_registrada():
    h = PERFIS[PERFIL]['homologacao_diagnostico']
    assert (h['estado'], h['data'], h['escopo'], h['data_referencia'], h['importacao_easycollector']) == (
        'HOMOLOGADO_PELO_RESPONSAVEL', '2026-12-22', 'conversao_diagnostica_A', '2026-10-15', 'NAO_EXECUTADA')
    assert any('homologada pelo responsável em 22/12/2026' in r for r in PERFIS[PERFIL]['ressalvas'])
    assert not any('Pendente de confirmação' in r for r in PERFIS[PERFIL]['ressalvas'])
