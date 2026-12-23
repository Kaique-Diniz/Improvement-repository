"""Living Magic (BBZ 1382): identidade, prazo 30 da régua, códigos do template e cadastro
"Relação de Condôminos Simplificada" (sem CPF; contatos do grupo Cliente). Fixtures sintéticas."""
from datetime import date, timedelta
import json

import pytest
from openpyxl import load_workbook

from conversor.domain.canonical import Origem, Unidade
from conversor.export.identifiers import PerfilIdentificadores
from conversor.readers.exp04_identity import PERFIS_EXP04
from conversor.readers.relacao_condominos_pdf import LeitorRelacaoCondominos, identificar
from conversor.readers.text_support import ContextoLeitura, ErroLeitura
from conversor.web.demo import pdf
from conversor.web.service import PERFIS, PERFIS_SAIDA_PATH, PedidoDiagnostico, analisar, reconhecer
from tests.bbz.conftest import planilha, recibo, unidade

PERFIL = 'living_magic'
REF = date(2026, 12, 14)
SUFIXO = 'LIVING MAGIC'
NOME = 'CONTATO INTEGRALMENTE FICTICIO / OUTRO CONTATO'
COTA = [('COTA CONDOMINIAL NOV/2026', '900.00'), ('FUNDO DE RESERVA NOV/2026', '90.00')]


def _fin(unidades, **kw):
    p = PERFIS[PERFIL]
    return planilha(unidades, codigo=kw.get('codigo', p['codigo_origem_documentado']), nome=kw.get('nome', p['aliases'][0]))


def _perfil_saida():
    (p,) = [x for x in json.loads(PERFIS_SAIDA_PATH.read_text(encoding='utf-8'))
            if x['condominio_id'] == PERFIS[PERFIL]['condominio_id']]
    return PerfilIdentificadores.model_validate(p)


def _unidade(bloco, numero):
    o = Origem(arquivo_id='a', sha256='0' * 64, leitor_versao='x', identificador='i')
    return Unidade(id='u', condominio_id=PERFIS[PERFIL]['condominio_id'], administradora_id='adm_bbz',
                   bloco_original=bloco, unidade_original=numero, chave_normalizada='k', normalizador_versao='v', origem=o)


def registro(bloco, numero, nome=NOME, cliente='900001', agenda=()):
    """agenda: [(grupo ou None, 'Rótulo: valor')]."""
    return dict(bloco=bloco, numero=numero, nome=nome, cliente=cliente, agenda=list(agenda))


def relacao(paginas, *, codigo='1382', nome='LIVING MAGIC', total=None, continuar=None):
    """paginas: lista de listas de registros. continuar: {índice da página: [(grupo, valor)]} no topo."""
    saida, quantidade = [], sum(len(p) for p in paginas)
    for n, regs in enumerate(paginas, 1):
        itens = [(186.5, 799.5, 'Relação de Condôminos Simplificada'),
                 (18.6, 749.5, f'Condominio: {codigo} - {nome}'), (465.8, 749.5, 'CNPJ: 11.222.333/0001-81'),
                 (19.1, 736.1, 'Bloco'), (51.1, 736.1, 'Unidade'), (88.0, 735.9, 'Cliente'), (123.4, 735.9, 'Nome'),
                 (282.2, 735.9, 'Agenda de contatos'),
                 (324.4, 20.0, f'Emitido em 27/07/2026 14:47:57 - Página {n} de {len(paginas)}')]
        y = 724.0
        for grupo, valor in (continuar or {}).get(n - 1, ()):
            if grupo:
                itens.append((282.4, y, grupo))
            itens.append((324.4, y, valor))
            y -= 10.3
        for r in regs:
            itens += [(34.2, y - 0.9, r['bloco']), (58.6, y - 0.9, r['numero']), (88.8, y - 0.9, r['cliente']),
                      (123.4, y - 0.9, r['nome'])]
            for i, (grupo, valor) in enumerate(r['agenda'] or [(None, None)]):
                if valor is not None:
                    if grupo:
                        itens.append((282.4, y, grupo))
                    itens.append((324.4, y, valor))
                y -= 10.3
        if n == len(paginas):
            itens.append((18.6, y - 10, f'Quantidade de Condômino: {quantidade if total is None else total}'))
        saida.append(itens)
    return pdf(saida)


