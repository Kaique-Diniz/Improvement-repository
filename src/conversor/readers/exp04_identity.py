"""Identidade documental EXP-04 separada da administradora e integração aprovadas."""
from hashlib import sha256
from conversor.domain.recognition import normalizar_assinatura
from .bbz_cadastro import codigo_origem
from .bbz_xlsx import LeitorBBZXLSX, LeitorBBZPDF
from .bbz_cadastro import FonteCadastroBBZ, LeitorCadastroBBZ
from .do_it_xlsx import CODIGO_TECNICO, LeitorDoItXLSX, identificar
from .do_it_cadastro import LeitorCadastroDoIt
from .text_support import ErroLeitura

PERFIS_EXP04=('on_brooklin','citzy_paulista','panorama_diadema_club','do_it_pinheiros','piscine_home_resort','on_melo_alves','vila_nova_leopoldina_i','jardins_do_brasil_reserva','mariana_tower','spazio_dell_acqua','living_magic','vn_millennium_faria_lima')


def codigos_documentados(perfil):
    """Códigos BBZ aceitos: o documentado ou, em fonte composta, os segmentos declarados."""
    compostas=perfil.get('fontes_compostas')
    if compostas:return tuple(s['codigo_origem'] for s in compostas['segmentos'])
    return (perfil['codigo_origem_documentado'],)


def validar_cadastro_bbz_protegido(conteudo,perfil):
    """Cadastro BBZ protegido só para perfil que declara a exceção: senha vazia e EXTRACT explícito.

    Mesmos limites do leitor (páginas, streams, caracteres); não remove a proteção, não grava
    cópia e não aceita senha informada. O código do documento precisa ser do próprio perfil.
    """
    if not perfil.get('cadastro_pdf_protegido_sem_senha'):
        raise ErroLeitura('CADASTRO_PROTEGIDO_NAO_HABILITADO_PARA_O_PERFIL')
    identidade=FonteCadastroBBZ(conteudo).identidade
    if codigo_origem(identidade['codigo']) not in codigos_documentados(perfil):
        raise ErroLeitura('CADASTRO_DE_OUTRO_CONDOMINIO')


def reconhecer_documental(conteudo,perfis,*,cadastro=False,escolha=None,identidade=None,doit=False,pdf=False):
    papel='cadastro'if cadastro else'inadimplencia'
    digest=sha256(conteudo).hexdigest()
    if doit:
        perfil=perfis['do_it_pinheiros']
        if cadastro:
            # Este cadastro nao contem identidade interna do condominio.
            if digest!=perfil['fontes_homologacao_sha256']['cadastro']:
                raise ErroLeitura('EXP04_CADASTRO_IDENTIDADE_NAO_COMPROVADA')
            formato=LeitorCadastroDoIt.formato_id
        else:
            identificar(conteudo)
            formato=LeitorDoItXLSX.formato_id
        codigo=CODIGO_TECNICO
    else:
        codigo,nome=identidade
        matches=[perfis[k]for k in PERFIS_EXP04 if k!='do_it_pinheiros'and
            normalizar_assinatura(nome)in{normalizar_assinatura(a)for a in perfis[k]['aliases']}]
        if not matches:return None
        if len(matches)!=1:raise ErroLeitura('EXP04_IDENTIDADE_AMBIGUA')
        perfil=matches[0]
        if codigo_origem(codigo) not in codigos_documentados(perfil):
            raise ErroLeitura('IDENTIDADE_DOCUMENTAL_CONFLITANTE')
        compostas=perfil.get('fontes_compostas')
        if compostas:
            # Cada segmento só é aceito com o nome documentado do seu próprio código.
            segmento=next(s for s in compostas['segmentos'] if s['codigo_origem']==codigo_origem(codigo))
            if normalizar_assinatura(nome)!=normalizar_assinatura(segmento['nome_documentado']):
                raise ErroLeitura('IDENTIDADE_DOCUMENTAL_CONFLITANTE')
        formato=LeitorCadastroBBZ.formato_id if cadastro else (
            LeitorBBZPDF.formato_id if pdf else LeitorBBZXLSX.formato_id)
    if escolha not in(None,'auto',perfil['id']):raise ErroLeitura('IDENTIDADE_DOCUMENTAL_CONFLITANTE')
    conhecidos=[p['id']for p in perfis.values()if p.get('fontes_homologacao_sha256',{}).get(papel)==digest]
    if conhecidos and conhecidos!=[perfil['id']]:raise ErroLeitura('IDENTIDADE_DOCUMENTAL_CONFLITANTE')
    return dict(perfil,identificacao_diagnostica='fonte_conhecida_por_hash'if conhecidos else'identidade_interna_validada',
        identidade_EXP04={'estado':'DOCUMENTAL_SEM_AUTORIZACAO_OPERACIONAL',
            'codigo_origem':codigo_origem(codigo)if perfil.get('fontes_compostas')else perfil['codigo_origem_documentado'],
            'politica_cobranca_aprovada':False,'vinculo_integracao_aprovado':False}),codigo,formato
