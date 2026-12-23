"""Identidade ZANGARI: código e nome do condomínio impressos no relatório (PDF: em todas as páginas; XLSX: título e
linha "Condomínio:" únicos).

O mesmo relatório traz devedor, documento e contatos. O relatório de pendentes no campo de cadastro é
recusado (não é lido como cadastro). O único cadastro complementar aceito é a "Lista geral de Condôminos" do
perfil que a declara (``lista_condominos``): sem código impresso, a identidade é o nome impresso conferido pelo
perfil, e o arquivo só é aceito no papel de cadastro.
"""
from .lista_condominos_pdf import LeitorListaCondominos, identificar as identificar_lista
from .text_support import ContextoLeitura, ErroLeitura
from .zangari_pdf import FORMATO, LeitorZangariPendentes, eh_relatorio, identificar, protegido
from .zangari_xlsx import LeitorZangariPendentesXLSX, eh_relatorio_xlsx, identificar_xlsx

FAMILIA = 'zangari_pdf'


def _normal(texto):
    return ' '.join(texto.replace('–', '-').split()).casefold()


def eh_zangari(conteudo):
    return eh_relatorio(conteudo) or eh_relatorio_xlsx(conteudo)


def reconhecer_zangari(conteudo, perfis, *, cadastro=False, escolha=None):
    if cadastro:
        raise ErroLeitura('ZGR_RELATORIO_DE_PENDENTES_NAO_E_CADASTRO')
    xlsx = not conteudo.startswith(b'%PDF-')
    # Identidade apenas; o PDF protegido só é lido pelo perfil que declara a exceção.
    fechado = not xlsx and protegido(conteudo)
    codigo, nome = identificar_xlsx(conteudo) if xlsx else identificar(conteudo, permitir_protegido=fechado)
    candidatos = [p for p in perfis.values() if p.get('familia') == FAMILIA
                  and int(p['codigo_administrativo']) == int(codigo)
                  and _normal(nome) in {_normal(n) for n in p['nomes_impressos']}]
    if len(candidatos) != 1:
        raise ErroLeitura('CONDOMINIO_DESCONHECIDO_OU_AMBIGUO')
    perfil = candidatos[0]
    if escolha not in (None, 'auto', perfil['id']):
        raise ErroLeitura('IDENTIDADE_DOCUMENTAL_CONFLITANTE')
    if fechado and not perfil.get('zangari_pdf_protegido_sem_senha'):
        raise ErroLeitura('INADIMPLENCIA_PROTEGIDA_NAO_HABILITADA_PARA_O_PERFIL')
    leitor = (LeitorZangariPendentesXLSX(perfil.get('zangari_prefixos_unidade', ())) if xlsx else LeitorZangariPendentes(
        perfil.get('zangari_prefixos_unidade', ()), permitir_protegido=bool(perfil.get('zangari_pdf_protegido_sem_senha'))))
    leitor.ler(conteudo, contexto=ContextoLeitura(
        perfil['condominio_id'], perfil['administradora_id'], leitor.formato_id, 'identificacao', perfil['id']))
    return dict(perfil, identificacao_diagnostica='codigo_e_nome_impressos_no_documento'), codigo, leitor.formato_id


def reconhecer_lista_condominos(conteudo, perfis, *, cadastro=False, escolha=None):
    """Lista geral de Condôminos: só como cadastro e só para o perfil que declara o nome impresso."""
    if not cadastro:
        raise ErroLeitura('LCD_LISTA_DE_CONDOMINOS_NAO_E_INADIMPLENCIA')
    nome = identificar_lista(conteudo)
    candidatos = [p for p in perfis.values() if p.get('familia') == FAMILIA and p.get('lista_condominos')
                  and _normal(p['lista_condominos']['nome_impresso']) == _normal(nome)]
    if len(candidatos) != 1:
        raise ErroLeitura('CONDOMINIO_DESCONHECIDO_OU_AMBIGUO')
    perfil = candidatos[0]
    if escolha not in (None, 'auto', perfil['id']):
        raise ErroLeitura('IDENTIDADE_DOCUMENTAL_CONFLITANTE')
    leitor = leitor_lista(perfil)
    leitor.ler(conteudo, contexto=ContextoLeitura(
        perfil['condominio_id'], perfil['administradora_id'], leitor.formato_id, 'identificacao', perfil['id']))
    # Sem código impresso: o cruzamento confere só o perfil (código None).
    return dict(perfil, identificacao_diagnostica='nome_impresso_na_lista_de_condominos'), None, leitor.formato_id


def leitor_lista(perfil):
    config = perfil.get('lista_condominos')
    if not config:
        raise ErroLeitura('ZGR_RELATORIO_DE_PENDENTES_NAO_E_CADASTRO')
    return LeitorListaCondominos(config['nome_impresso'], config['bloco'])
