"""Identidade Condomínio21: administradora e condomínio impressos em todas as páginas.

O documento comprova a identidade (nome do arquivo não). A seleção do usuário só confirma;
nunca substitui o cabeçalho. O documento é lido integralmente antes de aceitar o perfil.
"""
from .condominio21_cadastro import LeitorCadastroCondominio21, identificar as identificar_proprietarios
from .condominio21_pdf import LeitorCondominio21PDF, identificar as identificar_financeiro
from .condominio21_unidades import LeitorUnidadesProprietariosC21, identificar as identificar_unidades
from .text_support import ContextoLeitura, ErroLeitura


def _normal(texto):
    return ' '.join(texto.split()).casefold()


def _cadastro(conteudo):
    """(identidade, leitor) do cadastro: Dados Gerais de Proprietários ou Unidades por Proprietários/Locatários."""
    try:
        return identificar_proprietarios(conteudo), LeitorCadastroCondominio21()
    except ErroLeitura:
        return identificar_unidades(conteudo), LeitorUnidadesProprietariosC21()


def identificar_cadastro(conteudo):
    return _cadastro(conteudo)[0]


def reconhecer_condominio21(conteudo, perfis, *, cadastro=False, escolha=None):
    if cadastro:
        (administradora, nome), parser = _cadastro(conteudo)
    else:
        (administradora, nome), parser = identificar_financeiro(conteudo), LeitorCondominio21PDF()
    candidatos = [p for p in perfis.values() if p.get('familia') == 'condominio21'
                  and _normal(p.get('administradora_impressa', '')) == _normal(administradora)
                  and _normal(nome) in {_normal(a) for a in p['aliases']}]
    if len(candidatos) != 1:
        raise ErroLeitura('CONDOMINIO_DESCONHECIDO_OU_AMBIGUO')
    perfil = candidatos[0]
    if escolha not in (None, 'auto', perfil['id']):
        raise ErroLeitura('IDENTIDADE_DOCUMENTAL_CONFLITANTE')
    parser.ler(conteudo, contexto=ContextoLeitura(perfil['condominio_id'], perfil['administradora_id'],
                                                  parser.formato_id, 'identificacao', perfil['id']))
    return (dict(perfil, identificacao_diagnostica='administradora_e_condominio_impressos_no_documento'),
            perfil['id'], parser.formato_id)
