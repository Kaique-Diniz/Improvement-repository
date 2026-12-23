"""George V Residence – Itaim (ZANGARI, Relação Analítica de Pendentes): somente documentos fictícios."""
from collections import Counter
from decimal import Decimal

import pytest
from openpyxl import load_workbook

from conversor.domain.george_v import complemento_unidade, natureza_recibo
from conversor.readers.text_support import ContextoLeitura, ErroLeitura
from conversor.readers.zangari_pdf import LeitorZangariPendentes, normalizar_telefone
from conversor.web.service import PedidoDiagnostico, analisar, reconhecer
from .fixtures import CNPJ, CPF, EMITIDO, recibo, relatorio, unidade

PERFIL = 'george_v_residence_itaim'
AR = (('7', 'AR CONDICIONADO PC 3/10', '50.00'),)


def ler(raw):
    return LeitorZangariPendentes().ler(raw, contexto=ContextoLeitura(
        'cond_zangari_george_v_itaim', 'adm_zangari', 'x', 'teste', PERFIL))


def linhas_xlsx(tmp_path):
    ws = load_workbook(tmp_path / 'TESTE_LOCAL_NAO_IMPORTAR.xlsx').active
    cab = [c.value for c in ws[1]]
    return [dict(zip(cab, [c.value for c in r])) for r in ws.iter_rows(min_row=2)]


def test_leitor_reconcilia_recibos_unidades_resumo_e_marcas():
    raw = relatorio([
        unidade('000036', [recibo('1000001', itens=(('1', 'COTA ORD. AGOSTO', '100.00'), ('1', 'FUNDO DE RESERVA', '10.00'))),
                           recibo('1000002', marca='J', itens=AR)]),
        unidade('ATLANT', [recibo('1000003', marca='AE')], nome='EMPRESA FICTICIA LTDA', tipo='CNPJ',
                doc='11.222.333/0001-81', ac='PESSOA FICTICIA CONTATO', locatario='LOCATARIO FICTICIO')])
    lote = ler(raw)
    assert [u.unidade_original for u in lote.unidades] == ['000036', 'ATLANT']
    assert [(b.identificador, b.composicao.total_original) for b in lote.boletos] == [
        ('1000001', Decimal('110.00')), ('1000002', Decimal('50.00')), ('1000003', Decimal('100.00'))]
    # A mesma conta pode repetir no recibo: códigos posicionais, descrições preservadas.
    assert [i.codigo for i in lote.boletos[0].composicao.itens] == ['conta_1_1', 'conta_1_2']
    # Sem multa/juros na fonte: ausentes, não zero.
    assert all(b.competencia is None and b.juros is None and b.multa is None for b in lote.boletos)
    codigos = Counter(r.codigo for r in lote.ressalvas)
    assert codigos['ZGR_MARCA_LEGENDA_J'] == codigos['ZGR_MARCA_LEGENDA_AE'] == 1
    assert codigos['ZGR_AOS_CUIDADOS_DIFERENTE_DO_DEVEDOR'] == codigos['ZGR_LOCATARIO_INFORMADO_NAO_E_DEVEDOR'] == 1
    assert codigos['ZGR_RESUMO_RECONCILIADO'] == 1
    assert all(r.gravidade == 'informativo' for r in lote.ressalvas)
    pf, pj = lote.pessoas
    assert (pf.nome, pf.documento.valor, pj.nome, pj.documento.valor) == (
        'PESSOA FICTICIA DEVEDORA', CPF, 'EMPRESA FICTICIA LTDA', CNPJ)
    assert pf.evidencias_documentais[0].titular_id == pf.id
    assert [(t.ddd, t.numero) for t in pf.contato.telefones] == [('11', '999990001')]
    assert pf.contato.emails == ('devedor@example.invalid',)


