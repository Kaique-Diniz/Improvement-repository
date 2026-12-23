"""Identidade Nattur Nova Klabin.

Inadimplência: layout OMA com o nome impresso em "Condomínio:" (documento, não arquivo).
Cadastro: sem título interno; aceito apenas para o perfil já comprovado pela inadimplência
da mesma conversão (ou fonte homologada por hash).
"""
from hashlib import sha256

from .nova_klabin_cadastro import FORMATO as FORMATO_CADASTRO, LeitorCadastroNovaKlabin, estrutura_reconhecida
from .oma_xlsx import FORMATO, LeitorOMAXLSX, nome_impresso
from .text_support import ContextoLeitura, ErroLeitura

PERFIL = 'nattur_nova_klabin'


def eh_nova_klabin(conteudo, *, cadastro):
    if cadastro:
        return estrutura_reconhecida(conteudo)
    try:
        return nome_impresso(conteudo) == 'NATTUR NOVA KLABIN'
    except ErroLeitura:
        return False


def reconhecer_nova_klabin(conteudo, perfis, *, cadastro=False, escolha=None):
    perfil = perfis[PERFIL]
    if escolha not in (None, 'auto', PERFIL):
        raise ErroLeitura('IDENTIDADE_DOCUMENTAL_CONFLITANTE')
    contexto = ContextoLeitura(perfil['condominio_id'], perfil['administradora_id'],
                               FORMATO_CADASTRO if cadastro else FORMATO, 'identificacao', PERFIL)
    if cadastro:
        homologado = sha256(conteudo).hexdigest() == perfil['fontes_homologacao_sha256'].get('cadastro')
        if escolha != PERFIL and not homologado:
            raise ErroLeitura('NK_CADASTRO_SEM_INADIMPLENCIA_DO_CONDOMINIO')
        LeitorCadastroNovaKlabin().ler(conteudo, contexto=contexto)
        identificacao = 'fonte_homologada_por_hash' if homologado else 'perfil_comprovado_pela_inadimplencia'
        return dict(perfil, identificacao_diagnostica=identificacao), PERFIL, FORMATO_CADASTRO
    LeitorOMAXLSX().ler(conteudo, contexto=contexto)
    return dict(perfil, identificacao_diagnostica='nome_impresso_no_documento'), PERFIL, FORMATO
