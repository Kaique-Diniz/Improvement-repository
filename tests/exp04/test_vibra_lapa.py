"""Condomínio Vibra Lapa (GRAICHE, código 1873): inadimplência BBZ em XLSX e Relação de Condôminos Simplificada em
PDF com textos partidos em pedaços pelo gerador. Fixtures inteiramente sintéticas."""
from datetime import date
import json
import re

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook

from conversor.domain.canonical import Origem, Unidade
from conversor.export.identifiers import PerfilIdentificadores
from conversor.readers.exp04_identity import PERFIS_EXP04
from conversor.readers.relacao_condominos_pdf import FonteRelacaoCondominos, LeitorRelacaoCondominos
from conversor.readers.text_support import ContextoLeitura, ErroLeitura
from conversor.web.demo import pdf
from conversor.web.ephemeral import criar_app_efemero
from conversor.web.service import PERFIS, PERFIS_SAIDA_PATH, PedidoDiagnostico, analisar, reconhecer
from tests.bbz.conftest import planilha, recibo, unidade
from tests.web.test_classic_local import ORIGIN, boot

PERFIL = 'vibra_lapa'
REF = date(2026, 10, 22)
NOME = 'VIBRA LAPA'
TITULAR = 'TITULAR INTEGRALMENTE FICTICIO'
SUFIXO = 'CONDOMINIO VIBRA LAPA'
LARGURA = 4.2  # Courier 7 pt do gerador sintético: 0,6 em por caractere


def _fin(codigo='1873', nome=NOME):
    # 21/09 tem 31 dias em 22/10 (entra); 22/09 tem 30 (não entra: atraso estritamente superior a 30).
    u = unidade('000015', bloco='A', recibos=[recibo('90000001', due=date(2026, 9, 21)),
                                             recibo('90000002', due=date(2026, 9, 22))])
    return planilha([dict(u, nome=TITULAR)], codigo=codigo, nome=nome)


def partir(x, y, *pedacos):
    """Pedaços contíguos de um mesmo texto, como o gerador real emite ('Condomínio', ': ', '1873 ', ...)."""
    out = []
    for p in pedacos:
        out.append((round(x, 2), y, p))
        x += len(p) * LARGURA
    return out


def relacao(registros, *, codigo='1873', nome=NOME, partido=True):
    """registros: [(bloco, unidade, cliente, nome, [(grupo, (pedaços do valor))])]."""
    juntar = (lambda x, y, *p: [(x, y, ''.join(p).strip())]) if not partido else partir
    itens = [(186.5, 799.5, 'Relação de Condôminos Simplificada'),
             *juntar(19.2, 749.3, 'Condomínio', ': ', f'{codigo} ', '- ', nome),
             *juntar(472.1, 749.3, 'CNPJ', ': ', '11', '.', '222', '.', '333', '/', '0001', '-', '81'),
             (19.2, 735.6, 'Bloco'), (51.2, 735.6, ' Unidade' if partido else 'Unidade'),
             (88.1, 735.4, ' Cliente' if partido else 'Cliente'), (123.5, 735.4, ' Nome' if partido else 'Nome'),
             (282.3, 735.4, ' Agenda de contatos' if partido else 'Agenda de contatos'),
             (404.7, 19.9, 'Emitido em 04/08/2026 09:51:25 - Página 1 de 1')]
    y = 724.0
    for bloco, numero, cliente, nome_, agenda in registros:
        for i, (grupo, valor) in enumerate(agenda):
            itens += juntar(324.5, y - 10.3 * i, *valor)  # valor emitido antes do grupo, como no gerador real
            if grupo:
                itens += juntar(282.6, y - 10.3 * i, grupo, ':')
        espaco = ' ' if partido else ''
        itens += [(38.0, y - 0.8, bloco), (59.3, y - 0.8, numero), (89.0, y - 0.8, espaco + cliente),
                  (123.5, y - 0.8, espaco + nome_)]
        y -= 10.3 * max(1, len(agenda))
    itens.append((19.2, y - 10, f'Quantidade de Condômino: {len(registros)}'))
    return pdf([itens])


def _rel(**kw):
    return relacao([('A', '000015', '900001', TITULAR, [
        ('Cliente', ('Celular', ': ', '99999', '-', '0001')),
        (None, ('E', '-', 'mail', ': ', 'titular', '@', 'exemplo', '.', 'invalid'))])], **kw)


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
    assert (p['codigo_origem_documentado'], p['dias'], p['origem_regua']['linha']) == ('1873', 30, 474)
    assert p['cadastro_relacao_condominos'] is True
    assert (p['politica_cobranca_status'], p['integracao_status']) == (
        'CONFIRMADA_PELO_RESPONSAVEL_DIAGNOSTICO', 'APROVADA')