def test_recibo_partido_pela_quebra_de_pagina_e_unido():
    raw = relatorio([unidade(recibos=[recibo(itens=(('1', 'COTA ORD. AGOSTO', '100.00'),
                                                     ('2', 'FUNDO DE RESERVA', '10.00')))])], quebrar_recibo=True)
    (boleto,) = ler(raw).boletos
    assert boleto.composicao.total_original == Decimal('110.00')
    assert [o.pagina for o in boleto.origens] == [1, 2]


@pytest.mark.parametrize('kwargs,codigo', [
    ({'total': Decimal('1.00')}, 'ZGR_RESUMO_GERAL_DIVERGENTE'),
    ({'quantidade': 2}, 'ZGR_RESUMO_GERAL_DIVERGENTE'),
    ({'tipos': {}}, 'ZGR_RESUMO_POR_TIPO_DIVERGENTE'),
    ({'tipos': {'Jurídico': (1, Decimal('99.00'))}}, 'ZGR_RESUMO_POR_TIPO_DIVERGENTE'),
])
def test_resumo_divergente_bloqueia_leitura(kwargs, codigo):
    raw = relatorio([unidade(recibos=[recibo(marca='J')])], **kwargs)
    with pytest.raises(ErroLeitura) as erro:
        ler(raw)
    assert erro.value.codigo == codigo


def test_reconhecimento_pelo_codigo_e_nome_impressos():
    perfil, codigo, leitor = reconhecer(relatorio())
    assert (perfil['id'], codigo, leitor) == (PERFIL, '0634', 'zangari_pendentes_pdf_v1')
    with pytest.raises(ErroLeitura) as erro:
        reconhecer(relatorio(), cadastro=True)
    assert erro.value.codigo == 'ZGR_RELATORIO_DE_PENDENTES_NAO_E_CADASTRO'
    with pytest.raises(ErroLeitura) as erro:
        reconhecer(relatorio(), perfil_informado='parque_dos_rios_i')
    assert erro.value.codigo == 'IDENTIDADE_DOCUMENTAL_CONFLITANTE'


def test_outro_condominio_zangari_nao_e_reconhecido(monkeypatch):
    from tests.zangari import fixtures
    monkeypatch.setattr(fixtures, 'CONDOMINIO', 'Condomínio: 0635 - CONDOMÍNIO EDIFÍCIO GEORGE V - ITAIM')
    with pytest.raises(ErroLeitura) as erro:
        reconhecer(fixtures.relatorio())
    assert erro.value.codigo == 'CONDOMINIO_DESCONHECIDO_OU_AMBIGUO'


@pytest.mark.parametrize('bloco,unidade_,esperado', [
    ('0', '000036', 'BL00-UNI0306'), ('0', '000145', 'BL00-UNI1405'), ('0', '000011', 'BL00-UNI0101'),
    ('0', 'ATLANT', 'BL00-UNIATLANT')])
def test_codificacao_documental(bloco, unidade_, esperado):
    assert complemento_unidade(bloco, unidade_) == esperado


@pytest.mark.parametrize('bloco,unidade_', [('0', 'POWER2'), ('1', '000036'), ('0', '000030'), ('0', '36'),
                                            ('0', '010036'), ('0', 'atlant')])
def test_unidade_sem_formato_documentado_nao_e_codificada(bloco, unidade_):
    with pytest.raises(ValueError):
        complemento_unidade(bloco, unidade_)


def test_natureza_do_recibo():
    assert natureza_recibo(['COTA ORD. AGOSTO', 'AR CONDICIONADO PC 3/10']) == 'COTA'
    assert natureza_recibo(['AR CONDICIONADO PC 3/10']) == 'EXTRA'
    assert natureza_recibo(['ar   condicionado']) == 'EXTRA'
    assert natureza_recibo(['CESSÃO DE ESPAÇO']) == 'COTA'


@pytest.mark.parametrize('texto,esperado', [
    ('11)9999-0001 - recado', '(11) 9999-0001 - recado'), ('11 - 3333-4444 - comercial', '(11) 3333-4444 - comercial'),
    ('11 99999 0001', '11 99999-0001'), ('(11)99999-0001', '(11) 99999-0001'), ('99999-0001', '99999-0001')])
