"""Identidade Condomínio21: administradora e condomínio impressos em todas as páginas.

O documento comprova a identidade (nome do arquivo não). A seleção do usuário só confirma;
nunca substitui o cabeçalho. O documento é lido integralmente antes de aceitar o perfil.
"""
from .condominio21_cadastro import LeitorCadastroCondominio21, identificar as identificar_cadastro
from .condominio21_pdf import LeitorCondominio21PDF, identificar as identificar_financeiro
from .text_support import ContextoLeitura, ErroLeitura


def _normal(texto):
    return ' '.join(texto.split()).casefold()


def reconhecer_condominio21(conteudo, perfis, *, cadastro=False, escolha=None):
    administradora, nome = (identificar_cadastro if cadastro else identificar_financeiro)(conteudo)
    candidatos = [p for p in perfis.values() if p.get('familia') == 'condominio21'
                  and _normal(p.get('administradora_impressa', '')) == _normal(administradora)
                  and _normal(nome) in {_normal(a) for a in p['aliases']}]
    if len(candidatos) != 1:
        raise ErroLeitura('CONDOMINIO_DESCONHECIDO_OU_AMBIGUO')
    perfil = candidatos[0]
    if escolha not in (None, 'auto', perfil['id']):
        raise ErroLeitura('IDENTIDADE_DOCUMENTAL_CONFLITANTE')
    parser = LeitorCadastroCondominio21() if cadastro else LeitorCondominio21PDF()
    parser.ler(conteudo, contexto=ContextoLeitura(perfil['condominio_id'], perfil['administradora_id'],
                                                  parser.formato_id, 'identificacao', perfil['id']))
    return (dict(perfil, identificacao_diagnostica='administradora_e_condominio_impressos_no_documento'),
            perfil['id'], parser.formato_id)
