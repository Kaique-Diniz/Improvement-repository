"""Identidade BRCondomínio: nome do condomínio impresso no topo das páginas e tipo do relatório."""
from .brcondominio_pdf import (FORMATO, FORMATO_CADASTRO, LeitorBRCondominioDebitos, LeitorBRCondominioUnidades,
                               identificar)
from .text_support import ContextoLeitura, ErroLeitura

FAMILIA = 'brcondominio_pdf'


def _normal(texto):
    return ' '.join(texto.split()).casefold()


def eh_brcondominio(conteudo):
    try:
        return identificar(conteudo)
    except ErroLeitura:
        return None


def leitor(perfil, cadastro):
    return (LeitorBRCondominioUnidades if cadastro else LeitorBRCondominioDebitos)(perfil['nome_impresso'])


def reconhecer_brcondominio(conteudo, perfis, *, cadastro=False, escolha=None):
    nome, papel = identificar(conteudo)
    if papel != ('cadastro' if cadastro else 'inadimplencia'):
        raise ErroLeitura('CADASTRO_NO_CAMPO_DE_INADIMPLENCIA' if papel == 'cadastro' else 'INADIMPLENCIA_NO_CAMPO_DE_CADASTRO')
    candidatos = [p for p in perfis.values() if p.get('familia') == FAMILIA and _normal(p['nome_impresso']) == _normal(nome)]
    if len(candidatos) != 1:
        raise ErroLeitura('CONDOMINIO_DESCONHECIDO_OU_AMBIGUO')
    perfil = candidatos[0]
    if escolha not in (None, 'auto', perfil['id']):
        raise ErroLeitura('IDENTIDADE_DOCUMENTAL_CONFLITANTE')
    formato = FORMATO_CADASTRO if cadastro else FORMATO
    leitor(perfil, cadastro).ler(conteudo, contexto=ContextoLeitura(
        perfil['condominio_id'], perfil['administradora_id'], formato, 'identificacao', perfil['id']))
    return dict(perfil, identificacao_diagnostica='nome_impresso_no_documento'), perfil['id'], formato