def test_grafia_do_telefone_sem_criar_ddd(texto, esperado):
    assert normalizar_telefone(texto) == esperado


def test_telefone_sem_ddd_fica_com_ddd_vazio():
    raw = relatorio([unidade(contatos=('Telefone comercial: 3333-4444', 'Celular: 11 99999 0001 - pessoal'))])
    (pessoa,) = ler(raw).pessoas
    assert [(t.ddd, t.numero) for t in pessoa.contato.telefones] == [('', '33334444'), ('11', '999990001')]


def test_conversao_prazo_30_marcas_incluidas_e_rotulo_cota_extra(tmp_path):
    raw = relatorio([
        unidade('000036', [recibo('1000001', dias=61), recibo('1000002', dias=31, marca='J', itens=AR),
                           recibo('1000003', dias=30)]),
        unidade('000145', [recibo('1000004', dias=45, marca='AE')], nome='EMPRESA FICTICIA LTDA', tipo='CNPJ',
                doc='11.222.333/0001-81', contatos=('E-mail: empresa@example.invalid',))])
    resultado = analisar(raw, PedidoDiagnostico(data_ref=EMITIDO, modo='A'), processamento_id='gv_ficticio',
                         destino=tmp_path, cadastro=None, historico=(), estado_historico='nao_disponivel')
    assert resultado['perfil'] == PERFIL
    linhas = linhas_xlsx(tmp_path)
    dividas = [l for l in linhas if l['VL_PARCELA']]
    venc = lambda d: EMITIDO.fromordinal(EMITIDO.toordinal() - d)
    # 30 dias exatos não passam (> 30); J e AE entram pelo prazo.
    assert [(l['COMPLEMENTO'], l['NM_DIVIDA_CEDENTE']) for l in dividas] == [
        ('BL00-UNI0306', f'COTA {venc(61):%m/%Y} - 1'), ('BL00-UNI0306', f'EXTRA {venc(31):%m/%Y} - 2'),
        ('BL00-UNI1405', f'COTA {venc(45):%m/%Y} - 1')]
    r = dividas[0]
    assert r['CEDENTE'] == r['NM_CONTRATO_CEDENTE'] == 'BL00-UNI0306-GEORGE V RESIDENCE - ITAIM'
    assert (r['NM_CEDENTE_CEDENTE'], r['PRODUTO_CEDENTE']) == ('ZANGARI', 'CONDOMINIO EDIFICIO GEORGE V RESIDENCE - ITAIM')
    assert (r['NOME'], r['CPF'], r['EMAIL1'], r['DDD1'], r['FONE1']) == (
        'PESSOA FICTICIA DEVEDORA', CPF, 'devedor@example.invalid', '11', '999990001')
    assert (dividas[2]['NOME'], dividas[2]['CPF']) == ('EMPRESA FICTICIA LTDA', CNPJ)


def test_unidade_sem_formato_documentado_fica_provisoria(tmp_path):
    import json
    raw = relatorio([unidade('POWER2', [recibo('1000001', dias=61)])])
    analisar(raw, PedidoDiagnostico(data_ref=EMITIDO, modo='A'), processamento_id='gv_power',
             destino=tmp_path, cadastro=None, historico=(), estado_historico='nao_disponivel')
    manifesto = json.loads(next(tmp_path.rglob('auditoria.json')).read_text(encoding='utf-8'))
    (ident,) = manifesto['codificacao_template']['unidades'].values()
    assert (ident['estado'], ident['motivo']) == ('provisorio', 'UNIDADE_SEM_CODIFICACAO_DOCUMENTAL')
    assert manifesto['codificacao_template']['pendentes'] == 1
    assert all(not str(l['CEDENTE']).endswith('GEORGE V RESIDENCE - ITAIM') for l in linhas_xlsx(tmp_path))
