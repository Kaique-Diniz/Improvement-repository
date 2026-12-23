"""Bellagio Residencial Clube (BBZ 2, código 1436): Inadimplência por Unidade em PDF (leitor BBZ), Relatório de
Unidades em PDF sob o código 0683 declarado, prazo 60 da régua e códigos por tabela documental dos templates.
Inclui a variante antiga de cadastro sem CNPJ, aceita só por sha256. Fixtures inteiramente sintéticas."""
from datetime import date
from hashlib import sha256
import json

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook

from conversor.domain.canonical import Origem, Unidade
from conversor.export.identifiers import PerfilIdentificadores
from conversor.readers.bbz_cadastro import LeitorCadastroBBZ, identificar
from conversor.readers.exp04_identity import PERFIS_EXP04
from conversor.readers.text_support import ErroLeitura
from conversor.web.ephemeral import criar_app_efemero
from conversor.web.service import PERFIS, PERFIS_SAIDA_PATH, PedidoDiagnostico, analisar, reconhecer
from tests.bbz.analitico_fixtures import fechamento, recibo, relatorio, total_unidade, unidade
from tests.bbz.analitico_fixtures import valores as v
from tests.bbz.cadastro_fixtures import CPF, cadastro, ficha
from tests.web.test_classic_local import ORIGIN, boot

PERFIL = 'bellagio_residencial_clube'
REF = date(2026, 10, 8)
NOME = 'BELLAGIO RESIDENCIAL CLUBE'
TITULAR = 'TITULAR INTEGRALMENTE FICTICIO'


def _fin(codigo='1436', numero='000007'):
    # 07/08 tem 62 dias em 08/10 (entra); 09/08 tem 60 (não entra: atraso estritamente superior a 60).
    pagina = [unidade('0', numero, TITULAR),
              recibo('123456', '07/08/2026', '1', 'COND.AGOSTO/2026', v('300,00')),
              recibo('123457', '09/08/2026', '1', 'COND.AGOSTO/2026', v('200,00')),
              total_unidade(v('500,00')),
              *fechamento(1, v('500,00'))]
    return relatorio([pagina], codigo=codigo, nome=NOME)


def _cad(codigo='0683', numero='000007', sem_cnpj=False):
    def mutar(_, rows):
        rows = [r for r in rows if not str(r[2]).startswith('CNPJ:')]
        return [(x, y, 'Total de Unidade 0' if str(s).startswith('Total de Unidade') else s) for x, y, s in rows]
    return cadastro([ficha(numero, bloco='0', nome=TITULAR)], codigo=codigo, nome=NOME,
                    mutar=mutar if sem_cnpj else None)


def _perfil_saida():
    (p,) = [x for x in json.loads(PERFIS_SAIDA_PATH.read_text(encoding='utf-8'))
            if x['condominio_id'] == PERFIS[PERFIL]['condominio_id']]
    return PerfilIdentificadores.model_validate(p)


def _unidade(bloco, numero):
    o = Origem(arquivo_id='a', sha256='0' * 64, leitor_versao='x', identificador='i')
    return Unidade(id='u', condominio_id=PERFIS[PERFIL]['condominio_id'], administradora_id='adm_bbz',
                   bloco_original=bloco, unidade_original=numero, chave_normalizada='k', normalizador_versao='v', origem=o)


def test_perfil_exp04_bbz2_prazo_60_e_cadastro_0683_declarado():
    p = PERFIS[PERFIL]
    assert PERFIL in PERFIS_EXP04 and (p['familia'], p['administradora_id']) == ('bbz_exp04', 'adm_bbz')
    assert (p['codigo_origem_documentado'], p['dias'], p['origem_regua']['linha']) == ('1436', 60, 255)
    assert p['cadastro_documentado']['codigo_origem'] == '683'
    assert (p['politica_cobranca_status'], p['integracao_status']) == (
        'CONFIRMADA_PELO_RESPONSAVEL_DIAGNOSTICO', 'APROVADA')
    (variante,) = p['cadastro_bbz_variante_sem_cnpj_aceita']
    assert variante['codigo_origem'] == '683' and len(variante['sha256']) == 64


