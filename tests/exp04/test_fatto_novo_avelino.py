"""Residencial Fatto Novo Avelino (GRAICHE, código 2078): Relação Analítica de Pendentes em PDF (leitor BBZ) e
Relação de Condôminos Simplificada em XLSX. Fixtures inteiramente sintéticas."""
from datetime import date
from io import BytesIO
import json

import pytest
from fastapi.testclient import TestClient
from openpyxl import Workbook, load_workbook

from conversor.domain.canonical import Origem, Unidade
from conversor.export.identifiers import PerfilIdentificadores
from conversor.readers.exp04_identity import PERFIS_EXP04
from conversor.readers.relacao_condominos_xlsx import FORMATO, LeitorRelacaoCondominosXLSX
from conversor.readers.text_support import ContextoLeitura, ErroLeitura
from conversor.web.ephemeral import criar_app_efemero
from conversor.web.service import PERFIS, PERFIS_SAIDA_PATH, PedidoDiagnostico, analisar, reconhecer
from tests.bbz.analitico_fixtures import fechamento, recibo, relatorio, total_unidade, unidade
from tests.bbz.analitico_fixtures import valores as v
from tests.web.test_classic_local import ORIGIN, boot

PERFIL = 'fatto_novo_avelino'
REF = date(2026, 11, 30)
NOME_COND = 'RES.FATTO NOVO AVELINO'
TITULAR = 'TITULAR INTEGRALMENTE FICTICIO'
SUFIXO = 'RESIDENCIAL FATTO NOVO AVELINO'


def _fin(codigo='2078', nome=NOME_COND):
    # 30/10 tem 31 dias em 30/11 (entra); 31/10 tem 30 (não entra: atraso estritamente superior a 30).
    pagina = [unidade('0', '000044', TITULAR),
              recibo('123456', '30/10/2026', '1', 'COND.OUTUBRO/2026', v('300,00')),
              recibo('123457', '31/10/2026', '1', 'COND.OUTUBRO/2026', v('200,00')),
              total_unidade(v('500,00')),
              *fechamento(1, v('500,00'))]
    return relatorio([pagina], codigo=codigo, nome=nome)


def registro(unidade_='000044', nome=TITULAR, cliente='900001', bloco='0', contatos=(('Cliente:', 'E-mail: titular@exemplo.invalid'),)):
    """Linhas de um condômino: a agenda começa uma linha acima do registro."""
    linhas = []
    for i, (grupo, valor) in enumerate(contatos):
        linhas.append({**({106: grupo} if grupo else {}), 107: valor})
        if i == 0:
            linhas.append({4: bloco, 8: unidade_, 12: cliente, 15: nome})
    if not contatos:
        linhas.append({4: bloco, 8: unidade_, 12: cliente, 15: nome})
    return linhas


def relacao(paginas=None, *, codigo='2078', nome=NOME_COND, total=None, quantidade=None):
    paginas = paginas if paginas is not None else [registro()]
    paginas = paginas if paginas and isinstance(paginas[0], list) else [paginas]
    registros = sum(1 for p in paginas for linha in p if 4 in linha)
    wb = Workbook(); ws = wb.active; ws.title = 'Page 1'; n = 1
    for i, corpo in enumerate(paginas, 1):
        fim = [{3: f'Quantidade de Condômino: {quantidade if quantidade is not None else registros}'}] if i == len(paginas) else []
        for linha in ([{18: 'Relação de Condôminos Simplificada'},
                       {3: f'Condomínio: {codigo} - {nome}', 108: 'CNPJ: 11.222.333/0001-81'},
                       {3: 'Bloco', 7: 'Unidade', 11: 'Cliente', 15: 'Nome', 106: 'Agenda de contatos'}]
                      + corpo + fim + [{72: f'Emitido em 29/10/2026 10:25:12 - Página {i} de {total or len(paginas)}'}]):
            n += 1
            for coluna, valor in linha.items():
                ws.cell(n, coluna, valor)
    bio = BytesIO(); wb.save(bio)
    return bio.getvalue()


