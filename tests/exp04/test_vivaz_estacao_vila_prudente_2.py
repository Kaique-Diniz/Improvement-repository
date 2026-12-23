"""Vivaz Estação Vila Prudente 2 (BBZ 0684, VERTI): relação analítica de pendentes em PDF protegido sem senha,
emitida página a página por unidade e sem o fechamento do condomínio; Relatório de Unidades em PDF protegido;
prazo 35 da régua; blocos 1/2 -> BL01/BL02 do template de outubro/2026. Fixtures sintéticas."""
from datetime import date
import json

import pytest
from fastapi.testclient import TestClient

from conversor.application.debt_descriptions import POLITICAS_BBZ, normalizar_historico
from conversor.domain.canonical import Origem, Unidade
from conversor.export.identifiers import PerfilIdentificadores
from conversor.readers.bbz_cadastro import _telefone
from conversor.readers.exp04_identity import PERFIS_EXP04
from conversor.readers.text_support import ErroLeitura
from conversor.web.ephemeral import criar_app_efemero
from conversor.web.service import PERFIS, PERFIS_SAIDA_PATH, PedidoDiagnostico, analisar, reconhecer
from tests.bbz.analitico_fixtures import (componente, fechamento, recibo, relatorio, total_recibo, total_unidade,
                                          unidade, valores as v)
from tests.bbz.cadastro_fixtures import cadastro, ficha
from tests.web.test_classic_local import ORIGIN, boot

PERFIL = 'vivaz_estacao_vila_prudente_2'
REF = date(2026, 10, 22)
NOME = 'COND VIVAZ ESTACAO VL PRUDENTE 2'
SUFIXO = 'CONDOMINIO VIVAZ ESTACAO VILA PRUDENTE 2'


def _unidade1(cabecalho_repetido=True):
    # Unidade 1/0101: cota de 16/09 (36 dias, > 35) e de 17/09 (35 dias), com acessórios da fonte.
    pagina = [unidade('1', '0101'),
              recibo('9000001', '16/09/2026', '1', 'Condominio Setembro/2026', v('300,00'), marcador='J'),
              componente('11', 'F. Reserva Setembro/2026', v('30,00')),
              componente('12', 'F. Melhorias Setembro/2026', v('20,00')),
              componente('3010', 'Sistema de Seguranca 03/12', v('10,00')),
              componente('3011', 'Gas 08/2026', v('5,00')),
              componente('3012', 'Agua 08/2026', v('6,00')),
              componente('3013', 'Energia 08/2026', v('4,00')),
              total_recibo(v('375,00')),
              recibo('9000002', '17/09/2026', '1', 'Condominio Setembro/2026', v('100,00')),
              total_recibo(v('100,00')),
              total_unidade(v('475,00'))]
    # Folha "2 de 2" da mesma unidade: só o cabeçalho repetido (contatos transbordados).
    return [pagina, [unidade('1', '0101')]] if cabecalho_repetido else [pagina]


def _unidade2():
    return [[unidade('2', '0203', 'OUTRO TITULAR FICTICIO', '000.000.002-72'),
             recibo('9000003', '10/08/2026', '1', 'Condominio Agosto/2026', v('200,00')),
             total_recibo(v('200,00')), total_unidade(v('200,00'))]]


def _fin(paginas=None, codigo='0684', nome=NOME, protecao='permitida'):
    return relatorio(paginas or _unidade1() + _unidade2(), codigo=codigo, nome=nome, protecao=protecao)


def _cad(protecao='permitida'):
    return cadastro([ficha('0101', bloco='1'), ficha('0203', bloco='2', nome='OUTRO TITULAR FICTICIO',
                                                     documento='000.000.002-72')],
                    total=2, codigo='0684', nome=NOME, protecao=protecao)


def _perfil_saida():
    (p,) = [x for x in json.loads(PERFIS_SAIDA_PATH.read_text(encoding='utf-8'))
            if x['condominio_id'] == PERFIS[PERFIL]['condominio_id']]
    return PerfilIdentificadores.model_validate(p)


def _unidade(bloco, numero):
    o = Origem(arquivo_id='a', sha256='0' * 64, leitor_versao='x', identificador='i')
    return Unidade(id='u', condominio_id=PERFIS[PERFIL]['condominio_id'], administradora_id='adm_verti',
                   bloco_original=bloco, unidade_original=numero, chave_normalizada='k', normalizador_versao='v', origem=o)


def _codigos(r):
    out = []
    def andar(o):
        if isinstance(o, dict):
            if isinstance(o.get('codigo'), str) and 'gravidade' in o:
                out.append((o['codigo'], o['gravidade']))
            for x in o.values():
                andar(x)
        elif isinstance(o, list):
            for x in o:
                andar(x)
    andar(r)
    return out