def test_reconhece_pdf_financeiro_e_cadastro_do_codigo_declarado():
    perfil, codigo, leitor = reconhecer(_fin())
    assert (perfil['id'], codigo, leitor) == (PERFIL, '1436', 'bbz_inadimplencia_pdf_v1')
    perfil, codigo, _ = reconhecer(_cad(), cadastro=True)
    assert (perfil['id'], codigo) == (PERFIL, '683')


@pytest.mark.parametrize('numero,cedente,complemento', [
    ('000007', '0000070000007205', 'UNIDADE 7'), ('000014', '000140000014205', 'UNIDADE 14'),
    ('000133', '0001330000133205', 'UNIDADE 133')])
def test_codigos_da_tabela_dos_templates(numero, cedente, complemento):
    assert _perfil_saida().codificar(_unidade('0', numero), administradora_id='adm_bbz') == (cedente, complemento)


@pytest.mark.parametrize('bloco,numero', [('0', '000041'), ('1', '000007'), ('0', '7')])
def test_unidade_fora_da_tabela_nao_e_codificada(bloco, numero):
    with pytest.raises(ErroLeitura) as erro:
        _perfil_saida().codificar(_unidade(bloco, numero), administradora_id='adm_bbz')
    assert erro.value.codigo == 'UNIDADE_SEM_CODIFICACAO_DOCUMENTAL'


def test_conversao_prazo_60_com_cpf_do_cadastro(tmp_path):
    r = analisar(_fin(), PedidoDiagnostico(data_ref=REF, modo='A'), processamento_id='bellagio_ficticio',
                 destino=tmp_path, cadastro=_cad(), historico=(), estado_historico='nao_disponivel')
    assert r['perfil'] == PERFIL and (r['resumo']['elegivel'], r['resumo']['nao_elegivel']) == (1, 1)
    ws = load_workbook(tmp_path / 'TESTE_LOCAL_NAO_IMPORTAR.xlsx').active
    cab = [c.value for c in ws[1]]
    (linha,) = [dict(zip(cab, [c.value for c in x])) for x in ws.iter_rows(min_row=2)]
    assert (linha['CPF'], linha['NM_CEDENTE_CEDENTE'], linha['PRODUTO_CEDENTE'], linha['NM_DIVIDA_CEDENTE']) == (
        CPF, 'BBZ2', NOME, 'COTA 08/2026')
    assert (linha['CEDENTE'], linha['NM_CONTRATO_CEDENTE'], linha['COMPLEMENTO']) == (
        '0000070000007205', '0000070000007205', 'UNIDADE 7')


def test_unidade_41_nao_recebe_codigo_de_integracao(tmp_path):
    r = analisar(_fin(numero='000041'), PedidoDiagnostico(data_ref=REF, modo='A'), processamento_id='bellagio_41',
                 destino=tmp_path, historico=(), estado_historico='nao_disponivel')
    (u,) = r['codificacao_template']['unidades'].values()
    assert (u['estado'], u['motivo']) == ('provisorio', 'UNIDADE_SEM_CODIFICACAO_DOCUMENTAL')
    (o,) = [o for o in r['ocorrencias'] if o['codigo'] == 'CODIGO_INTEGRACAO_FORA_DA_TABELA_DOCUMENTAL']
    assert o['gravidade'] == 'alerta'


def test_variante_sem_cnpj_so_e_aceita_pelo_hash_e_codigo_declarados():
    conteudo = _cad(sem_cnpj=True)
    with pytest.raises(ErroLeitura) as erro:
        identificar(conteudo)
    assert erro.value.codigo == 'BBZ_CADASTRO_IDENTIDADE_INCOMPLETA'
    outro_hash = [{'sha256': '0' * 64, 'codigo_origem': '683'}]
    with pytest.raises(ErroLeitura):
        identificar(conteudo, outro_hash)
    outro_codigo = [{'sha256': sha256(conteudo).hexdigest(), 'codigo_origem': '684'}]
    with pytest.raises(ErroLeitura):
        identificar(conteudo, outro_codigo)
    aceita = [{'sha256': sha256(conteudo).hexdigest(), 'codigo_origem': '683'}]
    ident = identificar(conteudo, aceita)
    assert (ident['codigo'], ident['cnpj'], ident['unidades_resumo'], ident['variante_sem_cnpj_aceita']) == (
        '683', None, None, True)