def ler(raw, codigo='2078'):
    return LeitorRelacaoCondominosXLSX().ler(raw, contexto=ContextoLeitura(
        PERFIS[PERFIL]['condominio_id'], 'adm_graiche', FORMATO, 'teste', codigo))


def _perfil_saida():
    (p,) = [x for x in json.loads(PERFIS_SAIDA_PATH.read_text(encoding='utf-8'))
            if x['condominio_id'] == PERFIS[PERFIL]['condominio_id']]
    return PerfilIdentificadores.model_validate(p)


def _unidade(bloco, numero):
    o = Origem(arquivo_id='a', sha256='0' * 64, leitor_versao='x', identificador='i')
    return Unidade(id='u', condominio_id=PERFIS[PERFIL]['condominio_id'], administradora_id='adm_graiche',
                   bloco_original=bloco, unidade_original=numero, chave_normalizada='k', normalizador_versao='v', origem=o)


def test_perfil_exp04_graiche_prazo_30_da_regua():
    p = PERFIS[PERFIL]
    assert PERFIL in PERFIS_EXP04 and (p['familia'], p['administradora_id']) == ('bbz_exp04', 'adm_graiche')
    assert (p['codigo_origem_documentado'], p['dias'], p['origem_regua']['linha']) == ('2078', 30, 553)
    assert p['cadastro_relacao_condominos'] is True and _perfil_saida().nome_cedente == 'GRAICHE'
    assert (p['politica_cobranca_status'], p['integracao_status']) == (
        'CONFIRMADA_PELO_RESPONSAVEL_DIAGNOSTICO', 'APROVADA')


def test_reconhece_financeiro_pdf_e_relacao_xlsx_pelo_codigo_e_nome_impressos():
    perfil, codigo, leitor = reconhecer(_fin())
    assert (perfil['id'], codigo, leitor) == (PERFIL, '2078', 'bbz_inadimplencia_pdf_v1')
    perfil, codigo, leitor = reconhecer(relacao(), cadastro=True)
    assert (perfil['id'], codigo, leitor) == (PERFIL, '2078', FORMATO)
    with pytest.raises(ErroLeitura) as erro:
        reconhecer(relacao(codigo='2079'), cadastro=True)
    assert erro.value.codigo == 'IDENTIDADE_DOCUMENTAL_CONFLITANTE'


@pytest.mark.parametrize('numero,complemento', [('000002', 'BL00-UNI0002'), ('000136', 'BL00-UNI0136'),
                                                ('000203', 'BL00-UNI0203')])
def test_codigos_do_template(numero, complemento):
    assert _perfil_saida().codificar(_unidade('0', numero), administradora_id='adm_graiche') == (
        f'{complemento}-{SUFIXO}', complemento)


def test_relacao_xlsx_so_contatos_do_cliente_vao_ao_titular_e_agenda_continua_na_pagina_seguinte():
    primeiro = registro(contatos=(('Cliente:', 'Celular: 11 98765-4321'), ('Unidade:', 'E-mail: unidade@exemplo.invalid'),
                                  ('Locatário:', 'E-mail: locatario@exemplo.invalid')))
    continuacao = [{107: 'E-mail: segunda@exemplo.invalid'}]  # topo da página 2: ainda do grupo Locatário
    segundo = registro('000058', 'OUTRA PESSOA FICTICIA', '900002')
    lote = ler(relacao([primeiro, continuacao + segundo]))
    a, b = lote.pessoas
    assert (a.nome, [(t.ddd, t.numero) for t in a.contato.telefones], a.contato.emails) == (
        TITULAR, [('11', '987654321')], ())
    assert (b.nome, b.contato.emails) == ('OUTRA PESSOA FICTICIA', ('titular@exemplo.invalid',))
    assert [(u.bloco_original, u.unidade_original) for u in lote.unidades] == [('0', '000044'), ('0', '000058')]
    meta = next(r for r in lote.ressalvas if r.codigo == 'BBZ_CADASTRO_IDENTIDADE_E_COMPLETUDE')
    assert json.loads(meta.valores_originais[0])['continuidades'] == 1


