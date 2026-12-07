from copy import deepcopy
import json
import pytest

from conversor.web.validation_view import INDICADORES, projetar_validacao
from tests.test_conversion_validation import _cenario, _validar


def test_projecao_da_conferencia_real_so_tem_lista_positiva(tmp_path):
    real = _validar(*_cenario(tmp_path))
    real.update(nome='PESSOA_SINTETICA_NAO_PUBLICAR', caminho='/area-privada/SENTINELA',
                documento='DOCUMENTO_SINTETICO_NAO_PUBLICAR', excecao='SEGREDO_SINTETICO')
    real['indicadores']['valor_financeiro_xlsx'] = 'VALOR_PRIVADO_SINTETICO'
    out = projetar_validacao(real, arquivo_disponivel=True)
    assert set(out) == {'versao', 'versao_validacao', 'estado', 'indicadores', 'ressalvas',
                        'erros_criticos', 'excel_diagnostico_disponivel', 'autoriza_cobranca',
                        'permite_exportacao_operacional'}
    assert set(out['indicadores']) == set(INDICADORES)
    assert out['versao'] == 'painel_validacao@1' and out['versao_validacao'] == real['versao']
    assert out['estado'] == real['estado'] == 'conforme'
    assert out['indicadores']['linhas_divida'] == 1 and out['excel_diagnostico_disponivel']
    text = json.dumps(out)
    assert all(s not in text for s in ('NAO_PUBLICAR', 'SENTINELA', 'SEGREDO', 'VALOR_PRIVADO'))
    assert not out['autoriza_cobranca'] and not out['permite_exportacao_operacional']


@pytest.mark.parametrize('alteracao', [
    None, {}, {'versao': 'VERSAO_PRIVADA'}, {'estado': 'ESTADO_PRIVADO'},
    {'indicadores': {}}, {'avisos': 'MENSAGEM_PRIVADA'}, {'erros': [None]},
    {'avisos': [{'codigo': 'X', 'quantidade': True}]},
    {'avisos': [{'codigo': 'X', 'quantidade': -1}]},
    {'avisos': [{'codigo': 'X', 'quantidade': 10000000000}]},
    {'estado': 'erro_critico', 'erros': []},
    {'erros': [{'codigo': 'CELULA_DIVERGENTE'}]},
])
def test_contrato_incompativel_nao_vira_conforme_nem_vaza_dados(tmp_path, alteracao):
    real = _validar(*_cenario(tmp_path))
    bad = alteracao if alteracao is None or alteracao == {} else real | alteracao
    out = projetar_validacao(bad, arquivo_disponivel=True)
    assert out['estado'] == 'erro_critico' and not out['excel_diagnostico_disponivel']
    assert out['erros_criticos'][0]['codigo'] == 'VALIDACAO_INDISPONIVEL'
    assert all(v is None for v in out['indicadores'].values())
    assert 'PRIVADA' not in json.dumps(out)


def test_codes_nao_catalogados_e_descricoes_livres_nunca_sao_repassados(tmp_path):
    real = _validar(*_cenario(tmp_path))
    real.update(estado='erro_critico', erros=[{'codigo': 'CPF_SINTETICO_NAO_PUBLICAR',
                                           'descricao': 'CONTATO_SINTETICO_NAO_PUBLICAR',
                                           'linha': 'CAMINHO_SINTETICO_PRIVADO'}] * 2)
    real['avisos'] = [{'codigo': 'BOLETOS_EM_REVISAO', 'quantidade': 3, 'descricao': 'NOME_PRIVADO'},
                      {'codigo': 'CODIGO_PRIVADO', 'quantidade': 2}]
    out = projetar_validacao(real, arquivo_disponivel=True)
    assert out['erros_criticos'][0]['codigo'] == 'ERRO_NAO_CATALOGADO'
    assert out['erros_criticos'][0]['quantidade'] == 2
    assert out['ressalvas'][0]['codigo'] == 'BOLETOS_EM_REVISAO'
    assert out['ressalvas'][0]['quantidade'] == 3
    assert 'PRIVADO' not in json.dumps(out) and 'NAO_PUBLICAR' not in json.dumps(out)


@pytest.mark.parametrize('disponivel', [False, None, 1, 'true'])
def test_projecao_nunca_libera_arquivo_negado_pelo_servico(tmp_path, disponivel):
    out = projetar_validacao(_validar(*_cenario(tmp_path)), arquivo_disponivel=disponivel)
    assert out['estado'] == 'conforme' and not out['excel_diagnostico_disponivel']


def test_ressalva_preserva_quantidades_e_download_sem_mudar_relatorio(tmp_path):
    real = _validar(*_cenario(tmp_path), unidades_contato_retido={'u1'})
    before = deepcopy(real)
    out = projetar_validacao(real, arquivo_disponivel=True)
    assert real == before and out['estado'] == real['estado'] == 'conforme_com_ressalvas'
    assert out['ressalvas'][0]['codigo'] == 'CONTATOS_DOCUMENTAIS_RETIDOS'
    assert out['indicadores']['linhas_divida'] == 1 and out['excel_diagnostico_disponivel']


def test_escopo_pendente_e_boletos_em_revisao_usam_textos_controlados(tmp_path):
    from types import SimpleNamespace
    arq, registros, infos, decisoes = _cenario(tmp_path)
    decisoes += [{'id': 'SENTINELA_PRIVADA', 'situacao': 'revisao', 'bloqueios': ['CODIGO_PRIVADO']}]
    escopo = SimpleNamespace(unidades=[SimpleNamespace(unidade_id='u1', estado='comprovado_documentalmente'),
                                       SimpleNamespace(unidade_id='u2', estado='pendente')])
    real = _validar(arq, registros, infos, decisoes, escopo_destino=escopo)
    out = projetar_validacao(real, arquivo_disponivel=True)
    assert out['estado'] == 'conforme_com_ressalvas'
    assert {a['codigo'] for a in out['ressalvas']} == {'BOLETOS_EM_REVISAO', 'ESCOPO_NAO_COMPROVADO'}
    assert out['indicadores']['boletos_em_revisao'] == 1
    assert 'PRIVADA' not in json.dumps(out) and 'PRIVADO' not in json.dumps(out)
