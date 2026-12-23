"""Identidade Administração Solaris (relatórios XLSX sem nome do condomínio).

O layout é do sistema da administradora e pode servir a vários condomínios: a estrutura
só indica a família. O condomínio é aceito por fonte homologada (hash) ou confirmado pelo
usuário; nome do arquivo nunca comprova associação.
"""
from hashlib import sha256

from conversor.domain.eliza_miranda import verificar_colisoes
from .solaris_xlsx import FORMATO, FORMATO_CADASTRO, LeitorSolarisInadimplencia, LeitorSolarisUnidades, estrutura
from .text_support import ContextoLeitura, ErroLeitura

FAMILIA = 'solaris_xlsx'


class IdentidadeSolarisNaoComprovada(ErroLeitura):
    def __init__(self, candidatos):
        super().__init__('SOLARIS_IDENTIDADE_PROVAVEL_CONFIRME_PERFIL')
        self.candidatos = tuple(candidatos)


def eh_solaris(conteudo):
    return estrutura(conteudo)


def ler_solaris(conteudo, perfil, *, cadastro, contexto):
    prefixo = perfil.get('solaris_unidade_sem_bloco')
    lote = (LeitorSolarisUnidades(prefixo) if cadastro else LeitorSolarisInadimplencia(prefixo, perfil.get('solaris_repetidos', 'falhar'))).ler(conteudo, contexto=contexto)
    if perfil.get('codificacao_colisoes') == 'eliza_miranda':
        try:
            verificar_colisoes(lote.unidades)
        except ValueError as erro:
            raise ErroLeitura(str(erro)) from None
    return lote


def reconhecer_solaris(conteudo, perfis, *, cadastro=False, escolha=None):
    papel = estrutura(conteudo)
    if papel is None:
        raise ErroLeitura('CONDOMINIO_DESCONHECIDO_OU_AMBIGUO')
    if papel != ('cadastro' if cadastro else 'inadimplencia'):
        raise ErroLeitura('CADASTRO_NO_CAMPO_DE_INADIMPLENCIA' if papel == 'cadastro' else 'INADIMPLENCIA_NO_CAMPO_DE_CADASTRO')
    candidatos = [p for p in perfis.values() if p.get('familia') == FAMILIA]
    digest = sha256(conteudo).hexdigest()
    conhecidos = [p['id'] for p in perfis.values() if p.get('fontes_homologacao_sha256', {}).get(papel) == digest]
    if len(conhecidos) > 1 or (conhecidos and escolha not in (None, 'auto', conhecidos[0])):
        raise ErroLeitura('IDENTIDADE_DOCUMENTAL_CONFLITANTE')
    if conhecidos:
        perfil, identificacao = perfis[conhecidos[0]], 'fonte_homologada_por_hash'
    elif escolha in (None, 'auto'):
        raise IdentidadeSolarisNaoComprovada(p['id'] for p in candidatos)
    elif escolha in {p['id'] for p in candidatos}:
        perfil, identificacao = perfis[escolha], 'condominio_informado_pelo_usuario'
    else:
        raise ErroLeitura('IDENTIDADE_DOCUMENTAL_CONFLITANTE')
    formato = FORMATO_CADASTRO if cadastro else FORMATO
    ler_solaris(conteudo, perfil, cadastro=cadastro, contexto=ContextoLeitura(
        perfil['condominio_id'], perfil['administradora_id'], formato, 'identificacao', perfil['id']))
    return dict(perfil, identificacao_diagnostica=identificacao), perfil['id'], formato
