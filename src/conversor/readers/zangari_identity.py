"""Identidade ZANGARI: código e nome do condomínio impressos em todas as páginas do relatório.

O mesmo relatório traz devedor, documento e contatos: não há cadastro complementar. Um
arquivo no campo de cadastro é recusado (não é lido como cadastro).
"""
from .text_support import ContextoLeitura, ErroLeitura
from .zangari_pdf import FORMATO, LeitorZangariPendentes, eh_relatorio, identificar

FAMILIA = 'zangari_pdf'


def _normal(texto):
    return ' '.join(texto.replace('–', '-').split()).casefold()


def eh_zangari(conteudo):
    return eh_relatorio(conteudo)


def reconhecer_zangari(conteudo, perfis, *, cadastro=False, escolha=None):
    if cadastro:
        raise ErroLeitura('ZGR_RELATORIO_DE_PENDENTES_NAO_E_CADASTRO')
    codigo, nome = identificar(conteudo)
    candidatos = [p for p in perfis.values() if p.get('familia') == FAMILIA
                  and int(p['codigo_administrativo']) == int(codigo)
                  and _normal(nome) in {_normal(n) for n in p['nomes_impressos']}]
    if len(candidatos) != 1:
        raise ErroLeitura('CONDOMINIO_DESCONHECIDO_OU_AMBIGUO')
    perfil = candidatos[0]
    if escolha not in (None, 'auto', perfil['id']):
        raise ErroLeitura('IDENTIDADE_DOCUMENTAL_CONFLITANTE')
    LeitorZangariPendentes().ler(conteudo, contexto=ContextoLeitura(
        perfil['condominio_id'], perfil['administradora_id'], FORMATO, 'identificacao', perfil['id']))
    return dict(perfil, identificacao_diagnostica='codigo_e_nome_impressos_no_documento'), codigo, FORMATO
