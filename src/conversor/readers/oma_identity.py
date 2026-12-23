"""Identidade OMA: nomes/códigos documentais distintos do identificador destino."""
from hashlib import sha256
from .oma_cadastro import conferir_identidade, esperado_do_perfil
from .oma_pdf import LeitorOMAPDF, nome_impresso_pdf
from .oma_xlsx import LeitorOMAXLSX, configuracao_subcondominio, nome_impresso
from .text_support import ContextoLeitura, ErroLeitura

PERFIL = 'parque_santa_monica'


class IdentidadeOMANaoComprovada(ErroLeitura):
    candidatos = (PERFIL,)

    def __init__(self):
        super().__init__('OMA_IDENTIDADE_PROVAVEL_CONFIRME_PERFIL')


def reconhecer_oma(conteudo, perfis, *, cadastro=False, escolha=None, identidade_pdf=None):
    if cadastro:
        conferir_identidade(identidade_pdf)
        formato = 'oma_cadastro_pdf_v1'
    else:
        contexto = ContextoLeitura('condominio_parque_santa_monica','oma','oma_inadimplencia_xlsx_v1','identificacao',PERFIL)
        LeitorOMAXLSX().ler(conteudo, contexto=contexto)
        formato = 'oma_inadimplencia_xlsx_v1'
    papel = 'cadastro' if cadastro else 'inadimplencia'
    digest = sha256(conteudo).hexdigest()
    conhecidos = [p['id'] for p in perfis.values() if p.get('fontes_homologacao_sha256',{}).get(papel)==digest]
    if len(conhecidos)>1 or (conhecidos and conhecidos != [PERFIL]) or escolha not in (None,'auto',PERFIL):
        raise ErroLeitura('IDENTIDADE_DOCUMENTAL_CONFLITANTE')
    if not conhecidos and escolha in (None,'auto'):
        raise IdentidadeOMANaoComprovada()
    return dict(perfis[PERFIL], identificacao_diagnostica='fonte_homologada_por_hash' if conhecidos else 'condominio_informado_pelo_usuario'), PERFIL, formato


def validar_cadastro_protegido(conteudo, financeiro, *, escolha, perfis):
    """Exceção restrita ao cadastro OMA: senha vazia e EXTRACT explícito.

    Não remove proteção, não grava cópia descriptografada, não aceita senha
    fornecida pelo cliente e mantém limites de páginas, streams e caracteres.
    """
    from .bbz_cadastro import FonteCadastroBBZ
    perfil, _, _ = reconhecer_oma(financeiro, perfis, escolha=escolha)
    if perfil['id'] != PERFIL:
        raise ErroLeitura('OMA_CADASTRO_DE_OUTRO_PERFIL')
    fonte = FonteCadastroBBZ(conteudo)
    conferir_identidade(fonte.identidade)


def subcondominios(perfis):
    return [p for p in perfis.values() if p.get('familia') == 'oma' and p.get('oma_subcondominio')]


def perfil_por_nome_impresso(conteudo, perfis):
    """Perfil cujo nome em "Condomínio:" é exatamente o impresso; None se nenhum declara esse nome."""
    nome = nome_impresso(conteudo)
    achados = [p for p in subcondominios(perfis) if p['oma_subcondominio']['nome_impresso'] == nome]
    if len(achados) > 1:
        raise ErroLeitura('IDENTIDADE_DOCUMENTAL_CONFLITANTE')
    return (achados[0] if achados else None), nome


def perfil_por_cadastro(identidade, perfis):
    achados = [p for p in subcondominios(perfis) if (esperado_do_perfil(p) or {}).get('codigo') == identidade['codigo']
               and esperado_do_perfil(p)['nome'] == identidade['nome']]
    if len(achados) > 1:
        raise ErroLeitura('IDENTIDADE_DOCUMENTAL_CONFLITANTE')
    return achados[0] if achados else None


def reconhecer_oma_subcondominio(conteudo, perfil, *, cadastro=False, escolha=None, identidade_pdf=None):
    """Identidade documental: nome impresso (inadimplência) ou código + nome (cadastro) do perfil."""
    if escolha not in (None, 'auto', perfil['id']):
        raise ErroLeitura('IDENTIDADE_DOCUMENTAL_CONFLITANTE')
    contexto = ContextoLeitura(perfil['condominio_id'], perfil['administradora_id'], 'identificacao', 'identificacao', perfil['id'])
    if cadastro:
        conferir_identidade(identidade_pdf, contexto, esperado_do_perfil(perfil))
        formato, identificacao = 'oma_cadastro_pdf_v1', 'codigo_e_nome_impressos_no_cadastro'
    else:
        LeitorOMAXLSX(configuracao_subcondominio(perfil)).ler(conteudo, contexto=contexto)
        formato, identificacao = 'oma_inadimplencia_xlsx_v1', 'nome_impresso_no_documento'
    return dict(perfil, identificacao_diagnostica=identificacao), perfil['id'], formato


def reconhecer_oma_pdf(conteudo, perfis, *, cadastro=False, escolha=None):
    """Inadimplência OMA impressa em PDF: só para o subcondomínio cujo nome impresso é exatamente o de "Condomínio:"."""
    if cadastro:
        raise ErroLeitura('OMA_INADIMPLENCIA_NAO_E_CADASTRO')
    nome = nome_impresso_pdf(conteudo)
    achados = [p for p in subcondominios(perfis) if p['oma_subcondominio']['nome_impresso'] == nome]
    if len(achados) > 1:
        raise ErroLeitura('IDENTIDADE_DOCUMENTAL_CONFLITANTE')
    if not achados:
        raise ErroLeitura('OMA_CONDOMINIO_NAO_CONFIGURADO')
    perfil = achados[0]
    if escolha not in (None, 'auto', perfil['id']):
        raise ErroLeitura('IDENTIDADE_DOCUMENTAL_CONFLITANTE')
    contexto = ContextoLeitura(perfil['condominio_id'], perfil['administradora_id'], 'identificacao', 'identificacao', perfil['id'])
    LeitorOMAPDF(configuracao_subcondominio(perfil)).ler(conteudo, contexto=contexto)
    return dict(perfil, identificacao_diagnostica='nome_impresso_no_documento'), perfil['id'], LeitorOMAPDF.formato_id
