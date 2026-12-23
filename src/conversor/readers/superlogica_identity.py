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


def segmento(perfil, codigo):
    """Segmento declarado da fonte composta (um relatório por torre) pelo código impresso."""
    return next((s for s in perfil.get('fontes_compostas', {}).get('segmentos', ()) if s['codigo_origem'] == codigo), None)


def _identidades(perfil):
    if perfil.get('fontes_compostas'):
        return [(s['nome_documentado'], s['codigo_origem']) for s in perfil['fontes_compostas']['segmentos']]
    return [(perfil['nome_impresso'], perfil['codigo_relatorio'])]


def leitor(perfil, cadastro, codigo=None):
    classe = LeitorSuperlogica045A if cadastro else LeitorSuperlogica003A
    formato = perfil.get('superlogica_formato_unidade', 'numero_bloco')
    extra = {'proprietario_no_grupo': True} if cadastro and perfil.get('superlogica_proprietario_no_grupo') else {}
    if perfil.get('fontes_compostas'):
        s = segmento(perfil, codigo)
        if s is None:
            raise ErroLeitura('FONTE_COMPOSTA_DE_OUTRO_CONDOMINIO')
        return classe(s['nome_documentado'], s['codigo_origem'], formato, bloco_esperado=s.get('bloco'),
                      fonte_composta=True, **extra)
    return classe(perfil['nome_impresso'], perfil['codigo_relatorio'], formato, **extra)


def reconhecer_superlogica(conteudo, perfis, *, cadastro=False, escolha=None):
    relatorio, nome, codigo = identificar(conteudo)
    if relatorio != ('045A' if cadastro else '003A'):
        raise ErroLeitura('CADASTRO_NO_CAMPO_DE_INADIMPLENCIA' if relatorio == '045A' else 'INADIMPLENCIA_NO_CAMPO_DE_CADASTRO')
    # Perfil Euro (inadimplência do portal em PDF) que declara o 045A em XLSX como cadastro (Machado de Assis).
    candidatos = [p for p in perfis.values() if (p.get('familia') == 'superlogica_xlsx' or (
                      cadastro and p.get('familia') == 'superlogica_pdf' and p.get('euro_cadastro_045a_xlsx')))
                  and any(_normal(n) == _normal(nome) and c == codigo for n, c in _identidades(p))]
    if len(candidatos) != 1:
        raise ErroLeitura('CONDOMINIO_DESCONHECIDO_OU_AMBIGUO')
    perfil = candidatos[0]
    if escolha not in (None, 'auto', perfil['id']):
        raise ErroLeitura('IDENTIDADE_DOCUMENTAL_CONFLITANTE')
    formato = FORMATO_CONTATOS if cadastro else FORMATO
    leitor(perfil, cadastro, codigo).ler(conteudo, contexto=ContextoLeitura(
        perfil['condominio_id'], perfil['administradora_id'], formato, 'identificacao', perfil['id']))
    return (dict(perfil, identificacao_diagnostica='relatorio_nome_e_codigo_impressos_no_documento'), codigo, formato)