def test_variante_aceita_le_fichas_com_alerta_e_sem_contagem():
    conteudo = _cad(sem_cnpj=True)
    perfil = dict(PERFIS[PERFIL], cadastro_bbz_variante_sem_cnpj_aceita=[
        {'sha256': sha256(conteudo).hexdigest(), 'codigo_origem': '683'}])
    from conversor.web.service import ler
    lote = ler(conteudo, perfil, '683', 'bbz_cadastro_geral_pdf_v1', 'cadastro')
    lote = lote[0] if isinstance(lote, tuple) else lote
    assert len(lote.unidades) == 1
    (alerta,) = [r for r in lote.ressalvas if r.codigo == 'BBZ_CADASTRO_VARIANTE_SEM_CNPJ_ACEITA']
    assert alerta.gravidade == 'alerta'


def test_cadastro_com_cnpj_e_resumo_zero_continua_bloqueado():
    def zero(_, rows):
        return [(x, y, 'Total de Unidade 0' if str(s).startswith('Total de Unidade') else s) for x, y, s in rows]
    conteudo = cadastro([ficha('000007', bloco='0', nome=TITULAR)], codigo='0683', nome=NOME, mutar=zero)
    with pytest.raises(ErroLeitura) as erro:
        identificar(conteudo, [{'sha256': sha256(conteudo).hexdigest(), 'codigo_origem': '683'}])
    assert erro.value.codigo == 'BBZ_CADASTRO_RESUMO_AUSENTE'


@pytest.mark.parametrize('condominio', ['auto', PERFIL])
def test_http_pdf_financeiro_e_cadastro(tmp_path, condominio):
    with TestClient(criar_app_efemero(area_temporaria=tmp_path), base_url=ORIGIN) as c:
        boot(c)
        r = c.post('/api/conversoes', data={'data_ref': REF.isoformat(), 'modo': 'A', 'condominio': condominio},
                   files={'inadimplencia': ('r.pdf', _fin()), 'cadastro': ('u.pdf', _cad())})
        assert r.status_code == 200, r.text
    assert not list(tmp_path.iterdir())


def test_homologacao_diagnostica_registrada():
    h = PERFIS[PERFIL]['homologacao_diagnostico']
    assert (h['estado'], h['data'], h['importacao_easycollector']) == ('HOMOLOGADO_PELO_RESPONSAVEL', '2026-12-17', 'NAO_EXECUTADA')


def test_variante_aceita_chega_ao_resultado_e_a_auditoria(tmp_path, monkeypatch):
    raw = _cad(sem_cnpj=True)
    monkeypatch.setitem(PERFIS, PERFIL, dict(PERFIS[PERFIL], cadastro_bbz_variante_sem_cnpj_aceita=[
        {'sha256': sha256(raw).hexdigest(), 'codigo_origem': '683'}]))
    r = analisar(_fin(), PedidoDiagnostico(data_ref=REF, modo='A'), processamento_id='bellagio_variante', destino=tmp_path,
                 cadastro=raw, historico=(), estado_historico='nao_disponivel')
    (o,) = [o for o in r['ocorrencias'] if o['codigo'] == 'BBZ_CADASTRO_VARIANTE_SEM_CNPJ_ACEITA']
    assert (o['gravidade'], o['escopo']) == ('alerta', 'arquivo')
    assert 'BBZ_CADASTRO_VARIANTE_SEM_CNPJ_ACEITA' in (tmp_path / 'auditoria.json').read_text(encoding='utf-8')