def ler(raw):
    return LeitorRelacaoCondominos().ler(raw, contexto=ContextoLeitura(
        PERFIS[PERFIL]['condominio_id'], 'adm_bbz', 'x', 'cadastro', '1382'))


def test_perfil_exp04_bbz_prazo_30_da_regua_e_status_aprovados():
    p = PERFIS[PERFIL]
    assert PERFIL in PERFIS_EXP04 and (p['familia'], p['administradora_id']) == ('bbz_exp04', 'adm_bbz')
    assert (p['codigo_origem_documentado'], p['dias'], p['origem_regua']['linha']) == ('1382', 30, 89)
    assert (p['politica_cobranca_status'], p['integracao_status']) == ('CONFIRMADA_PELO_RESPONSAVEL_DIAGNOSTICO', 'APROVADA')
    assert p['cadastro_relacao_condominos'] is True


def test_reconhece_inadimplencia_e_relacao_pelo_codigo_e_nome_impressos():
    perfil, codigo, leitor = reconhecer(_fin([unidade('000045', bloco='01', recibos=[recibo('90000001')])]))
    assert (perfil['id'], codigo, leitor) == (PERFIL, '1382', 'bbz_inadimplencia_xlsx_v1')
    raw = relacao([[registro('01', '000045')]])
    perfil, codigo, leitor = reconhecer(raw, cadastro=True)
    assert (perfil['id'], codigo, leitor) == (PERFIL, '1382', 'relacao_condominos_simplificada_pdf_v1')
    with pytest.raises(ErroLeitura) as erro:
        reconhecer(relacao([[registro('01', '000045')]], codigo='1383'), cadastro=True)
    assert erro.value.codigo == 'IDENTIDADE_DOCUMENTAL_CONFLITANTE'


@pytest.mark.parametrize('bloco,numero,complemento', [
    ('01', '000045', 'BL01-UNI0045'), ('02', '000188', 'BL02-UNI0188'), ('03', '000007', 'BL03-UNI0007'),
    ('DEP', '000070', 'BLDEP-UNI0070')])
def test_codigos_do_template(bloco, numero, complemento):
    assert _perfil_saida().codificar(_unidade(bloco, numero), administradora_id='adm_bbz') == (
        f'{complemento}-{SUFIXO}', complemento)


@pytest.mark.parametrize('bloco,numero', [('04', '000045'), ('0', '1382'), ('DEP', 'A00070'), ('01', '0012345')])
def test_bloco_ou_unidade_sem_evidencia_nao_e_codificado(bloco, numero):
    with pytest.raises(ErroLeitura):
        _perfil_saida().codificar(_unidade(bloco, numero), administradora_id='adm_bbz')


