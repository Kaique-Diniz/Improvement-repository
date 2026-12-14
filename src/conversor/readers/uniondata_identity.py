"""Reconhecimento Union Data: papel do arquivo, identidade do condomínio e leitor.

O "Relatório de Débito Atualizado Monetariamente" (Cndr018) imprime "Condomínio: 172 - NOME" e o
"Relatório de Condôminos Simples" (Cndr033) imprime "0172 - NOME": código (sem zeros à esquerda)
e nome precisam coincidir com o perfil. Nome do arquivo nunca comprova a associação.
"""
from .text_support import ErroLeitura
from .uniondata_cadastro_pdf import LeitorCadastroUnion, identificar as identificar_cadastro
from .uniondata_pdf import FORMATO, FORMATO_CADASTRO, LeitorUnionDebitos, identificar, nome_condominio, papel_union

FAMILIA = 'uniondata'


def reconhecer(conteudo, perfis, *, cadastro=False, escolha=None, papel=None):
    papel = papel or papel_union(conteudo)
    if papel == 'cadastro' and not cadastro:
        raise ErroLeitura('CADASTRO_NO_CAMPO_DE_INADIMPLENCIA')
    if papel == 'inadimplencia' and cadastro:
        raise ErroLeitura('INADIMPLENCIA_NO_CAMPO_DE_CADASTRO')
    if papel is None:
        raise ErroLeitura('FORMATO_DESCONHECIDO')
    codigo, nome = identificar_cadastro(conteudo) if cadastro else identificar(conteudo)
    achados = [p for p in perfis.values() if p.get('familia') == FAMILIA
               and str(int(p.get('codigo_origem_documentado', '-1'))) == str(int(codigo))
               and nome_condominio(nome) in {nome_condominio(a) for a in p.get('aliases', ())}]
    if len(achados) != 1:
        raise ErroLeitura('CONDOMINIO_DESCONHECIDO_OU_AMBIGUO')
    perfil = achados[0]
    if escolha not in (None, 'auto', perfil['id']):
        raise ErroLeitura('IDENTIDADE_DOCUMENTAL_CONFLITANTE')
    modo = 'codigo_e_nome_do_condominio_impressos' + ('_no_cadastro' if cadastro else '')
    return (dict(perfil, identificacao_diagnostica=modo), perfil['codigo_origem_documentado'],
            FORMATO_CADASTRO if cadastro else FORMATO)


def leitor(cadastro):
    return LeitorCadastroUnion() if cadastro else LeitorUnionDebitos()
