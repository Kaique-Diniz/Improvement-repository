"""Identidade Superlógica XLSX: relatório, nome e código impressos em A1 ("003A Nome (1062)").

Nome do arquivo não comprova identidade. O código do relatório é auxiliar e deve coincidir
com o perfil; a seleção do usuário só confirma. O documento é lido inteiro antes do aceite.
"""
from .superlogica_xlsx import FORMATO, FORMATO_CONTATOS, LeitorSuperlogica003A, LeitorSuperlogica045A, identificar
from .text_support import ContextoLeitura, ErroLeitura


def _normal(texto):
    return ' '.join(texto.split()).casefold()


def eh_superlogica(conteudo):
    try:
        return identificar(conteudo)[0]
    except ErroLeitura:
        return None


def leitor(perfil, cadastro):
    classe = LeitorSuperlogica045A if cadastro else LeitorSuperlogica003A
    return classe(perfil['nome_impresso'], perfil['codigo_relatorio'],
                  perfil.get('superlogica_formato_unidade', 'numero_bloco'))


def reconhecer_superlogica(conteudo, perfis, *, cadastro=False, escolha=None):
    relatorio, nome, codigo = identificar(conteudo)
    if relatorio != ('045A' if cadastro else '003A'):
        raise ErroLeitura('CADASTRO_NO_CAMPO_DE_INADIMPLENCIA' if relatorio == '045A' else 'INADIMPLENCIA_NO_CAMPO_DE_CADASTRO')
    candidatos = [p for p in perfis.values() if p.get('familia') == 'superlogica_xlsx'
                  and _normal(p['nome_impresso']) == _normal(nome) and p['codigo_relatorio'] == codigo]
    if len(candidatos) != 1:
        raise ErroLeitura('CONDOMINIO_DESCONHECIDO_OU_AMBIGUO')
    perfil = candidatos[0]
    if escolha not in (None, 'auto', perfil['id']):
        raise ErroLeitura('IDENTIDADE_DOCUMENTAL_CONFLITANTE')
    formato = FORMATO_CONTATOS if cadastro else FORMATO
    leitor(perfil, cadastro).ler(conteudo, contexto=ContextoLeitura(
        perfil['condominio_id'], perfil['administradora_id'], formato, 'identificacao', perfil['id']))
    return (dict(perfil, identificacao_diagnostica='relatorio_nome_e_codigo_impressos_no_documento'), codigo, formato)
