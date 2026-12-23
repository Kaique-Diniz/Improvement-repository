"""Reconhecimento Lello Vero: estrutura, identidade e confirmação de fontes novas."""
from hashlib import sha256

from .text_support import ContextoLeitura, ErroLeitura
from .vero_xlsx import LeitorVeroXLSX
from .vero_cadastro import LeitorCadastroVero
from .unidades_completo_xlsx import LeitorUnidadesCompletoXLSX, identificar as eh_unidades_completo_xlsx

PERFIL = 'vero_encanto'


class IdentidadeVeroNaoComprovada(ErroLeitura):
    candidatos = (PERFIL,)

    def __init__(self):
        super().__init__('VERO_IDENTIDADE_PROVAVEL_CONFIRME_PERFIL')


def _por_referencia_impressa(conteudo, perfis, escolha, cadastro=False):
    """Perfis LELLO com `referencia_lello`: a referência impressa identifica o condomínio (no cadastro,
    referência e nome impressos do condomínio)."""
    candidatos = []
    leitor = LeitorCadastroVero if cadastro else LeitorVeroXLSX
    for perfil in perfis.values():
        if perfil.get('familia') != 'lello_vero' or not perfil.get('referencia_lello'):
            continue
        if cadastro and not perfil.get('cadastro_lello'):
            continue
        try:
            leitor().ler(conteudo, contexto=ContextoLeitura(perfil['condominio_id'], perfil['administradora_id'],
                                                           leitor.formato_id, 'identificacao', perfil['id']))
        except ErroLeitura as erro:
            if erro.codigo in ('VERO_IDENTIDADE_DIVERGENTE', 'VERO_CADASTRO_IDENTIDADE_DIVERGENTE'):
                continue
            raise
        candidatos.append(perfil)
    if len(candidatos) > 1:
        raise ErroLeitura('IDENTIDADE_DOCUMENTAL_CONFLITANTE')
    if not candidatos:
        return None
    perfil = candidatos[0]
    if escolha not in (None, 'auto', perfil['id']):
        raise ErroLeitura('IDENTIDADE_DOCUMENTAL_CONFLITANTE')
    return (dict(perfil, identificacao_diagnostica='referencia_impressa_no_documento'), perfil['id'],
            leitor.formato_id)


def reconhecer_unidades_xlsx(conteudo, perfis, escolha=None):
    """Relatório de Unidades - Completo (XLSX) dos perfis LELLO habilitados: o condomínio impresso identifica o
    perfil. Sem perfil habilitado que o comprove, devolve None (outros reconhecedores continuam)."""
    if not eh_unidades_completo_xlsx(conteudo):
        return None
    candidatos = []
    for perfil in perfis.values():
        if perfil.get('familia') != 'lello_vero' or not perfil.get('cadastro_unidades_xlsx'):
            continue
        try:
            LeitorUnidadesCompletoXLSX().ler(conteudo, contexto=ContextoLeitura(
                perfil['condominio_id'], perfil['administradora_id'], LeitorUnidadesCompletoXLSX.formato_id,
                'identificacao', perfil['id']))
        except ErroLeitura as erro:
            if erro.codigo in ('UNIDADES_XLSX_IDENTIDADE_DIVERGENTE', 'UNIDADES_XLSX_CONTEXTO_DIVERGENTE'):
                continue
            raise
        candidatos.append(perfil)
    if not candidatos:
        return None
    if len(candidatos) > 1 or escolha not in (None, 'auto', candidatos[0]['id']):
        raise ErroLeitura('IDENTIDADE_DOCUMENTAL_CONFLITANTE')
    perfil = candidatos[0]
    return (dict(perfil, identificacao_diagnostica='condominio_impresso_no_cadastro'), perfil['id'],
            LeitorUnidadesCompletoXLSX.formato_id)


def reconhecer_vero(conteudo, perfis, *, cadastro=False, escolha=None):
    if escolha in (None, 'auto') or perfis.get(escolha, {}).get('referencia_lello'):
        encontrado = _por_referencia_impressa(conteudo, perfis, escolha, cadastro)
        if encontrado:
            return encontrado
    parser = LeitorCadastroVero() if cadastro else LeitorVeroXLSX()
    context = ContextoLeitura('condominio_vero_encanto','lello_2',parser.formato_id,'identificacao',PERFIL)
    parser.ler(conteudo,contexto=context)
    role = 'cadastro' if cadastro else 'inadimplencia'
    digest = sha256(conteudo).hexdigest()
    known = [p['id'] for p in perfis.values() if p.get('fontes_homologacao_sha256',{}).get(role) == digest]
    if len(known)>1 or known and known != [PERFIL] or escolha not in (None,'auto',PERFIL):
        raise ErroLeitura('IDENTIDADE_DOCUMENTAL_CONFLITANTE')
    if not known and escolha in (None,'auto'):
        raise IdentidadeVeroNaoComprovada()
    return dict(perfis[PERFIL],identificacao_diagnostica='fonte_homologada_por_hash' if known else
        'condominio_informado_pelo_usuario'), PERFIL, parser.formato_id