def test_reconhece_inadimplencia_e_relacao_partida_pelo_codigo_e_nome_impressos():
    perfil, codigo, leitor = reconhecer(_fin())
    assert (perfil['id'], codigo, leitor) == (PERFIL, '1873', 'bbz_inadimplencia_xlsx_v1')
    perfil, codigo, leitor = reconhecer(_rel(), cadastro=True)
    assert (perfil['id'], codigo, leitor) == (PERFIL, '1873', 'relacao_condominos_simplificada_pdf_v1')
    with pytest.raises(ErroLeitura) as erro:
        reconhecer(_fin(codigo='1874'))
    assert erro.value.codigo == 'IDENTIDADE_DOCUMENTAL_CONFLITANTE'


def test_pedacos_do_mesmo_texto_sao_reunidos_e_colunas_continuam_separadas():
    fonte = FonteRelacaoCondominos(_rel())
    assert fonte.texto_reunido and (fonte.identidade['codigo'], fonte.identidade['nome']) == ('1873', NOME)
    assert fonte.identidade['cnpj'] == '11.222.333/0001-81'
    (r,) = fonte.registros
    assert (r['bloco'], r['unidade'], r['cliente'], r['nome']) == ('A', '000015', '900001', TITULAR)
    inteiro = FonteRelacaoCondominos(_rel(partido=False))
    assert not inteiro.texto_reunido and len(inteiro.registros) == 1


def test_contatos_do_cliente_reunidos_vao_ao_titular():
    lote = LeitorRelacaoCondominos().ler(_rel(), contexto=ContextoLeitura(
        PERFIS[PERFIL]['condominio_id'], 'adm_graiche', 'x', 'cadastro', '1873'))
    (pessoa,) = lote.pessoas
    assert pessoa.nome == TITULAR and pessoa.documento is None
    # Celular impresso sem DDD: DDD fica vazio, sem herdar código de outro contato.
    assert [(t.ddd or '', t.numero) for t in pessoa.contato.telefones] == [('', '999990001')]
    assert pessoa.contato.emails == ('titular@exemplo.invalid',)
    meta = next(r for r in lote.ressalvas if r.codigo == 'BBZ_CADASTRO_IDENTIDADE_E_COMPLETUDE')
    assert json.loads(meta.valores_originais[0])['texto_partido_reunido'] is True


def test_moldura_ausente_continua_bloqueando_mesmo_com_reuniao():
    raw = relacao([('A', '000015', '900001', TITULAR, [])], nome='')
    with pytest.raises(ErroLeitura):
        FonteRelacaoCondominos(raw)


@pytest.mark.parametrize('bloco,numero,complemento', [('A', '000015', 'BLA-UNI0015'), ('B', '000002', 'BLB-UNI0002'),
                                                      ('C', '000208', 'BLC-UNI0208')])
def test_codigos_do_template(bloco, numero, complemento):
    assert _perfil_saida().codificar(_unidade(bloco, numero), administradora_id='adm_graiche') == (
        f'{complemento}-{SUFIXO}', complemento)


@pytest.mark.parametrize('bloco,numero', [('D', '000015'), ('0', '000015'), ('a', '000015'), ('A', '0012345')])
def test_bloco_ou_unidade_sem_evidencia_nao_e_codificado(bloco, numero):
    with pytest.raises(ErroLeitura):
        _perfil_saida().codificar(_unidade(bloco, numero), administradora_id='adm_graiche')


def test_conversao_prazo_30_com_contatos_da_relacao(tmp_path):
    r = analisar(_fin(), PedidoDiagnostico(data_ref=REF, modo='A'), processamento_id='vibra_ficticio', destino=tmp_path,
                 cadastro=_rel(), historico=(), estado_historico='nao_disponivel')
    assert r['perfil'] == PERFIL
    assert (r['resumo']['elegivel'], r['resumo']['nao_elegivel']) == (1, 1)
    ws = load_workbook(tmp_path / 'TESTE_LOCAL_NAO_IMPORTAR.xlsx').active
    cab = [c.value for c in ws[1]]
    (linha,) = [dict(zip(cab, [c.value for c in x])) for x in ws.iter_rows(min_row=2)]
    assert (linha['EMAIL1'], linha['DDD1'] or '', re.sub(r'\D', '', str(linha['FONE1']))) == (
        'titular@exemplo.invalid', '', '999990001')
    assert (linha['NM_CEDENTE_CEDENTE'], linha['PRODUTO_CEDENTE']) == ('GRAICHE', SUFIXO)
    assert (linha['CEDENTE'], linha['COMPLEMENTO']) == (f'BLA-UNI0015-{SUFIXO}', 'BLA-UNI0015')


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