def test_relacao_separa_grupos_e_une_agenda_continuada_na_pagina_seguinte():
    raw = relacao([
        [registro('01', '000045', agenda=[('Cliente:', 'Celular: 11999990001'), (None, 'E-mail: titular@example.invalid'),
                                          ('Unidade:', 'E-mail: unidade@example.invalid'),
                                          ('Locatário:', 'Celular: 11988880002')]),
         registro('DEP', '000070', nome='OUTRA PESSOA FICTICIA', cliente='900002',
                  agenda=[('Cliente:', 'Telefone residencial: 551133334444')])],
        [registro('02', '000188', nome='TERCEIRA PESSOA FICTICIA', cliente='900003',
                  agenda=[('Cliente:', 'E-mail: a@example.invalid  - b@example.invalid')])]],
        continuar={1: [(None, 'Celular: 11977770003')]})
    assert identificar(raw) == ('1382', 'LIVING MAGIC')
    lote = ler(raw)
    assert [(u.bloco_original, u.unidade_original) for u in lote.unidades] == [('01', '000045'), ('DEP', '000070'), ('02', '000188')]
    a, b, c = lote.pessoas
    # Somente o grupo Cliente descreve o titular; Unidade e Locatário ficam na ficha.
    assert [(t.ddd, t.numero) for t in a.contato.telefones] == [('11', '999990001')]
    assert a.contato.emails == ('titular@example.invalid',) and a.documento is None
    assert [(t.ddd, t.numero) for t in b.contato.telefones] == [('11', '33334444'), ('11', '977770003')]
    assert c.contato.emails == ('a@example.invalid', 'b@example.invalid')
    ficha = json.loads(next(r for r in lote.ressalvas if r.codigo == 'BBZ_CADASTRO_FICHA_ORIGINAL'
                            and r.registro_id == lote.unidades[0].id).valores_originais[0])
    assert [p['papel'] for p in ficha['participantes']] == ['titular', 'unidade', 'locatario']
    meta = json.loads(next(r for r in lote.ressalvas if r.codigo == 'BBZ_CADASTRO_IDENTIDADE_E_COMPLETUDE').valores_originais[0])
    assert (meta['codigo'], meta['registros_resumo'], meta['paginas'], meta['continuidades']) == ('1382', 3, 2, 1)


def test_contagem_divergente_e_registro_incompleto_bloqueiam():
    with pytest.raises(ErroLeitura) as erro:
        ler(relacao([[registro('01', '000045')]], total=2))
    assert erro.value.codigo == 'RELACAO_CONDOMINOS_CONTAGEM_DIVERGENTE'
    with pytest.raises(ErroLeitura) as erro:
        ler(relacao([[registro('01', '000045', nome='')]]))
    assert erro.value.codigo == 'RELACAO_CONDOMINOS_REGISTRO_INCOMPLETO'


def test_conversao_prazo_30_competencia_codigos_contatos_do_titular_sem_cpf(tmp_path):
    fin = _fin([
        unidade('000045', bloco='01', recibos=[recibo('90000001', due=REF - timedelta(days=31), componentes=COTA),
                                               recibo('90000002', due=REF - timedelta(days=30), componentes=COTA)]),
        unidade('000070', bloco='DEP', recibos=[recibo('90000003', due=REF - timedelta(days=45), componentes=COTA)])])
    cad = relacao([[registro('01', '000045', agenda=[('Cliente:', 'Celular: 11999990001'),
                                                      ('Locatário:', 'E-mail: locatario@example.invalid')]),
                    registro('DEP', '000070', nome='NOME DIFERENTE FICTICIO',
                             agenda=[('Cliente:', 'E-mail: outro@example.invalid')])]])
    r = analisar(fin, PedidoDiagnostico(data_ref=REF, modo='A', condominio=PERFIL), processamento_id='ficticio',
                 destino=tmp_path, cadastro=cad)
    assert r['perfil'] == PERFIL
    wb = load_workbook(tmp_path / 'TESTE_LOCAL_NAO_IMPORTAR.xlsx', data_only=True)
    ws = wb['Dados']; h = [c.value for c in ws[1]]
    linhas = [dict(zip(h, (c.value for c in row))) for row in ws.iter_rows(min_row=2)]
    wb.close()
    # 30 dias exatos não passam (> 30); competência explícita do principal (NOV/2026).
    assert [(l['CEDENTE'], l['NM_DIVIDA_CEDENTE']) for l in linhas] == [
        (f'BL01-UNI0045-{SUFIXO}', 'COTA 11/2026'), (f'BLDEP-UNI0070-{SUFIXO}', 'COTA 11/2026')]
    assert (linhas[0]['NM_CEDENTE_CEDENTE'], linhas[0]['PRODUTO_CEDENTE']) == ('BBZ', SUFIXO)
    assert (linhas[0]['DDD1'], linhas[0]['FONE1'], linhas[0]['EMAIL1']) == ('11', '999990001', None)
    # Nome divergente entre as fontes: associação retida, sem contatos transferidos.
    assert (linhas[1]['FONE1'], linhas[1]['EMAIL1']) == (None, None)
    assert all(not l['CPF'] for l in linhas)
