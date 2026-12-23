"""Associação Alphaville Campo Grande 4 (AUTO GESTÃO, layout BBZ com ASSOCIACAO/QUADRA/LOTE, código 0001):
identidade, prazo 20 da régua, códigos do template de outubro/2026 e integração aprovada. Fixtures sintéticas."""
from datetime import date
import json

import pytest
from fastapi.testclient import TestClient

from conversor.domain.canonical import Origem, Unidade
from conversor.export.identifiers import PerfilIdentificadores
from conversor.readers.exp04_identity import PERFIS_EXP04
from conversor.readers.text_support import ErroLeitura
from conversor.web.ephemeral import criar_app_efemero
from conversor.web.service import PERFIS, PERFIS_SAIDA_PATH, PedidoDiagnostico, analisar, reconhecer
from tests.bbz.analitico_fixtures import fechamento, para_associacao, recibo, relatorio, total_recibo, total_unidade, unidade
from tests.bbz.analitico_fixtures import valores as v
from tests.bbz.cadastro_fixtures import cadastro, ficha
from tests.web.test_classic_local import ORIGIN, boot

PERFIL = 'alphaville_campo_grande_4'
REF = date(2026, 10, 20)
NOME = 'ASSOCIACAO ALPHAVILLE CAMPO GRANDE 4'
SUFIXO = 'ASS. ALPHAVILLE CAMPO GRANDE 4'


def _fin(codigo='0001', nome=NOME, quadra='03', lote='12'):
    # 29/09 tem 21 dias em 20/10 (entra); 30/09 tem 20 (não entra). O recibo jurídico (J) entra como os demais.
    pagina = [unidade(quadra, lote),
              recibo('123456', '29/09/2026', '1', 'TX MANUTENCAO SET/26', v('300,00'), marcador='J'),
              recibo('123457', '30/09/2026', '1', 'TX MANUTENCAO SET/26', v('200,00')),
              total_unidade(v('500,00')),
              *fechamento(1, v('500,00'), (('Jurídico', '1', '300,00'),))]
    return relatorio(para_associacao([pagina]), codigo=codigo, nome=nome, rotulo_identidade='ASSOCIACAO')


def _rotulos_associacao(i, rows):
    trocas = (('Condomínio:', 'ASSOCIACAO:'), ('Bloco:', 'QUADRA:'), ('Unidade:', 'LOTE:'),
              ('Quantidade de Unidade por tipo', 'Quantidade de LOTE por tipo'), ('Total de Unidade', 'Total de LOTE'))
    out = []
    for x, y, s in rows:
        for a, b in trocas:
            if s.startswith(a):
                s = b + s[len(a):]
        out.append((x, y, s))
    return out


def _cad(codigo='0001'):
    return cadastro([ficha('12', bloco='03', nome='TITULAR INTEGRALMENTE FICTICIO')], codigo=codigo, nome=NOME,
                    mutar=_rotulos_associacao)


def _perfil_saida():
    (p,) = [x for x in json.loads(PERFIS_SAIDA_PATH.read_text(encoding='utf-8'))
            if x['condominio_id'] == PERFIS[PERFIL]['condominio_id']]
    return PerfilIdentificadores.model_validate(p)


def _unidade(bloco, numero):
    o = Origem(arquivo_id='a', sha256='0' * 64, leitor_versao='x', identificador='i')
    return Unidade(id='u', condominio_id=PERFIS[PERFIL]['condominio_id'], administradora_id='auto_gestao',
                   bloco_original=bloco, unidade_original=numero, chave_normalizada='k', normalizador_versao='v', origem=o)


def test_perfil_exp04_auto_gestao_prazo_20_da_regua_e_integracao_aprovada():
    p = PERFIS[PERFIL]
    assert PERFIL in PERFIS_EXP04 and (p['familia'], p['administradora_id']) == ('bbz_exp04', 'auto_gestao')
    assert (p['codigo_origem_documentado'], p['dias'], p['origem_regua']['linha']) == ('1', 20, 288)
    assert (p['politica_cobranca_status'], p['integracao_status']) == (
        'CONFIRMADA_PELO_RESPONSAVEL_DIAGNOSTICO', 'APROVADA')
    assert _perfil_saida().nome_cedente == 'AUTO GESTAO'