@pytest.mark.parametrize(('raw', 'codigo'), [
    (lambda: relacao(quantidade=2), 'RELACAO_CONDOMINOS_CONTAGEM_DIVERGENTE'),
    (lambda: relacao(registro() + [{50: 'texto solto'}]), 'RELACAO_CONDOMINOS_LINHA_NAO_RECONHECIDA'),
    (lambda: relacao(registro(contatos=(('Pagador:', 'E-mail: x@exemplo.invalid'),))),
     'RELACAO_CONDOMINOS_GRUPO_DE_CONTATO_INVALIDO'),
    (lambda: relacao(registro() + registro()), 'RELACAO_CONDOMINOS_UNIDADE_DUPLICADA'),
    (lambda: relacao(total=3), 'RELACAO_CONDOMINOS_PAGINACAO_INCOMPLETA'),
])
def test_bloqueios_estruturais(raw, codigo):
    with pytest.raises(ErroLeitura) as erro:
        ler(raw())
    assert erro.value.codigo == codigo


def test_codigo_impresso_diferente_do_contexto_bloqueia():
    with pytest.raises(ErroLeitura) as erro:
        ler(relacao(), codigo='2079')
    assert erro.value.codigo == 'RELACAO_CONDOMINOS_IDENTIDADE_DIVERGENTE'


def test_conversao_prazo_30_com_contatos_do_titular(tmp_path):
    r = analisar(_fin(), PedidoDiagnostico(data_ref=REF, modo='A'), processamento_id='fatto_ficticio', destino=tmp_path,
                 cadastro=relacao(), historico=(), estado_historico='nao_disponivel')
    assert r['perfil'] == PERFIL
    assert (r['resumo']['elegivel'], r['resumo']['nao_elegivel']) == (1, 1)
    ws = load_workbook(tmp_path / 'TESTE_LOCAL_NAO_IMPORTAR.xlsx').active
    cab = [c.value for c in ws[1]]
    (linha,) = [dict(zip(cab, [c.value for c in x])) for x in ws.iter_rows(min_row=2)]
    assert (linha['NOME'], linha['EMAIL1'], linha['CPF']) == (TITULAR, 'titular@exemplo.invalid', None)
    assert (linha['CEDENTE'], linha['COMPLEMENTO']) == (f'BL00-UNI0044-{SUFIXO}', 'BL00-UNI0044')
    assert (linha['NM_CEDENTE_CEDENTE'], linha['PRODUTO_CEDENTE']) == ('GRAICHE', 'CONDOMINIO RESIDENCIAL FATTO NOVO AVELINO')


@pytest.mark.parametrize('condominio', ['auto', PERFIL])
def test_http_financeiro_pdf_e_relacao_xlsx(tmp_path, condominio):
    with TestClient(criar_app_efemero(area_temporaria=tmp_path), base_url=ORIGIN) as c:
        boot(c)
        r = c.post('/api/conversoes', data={'data_ref': REF.isoformat(), 'modo': 'A', 'condominio': condominio},
                   files={'inadimplencia': ('a.pdf', _fin()), 'cadastro': ('RelatorioUnidades.xlsx', relacao())})
        assert r.status_code == 200, r.text
    assert not list(tmp_path.iterdir())


def test_homologacao_diagnostica_registrada():
    h = PERFIS[PERFIL]['homologacao_diagnostico']
    assert (h['estado'], h['data'], h['importacao_easycollector']) == ('HOMOLOGADO_PELO_RESPONSAVEL', '2026-12-16', 'NAO_EXECUTADA')