def test_perfil_exp04_verti_prazo_35_e_excecoes_declaradas():
    p = PERFIS[PERFIL]
    assert PERFIL in PERFIS_EXP04 and (p['familia'], p['administradora_id']) == ('bbz_exp04', 'adm_verti')
    assert (p['codigo_origem_documentado'], p['dias'], p['origem_regua']['linha']) == ('684', 35, 322)
    assert p['inadimplencia_pdf_protegido_sem_senha'] is True and p['cadastro_pdf_protegido_sem_senha'] is True
    assert p['inadimplencia_bbz_sem_fechamento_condominio'] is True
    assert p['politica_descricoes'] == 'descricao_obrigacao_bbz_condominio@1.7.0'
    # Integração dos códigos aprovada pelo responsável em 21/12/2026.
    assert (p['politica_cobranca_status'], p['integracao_status']) == (
        'CONFIRMADA_PELO_RESPONSAVEL_DIAGNOSTICO', 'APROVADA')
    # Nenhum outro perfil declara a emissão sem fechamento.
    # Exceção declarada só por perfis com emissão por unidade comprovada (Vivaz e Clube Vivavita, 22/12/2026;
    # Start Jardim Sul, 23/12/2026).
    assert {k for k, x in PERFIS.items() if x.get('inadimplencia_bbz_sem_fechamento_condominio')} == {
        PERFIL, 'clube_vivavita', 'start_jardim_sul'}


def test_reconhece_financeiro_paginado_e_cadastro_protegidos():
    perfil, codigo, leitor = reconhecer(_fin())
    assert (perfil['id'], codigo, leitor) == (PERFIL, '0684', 'bbz_inadimplencia_pdf_v1')
    perfil, codigo, leitor = reconhecer(_cad(), cadastro=True)
    assert (perfil['id'], leitor) == (PERFIL, 'bbz_cadastro_geral_pdf_v1')


def test_conversao_prazo_35_sem_fechamento_com_alerta(tmp_path):
    r = analisar(_fin(), PedidoDiagnostico(data_ref=REF, modo='A'), processamento_id='vvp_ficticio',
                 destino=tmp_path, cadastro=_cad(), historico=(), estado_historico='nao_disponivel')
    assert r['perfil'] == PERFIL
    # A folha que só repete o cabeçalho não abre outra unidade.
    assert r['resumo']['unidades'] == 2 and r['resumo']['boletos'] == 3
    # 36 dias e 73 dias passam; 35 não (> 35). A marca J não exclui neste perfil.
    assert r['resumo']['elegivel'] == 2 and r['resumo']['nao_elegivel'] == 1
    unidades = r['codificacao_template']['unidades'].values()
    assert sorted((u['bloco_original'], u['estado']) for u in unidades) == [
        ('1', 'codificado_para_teste'), ('2', 'codificado_para_teste')]
    codigos = _codigos(r)
    assert codigos.count(('BBZ_FECHAMENTO_CONDOMINIO_AUSENTE', 'alerta')) == 1
    # Acessórios recorrentes da fonte reconhecidos pela política 1.7.0.
    assert ('BBZ_HISTORICO_NAO_RECONHECIDO_OU_AMBIGUO', 'alerta') not in codigos


def test_mesmo_relatorio_sem_fechamento_em_perfil_sem_a_excecao_falha():
    # TEG Corazza (1881) aceita o analítico protegido, mas exige o fechamento do condomínio.
    from conversor.readers.bbz_xlsx import LeitorBBZPDF
    from conversor.readers.text_support import ContextoLeitura
    ctx = ContextoLeitura('cond_exp04_teg_corazza', 'adm_bbz', LeitorBBZPDF.formato_id, 'a', '1881')
    with pytest.raises(ErroLeitura) as erro:
        LeitorBBZPDF(True).ler(_fin(codigo='1881', nome='TEG CORAZZA'), contexto=ctx)
    assert erro.value.codigo == 'BBZ_RELATORIO_INCOMPLETO'


def test_com_fechamento_impresso_continua_aceito(tmp_path):
    paginas = _unidade1(cabecalho_repetido=False) + _unidade2()
    paginas[-1] = paginas[-1] + fechamento(2, v('675,00'), ())
    r = analisar(_fin(paginas), PedidoDiagnostico(data_ref=REF, modo='A'), processamento_id='vvp_ficticio',
                 destino=tmp_path, cadastro=_cad(), historico=(), estado_historico='nao_disponivel')
    assert r['resumo']['boletos'] == 3
    assert ('BBZ_FECHAMENTO_CONDOMINIO_AUSENTE', 'alerta') not in _codigos(r)