def test_reconhece_relacao_analitica_e_cadastro_pelo_codigo_e_nome_impressos():
    perfil, codigo, leitor = reconhecer(_fin())
    assert (perfil['id'], codigo, leitor) == (PERFIL, '0001', 'bbz_inadimplencia_pdf_v1')
    perfil, codigo, leitor = reconhecer(_cad(), cadastro=True)
    assert (perfil['id'], codigo, leitor) == (PERFIL, '1', 'bbz_cadastro_geral_pdf_v1')
    with pytest.raises(ErroLeitura) as erro:
        reconhecer(_fin(codigo='0002'))
    assert erro.value.codigo == 'IDENTIDADE_DOCUMENTAL_CONFLITANTE'


@pytest.mark.parametrize('quadra,lote,complemento', [
    ('01', '12', 'BL01-UNI0012'), ('09', '05', 'BL09-UNI0005'), ('19', '102', 'BL19-UNI0102'), ('C01', '07', 'BLC1-UNI0007')])
def test_codigos_do_template(quadra, lote, complemento):
    assert _perfil_saida().codificar(_unidade(quadra, lote), administradora_id='auto_gestao') == (
        f'{complemento}-{SUFIXO}', complemento)


@pytest.mark.parametrize('quadra,lote', [('C11', '01'), ('05', '12A'), ('02', '10R'), ('20', '01'), ('1', '01'),
                                         ('C1', '07'), ('01', '12345')])
def test_forma_sem_evidencia_nao_e_codificada(quadra, lote):
    with pytest.raises(ErroLeitura):
        _perfil_saida().codificar(_unidade(quadra, lote), administradora_id='auto_gestao')


def test_conversao_prazo_20_inclui_recibo_juridico(tmp_path):
    r = analisar(_fin(), PedidoDiagnostico(data_ref=REF, modo='A'), processamento_id='alpha_ficticio', destino=tmp_path,
                 cadastro=_cad(), historico=(), estado_historico='nao_disponivel')
    assert r['perfil'] == PERFIL
    # 21 dias passa, 20 não (> 20).
    assert (r['resumo']['elegivel'], r['resumo']['nao_elegivel']) == (1, 1)
    (u,) = r['codificacao_template']['unidades'].values()
    assert (u['bloco_original'], u['estado']) == ('03', 'codificado_para_teste')
    assert r['cadastro_bbz']['resumo']['documentos_validos_vinculados'] == 1


def test_sem_aprovacao_de_integracao_saida_usa_identificadores_sinteticos(tmp_path, monkeypatch):
    monkeypatch.setitem(PERFIS, PERFIL, dict(PERFIS[PERFIL], integracao_status='PENDENTE_COMPROVACAO'))
    r = analisar(_fin(), PedidoDiagnostico(data_ref=REF, modo='A'), processamento_id='alpha_pendente', destino=tmp_path)
    assert all(u['estado'] != 'codificado_para_teste' for u in r['codificacao_template']['unidades'].values())


@pytest.mark.parametrize('condominio', ['auto', PERFIL])
def test_http_relacao_analitica_e_cadastro_de_associacao(tmp_path, condominio):
    with TestClient(criar_app_efemero(area_temporaria=tmp_path), base_url=ORIGIN) as c:
        boot(c)
        r = c.post('/api/conversoes', data={'data_ref': REF.isoformat(), 'modo': 'A', 'condominio': condominio},
                   files={'inadimplencia': ('a.pdf', _fin()), 'cadastro': ('u.pdf', _cad())})
        assert r.status_code == 200, r.text
    assert not list(tmp_path.iterdir())