def test_lancamento_depois_do_cabecalho_repetido_bloqueia():
    pagina1, _ = _unidade1()
    residual = [unidade('1', '0101'), recibo('9000009', '10/07/2026', '1', 'Condominio Julho/2026', v('50,00')),
                total_recibo(v('50,00')), total_unidade(v('50,00'))]
    with pytest.raises(ErroLeitura) as erro:
        reconhecer(_fin([pagina1, residual] + _unidade2()))
    assert erro.value.codigo == 'BBZ_LANCAMENTO_APOS_CABECALHO_REPETIDO'


def test_cabecalho_repetido_de_outra_unidade_ou_unidade_sem_total_bloqueia():
    pagina1, _ = _unidade1()
    with pytest.raises(ErroLeitura):
        # Página que só traz o cabeçalho de uma unidade diferente da totalizada: unidade sem total.
        reconhecer(_fin([pagina1, [unidade('2', '0203', 'OUTRO TITULAR FICTICIO', '000.000.002-72')]]))
    with pytest.raises(ErroLeitura):
        # Unidade aberta sem "Total da Unidade" seguida de outra unidade.
        reconhecer(_fin([pagina1[:-1]] + _unidade2()))


@pytest.mark.parametrize('historico', ['F. Reserva Setembro/2026', 'F. Melhorias Marco/2026', 'Agua 08/2026', 'Agua',
                                       'Energia 08/2026', 'Gas 07 e 08/2026', 'Sistema de Seguranca 03/12',
                                       'IPTU 2026 05/10'])
def test_politica_17_descreve_acessorios_da_fonte_sem_competencia(historico):
    regras = POLITICAS_BBZ['descricao_obrigacao_bbz_condominio@1.7.0'].regras
    import re
    casadas = [g for g in regras if re.fullmatch(g.padrao, normalizar_historico(historico))]
    assert casadas and all(g.papel == 'acessorio' and not g.natureza_competencia for g in casadas)
    # Versão anterior permanece reproduzível, sem as novas regras.
    anteriores = POLITICAS_BBZ['descricao_obrigacao_bbz_condominio@1.6.0'].regras
    assert len(anteriores) < len(regras)


def test_historico_raro_continua_nao_reconhecido():
    import re
    regras = POLITICAS_BBZ['descricao_obrigacao_bbz_condominio@1.7.0'].regras
    assert not any(re.fullmatch(g.padrao, normalizar_historico('SALAO FESTAS/CHURRASQ. 01/01/26ROOFTOP'))
                   for g in regras)


@pytest.mark.parametrize('texto,esperado', [('0551190000 0001', ('11', '900000001')),
                                            ('0552190000 0001', ('21', '900000001'))])
def test_telefone_com_zero_e_ddi_55(texto, esperado):
    (tel,), valido = _telefone(texto)
    assert valido and (tel.ddd, tel.numero) == esperado


@pytest.mark.parametrize('texto', ['0561190000 0001', '05511900000001 2', '055119000 0001'])
def test_telefone_com_zero_fora_do_padrao_continua_recusado(texto):
    assert _telefone(texto) == ((), False)


@pytest.mark.parametrize('bloco,numero,complemento', [('1', '0101', 'BL01-UNI0101'), ('2', '0203', 'BL02-UNI0203'),
                                                      ('2', '1504', 'BL02-UNI1504')])
def test_codigos_do_template(bloco, numero, complemento):
    assert _perfil_saida().codificar(_unidade(bloco, numero), administradora_id='adm_verti') == (
        f'{complemento}-{SUFIXO}', complemento)


@pytest.mark.parametrize('bloco,numero', [('3', '0101'), ('01', '0101'), ('0', '0101'), ('1', '12345'), ('1', 'LJ01')])
def test_bloco_ou_unidade_sem_evidencia_nao_e_codificado(bloco, numero):
    with pytest.raises(ErroLeitura):
        _perfil_saida().codificar(_unidade(bloco, numero), administradora_id='adm_verti')


@pytest.mark.parametrize('condominio', ['auto', PERFIL])
def test_http_financeiro_e_cadastro_protegidos(tmp_path, condominio):
    with TestClient(criar_app_efemero(area_temporaria=tmp_path), base_url=ORIGIN) as c:
        boot(c)
        r = c.post('/api/conversoes', data={'data_ref': REF.isoformat(), 'modo': 'A', 'condominio': condominio},
                   files={'inadimplencia': ('p.pdf', _fin()), 'cadastro': ('c.pdf', _cad())})
        assert r.status_code == 200, r.text
    assert not list(tmp_path.iterdir())


def test_homologacao_diagnostica_registrada():
    h = PERFIS[PERFIL]['homologacao_diagnostico']
    assert (h['estado'], h['data'], h['data_referencia'], h['importacao_easycollector']) == (
        'HOMOLOGADO_PELO_RESPONSAVEL', '2026-12-21', '2026-10-22', 'NAO_EXECUTADA')
