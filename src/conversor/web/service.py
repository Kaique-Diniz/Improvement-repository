"""Orquestração diagnóstica: leitores, núcleo 4.2 e XLSX; nunca autoriza operação.

Não usa repositórios de planos nem fabrica assinaturas/atestos. As decisões de
negócio confirmadas alimentam apenas as funções puras diagnósticas existentes.
"""
from collections import Counter
from contextlib import nullcontext
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import re
from typing import Literal

from openpyxl import load_workbook
from pydantic import Field

from conversor.adapters.document_probe import SondadorLocal
from conversor.adapters.xlsx_reader import cabecalho_normalizado
from conversor.adapters.cadastral_reference import confrontar_documentos_historicos
from conversor.adapters.scope_reference import delimitar_escopo_destino
from conversor.adapters.integration_identity_json import RepositorioIdentidadesIntegracaoJSON
from conversor.adapters.private_json import escrever_json
from conversor.application.cadastro import cruzar_cadastro, reavaliar_pendencias_cadastrais
from conversor.application.exp04_preparation import associar_doit
from conversor.application.conversion_validation import validar_conversao
from conversor.application.debt_descriptions import interpretar_lote_bbz, POLITICA_BBZ, POLITICAS_BBZ, competencia_cond_unica
from conversor.application.bbz_cadastro import cruzar_cadastro_bbz, reter_documentos_historicos_conflitantes, registrar_temporalidade_cadastro
from conversor.application.bbz_cadastro import reter_associacoes_persistentes
from conversor.application.document_links import resolver_vinculos, registrar_conflitos, retencoes_do_snapshot
from conversor.application.grouped_diagnostics import projetar_cotas
from conversor.application.reading import resultado_leitura
from conversor.application.passaredo_cadastro import associar as associar_passaredo
from conversor.application.cadastral_rows import associacao_cadastral_b
from conversor.domain.audit_identity import ReconciliacaoOcorrencias
from conversor.domain.base import Data, Modelo
from conversor.domain.billing_evaluation import CoberturaApontamentos, EntradaSimulacao
from conversor.domain.billing_rules import ClausulaCobranca, bytes_canonicos, hash_modelo
from conversor.domain.canonical import Contato, Endereco, Ocorrencia, Origem, Pessoa, RessalvaLeitura
from conversor.domain.documents import resolver_documento
from conversor.domain.identity import chave_unidade
from conversor.domain.template import Template
from conversor.export.contract import DividaExportacao, LinhaExportacao, materializar
from conversor.export.identifiers import POLITICA_ENDERECO_CONDOMINIO, preencher_endereco, selecionar_perfil, registrar_codigo_integracao
from conversor.export.xlsx import escrever_xlsx
from conversor.export.historical_comparison import classificar_historico
from conversor.adapters.pdf_texto import escopo_extracao
from conversor.readers.contracts import FonteProtegida
from conversor.readers.habita_point_coverage import conferir_apontamentos_habita
from conversor.readers.habita_closing import conferir_fechamento_habita
from conversor.readers.operational import GRAMATICAS, RegistroLeitores, validar_assinatura_para_leitura
from conversor.readers.bbz_xlsx import LeitorBBZXLSX, LeitorBBZPDF, identificar as identificar_bbz
from conversor.readers.bbz_cadastro import LeitorCadastroBBZ, identificar as identificar_cadastro_bbz, conferir_emissoes, codigo_origem as codigo_origem_bbz
from conversor.readers.relacao_condominos_pdf import (FORMATO as FORMATO_RELACAO_CONDOMINOS,
    LeitorRelacaoCondominos, reconhecer as reconhecer_relacao_condominos)
from conversor.readers.webminio_cadastro import (FORMATO as FORMATO_CADASTRO_WEBMINIO, LeitorCadastroWebminio,
    reconhecer as reconhecer_cadastro_webminio)
from conversor.readers.text_support import ContextoLeitura, ErroLeitura
from conversor.readers.passaredo_inadimplencia import COLUNAS_OBRIGATORIAS as COLUNAS_PASSAREDO
from conversor.readers.passaredo_cadastro import CAMPOS_OBRIGATORIOS as CAMPOS_PASSAREDO
from conversor.readers.passaredo_canonical import lancamentos_originais
from conversor.domain.forest_hill import rotulo_descricao as rotulo_forest_hill
from conversor.readers.auto_gestao_identity import reconhecer_tabular, ler_tabular, PERFIS_TABULARES
from conversor.readers.oma_xlsx import LeitorOMAXLSX, CABECALHO as CABECALHO_OMA
from conversor.readers.oma_cadastro import LeitorCadastroOMA, ALIAS as ALIAS_CADASTRO_OMA, esperado_do_perfil as esperado_oma_do_perfil
from conversor.readers.oma_xlsx import configuracao_subcondominio as configuracao_oma_subcondominio
from conversor.readers.oma_pdf import LeitorOMAPDF, eh_oma_pdf
from conversor.readers.oma_identity import reconhecer_oma_pdf
from conversor.readers.oma_identity import (reconhecer_oma, reconhecer_oma_subcondominio, perfil_por_nome_impresso,
                                           perfil_por_cadastro as perfil_oma_por_cadastro)
from conversor.application.oma_cadastro import associar as associar_oma
from conversor.application.oma_divisoes import adaptar_cadastro_divisoes
from conversor.readers.vero_xlsx import LeitorVeroXLSX, CABECALHO as CABECALHO_VERO
from conversor.readers.vero_cadastro import LeitorCadastroVero
from conversor.readers.vero_identity import reconhecer_vero, reconhecer_unidades_xlsx
from conversor.readers.unidades_completo_xlsx import LeitorUnidadesCompletoXLSX
from conversor.readers.relacao_condominos_xlsx import (FORMATO as FORMATO_RELACAO_CONDOMINOS_XLSX,
    LeitorRelacaoCondominosXLSX, reconhecer as reconhecer_relacao_condominos_xlsx)
from conversor.application.vero_cadastro import associar as associar_vero
from conversor.readers.itajuba_pdf import LeitorItajubaPDF, originais as originais_itajuba
from conversor.readers.itajuba_cadastro import LeitorCadastroItajuba, CABECALHO as CABECALHO_ITAJUBA
from conversor.readers.itajuba_identity import reconhecer_itajuba
from conversor.application.itajuba import associar as associar_itajuba, rotulo as rotulo_itajuba
from conversor.readers.beach_parque_xlsx import LeitorBeachParqueXLSX, originais as originais_beach
from conversor.readers.beach_parque_cadastro import LeitorCadastroBeachParque, identificar as identificar_cadastro_beach
from conversor.readers.beach_parque_identity import reconhecer_beach
from conversor.application.beach_parque_cadastro import associar as associar_beach, resolver_linha_cadastral, POLITICA_B1
from conversor.domain.beach_parque import rotulo_descricao as rotulo_beach
from conversor.rules.engine import avaliar_regras, resolver_candidatos
from conversor.readers.exp04_identity import PERFIS_EXP04, cadastro_do_mesmo_condominio, reconhecer_documental as reconhecer_exp04
from conversor.application.fontes_compostas import (cruzar_cadastros_bbz_compostos, cruzar_cadastros_compostos,
    segmentos_ausentes, unir_lotes)
from conversor.readers.do_it_xlsx import LeitorDoItXLSX
from conversor.readers.do_it_cadastro import LeitorCadastroDoIt, CABECALHO as CABECALHO_CADASTRO_DOIT
from conversor.readers.condominio21_pdf import LeitorCondominio21PDF, originais as originais_c21
from conversor.readers.condominio21_cadastro import LeitorCadastroCondominio21
from conversor.readers.condominio21_unidades import LeitorUnidadesProprietariosC21
from conversor.readers.condominio21_identity import reconhecer_condominio21, identificar_financeiro as identificar_c21, identificar_cadastro as identificar_cadastro_c21
from conversor.application.condominio21 import associar as associar_c21, associar_contatos as associar_contatos_c21
from conversor.readers.condofy_devedores_pdf import (LeitorCondofyDevedoresPDF, identificar as identificar_condofy,
    reconhecer_condofy)
from conversor.readers.proprietarios_unidade_xlsx import (LeitorProprietariosUnidade,
    identificar as identificar_proprietarios_unidade)
from conversor.application.condofy import associar as associar_condofy
from conversor.application.meta_cadastro import associar as associar_meta
from conversor.readers.meta_inadimplentes_pdf import (LeitorMetaInadimplentesPDF, identificar as identificar_meta,
    reconhecer_meta)
from conversor.readers.meta_pessoas_pdf import (LeitorMetaPessoasPDF, identificar as identificar_meta_pessoas,
    reconhecer_meta_cadastro)
from conversor.readers.condofy_sila_pessoas_pdf import (LeitorPessoasSilaCondofy, identificar as identificar_sila,
    reconhecer_sila)
from conversor.readers.basis_debitos_pdf import (LeitorBasisDebitosPDF, identificar as identificar_basis,
    reconhecer_basis)
from conversor.readers.ucondo_pdf import (LeitorUcondoInadimplentesPDF, identificar as identificar_ucondo,
    reconhecer_ucondo)
from conversor.readers.contatos_unidade_xlsx import (LeitorContatosUnidade, CadastroContatos,
    identificar as identificar_contatos_unidade)
from conversor.readers.superlogica_identity import reconhecer_superlogica, eh_superlogica, leitor as leitor_superlogica
from conversor.readers.superlogica_pdf import (eh_superlogica_pdf, leitor as leitor_superlogica_pdf,
    reconhecer as reconhecer_superlogica_pdf)
from conversor.readers.euro_inadimplencia_pdf import (eh_euro_inadimplencia,
    reconhecer as reconhecer_euro_inadimplencia)
from conversor.readers.nova_klabin_identity import reconhecer_nova_klabin, eh_nova_klabin
from conversor.readers.solaris_identity import reconhecer_solaris, eh_solaris, ler_solaris
from conversor.readers.brcondominio_identity import reconhecer_brcondominio, eh_brcondominio, leitor as leitor_brcondominio
from conversor.application.brcondominio import associar as associar_brcondominio
from conversor.readers.almah_pdf import reconhecer_almah, eh_almah, leitor as leitor_almah
from conversor.readers.almah_planilha_xlsx import eh_almah_planilha
from conversor.application.almah import associar as associar_almah
from conversor.application.cipa_cadastro import associar as associar_cipa
from conversor.application.bcf_cadastro import associar as associar_bcf
from conversor.readers.bcf_identity import leitor as leitor_bcf, papel_bcf, reconhecer as reconhecer_bcf
from conversor.application.uniondata_cadastro import associar as associar_union
from conversor.readers.uniondata_identity import leitor as leitor_union, reconhecer as reconhecer_union
from conversor.readers.uniondata_pdf import papel_union
from conversor.readers.cipa_pdf import (leitor as leitor_cipa, papel_cipa, reconhecer as reconhecer_cipa)
from conversor.readers.zangari_identity import leitor_lista, reconhecer_lista_condominos, reconhecer_zangari, eh_zangari
from conversor.readers.lista_condominos_pdf import FORMATO as FORMATO_LISTA_CONDOMINOS, eh_lista_condominos
from conversor.readers.zangari_pdf import LeitorZangariPendentes
from conversor.readers.zangari_xlsx import LeitorZangariPendentesXLSX
from conversor.readers.nova_klabin_cadastro import LeitorCadastroNovaKlabin
from conversor.application.nova_klabin import associar as associar_nova_klabin
from conversor.readers.oma_xlsx import originais as originais_oma

PERFIS_PATH = Path(__file__).with_name('perfis.json')
PERFIS_SAIDA_PATH = Path(__file__).with_name('perfis_saida.json')
IDENTIDADES_PATH = Path(__file__).with_name('identidades_integracao.json')
PERFIS = {p['id']: p for p in json.loads(PERFIS_PATH.read_text(encoding='utf-8'))}
LIMIT = 32 * 1024 * 1024


class PedidoDiagnostico(Modelo):
    data_ref: Data
    modo: Literal['A', 'B']
    condominio: Literal['auto', 'tree', 'plaza', 'nova_york', 'innova_blue', 'nova_reboucas', 'edificio_win', 'abrolhos', 'passaredo', 'forest_hill', 'parque_santa_monica', 'vero_encanto', 'itajuba', 'terraco_beach_parque', 'on_brooklin', 'citzy_paulista', 'panorama_diadema_club', 'do_it_pinheiros', 'piscine_home_resort', 'wish_passeio_castanheiras', 'solar_das_dunas', 'nattur_nova_klabin', 'on_melo_alves', 'eliza_miranda_pernambuco', 'parque_dos_rios_i', 'vila_nova_leopoldina_i', 'jardins_do_brasil_amazonia', 'george_v_residence_itaim', 'ibirapuera_park_studios', 'jardins_do_brasil_reserva', 'juliana_iii_2_etapa', 'mariana_tower', 'spazio_dell_acqua', 'edificio_bahia', 'residencial_pablo_picasso', 'living_magic', 'residencial_mediterraneo', 'reserva_marajoara_park', 'soho_residence', 'via_alto_mapendi_2', 'vila_borghese', 'vn_millennium_faria_lima', 'residencial_boghos_ii', 'edificio_meridien', 'estacao_084', 'linea_tatuape_studio_torre_3', 'sintonia_perdizes', 'sublime_vila_prudente', 'teg_corazza', 'maxhaus_mobi', 'the_house_golf_sao_francisco', 'alphaville_campo_grande_4', 'doutor_boghos_boghossian_fase_i', 'residencial_buena_vista', 'arbos_butanta', 'tucuna', 'maxhaus_vila_leopoldina_i', 'sao_judas_iii', 'sppace_jardim_botanica', 'scorpius_antares', 'prime_office_park_granja_viana', 'the_winner', 'fatto_novo_avelino', 'ilhas_polinesias', 'uplife_conceicao', 'vibra_lapa', 'cennario', 'mozaik_vila_sonia', 'host_paraiso', 'mandarim', 'veredas_do_carmo', 'viva_cor', 'bellagio_residencial_clube', 'manaca', 'new_worker_tower', 'villagio_ecovida', 'in_berrini', 'residencial_flamboyant', 'solon', 'vibra_estacao_campo_belo', 'parque_das_acacias', 'parque_das_tulipas', 'swiss_park_sao_carlos', 'mirante_araucaria', 'elegance_residence', 'hm_smart_sao_carlos_i', 'lisboa_residence', 'parque_dos_jacarandas', 'gibran', 'hannover', 'nebraska', 'pitangueiras', 'itaquera', 'square_residence', 'residencial_independencia', 'london_park', 'residencial_solar_dos_mares', 'imigrantes', 'residencial_osorio_franco', 'solar_dos_duques', 'horizons_alto_da_lapa', 'shopping_maria_paula', 'vista_parque_villa_lobos', 'vivaz_lapa', 'maxhaus_mooca', 'praca_pompeia', 'diamond_office_tower', 'reserva_mata_atlantica', 'park_hills', 'openhouse_loft_panamby', 'mata_atlantica_osasco_center_sul', 'square_ii', 'vivaz_estacao_vila_prudente_2', 'design_lifestyle', 'ouro_branco', 'village_du_carmo', 'queimados_top_center_i', 'splendore_valqueire_ii', 'tricolor', 'lotes_recanto_do_sabia', 'eco_residence_jardim_gibertoni', 'parque_monte_olimpo', 'residencial_nova_estancia', 'residencial_vila_plenna', 'parque_sun_valley', 'colors_alto_da_lapa_ii_liverpool', 'business_and_residence_inovarte', 'monte_das_araucarias', 'nossa_senhora_de_nazare', 'hm_smart_sao_carlos_ii', 'monte_dos_pinheiros', 'parque_dos_pinheiros', 'residencial_villeneuve', 'residencial_laranjeiras', 'clube_vivavita', 'edificio_bougainville', 'liv_parque_dos_poderes', 'edificio_machado_de_assis', 'edificio_acqua_verano', 'village_itanema', 'richmond_condominio_resort', 'ibirapuera_park_residencial', 'condominio_oficina', 'dallas', 'edificio_family_santana', 'condominio_edificio_rg_oscar', 'residencial_spazio_clube', 'smart_vila_madalena', 'start_jardim_sul', 'alto_do_morumbi'] = 'auto'


def normalizar(s):
    from conversor.domain.recognition import normalizar_assinatura
    return re.sub(r'[^a-z0-9]', '', normalizar_assinatura(s))


def _perfil_bbz(codigo,nome,repositorio_identidades=None):
    repo=repositorio_identidades or RepositorioIdentidadesIntegracaoJSON(IDENTIDADES_PATH)
    catalogo,digest=repo.carregar()
    candidatos=catalogo.candidatos(nome,codigo_origem_bbz(codigo))
    if len(candidatos)!=1:
        raise ErroLeitura('CONDOMINIO_DESCONHECIDO_OU_AMBIGUO')
    identidade=candidatos[0]
    matches = [p for p in PERFIS.values() if p['familia']=='bbz' and
               (p['administradora_id'],p['condominio_id'])==(identidade.administradora_id,identidade.condominio_id)]
    if len(matches)!=1:
        raise ErroLeitura('CONDOMINIO_IDENTIFICADO_LEITOR_NAO_HABILITADO')
    if matches[0].get('codigo_easycollector')!=identidade.codigo_easycollector:
        raise ErroLeitura('CODIGO_DESTINO_DIVERGENTE_DO_PERFIL')
    perfil=dict(matches[0],identidade_integracao={
        **identidade.model_dump(mode='json'),'codigo_origem_observado':codigo,
        'catalogo_versao':catalogo.versao,'catalogo_sha256':digest,
        'origem_codigo_easycollector':catalogo.origem_codigos_destino})
    return perfil


def _eh_contatos_unidade(conteudo):
    try:
        identificar_contatos_unidade(conteudo)
    except ErroLeitura:
        return False
    return True


def _eh_condofy(conteudo):
    try:
        identificar_condofy(conteudo)
    except ErroLeitura:
        return False
    return True


def _eh_sila(conteudo):
    try:
        identificar_sila(conteudo)
    except ErroLeitura:
        return False
    return True


def _eh_proprietarios_unidade(conteudo):
    try:
        identificar_proprietarios_unidade(conteudo)
    except ErroLeitura:
        return False
    return True


def _eh_basis(conteudo):
    try:
        identificar_basis(conteudo)
    except ErroLeitura:
        return False
    return True


def _eh_meta(conteudo, cadastro):
    try:
        (identificar_meta_pessoas if cadastro else identificar_meta)(conteudo)
    except ErroLeitura:
        return False
    return True


def _eh_ucondo(conteudo):
    try:
        identificar_ucondo(conteudo)
    except ErroLeitura:
        return False
    return True


def _eh_condominio21(conteudo, cadastro):
    """Cabeçalho e rodapé do Condomínio21 na primeira página; qualquer falha = outro formato."""
    try:
        (identificar_cadastro_c21 if cadastro else identificar_c21)(conteudo)
    except ErroLeitura:
        return False
    return True


def reconhecer(conteudo, *, cadastro=False, repositorio_identidades=None, perfil_informado=None):
    if cadastro and conteudo.startswith(b'PK') and _eh_contatos_unidade(conteudo):
        # Sem condomínio impresso: só para o perfil já comprovado pelo financeiro que declara o formato.
        perfil = PERFIS.get(perfil_informado or '')
        if not perfil or not perfil.get('cadastro_contatos_unidade_xlsx'):
            raise ErroLeitura('CONTATOS_SEM_CONDOMINIO_IMPRESSO_EXIGEM_PERFIL_COMPROVADO')
        return (dict(perfil, identificacao_diagnostica='perfil_comprovado_pelo_financeiro_do_envio'),
                perfil['id'], LeitorContatosUnidade.formato_id)
    if cadastro and conteudo.startswith(b'PK') and _eh_proprietarios_unidade(conteudo):
        # Sem condomínio impresso: só para o perfil já comprovado pelo financeiro que declara o formato.
        perfil = PERFIS.get(perfil_informado or '')
        if not perfil or not perfil.get('cadastro_proprietarios_unidade_xlsx'):
            raise ErroLeitura('CONTATOS_SEM_CONDOMINIO_IMPRESSO_EXIGEM_PERFIL_COMPROVADO')
        return (dict(perfil, identificacao_diagnostica='perfil_comprovado_pelo_financeiro_do_envio'),
                perfil['id'], LeitorProprietariosUnidade.formato_id)
    if cadastro and conteudo.startswith(b'PK') and (
            encontrado := reconhecer_unidades_xlsx(conteudo, PERFIS, escolha=perfil_informado)):
        return encontrado
    if cadastro and conteudo.startswith(b'PK') and (
            encontrado := reconhecer_relacao_condominos_xlsx(conteudo, PERFIS, escolha=perfil_informado)):
        return encontrado
    if not cadastro and conteudo.startswith(b'PK') and eh_almah_planilha(conteudo):
        return reconhecer_almah(conteudo, PERFIS, cadastro=False, escolha=perfil_informado)
    if conteudo.startswith(b'PK') and eh_solaris(conteudo):
        return reconhecer_solaris(conteudo, PERFIS, cadastro=cadastro, escolha=perfil_informado)
    if conteudo.startswith(b'PK') and (perfil_informado in (None, 'auto', 'nattur_nova_klabin')
                                       and eh_nova_klabin(conteudo, cadastro=cadastro)):
        return reconhecer_nova_klabin(conteudo, PERFIS, cadastro=cadastro, escolha=perfil_informado)
    if conteudo.startswith(b'PK') and eh_superlogica(conteudo):
        return reconhecer_superlogica(conteudo, PERFIS, cadastro=cadastro, escolha=perfil_informado)
    if conteudo.startswith(b'%PDF-') and eh_superlogica_pdf(conteudo):
        return reconhecer_superlogica_pdf(conteudo, PERFIS, cadastro=cadastro, escolha=perfil_informado)
    if conteudo.startswith(b'%PDF-') and eh_euro_inadimplencia(conteudo):
        return reconhecer_euro_inadimplencia(conteudo, PERFIS, cadastro=cadastro, escolha=perfil_informado)
    if papel_cipa(conteudo):
        return reconhecer_cipa(conteudo, PERFIS, cadastro=cadastro, escolha=perfil_informado)
    if papel := papel_bcf(conteudo):
        return reconhecer_bcf(conteudo, PERFIS, cadastro=cadastro, escolha=perfil_informado, papel=papel)
    if papel := papel_union(conteudo):
        return reconhecer_union(conteudo, PERFIS, cadastro=cadastro, escolha=perfil_informado, papel=papel)
    if conteudo.startswith(b'%PDF-') and eh_oma_pdf(conteudo):
        return reconhecer_oma_pdf(conteudo, PERFIS, cadastro=cadastro, escolha=perfil_informado)
    if conteudo.startswith(b'%PDF-') and eh_lista_condominos(conteudo):
        return reconhecer_lista_condominos(conteudo, PERFIS, cadastro=cadastro, escolha=perfil_informado)
    if (conteudo.startswith(b'%PDF-') or conteudo.startswith(b'PK')) and eh_zangari(conteudo):
        return reconhecer_zangari(conteudo, PERFIS, cadastro=cadastro, escolha=perfil_informado)
    if conteudo.startswith(b'%PDF-') and eh_brcondominio(conteudo):
        return reconhecer_brcondominio(conteudo, PERFIS, cadastro=cadastro, escolha=perfil_informado)
    if conteudo.startswith(b'%PDF-') and eh_almah(conteudo):
        return reconhecer_almah(conteudo, PERFIS, cadastro=cadastro, escolha=perfil_informado)
    if conteudo.startswith(b'%PDF-') and cadastro and _eh_sila(conteudo):
        return reconhecer_sila(conteudo, PERFIS, escolha=perfil_informado)
    if conteudo.startswith(b'%PDF-') and not cadastro and _eh_condofy(conteudo):
        return reconhecer_condofy(conteudo, PERFIS, cadastro=cadastro, escolha=perfil_informado)
    if conteudo.startswith(b'%PDF-') and not cadastro and _eh_basis(conteudo):
        return reconhecer_basis(conteudo, PERFIS, cadastro=cadastro, escolha=perfil_informado)
    if conteudo.startswith(b'%PDF-') and not cadastro and _eh_ucondo(conteudo):
        return reconhecer_ucondo(conteudo, PERFIS, cadastro=cadastro, escolha=perfil_informado)
    if conteudo.startswith(b'%PDF-') and _eh_meta(conteudo, cadastro):
        return (reconhecer_meta_cadastro(conteudo, PERFIS, escolha=perfil_informado) if cadastro
                else reconhecer_meta(conteudo, PERFIS, escolha=perfil_informado))
    if conteudo.startswith(b'%PDF-') and _eh_condominio21(conteudo, cadastro):
        return reconhecer_condominio21(conteudo, PERFIS, cadastro=cadastro, escolha=perfil_informado)
    if cadastro and conteudo.startswith(b'%PDF-'):
        # A família própria valida também a geometria particular do cabeçalho.
        if perfil_informado == 'terraco_beach_parque' or sha256(conteudo).hexdigest() == PERFIS['terraco_beach_parque']['fontes_homologacao_sha256']['cadastro']:
            identificacao = identificar_cadastro_beach(conteudo)
            return reconhecer_beach(conteudo, PERFIS, cadastro=True, escolha=perfil_informado, identidade_pdf=identificacao)
        try:
            identificacao=identificar_cadastro_bbz(conteudo,tuple(v for p in PERFIS.values()
                for v in p.get('cadastro_bbz_variante_sem_cnpj_aceita',())))
        except ErroLeitura as erro:
            if erro.codigo!='FORMATO_DESCONHECIDO':raise
            # Lista de unidades impressa do portal Webmínio: somente perfis habilitados.
            try:
                portal=reconhecer_cadastro_webminio(conteudo,PERFIS,escolha=perfil_informado)
            except ErroLeitura as erro_portal:
                if erro_portal.codigo!='FORMATO_DESCONHECIDO':raise
            else:
                if portal:return portal
            # Relação de Condôminos Simplificada (código e nome impressos): perfis habilitados.
            try:
                relacao=reconhecer_relacao_condominos(conteudo,PERFIS,escolha=perfil_informado)
            except ErroLeitura as erro_relacao:
                if erro_relacao.codigo!='FORMATO_DESCONHECIDO':raise
            else:
                if relacao:return relacao
        else:
            exp04=reconhecer_exp04(conteudo,PERFIS,cadastro=True,escolha=perfil_informado,
                identidade=(identificacao['codigo'],identificacao['nome']))
            if exp04:return exp04
            subcondominio_oma = perfil_oma_por_cadastro(identificacao, PERFIS)
            if subcondominio_oma:
                return reconhecer_oma_subcondominio(conteudo, subcondominio_oma, cadastro=True,
                                                    escolha=perfil_informado, identidade_pdf=identificacao)
            if (identificacao['nome'] == ALIAS_CADASTRO_OMA or perfil_informado == 'parque_santa_monica' or
                    sha256(conteudo).hexdigest() == PERFIS['parque_santa_monica']['fontes_homologacao_sha256']['cadastro']):
                return reconhecer_oma(conteudo, PERFIS, cadastro=True, escolha=perfil_informado, identidade_pdf=identificacao)
            codigo=identificacao['codigo']
            perfil=_perfil_bbz(codigo,identificacao['nome'],repositorio_identidades)
            return perfil,codigo,LeitorCadastroBBZ.formato_id
    sonda = SondadorLocal().sondar(conteudo, arquivo_id='upload')
    if not cadastro and sonda.tipo=='pdf_texto' and sonda.completo and not sonda.bloqueios:
        try:
            # Identidade apenas; o leitor do perfil exige o fechamento do condomínio, salvo exceção declarada.
            codigo,nome=identificar_bbz(conteudo,permitir_sem_fechamento=True)
        except ErroLeitura as erro:
            if erro.codigo!='FORMATO_DESCONHECIDO':raise
        else:
            perfil_exp=reconhecer_exp04(conteudo,PERFIS,escolha=perfil_informado,
                identidade=(codigo,nome),pdf=True)
            if perfil_exp:
                if perfil_exp[0]['id'] not in ('on_brooklin','citzy_paulista','panorama_diadema_club','teg_corazza','alphaville_campo_grande_4','fatto_novo_avelino','uplife_conceicao','bellagio_residencial_clube','vista_parque_villa_lobos','clube_vivavita','start_jardim_sul'):
                    raise ErroLeitura('BBZ_PDF_FINANCEIRO_NAO_HOMOLOGADO')
                return perfil_exp
            perfil=_perfil_bbz(codigo,nome,repositorio_identidades)
            return perfil,codigo,LeitorBBZPDF.formato_id
    if not cadastro and sonda.tipo=='pdf_texto' and tuple(sonda.bloqueios)==('DOCUMENTO_PROTEGIDO',):
        # Relatório financeiro BBZ protegido: só o perfil EXP04 que declara a exceção (senha vazia e EXTRACT).
        try:
            # Identidade apenas; o leitor do perfil exige o fechamento, salvo exceção declarada.
            codigo,nome=identificar_bbz(conteudo,permitir_protegido=True,permitir_sem_fechamento=True)
        except ErroLeitura as erro:
            if erro.codigo not in ('FORMATO_DESCONHECIDO','BBZ_PDF_EXTRACAO_NAO_AUTORIZADA'):raise
        else:
            perfil_exp=reconhecer_exp04(conteudo,PERFIS,escolha=perfil_informado,
                identidade=(codigo,nome),pdf=True)
            if not perfil_exp or not perfil_exp[0].get('inadimplencia_pdf_protegido_sem_senha'):
                raise ErroLeitura('INADIMPLENCIA_PROTEGIDA_NAO_HABILITADA_PARA_O_PERFIL')
            return perfil_exp
    perfil_divisoes = PERFIS.get(perfil_informado) if cadastro and perfil_informado else None
    if (perfil_divisoes and perfil_divisoes.get('familia') == 'oma' and perfil_divisoes.get('cadastro_divisoes')
            and sonda.tipo == 'xlsx' and any(tuple(linha.split('\t')) == CABECALHO_CADASTRO_DOIT
                                             for f in sonda.fragmentos for linha in f.texto.splitlines())):
        # Relatório de unidades sem condomínio impresso: aceito só com a inadimplência do perfil; a estrutura
        # (divisões do mapa e unidades devedoras) é conferida no cruzamento.
        LeitorCadastroDoIt().ler(conteudo, contexto=ContextoLeitura(perfil_divisoes['condominio_id'],
            perfil_divisoes['administradora_id'], LeitorCadastroDoIt.formato_id, 'identificacao', perfil_divisoes['id']))
        return (dict(perfil_divisoes, identificacao_diagnostica='estrutura_do_cadastro_conferida_com_a_inadimplencia'),
                perfil_divisoes['id'], LeitorCadastroDoIt.formato_id)
    if sonda.tipo=='xlsx' and (perfil_informado=='do_it_pinheiros' or any(
            ('Condomínio: DO IT PINHEIROS' in f.texto if not cadastro else any(
                tuple(linha.split('\t'))==CABECALHO_CADASTRO_DOIT for linha in f.texto.splitlines()))
            for f in sonda.fragmentos)):
        return reconhecer_exp04(conteudo,PERFIS,cadastro=cadastro,escolha=perfil_informado,doit=True)
    if ((cadastro and sonda.tipo == 'pdf_texto' and any('Dados do condomínio' in f.texto for f in sonda.fragmentos[:1]))
            or (not cadastro and sonda.tipo == 'xlsx' and (perfil_informado == 'vero_encanto' or any(
                tuple(c.strip() for c in linha.split('\t')) == CABECALHO_VERO
                for f in sonda.fragmentos for linha in f.texto.splitlines())))):
        return reconhecer_vero(conteudo, PERFIS, cadastro=cadastro, escolha=perfil_informado)
    if ((not cadastro and sonda.tipo == 'pdf_texto' and (perfil_informado == 'itajuba' or any(
            'Lista de Ctas a Receber' in f.texto for f in sonda.fragmentos[:1])))
            or (cadastro and sonda.tipo == 'xlsx' and (perfil_informado == 'itajuba' or any(
                tuple(c.strip() for c in linha.split('\t')) == CABECALHO_ITAJUBA
                for f in sonda.fragmentos for linha in f.texto.splitlines())))):
        return reconhecer_itajuba(conteudo, PERFIS, cadastro=cadastro, escolha=perfil_informado)
    if sonda.tipo == 'xlsx' and sonda.completo and not sonda.bloqueios and sonda.fragmentos:
        primeira = sonda.fragmentos[0].texto.splitlines()
        campos = {cabecalho_normalizado(c) for c in primeira[0].split('\t')} if primeira else set()
        if cadastro and 'CPF' in campos:
            campos.add('CPF_CNPJ')
        if set(CAMPOS_PASSAREDO if cadastro else COLUNAS_PASSAREDO) <= campos:
            return reconhecer_tabular(conteudo, PERFIS, cadastro=cadastro, escolha=perfil_informado)
    if sonda.tipo == 'xlsx' and not cadastro:
        estrutura_oma = any(tuple(c.strip() for c in linha.split('\t')) == CABECALHO_OMA
            for f in sonda.fragmentos for linha in f.texto.splitlines())
        if estrutura_oma or perfil_informado == 'parque_santa_monica':
            subcondominio_oma, nome_oma = perfil_por_nome_impresso(conteudo, PERFIS)
            if subcondominio_oma:
                return reconhecer_oma_subcondominio(conteudo, subcondominio_oma, escolha=perfil_informado)
            if nome_oma != 'PARQUE SANTA MONICA' and perfil_informado != 'parque_santa_monica':
                # Mesmo layout de outro condomínio/subcondomínio: precisa de perfil próprio (régua, endereço, códigos).
                raise ErroLeitura('OMA_CONDOMINIO_NAO_CONFIGURADO')
            return reconhecer_oma(conteudo, PERFIS, escolha=perfil_informado)
        codigo,nome = identificar_bbz(conteudo)
        exp04=reconhecer_exp04(conteudo,PERFIS,escolha=perfil_informado,identidade=(codigo,nome))
        if exp04:return exp04
        if codigo == '3075' or normalizar(nome) == normalizar('TERRAÇO BEACH PARQUE') or perfil_informado == 'terraco_beach_parque':
            return reconhecer_beach(conteudo, PERFIS, escolha=perfil_informado)
        perfil=_perfil_bbz(codigo,nome,repositorio_identidades)
        return perfil,codigo,LeitorBBZXLSX.formato_id
    if sonda.tipo != 'pdf_texto' or sonda.bloqueios or not sonda.completo:
        raise ErroLeitura('PDF_NAO_EXTRAIVEL_COM_SEGURANCA')
    texto = '\n'.join(p.texto for p in sonda.fragmentos)
    candidatos = []
    for id_ in GRAMATICAS:
        if ('cadastro' in id_) != cadastro:
            continue
        try:
            validar_assinatura_para_leitura(conteudo, id_)
            candidatos.append(id_)
        except ErroLeitura as e:
            if e.codigo == 'FORMATO_AMBIGUO':
                raise
    if len(candidatos) != 1:
        raise ErroLeitura('FORMATO_AMBIGUO' if candidatos else 'FORMATO_DESCONHECIDO')
    leitor = candidatos[0]
    familia = 'habita' if leitor.startswith('habita') else 'fl'
    pattern = (r'Condom[ií]nio:\s*(\d+)\s*-\s*([^\n]+)' if familia == 'habita' else
               rf'W{"045A" if cadastro else "002A"}\s+([^\n]*?)\s*\((\d+)\)')
    headers = list(re.finditer(pattern, texto, re.I))
    identidades = set()
    for m in headers:
        codigo, nome = (m[1], m[2]) if familia == 'habita' else (m[2], m[1])
        # Identificação fiscal do condomínio pode compartilhar a linha do título.
        # Não integra o nome nem o documento do titular da unidade.
        nome = re.split(r'\s+(?:CNPJ|CPF)\s*:', nome, maxsplit=1, flags=re.I)[0]
        limpo = normalizar(nome)
        for prefixo in ('condominioedificio', 'condominiodoedificio', 'condominio', 'edificio'):
            if limpo.startswith(prefixo):
                limpo = limpo[len(prefixo):]
                break
        matches = [p['id'] for p in PERFIS.values() if p['familia'] == familia
                   and limpo in {normalizar(a) for a in p['aliases']}]
        if len(matches) != 1:
            raise ErroLeitura('CONDOMINIO_DESCONHECIDO_OU_AMBIGUO')
        identidades.add((matches[0], codigo))
    if len(identidades) != 1:
        raise ErroLeitura('CONDOMINIO_DIVERGENTE_OU_AMBIGUO')
    perfil, codigo = identidades.pop()
    return PERFIS[perfil], codigo, leitor


MAX_LOTE = 40


def classificar_lote(arquivos, *, condominio='auto'):
    """Classifica pelo conteúdo cada arquivo de um envio em lote (ex.: um relatório por torre).

    Nome do arquivo não comprova nada: papel (inadimplência/cadastro), condomínio e código
    vêm do documento. Todos devem pertencer ao mesmo perfil com fonte composta; o mesmo
    papel e código repetidos bloqueiam. Devolve os itens na ordem recebida e a lista de
    segmentos declarados no perfil com o que foi recebido para cada um.
    """
    if not arquivos or len(arquivos) > MAX_LOTE:
        raise ErroLeitura('LOTE_VAZIO_OU_EXCEDE_LIMITE')
    escolha = None if condominio in (None, 'auto') else condominio
    itens = []
    for indice, conteudo in enumerate(arquivos):
        item = {'indice': indice}
        for cadastro in (False, True):
            try:
                perfil, codigo, leitor = reconhecer(conteudo, cadastro=cadastro, perfil_informado=escolha)
            except ErroLeitura:
                # O motivo interno de cada leitor não é exposto: o arquivo apenas não foi reconhecido.
                continue
            item.update(papel='cadastro' if cadastro else 'inadimplencia', perfil=perfil['id'],
                        codigo_origem=codigo_origem_bbz(codigo), leitor=leitor)
            break
        else:
            item['erro'] = 'LOTE_ARQUIVO_NAO_RECONHECIDO'
        itens.append(item)
    perfis = {i['perfil'] for i in itens if 'perfil' in i}
    if len(perfis) > 1:
        raise ErroLeitura('LOTE_COM_MAIS_DE_UM_CONDOMINIO')
    perfil = PERFIS[perfis.pop()] if perfis else None
    segmentos = []
    if perfil is not None:
        if not perfil.get('fontes_compostas'):
            raise ErroLeitura('FONTES_ADICIONAIS_NAO_HABILITADAS_PARA_O_PERFIL')
        por_unidade = perfil['fontes_compostas'].get('modo') == 'um_arquivo_por_unidade'
        declarados = ({i['codigo_origem']: {'rotulo': i['codigo_origem']} for i in sorted(
            (i for i in itens if 'perfil' in i), key=lambda i: i['codigo_origem'])} if por_unidade
            else {s['codigo_origem']: s for s in perfil['fontes_compostas']['segmentos']})
        vistos = set()
        for i in itens:
            if 'perfil' not in i:
                continue
            chave = (i['papel'], i['codigo_origem'])
            if i['codigo_origem'] not in declarados:
                i['erro'] = 'FONTE_COMPOSTA_DE_OUTRO_CONDOMINIO'
                continue
            i['rotulo'] = declarados[i['codigo_origem']]['rotulo']
            if chave in vistos or (por_unidade and i['papel'] != 'inadimplencia'):
                i['erro'] = 'FONTE_COMPOSTA_DUPLICADA'
            vistos.add(chave)
        segmentos = [{'codigo_origem': c, 'rotulo': s['rotulo'], 'bloco': s.get('bloco'),
                      'inadimplencia': ('inadimplencia', c) in vistos, 'cadastro': ('cadastro', c) in vistos}
                     for c, s in declarados.items()]
    return {'perfil': perfil['id'] if perfil else None, 'nome': perfil['nome'] if perfil else None,
            'modo': (perfil['fontes_compostas'].get('modo', 'segmentos_declarados') if perfil else None),
            'itens': itens, 'segmentos': segmentos, 'valido': perfil is not None and not any('erro' in i for i in itens)
            and any(s['inadimplencia'] for s in segmentos)}


def separar_lote(arquivos, *, condominio='auto'):
    """(relatórios de inadimplência, cadastros) de um lote já validado, na ordem do perfil."""
    classificacao = classificar_lote(arquivos, condominio=condominio)
    erro = next((i['erro'] for i in classificacao['itens'] if 'erro' in i), None)
    if erro:
        raise ErroLeitura(erro)
    if not classificacao['valido']:
        raise ErroLeitura('LOTE_SEM_RELATORIO_DE_INADIMPLENCIA')
    ordem = [s['codigo_origem'] for s in classificacao['segmentos']]
    por_papel = {'inadimplencia': [], 'cadastro': []}
    for i in sorted(classificacao['itens'], key=lambda i: (ordem.index(i['codigo_origem']), i['indice'])):
        por_papel[i['papel']].append(arquivos[i['indice']])
    return classificacao, tuple(por_papel['inadimplencia']), tuple(por_papel['cadastro'])


def ler_contexto(perfil, codigo, leitor, arquivo_id):
    return ContextoLeitura(perfil['condominio_id'], perfil['administradora_id'], leitor,
                           arquivo_id, codigo, leitor_versao=leitor + '@1')


def ler(conteudo, perfil, codigo, leitor, papel, arquivo_id=None):
    fonte = FonteProtegida(arquivo_id=arquivo_id or papel, sha256=sha256(conteudo).hexdigest())
    ctx = ler_contexto(perfil, codigo, leitor, arquivo_id or papel)
    if leitor == FORMATO_CADASTRO_WEBMINIO:
        # Complemento cadastral opcional; nunca lê financeiro e só para perfis habilitados.
        if papel != 'cadastro' or perfil.get('cadastro_portal_webminio') is not True or perfil['familia'] not in ('bbz', 'bbz_exp04'):
            raise ErroLeitura('WEBMINIO_CADASTRO_NAO_HABILITADO_PARA_O_PERFIL')
        return LeitorCadastroWebminio().ler(conteudo, contexto=ctx), ctx
    if leitor in (FORMATO_RELACAO_CONDOMINOS, FORMATO_RELACAO_CONDOMINOS_XLSX):
        # Complemento cadastral sem documento; nunca lê financeiro e só para perfis habilitados.
        if (papel != 'cadastro' or perfil.get('cadastro_relacao_condominos') is not True
                or perfil['familia'] not in ('bbz', 'bbz_exp04')):
            raise ErroLeitura('RELACAO_CONDOMINOS_NAO_HABILITADA_PARA_O_PERFIL')
        parser = LeitorRelacaoCondominos() if leitor == FORMATO_RELACAO_CONDOMINOS else LeitorRelacaoCondominosXLSX()
        return parser.ler(conteudo, contexto=ctx), ctx
    if perfil.get('etapa')=='EXP04':
        if perfil['familia']=='do_it_exp04':
            parser=LeitorCadastroDoIt()if papel=='cadastro'else LeitorDoItXLSX()
        else:
            parser=LeitorCadastroBBZ(perfil.get('cadastro_bbz_blocos_fora_do_resumo',()),
                variantes_sem_cnpj_aceitas=perfil.get('cadastro_bbz_variante_sem_cnpj_aceita',()),
                contagem_divergente_aceita=
                perfil.get('cadastro_bbz_contagem_divergente_aceita',()))if papel=='cadastro' else (
                LeitorBBZPDF(perfil.get('inadimplencia_pdf_protegido_sem_senha'),
                             perfil.get('inadimplencia_bbz_sem_fechamento_condominio')) if leitor==LeitorBBZPDF.formato_id
                else LeitorBBZXLSX())
        aceitos=(parser.formato_id,)
        if leitor not in aceitos:raise ErroLeitura('EXP04_LEITOR_DE_OUTRO_PAPEL')
        return parser.ler(conteudo,contexto=ctx),ctx
    if perfil['familia'] == 'lello_vero':
        parser = ((LeitorUnidadesCompletoXLSX() if leitor == LeitorUnidadesCompletoXLSX.formato_id
                   and perfil.get('cadastro_unidades_xlsx') else LeitorCadastroVero())
                  if papel == 'cadastro' else LeitorVeroXLSX())
        if leitor != parser.formato_id:
            raise ErroLeitura('VERO_LEITOR_DE_OUTRO_PAPEL')
        return parser.ler(conteudo, contexto=ctx), ctx
    if perfil['familia'] == 'solaris_xlsx':
        from conversor.readers.solaris_xlsx import FORMATO_CADASTRO as FORMATO_SOLARIS_CADASTRO, FORMATO as FORMATO_SOLARIS
        if leitor != (FORMATO_SOLARIS_CADASTRO if papel == 'cadastro' else FORMATO_SOLARIS):
            raise ErroLeitura('SOLARIS_LEITOR_DE_OUTRO_PAPEL')
        return ler_solaris(conteudo, perfil, cadastro=papel == 'cadastro', contexto=ctx), ctx
    if perfil['familia'] == 'oma_nova_klabin':
        parser = LeitorCadastroNovaKlabin() if papel == 'cadastro' else LeitorOMAXLSX()
        if leitor != parser.formato_id:
            raise ErroLeitura('NK_LEITOR_DE_OUTRO_PAPEL')
        return parser.ler(conteudo, contexto=ctx), ctx
    if perfil['familia'] == 'superlogica_xlsx':
        parser = leitor_superlogica(perfil, papel == 'cadastro', codigo)
        if leitor != parser.formato_id:
            raise ErroLeitura('SL_LEITOR_DE_OUTRO_PAPEL')
        return parser.ler(conteudo, contexto=ctx), ctx
    if perfil['familia'] == 'cipa_pdf':
        parser = leitor_cipa(papel == 'cadastro')
        if leitor != parser.formato_id:
            raise ErroLeitura('CIPA_LEITOR_DE_OUTRO_PAPEL')
        return parser.ler(conteudo, contexto=ctx), ctx
    if perfil['familia'] == 'bcf':
        parser = leitor_bcf(papel == 'cadastro')
        if leitor != parser.formato_id:
            raise ErroLeitura('BCF_LEITOR_DE_OUTRO_PAPEL')
        return parser.ler(conteudo, contexto=ctx), ctx
    if perfil['familia'] == 'uniondata':
        parser = leitor_union(papel == 'cadastro')
        if leitor != parser.formato_id:
            raise ErroLeitura('UNION_LEITOR_DE_OUTRO_PAPEL')
        return parser.ler(conteudo, contexto=ctx), ctx
    if perfil['familia'] == 'superlogica_pdf':
        if papel == 'cadastro' and perfil.get('euro_cadastro_045a_xlsx'):
            # Euro: o cadastro é o 045A em XLSX da mesma administradora (leitor Superlógica XLSX).
            parser = leitor_superlogica(perfil, True, codigo)
            if leitor != parser.formato_id:
                raise ErroLeitura('SL_LEITOR_DE_OUTRO_PAPEL')
            return parser.ler(conteudo, contexto=ctx), ctx
        parser = leitor_superlogica_pdf(perfil, papel == 'cadastro')
        if leitor != parser.formato_id:
            raise ErroLeitura('SL_PDF_LEITOR_DE_OUTRO_PAPEL')
        return parser.ler(conteudo, contexto=ctx), ctx
    if perfil['familia'] == 'zangari_pdf':
        if papel == 'cadastro':
            parser = leitor_lista(perfil)
            if leitor != parser.formato_id:
                raise ErroLeitura('ZGR_LEITOR_DE_OUTRO_PAPEL')
            return parser.ler(conteudo, contexto=ctx), ctx
        parsers = {c.formato_id: c for c in (LeitorZangariPendentes, LeitorZangariPendentesXLSX)}
        if leitor not in parsers:
            raise ErroLeitura('ZGR_LEITOR_DE_OUTRO_PAPEL')
        extra = ({'permitir_protegido': True} if leitor == LeitorZangariPendentes.formato_id
                 and perfil.get('zangari_pdf_protegido_sem_senha') else {})
        return parsers[leitor](perfil.get('zangari_prefixos_unidade', ()), **extra).ler(conteudo, contexto=ctx), ctx
    if perfil['familia'] == 'brcondominio_pdf':
        parser = leitor_brcondominio(perfil, papel == 'cadastro')
        if leitor != parser.formato_id:
            raise ErroLeitura('BRC_LEITOR_DE_OUTRO_PAPEL')
        return parser.ler(conteudo, contexto=ctx), ctx
    if perfil['familia'] == 'almah_pdf':
        parser = leitor_almah(perfil, papel == 'cadastro')
        if leitor != parser.formato_id:
            raise ErroLeitura('ALMAH_LEITOR_DE_OUTRO_PAPEL')
        return parser.ler(conteudo, contexto=ctx), ctx
    if perfil['familia'] == 'condofy_pdf':
        parser = (LeitorPessoasSilaCondofy(perfil.get('sila_codigo')) if papel == 'cadastro'
                  and leitor == LeitorPessoasSilaCondofy.formato_id and perfil.get('sila_codigo')
                  else LeitorProprietariosUnidade() if papel == 'cadastro' and perfil.get('cadastro_proprietarios_unidade_xlsx')
                  else None if papel == 'cadastro' else LeitorCondofyDevedoresPDF())
        if parser is None or leitor != parser.formato_id:
            raise ErroLeitura('CONDOFY_LEITOR_DE_OUTRO_PAPEL')
        return parser.ler(conteudo, contexto=ctx), ctx
    if perfil['familia'] == 'basis_debitos':
        if papel != 'inadimplencia' or leitor != LeitorBasisDebitosPDF.formato_id:
            raise ErroLeitura('BASIS_LEITOR_DE_OUTRO_PAPEL')
        return LeitorBasisDebitosPDF().ler(conteudo, contexto=ctx), ctx
    if perfil['familia'] == 'meta_pdf':
        parser = (LeitorMetaPessoasPDF if papel == 'cadastro' else LeitorMetaInadimplentesPDF)(
            perfil['aliases'][0], perfil['cnpj_impresso'])
        if leitor != parser.formato_id:
            raise ErroLeitura('META_LEITOR_DE_OUTRO_PAPEL')
        return parser.ler(conteudo, contexto=ctx), ctx
    if perfil['familia'] == 'ucondo_pdf':
        if papel != 'inadimplencia' or leitor != LeitorUcondoInadimplentesPDF.formato_id:
            raise ErroLeitura('UCONDO_LEITOR_DE_OUTRO_PAPEL')
        return LeitorUcondoInadimplentesPDF(perfil['aliases'][0], perfil.get('ucondo_parcelas_acordo', 'reter')).ler(
            conteudo, contexto=ctx), ctx
    if perfil['familia'] == 'condominio21':
        parser = (LeitorContatosUnidade() if papel == 'cadastro' and leitor == LeitorContatosUnidade.formato_id
                  and perfil.get('cadastro_contatos_unidade_xlsx') else
                  LeitorUnidadesProprietariosC21() if papel == 'cadastro' and leitor == LeitorUnidadesProprietariosC21.formato_id else
                  LeitorCadastroCondominio21() if papel == 'cadastro' else LeitorCondominio21PDF())
        if leitor != parser.formato_id:
            raise ErroLeitura('C21_LEITOR_DE_OUTRO_PAPEL')
        return parser.ler(conteudo, contexto=ctx), ctx
    if perfil['familia'] == 'bn_planner':
        parser = LeitorCadastroItajuba() if papel == 'cadastro' else LeitorItajubaPDF()
        if leitor != parser.formato_id:
            raise ErroLeitura('ITAJUBA_LEITOR_DE_OUTRO_PAPEL')
        return parser.ler(conteudo, contexto=ctx), ctx
    if perfil['familia'] == 'habitacional_beach':
        parser = LeitorCadastroBeachParque() if papel == 'cadastro' else LeitorBeachParqueXLSX()
        if leitor != parser.formato_id:
            raise ErroLeitura('BPQ_LEITOR_DE_OUTRO_PAPEL')
        return parser.ler(conteudo, contexto=ctx), ctx
    if perfil['familia'] == 'oma':
        esperados = (((LeitorCadastroOMA.formato_id,) + ((LeitorCadastroDoIt.formato_id,) if perfil.get('cadastro_divisoes')
                                                         else ())) if papel == 'cadastro'
                     else (LeitorOMAXLSX.formato_id, LeitorOMAPDF.formato_id))
        if leitor not in esperados:
            raise ErroLeitura('OMA_LEITOR_DE_OUTRO_PAPEL')
        parser = (LeitorCadastroDoIt() if leitor == LeitorCadastroDoIt.formato_id
                  else LeitorCadastroOMA(esperado_oma_do_perfil(perfil)) if papel == 'cadastro'
                  else LeitorOMAPDF(configuracao_oma_subcondominio(perfil)) if leitor == LeitorOMAPDF.formato_id
                  else LeitorOMAXLSX(configuracao_oma_subcondominio(perfil)))
        return parser.ler(conteudo, contexto=ctx), ctx
    if perfil['id'] in PERFIS_TABULARES:
        return ler_tabular(conteudo, contexto=ctx, perfil_id=perfil['id'], formato=leitor, papel=papel), ctx
    class Fontes:
        def ler(self, f):
            if f != fonte:
                raise ErroLeitura('FONTE_DIVERGENTE')
            return conteudo
    class Contextos:
        def resolver(self, f, **kwargs):
            return ctx
    lote = RegistroLeitores(Fontes(), Contextos()).obter(leitor, '1').ler(
        fonte, formato_id=leitor, condominio_id=perfil['condominio_id'])
    return lote, ctx


@dataclass(frozen=True)
class ConfiguracaoDiagnostica:
    """Compartilha cláusulas 4.1; não é PlanoCobranca aprovado ou ativo."""
    versao: str
    fontes: tuple
    regras: tuple
    fatos: tuple = ()


def configurar(perfil, namespace):
    politica_confirmada = perfil.get('politica_cobranca_status') == 'CONFIRMADA_PELO_RESPONSAVEL_DIAGNOSTICO'
    if perfil.get('etapa')=='EXP04' and not politica_confirmada:
        raise ErroLeitura('EXP04_POLITICA_COBRANCA_NAO_APROVADA')
    fontes, regras, exclusoes = [], [], []
    config_hash = sha256(PERFIS_PATH.read_bytes()).hexdigest()
    def regra(id_, condicao, acao, prioridade, fonte_id=None, alvo='boleto'):
        origem_regua = perfil.get('origem_regua', {}) if politica_confirmada else {}
        fonte_id = fonte_id or origem_regua.get('identificador') or id_
        if not any(f.identificador == fonte_id for f in fontes):
            fontes.append(Origem(arquivo_id=origem_regua.get('arquivo_id', 'decisoes_negocio_mvp'),
                          sha256=origem_regua.get('sha256', config_hash),
                          leitor_versao=origem_regua.get('leitor_versao', 'configuracao_diagnostica@1'),
                          identificador=fonte_id, linha=origem_regua.get('linha')))
        regras.append(ClausulaCobranca(id=id_, prioridade=prioridade, alvo=alvo,
            quando=condicao, acao=acao, motivo_codigo=id_, fonte_id=fonte_id))
    for spec in perfil['exclusoes']:
        condicao = {k: v for k, v in spec.items() if k != 'id'}
        if condicao['tipo'] == 'apontamento':
            condicao['namespace'] = namespace
        exclusoes.append(condicao)
        alvo = perfil.get('escopo_exclusao', 'boleto')
        regra(spec['id'], {'tipo': 'existe_boleto', 'condicao': condicao} if alvo == 'unidade' else condicao,
              'excluir', perfil['prioridade_exclusao'], alvo=alvo)
    prazo = {'tipo': 'dias_atraso', 'operador': 'gt', 'valor': perfil['dias']}
    inclusao = {'tipo': 'todas', 'condicoes': [prazo,
        {'tipo': 'nao', 'condicao': {'tipo': 'qualquer', 'condicoes': exclusoes}}]} if exclusoes and perfil.get('escopo_exclusao') != 'unidade' else prazo
    regra(perfil['regra_prazo'], inclusao, 'incluir', perfil['prioridade_prazo'])
    regra(perfil['regra_prazo'] + '_nao_atingido',
          {'tipo': 'dias_atraso', 'operador': 'lte', 'valor': perfil['dias']},
          'excluir', perfil['prioridade_prazo'], perfil['regra_prazo'])
    return ConfiguracaoDiagnostica(perfil.get('configuracao_versao', '1.0.0'), tuple(fontes), tuple(regras))


def comparar_referencia(conteudo, lote, decisoes, mapeamento=None, identificadores=None, *, permitir_aba_historica=False, recibos_individuais=False):
    """Confronto estrito por identificador de origem ou bloco/unidade explícitos.

    Não infere torre numérica a partir de letra, não ajusta valores ou seleção.
    Sem vínculo inequívoco, a linha é não avaliável, nunca coincidência presumida.
    """
    def data_excel(valor):
        if isinstance(valor, datetime):
            return valor.date()
        if type(valor) is date:
            return valor
        if isinstance(valor, str):
            for formato in ('%d/%m/%Y', '%Y-%m-%d'):
                try:
                    return datetime.strptime(valor, formato).date()
                except ValueError:
                    pass
        return None
    sonda = SondadorLocal().sondar(conteudo, arquivo_id='referencia')
    if sonda.tipo != 'xlsx' or sonda.bloqueios or not sonda.completo:
        raise ErroLeitura('REFERENCIA_XLSX_INVALIDA')
    livro = load_workbook(BytesIO(conteudo), read_only=True, data_only=False)
    try:
        if 'Dados' in livro.sheetnames:
            aba = livro['Dados']
        elif permitir_aba_historica:
            logicas=Template(id='ref',nome='ref',versao='1').colunas_logicas
            candidatas=[s for s in livro if tuple(str(v).strip()for v in next(s.iter_rows(values_only=True),())[:30])==logicas]
            if len(candidatas)!=1:raise ErroLeitura('REFERENCIA_ABA_AMBIGUA_OU_INVALIDA')
            aba=candidatas[0]
        else:
            raise ErroLeitura('REFERENCIA_SEM_ABA_DADOS')
        rows = list(aba.iter_rows(values_only=True))
        if not rows or tuple(str(x).strip() for x in rows[0][:30]) != Template(id='ref', nome='ref', versao='1').colunas_logicas:
            raise ErroLeitura('REFERENCIA_FORA_DAS_30_COLUNAS')
        resumo = Counter()
        detalhes = []
        vinculos = {v['linha_excel']: v for v in (mapeamento or [])}
        if len(vinculos) != len(mapeamento or []):
            raise ErroLeitura('MAPEAMENTO_REFERENCIA_AMBIGUO')
        for i, row in enumerate(rows[1:], 2):
            if any(v is not None and v != '' for v in row[30:]):
                resumo['anotacoes_fora_das_30_colunas'] += 1
                resumo['formatacao'] += 1
                detalhes.append({'linha_excel': i, 'categoria': 'formatacao',
                    'codigo': 'REFERENCIA_CONTEM_ANOTACAO_FORA_DO_TEMPLATE'})
            row = row[:30]
            if not any(v is not None for v in row):
                continue
            tipo = 'cadastral' if all(v is None or v == '' for v in row[24:30]) else 'divida'
            resumo[tipo] += 1
            chave = str(row[1] or '')
            complemento = str(row[6] or '')
            unidades = [u for u in lote.unidades if chave == u.chave_normalizada]
            if re.fullmatch(r'\w+/\w+', chave):
                bloco, numero = chave.split('/')
                unidades = [u for u in lote.unidades if chave_unidade(bloco, numero) == u.chave_normalizada]
            m = re.fullmatch(r'BL(\w+)-UNI(\d+)', complemento)
            if m:
                unidades = [u for u in lote.unidades if u.bloco_original == m[1]
                            and int(u.unidade_original) == int(m[2])]
            if not unidades and identificadores:
                unidades = [u for u in lote.unidades if identificadores[u.id]['estado'] == 'codificado_para_teste'
                            and (chave, complemento) == (identificadores[u.id]['cedente'], identificadores[u.id]['complemento'])]
            vinculo = vinculos.get(i)
            if vinculo:
                unidades = [u for u in lote.unidades if u.chave_normalizada == vinculo['unidade']]
            codigo = 'VINCULO_NAO_COMPROVADO'
            categoria = 'nao_avaliavel'
            if len(unidades) == 1:
                u = unidades[0]
                if tipo == 'divida':
                    boletos = [b for b in lote.boletos if b.unidade_id == u.id and
                        (b.identificador == vinculo['boleto'] if vinculo else
                         b.vencimento == data_excel(row[28]))]
                    if recibos_individuais and not vinculo and len(boletos)>1:
                        candidatos=[b for b in boletos if row[29]is not None and b.composicao.total_original==Decimal(str(row[29]))]
                        # Nunca somar recibos distintos para imitar uma linha da referência.
                        boletos=candidatos if len(candidatos)==1 else []
                    if boletos and row[29] is not None and not isinstance(row[29], str):
                        original = sum((b.composicao.total_original for b in boletos), Decimal('0.00'))
                        if original == Decimal(str(row[29])):
                            resumo['valores_coincidentes'] += 1
                            codigo = 'VALOR_ORIGINAL_COINCIDENTE'
                            categoria = 'coincidente'
                            if any(decisoes[b.id]['situacao'] == 'revisao' for b in boletos):
                                resumo['linhas_financeiras_retidas_por_bloqueio_ou_revisao'] += 1
                            if any(decisoes[b.id]['situacao_financeira'] != 'elegivel_na_simulacao' for b in boletos):
                                categoria, codigo = 'regras', 'REFERENCIA_CONTEM_COTA_NAO_ELEGIVEL_NESTA_REFERENCIA'
                        else:
                            categoria, codigo = 'dados', 'VALOR_ORIGINAL_DIVERGENTE'
                elif tipo == 'cadastral':
                    categoria, codigo = 'regras', 'CADASTRO_DEPENDE_DO_MODO_E_CONTEXTO_DA_REFERENCIA'
                pessoa = next((p for p in lote.pessoas if p.unidade_id == u.id), None)
                if pessoa:
                    if (row[3] or '').strip().casefold() != pessoa.nome.strip().casefold():
                        resumo['nomes_divergentes'] += 1
                    doc = resolver_documento(pessoa)
                    if doc.bloqueante:
                        resumo['documentos_exigem_revisao'] += 1
                    elif str(row[2] or '') != doc.valor:
                        resumo['documentos_divergentes_ou_ausentes'] += 1
            if row[2] is not None and not isinstance(row[2], str):
                resumo['documentos_com_representacao_numerica'] += 1
            resumo[categoria] += 1
            detalhes.append({'linha_excel': i, 'categoria': categoria, 'codigo': codigo})
        return {'resumo': dict(resumo), 'linhas': detalhes, 'aba_referencia': aba.title,
                'vinculo_tecnico_historico_utilizado': bool(mapeamento),
                'referencia_nao_e_gabarito_absoluto': True,
                'limite': 'Sem inferir vínculos, nomes, agrupamentos ou torres; ver linhas não avaliáveis.'}
    finally:
        livro.close()


def analisar(conteudo, pedido: PedidoDiagnostico, **kwargs):
    # Cada documento é extraído uma vez por conversão (sondagem, reconhecimento e
    # leitura reutilizam o mesmo texto); nada é guardado após o processamento.
    with escopo_extracao():
        return _analisar(conteudo, pedido, **kwargs)


def _analisar(conteudo, pedido: PedidoDiagnostico, *, processamento_id, destino,
             cadastro=None, referencia=None, historico=None, origem='upload',
             mapeamento_referencia=None, estado_historico=None, progresso=lambda etapa: None,
             perfis_saida=None, buscar_endereco=None, repositorio_vinculos=None,
             inadimplencias_adicionais=(), cadastros_adicionais=()):
    progresso('Reconhecendo formato e condomínio')
    perfil, codigo, leitor = reconhecer(conteudo, perfil_informado=pedido.condominio)
    diagnostico_exp04_sem_integracao=(perfil.get('id') in PERFIS_EXP04 and
        perfil.get('integracao_status')!='APROVADA')
    # Cadastro do CRM Sila paginado no sistema: as demais páginas vêm como cadastros adicionais.
    partes_sila = bool(cadastros_adicionais) and not inadimplencias_adicionais and perfil.get('sila_partes') is True
    if partes_sila and cadastro is None:
        # Envio em lote: as partes chegam todas como adicionais; a ordem vem da página do CRM impressa.
        cadastro, cadastros_adicionais = cadastros_adicionais[0], cadastros_adicionais[1:]
        partes_sila = bool(cadastros_adicionais)
    if (inadimplencias_adicionais or cadastros_adicionais) and not perfil.get('fontes_compostas') and not partes_sila:
        raise ErroLeitura('FONTES_ADICIONAIS_NAO_HABILITADAS_PARA_O_PERFIL')
    if pedido.condominio != 'auto' and pedido.condominio != perfil['id']:
        raise ErroLeitura('SELECAO_DIVERGENTE_DO_CABECALHO')
    if perfil.get('etapa')=='EXP04':
        if perfil.get('politica_cobranca_status') != 'CONFIRMADA_PELO_RESPONSAVEL_DIAGNOSTICO':
            raise ErroLeitura('EXP04_POLITICA_COBRANCA_NAO_APROVADA')
        if perfil.get('integracao_status') != 'APROVADA' and not diagnostico_exp04_sem_integracao:
            raise ErroLeitura('EXP04_INTEGRACAO_NAO_APROVADA')
    progresso('Extraindo unidades, cotas e composições')
    lote, ctx = ler(conteudo, perfil, codigo, leitor, 'inadimplencia')
    if perfil.get('familia') == 'habita' and perfil.get('habita_subtotal_repete_total_geral_aceito'):
        from conversor.application.habita_subtotal import aceitar_subtotal_repetido
        lote = aceitar_subtotal_repetido(lote)
    if perfil.get('apontamentos_retidos'):
        from conversor.application.apontamentos_retidos import reter_apontamentos
        lote = reter_apontamentos(lote, perfil['apontamentos_retidos'])
    segmentos = None
    if perfil.get('fontes_compostas'):
        # Cada relatório é reconhecido e fechado isoladamente; a união vem depois.
        segmentos = [{'codigo_origem': codigo_origem_bbz(codigo), 'conteudo': conteudo, 'leitor': leitor,
                      'unidade_ids': {u.id for u in lote.unidades}, 'cadastro': None}]
        lotes = [lote]
        for i, adicional in enumerate(inadimplencias_adicionais, 2):
            pa, ca, la = reconhecer(adicional, perfil_informado=perfil['id'])
            if pa['id'] != perfil['id']:
                raise ErroLeitura('FONTE_COMPOSTA_DE_OUTRO_CONDOMINIO')
            if codigo_origem_bbz(ca) in {s['codigo_origem'] for s in segmentos}:
                raise ErroLeitura('FONTE_COMPOSTA_DUPLICADA')
            lote_adicional, _ = ler(adicional, perfil, ca, la, 'inadimplencia', arquivo_id=f'inadimplencia_{i}')
            lotes.append(lote_adicional)
            segmentos.append({'codigo_origem': codigo_origem_bbz(ca), 'conteudo': adicional, 'leitor': la,
                              'unidade_ids': {u.id for u in lote_adicional.unidades}, 'cadastro': None})
        # Ordem declarada no perfil: o resultado não depende de qual relatório foi o principal.
        if perfil['fontes_compostas'].get('modo') == 'um_arquivo_por_unidade':
            # Um arquivo por unidade: ordem pelo código impresso (bloco/unidade), nunca pelo envio.
            ordem = sorted(s['codigo_origem'] for s in segmentos)
            rotulos = {c: c for c in ordem}
        else:
            ordem = [s['codigo_origem'] for s in perfil['fontes_compostas']['segmentos']]
            rotulos = {s['codigo_origem']: s['rotulo'] for s in perfil['fontes_compostas']['segmentos']}
        pares = sorted(zip(segmentos, lotes), key=lambda p: ordem.index(p[0]['codigo_origem']))
        segmentos = [s for s, _ in pares]
        lote = unir_lotes([l for _, l in pares])
        for s in segmentos:
            s['rotulo'] = rotulos[s['codigo_origem']]
    dados_itajuba = originais_itajuba(lote) if perfil['familia'] == 'bn_planner' else {}
    familia_bbz = perfil['familia'] in ('bbz', 'bbz_exp04')
    lote_extraido = lote if familia_bbz else None
    descricoes_recibos = {}
    if familia_bbz:
        politica = POLITICAS_BBZ.get(perfil.get('politica_descricoes',POLITICA_BBZ.id+'@'+POLITICA_BBZ.versao))
        if politica is None:raise ErroLeitura('POLITICA_DESCRICOES_BBZ_NAO_REGISTRADA')
        lote, descricoes_recibos = interpretar_lote_bbz(lote,politica=politica)
    saida_bytes = Path(perfis_saida or PERFIS_SAIDA_PATH).read_bytes()
    perfil_saida = selecionar_perfil(json.loads(saida_bytes), administradora_id=perfil['administradora_id'],
                                     condominio_id=perfil['condominio_id'])
    if perfil_saida is None and perfis_saida:
        # Perfis privados antigos não precisam ser editados para receber um novo
        # condomínio comprovado. Nunca mesclar/sobrescrever um perfil já presente.
        integrados=PERFIS_SAIDA_PATH.read_bytes()
        perfil_integrado=selecionar_perfil(json.loads(integrados),administradora_id=perfil['administradora_id'],
                                         condominio_id=perfil['condominio_id'])
        if perfil_integrado:
            perfil_saida,saida_bytes=perfil_integrado,integrados
    endereco_cadastrado = buscar_endereco(perfil['administradora_id'], perfil['condominio_id']) if buscar_endereco else None
    padrao_endereco = endereco_cadastrado or (perfil_saida.endereco_padrao if perfil_saida else None)
    origem_endereco = ('cadastro_usuario' if endereco_cadastrado else 'perfil_privado_existente' if padrao_endereco else 'nao_cadastrado')
    identificadores, codigos = {}, {}
    for u in lote.unidades:
        cedente, complemento, estado, motivo = u.chave_normalizada, u.chave_normalizada, 'provisorio', 'PERFIL_SAIDA_NAO_CONFIGURADO'
        if diagnostico_exp04_sem_integracao:
            cedente='EXP04_NAO_INTEGRAR_'+sha256((perfil['id']+'\x1f'+u.id).encode()).hexdigest()[:24]
            estado,motivo='diagnostico_nao_integrar','VINCULO_DE_INTEGRACAO_PENDENTE'
        elif perfil_saida:
            try:
                cedente, complemento = perfil_saida.codificar(u, administradora_id=perfil['administradora_id'])
                estado, motivo = 'codificado_para_teste', None
            except ErroLeitura as erro:
                if erro.codigo not in ('TORRE_SEM_MAPEAMENTO_DOCUMENTAL', 'UNIDADE_SEM_CODIFICACAO_DOCUMENTAL', 'UNIDADE_FORA_DA_LARGURA_DOCUMENTADA'):
                    raise
                motivo = erro.codigo
        registrar_codigo_integracao(codigos,cedente,u.id,u.origem)
        identificadores[u.id] = {'estado': estado, 'motivo': motivo, 'cedente': cedente, 'complemento': complemento,
            'contrato': cedente, 'nome_cedente': perfil_saida.nome_cedente if perfil_saida else perfil['nome'],
            'produto': perfil_saida.produto if perfil_saida else perfil['nome'],
            'unidade_original': u.unidade_original, 'bloco_original': u.bloco_original,
            'chave_normalizada': u.chave_normalizada, 'origem_unidade': u.origem.model_dump(mode='json')}
        if perfil_saida and perfil_saida.codificador == 'bloco_tipo_unidade' and estado == 'codificado_para_teste':
            # Exceção legada vence o formato e pode existir num bloco sem formato (ex.: "Lazer" do bloco 0).
            legado = next((c for c in perfil_saida.excecoes_legadas
                           if (c.bloco_original, c.unidade_original) == (u.bloco_original, u.unidade_original)), None)
            formato = None if legado else next(f for f in perfil_saida.formatos_unidade if f.bloco_original == u.bloco_original)
            identificadores[u.id]['evidencia_codificacao'] = {
                'sha256_original_referencia': perfil_saida.evidencia.sha256, 'aba': perfil_saida.evidencia.aba,
                **({'excecao_legada': legado.model_dump(mode='json')} if legado else {'formato': formato.model_dump(mode='json')}),
                'limite': 'Padrão documental de apresentação; não presume vínculo individual com uma linha histórica nem identidade pessoal.'}
    escopo_destino = (delimitar_escopo_destino(lote_extraido, referencia=referencia, perfil_saida=perfil_saida,
        perfil=perfil, codigo_origem=codigo) if perfil.get('exigir_escopo_documental_destino') else None)
    snapshot_vinculos=None
    if escopo_destino and repositorio_vinculos:
        escopo_destino,snapshot_vinculos=resolver_vinculos(repositorio_vinculos,lote_extraido,
            financeiro=conteudo,referencia=referencia,perfil=perfil,perfil_saida=perfil_saida,codigo=codigo,data_ref=pedido.data_ref)
    fontes = [{'papel': 'inadimplencia', 'sha256': sha256(conteudo).hexdigest(), 'leitor': leitor + '@1'}]
    if segmentos:
        fontes = [{'papel': 'inadimplencia', 'sha256': sha256(s['conteudo']).hexdigest(), 'leitor': s['leitor'] + '@1',
                   'codigo_origem': s['codigo_origem'], 'segmento': s['rotulo']} for s in segmentos]
    if perfil.get('origem_regua'):
        fontes.append({'papel':'regua_requisitos_documentais','evidencia':perfil['origem_regua'],
                       'aprovacao_operacional':False})
    cad = None
    cadastro_bbz = None
    cadastro_nao_reconhecido = None
    associacoes_doit = {}
    if segmentos and (cadastro or cadastros_adicionais):
        progresso('Cruzando cada cadastro com o seu próprio segmento')
        por_codigo = {s['codigo_origem']: s for s in segmentos}
        lotes_cadastrais = []
        for i, conteudo_cadastro in enumerate((cadastro, *cadastros_adicionais) if cadastro else cadastros_adicionais, 1):
            pc, cc, lc = reconhecer(conteudo_cadastro, cadastro=True, perfil_informado=perfil['id'])
            segmento = por_codigo.get(codigo_origem_bbz(cc))
            if pc['id'] != perfil['id'] or segmento is None:
                raise ErroLeitura('CADASTRO_DE_OUTRO_CONDOMINIO')
            if segmento['cadastro'] is not None:
                raise ErroLeitura('CADASTRO_COMPOSTO_DUPLICADO')
            segmento['cadastro'], _ = ler(conteudo_cadastro, pc, cc, lc, 'cadastro',
                                          arquivo_id='cadastro' if i == 1 else f'cadastro_{i}')
            lotes_cadastrais.append(segmento['cadastro'])
            fontes.append({'papel': 'cadastro', 'sha256': sha256(conteudo_cadastro).hexdigest(), 'leitor': lc + '@1',
                           'codigo_origem': segmento['codigo_origem'], 'segmento': segmento['rotulo']})
        if perfil['familia'] in ('bbz', 'bbz_exp04'):
            lote, cadastro_bbz = cruzar_cadastros_bbz_compostos(lote, segmentos, endereco_configurado=padrao_endereco)
        elif perfil['familia'] == 'superlogica_xlsx':
            lote = cruzar_cadastros_compostos(lote, segmentos)
        cad = unir_lotes(lotes_cadastrais)
        cadastro = cadastro or cadastros_adicionais[0]
    elif cadastro:
        progresso('Cruzando o cadastro e preservando conflitos')
        try:
            pc, cc, lc = reconhecer(cadastro, cadastro=True,
                perfil_informado=perfil['id'] if perfil['familia'] in ('passaredo', 'forest_hill', 'oma', 'lello_vero', 'bn_planner', 'habitacional_beach', 'condominio21', 'oma_nova_klabin', 'brcondominio_pdf', 'almah_pdf', 'solaris_xlsx', 'condofy_pdf', 'meta_pdf') else None)
        except ErroLeitura as error:
            if perfil.get('etapa') != 'EXP04' or error.codigo != 'FORMATO_DESCONHECIDO':
                raise
            cadastro_nao_reconhecido = sha256(cadastro).hexdigest()
            fontes.append({'papel': 'cadastro', 'sha256': cadastro_nao_reconhecido,
                           'leitor': 'nao_reconhecido', 'uso': 'retido_sem_associacao'})
            cadastro = None
        if cadastro is not None:
            if lc == FORMATO_CADASTRO_WEBMINIO:
                # A lista do portal não traz código do condomínio: a identidade vem do
                # título interno do documento e é conferida pelo perfil (pc == perfil).
                mesmo_codigo = familia_bbz
            elif lc == FORMATO_LISTA_CONDOMINOS:
                # Lista geral de Condôminos sem código impresso: nome impresso conferido pelo perfil (pc == perfil).
                mesmo_codigo = perfil['familia'] == 'zangari_pdf'
            else:
                mesmo_codigo = cadastro_do_mesmo_condominio(pc, cc, codigo) if familia_bbz else cc == codigo
            if pc['id'] != perfil['id'] or not mesmo_codigo:
                raise ErroLeitura('CADASTRO_DE_OUTRO_CONDOMINIO')
            if partes_sila:
                if lc != LeitorPessoasSilaCondofy.formato_id:
                    raise ErroLeitura('FONTES_ADICIONAIS_NAO_HABILITADAS_PARA_O_PERFIL')
                for extra in cadastros_adicionais:
                    pe, ce, le = reconhecer(extra, cadastro=True, perfil_informado=perfil['id'])
                    if pe['id'] != perfil['id'] or le != lc:
                        raise ErroLeitura('CADASTRO_DE_OUTRO_CONDOMINIO')
                partes = (cadastro, *cadastros_adicionais)
                contextos = [ler_contexto(pc, cc, lc, 'cadastro' if i == 1 else f'cadastro_{i}') for i in range(1, len(partes) + 1)]
                cad = LeitorPessoasSilaCondofy(perfil.get('sila_codigo')).ler_partes(partes, contextos=contextos)
                contexto_cadastro = contextos[0]
                fontes += [{'papel': 'cadastro', 'sha256': sha256(c).hexdigest(), 'leitor': lc + '@1',
                            'parte': i} for i, c in enumerate(partes[1:], 2)]
            else:
                cad, contexto_cadastro = ler(cadastro, pc, cc, lc, 'cadastro')
        if cad is not None and familia_bbz:
            lote,cadastro_bbz=cruzar_cadastro_bbz(lote,cad,endereco_configurado=padrao_endereco,
                unidades_permitidas=escopo_destino.permitidas if escopo_destino else None,
                unidades_equivalentes=perfil_saida.unidades_equivalentes if perfil_saida else ())
            if perfil.get('auditar_temporalidade_cadastro'):
                lote,cadastro_bbz=registrar_temporalidade_cadastro(lote,cadastro_bbz,
                    conferir_emissoes(cadastro,contexto=contexto_cadastro,variantes_sem_cnpj_aceitas=perfil.get(
                        'cadastro_bbz_variante_sem_cnpj_aceita',())),data_ref=pedido.data_ref)
            if escopo_destino and repositorio_vinculos and snapshot_vinculos:
                referencias={sha256(referencia).hexdigest():referencia} if referencia else {}
                origens_por_unidade={}
                for m in escopo_destino.unidades:
                    if m.unidade_id not in escopo_destino.permitidas or not m.vinculo_id:continue
                    registro=snapshot_vinculos.registros[m.vinculo_id]
                    origens_por_unidade[m.unidade_id]={e.origem.sha256 for e in registro.evidencias if e.papel=='referencia'}
                    for digest in origens_por_unidade[m.unidade_id]:
                        if digest not in referencias:referencias[digest]=repositorio_vinculos.ler_fonte(digest)
                # Reutilizar os bytes comprovantes também detecta conflito quando
                # o Cadastro é fornecido pela primeira vez após aprovar o destino.
                for digest,original_ref in referencias.items():
                    conflitos=confrontar_documentos_historicos(original_ref,lote=lote,
                        identificadores=identificadores,perfil_saida=perfil_saida)
                    conflitos=tuple(c for c in conflitos if digest in origens_por_unidade.get(c['unidade_id'],set()))
                    snapshot_vinculos=registrar_conflitos(repositorio_vinculos,snapshot_vinculos,lote,
                        codigo=codigo,conflitos=conflitos,cadastro_bytes=cadastro,referencia_bytes=original_ref)
            elif referencia:
                conflitos=confrontar_documentos_historicos(referencia,lote=lote,
                    identificadores=identificadores,perfil_saida=perfil_saida)
                lote,cadastro_bbz=reter_documentos_historicos_conflitantes(lote,cadastro_bbz,conflitos)
            if escopo_destino and snapshot_vinculos:
                lote,cadastro_bbz=reter_associacoes_persistentes(lote,cadastro_bbz,
                    retencoes_do_snapshot(snapshot_vinculos,lote_extraido,codigo))
        elif cad is not None and perfil['familia']=='do_it_exp04':
            lote, associacoes_doit = associar_doit(lote, cad, mapa_divisoes=perfil.get('mapa_divisoes_cadastro'))
        elif cad is not None and perfil['familia'] not in ('passaredo', 'forest_hill', 'oma', 'lello_vero', 'bn_planner', 'habitacional_beach', 'condominio21', 'oma_nova_klabin', 'brcondominio_pdf', 'almah_pdf', 'cipa_pdf', 'bcf', 'uniondata', 'condofy_pdf', 'meta_pdf'):
            lote = cruzar_cadastro(lote, cad, manter_nome_financeiro=bool(
                (perfil.get('lista_condominos') or {}).get('nome_financeiro')))
        if cad is not None:
            fontes.append({'papel': 'cadastro', 'sha256': sha256(cadastro).hexdigest(), 'leitor': lc + '@1'})
    pessoas_passaredo, resumo_passaredo, originais_passaredo, revisao_passaredo = {}, None, {}, []
    if perfil['familia'] in ('passaredo', 'forest_hill'):
        lote, pessoas_passaredo, resumo_passaredo, revisao_passaredo = associar_passaredo(lote, cad)
        originais_passaredo = lancamentos_originais(lote)
        divergencias_dias = tuple(RessalvaLeitura(codigo='PASSAREDO_DIAS_FONTE_DIVERGEM_DO_CALCULO',
            registro_id=b.id, origens=b.origens,
            valores_originais=(str(originais_passaredo[b.id]['dias']),))
            for b in lote.boletos if originais_passaredo[b.id]['dias'] != (pedido.data_ref-b.vencimento).days)
        lote = lote.model_copy(update={'ressalvas': lote.ressalvas + divergencias_dias})
        resumo_passaredo['dias_informados_divergentes'] = len(divergencias_dias)
    if perfil['familia'] == 'oma':
        if cad is not None and perfil.get('cadastro_divisoes'):
            cad = adaptar_cadastro_divisoes(lote, cad, perfil['cadastro_divisoes'])
        lote, pessoas_passaredo, resumo_passaredo, revisao_passaredo = associar_oma(lote, cad)
    if perfil['familia'] == 'lello_vero':
        lote, pessoas_passaredo, resumo_passaredo, revisao_passaredo = associar_vero(lote, cad)
    if perfil['familia'] == 'bn_planner':
        lote, pessoas_passaredo, resumo_passaredo, revisao_passaredo = associar_itajuba(lote, cad)
    if perfil['familia'] == 'oma_nova_klabin':
        lote, pessoas_passaredo, resumo_passaredo, revisao_passaredo = associar_nova_klabin(lote, cad)
    dados_c21 = {}
    if perfil['familia'] == 'cipa_pdf':
        # Cada segmento já foi lido com o seu próprio cadastro (unidades com ids por código).
        lote, pessoas_passaredo, resumo_passaredo, revisao_passaredo = associar_cipa(lote, cad)
    if perfil['familia'] == 'bcf':
        lote, pessoas_passaredo, resumo_passaredo, revisao_passaredo = associar_bcf(lote, cad)
    if perfil['familia'] == 'uniondata':
        lote, pessoas_passaredo, resumo_passaredo, revisao_passaredo = associar_union(lote, cad)
    if perfil['familia'] == 'brcondominio_pdf':
        lote, pessoas_passaredo, resumo_passaredo, revisao_passaredo = associar_brcondominio(
            lote, cad, tipos_proprietario=tuple(perfil.get('brcondominio_tipos_proprietario', ('Proprietário',))))
    if perfil['familia'] == 'condofy_pdf':
        lote, pessoas_passaredo, resumo_passaredo, revisao_passaredo = associar_condofy(
            lote, cad, politica=perfil.get('politica_cadastro_condofy', 'registro_unico_da_unidade'))
    if perfil['familia'] == 'almah_pdf':
        lote, pessoas_passaredo, resumo_passaredo, revisao_passaredo = associar_almah(lote, cad)
    if perfil['familia'] == 'meta_pdf':
        lote, pessoas_passaredo, resumo_passaredo, revisao_passaredo = associar_meta(lote, cad)
    if perfil['familia'] == 'condominio21':
        lote, pessoas_passaredo, resumo_passaredo, revisao_passaredo = (
            associar_contatos_c21(lote, cad, condominio_impresso=cad.condominio_impresso)
            if isinstance(cad, CadastroContatos) else associar_c21(lote, cad))
        dados_c21 = originais_c21(lote)
    dados_beach = {}
    if perfil['familia'] == 'habitacional_beach':
        lote, pessoas_passaredo, resumo_passaredo, revisao_passaredo = associar_beach(lote, cad)
        dados_beach = originais_beach(lote)
    ocorrencias = list(resultado_leitura(lote, processamento_id=processamento_id).ocorrencias)
    if cadastro_nao_reconhecido:
        ocorrencias.append(Ocorrencia(id='cadastro_nao_reconhecido_'+cadastro_nao_reconhecido[:16],
            processamento_id=processamento_id,codigo='CADASTRO_COMPLEMENTAR_NAO_RECONHECIDO_RETIDO',
            gravidade='informativo',escopo='processamento'))
    if escopo_destino and snapshot_vinculos:
        escopo_destino=escopo_destino.model_copy(update={'cadastro_revisao':snapshot_vinculos.revisao,
            'cadastro_sha256':snapshot_vinculos.sha256,
            'unidades':tuple(m.model_copy(update={'vinculo_versao':snapshot_vinculos.registros[m.vinculo_id].versao})
                if m.vinculo_id in snapshot_vinculos.registros else m for m in escopo_destino.unidades)})
        if not cadastro:
            for uid in retencoes_do_snapshot(snapshot_vinculos,lote_extraido,codigo):
                ocorrencias.append(Ocorrencia(id='retencao_doc_'+sha256((processamento_id+uid).encode()).hexdigest(),
                    processamento_id=processamento_id,codigo='BBZ_CONFLITO_DOCUMENTAL_PERSISTENTE',
                    gravidade='alerta',escopo='registro',registro_id=uid))
    if perfil_saida and perfil_saida.codificador == 'tabela_documental' and not diagnostico_exp04_sem_integracao:
        # Unidade fora da tabela de códigos do template: identificador provisório na saída, nunca código presumido.
        for u in lote.unidades:
            if identificadores[u.id]['estado'] != 'codificado_para_teste':
                ocorrencias.append(Ocorrencia(id='tabela_' + sha256((processamento_id+u.id).encode()).hexdigest(),
                    processamento_id=processamento_id, codigo='CODIGO_INTEGRACAO_FORA_DA_TABELA_DOCUMENTAL',
                    gravidade='alerta', escopo='registro', registro_id=u.id, origem=u.origem))
    if escopo_destino:
        for u in lote.unidades:
            if u.id not in escopo_destino.permitidas:
                ocorrencias.append(Ocorrencia(id='escopo_' + sha256((processamento_id+u.id).encode()).hexdigest(),
                    processamento_id=processamento_id, codigo='DESTINO_TORRE_NAO_COMPROVADO',
                    gravidade='critico', escopo='registro', registro_id=u.id, origem=u.origem))
    if segmentos and perfil['fontes_compostas'].get('exigir_todos'):
        # Torre declarada sem relatório nesta conversão: o Excel ficaria incompleto sem aviso.
        for papel, recebidos in (('inadimplencia', [s['codigo_origem'] for s in segmentos]),
                                 ('cadastro', [s['codigo_origem'] for s in segmentos if s['cadastro'] is not None])):
            if papel == 'cadastro' and not cadastro:
                continue
            for s in segmentos_ausentes(perfil, recebidos):
                ocorrencias.append(Ocorrencia(id=f'segmento_ausente_{papel}_' + s['codigo_origem'],
                    processamento_id=processamento_id, codigo='FONTE_COMPOSTA_SEGMENTO_AUSENTE' if papel == 'inadimplencia'
                    else 'FONTE_COMPOSTA_CADASTRO_AUSENTE', gravidade='alerta', escopo='arquivo'))
    if not cadastro and perfil.get('informar_ausencia_cadastro'):
        ocorrencias.append(Ocorrencia(id='cadastro_ausente_' + sha256(processamento_id.encode()).hexdigest(),
            processamento_id=processamento_id, codigo='CADASTRO_GERAL_NAO_FORNECIDO',
            gravidade='informativo', escopo='processamento'))
    estado_historico = estado_historico or ('carregado' if historico else 'nao_disponivel')
    if estado_historico == 'nao_disponivel':
        ocorrencias.append(Ocorrencia(id='historico_info_' + sha256(processamento_id.encode()).hexdigest(),
            processamento_id=processamento_id, codigo='HISTORICO_TECNICO_NAO_DISPONIVEL',
            gravidade='informativo', escopo='processamento'))
    coberturas = ()
    if leitor == 'habita_composicao_real_v1':
        progresso('Conferindo o campo de apontamentos e continuidades')
        conferencia = conferir_apontamentos_habita(conteudo, contexto=ctx, lote=lote)
        coberturas = tuple(CoberturaApontamentos(boleto_id=c.boleto_id, namespace=c.namespace, origens=c.origens)
            for c in conferencia.campos if c.estado != 'inconclusivo')
        ocorrencias.extend(conferencia.ocorrencias_revisao(processamento_id=processamento_id))
    if historico:
        ocorrencias.extend(historico)
    reavaliacoes = [] if perfil['familia'] in ('bbz', 'bbz_exp04', 'do_it_exp04', 'passaredo', 'forest_hill', 'oma', 'lello_vero', 'bn_planner', 'habitacional_beach', 'condominio21', 'oma_nova_klabin', 'brcondominio_pdf', 'almah_pdf', 'cipa_pdf', 'bcf', 'uniondata', 'condofy_pdf', 'meta_pdf') else reavaliar_pendencias_cadastrais(lote, historico, cadastro=cad)
    reavaliadas = {r['ocorrencia_id'] for r in reavaliacoes}
    fechamento = (conferir_fechamento_habita(conteudo, contexto=ctx, lote=lote, ocorrencias=ocorrencias)
        if perfil['id'] == 'tree' and leitor == 'habita_composicao_real_v1' else None)
    reconciliadas_diagnostico = set(fechamento['ocorrencias_preservadas']) if fechamento else set()
    entrada = EntradaSimulacao(lote=lote, fatos=(), ocorrencias_anteriores=(), coberturas_apontamentos=coberturas)
    config = configurar(perfil, ctx.formato_id)
    progresso('Avaliando condições e bloqueios no motor existente')
    pessoas = {p.unidade_id: p for p in lote.pessoas}
    unidades = {u.id: u for u in lote.unidades}
    avaliacoes_unidade = {u.id: avaliar_regras(config, entrada, pedido.data_ref, u) for u in lote.unidades}
    identidades = set(unidades) | {b.id for b in lote.boletos} | {p.id for p in lote.pessoas}
    # Dispensa estritamente diagnóstica. Canônico, gravidade e histórico permanecem
    # intactos; o motor e a autorização operacional não recebem essa dispensa.
    efetivas = [o for o in ocorrencias if o.id not in reavaliadas | reconciliadas_diagnostico]
    globais = [o for o in efetivas if o.bloqueante and (o.escopo != 'registro' or o.registro_id not in identidades)]
    fora_vigencia = bool(perfil['vigente_de'] and pedido.data_ref < date.fromisoformat(perfil['vigente_de']))
    decisoes, linhas, linhas_info, previa = [], [], [], []
    decisoes_b1 = []
    associacoes_cadastrais_b = []
    rotulos_template, enderecos_template = {}, {}
    retencoes_vinculos=retencoes_do_snapshot(snapshot_vinculos,lote_extraido,codigo) if snapshot_vinculos else {}

    def prever(tipo, u, base, *, decisao=None, divida=None, bloqueios=(), parcela_final=None):
        # Somente visualização. Nunca encaminha linhas retidas ao escritor XLSX
        # nem contorna a validação documental do DTO de exportação.
        pessoa = base['pessoa']
        valores = None
        conflito_documental = resolver_documento(pessoa).bloqueante
        if not conflito_documental and (tipo == 'cadastral' or divida is not None):
            dto = LinhaExportacao(**base, tipo=tipo, divida=divida)
            valores = [v.isoformat() if isinstance(v, date) else format(v, '.2f') if isinstance(v, Decimal) else v
                       for v in materializar(dto).valores]
            if tipo == 'divida' and parcela_final is None:
                valores[27] = ''  # Projeção retida não recebe número final.
        previa.append({'tipo': tipo, 'unidade_id': u.id, 'bloco': u.bloco_original, 'unidade': u.unidade_original,
            'boleto_id': decisao['id'] if decisao else None, 'cota': decisao['cota'] if decisao else None,
            'bloqueada': bool(bloqueios), 'motivos': sorted(set(bloqueios)), 'valores': valores,
            'parcela_final': parcela_final, 'numeracao_pendente': tipo == 'divida' and parcela_final is None,
            'campos_retidos_por_conflito_documental': conflito_documental})
    for b in lote.boletos:
        u = unidades[b.unidade_id]
        avaliacoes = avaliar_regras(config, entrada, pedido.data_ref, u, b)
        regras_cota = avaliacoes_unidade[u.id]
        resolucao = resolver_candidatos(regras_cota, avaliacoes)
        pessoa = pessoas_passaredo.get(b.id) or pessoas.get(u.id)
        documento = resolver_documento(pessoa) if pessoa else None
        problemas = [o for o in efetivas if o.bloqueante and
                     (o in globais or o.registro_id in {u.id, b.id, pessoa.id if pessoa else None})]
        motivos = [o.codigo for o in problemas]
        if fora_vigencia:
            motivos.append('REFERENCIA_ANTERIOR_A_VIGENCIA_CONFIGURADA')
        if pessoa is None or not pessoa.nome.strip():
            motivos.append('TITULAR_AUSENTE')
        if documento and documento.bloqueante:
            motivos.extend(documento.codigos)
        zero_cadastral = (perfil.get('zero_original_cadastral',False) and
            b.composicao.total_original == 0 and resolucao.situacao == 'excluido')
        if b.composicao.total_original <= 0 and not zero_cadastral:
            motivos.append('VALOR_ORIGINAL_NAO_POSITIVO')
        status = 'revisao' if motivos or resolucao.revisao_humana else (
            'elegivel' if resolucao.situacao == 'elegivel_na_simulacao' else 'nao_elegivel')
        regras = [r for r in (*regras_cota, *avaliacoes) if r.passo.resultado == 'verdadeiro']
        veto = any(r.alvo == 'unidade' and r.acao == 'excluir' for r in regras)
        pendencias_documentais = sorted(set(
            (list(documento.codigos) if documento and documento.bloqueante else []) +
            [o.codigo for o in problemas if o.codigo in ('DOCUMENTOS_CONFLITANTES', 'DOCUMENTO_TITULAR_NAO_CONFIRMADO')]))
        if u.id in retencoes_vinculos:pendencias_documentais.append('BBZ_CONFLITO_DOCUMENTAL_PERSISTENTE')
        decisoes.append({'id': b.id, 'unidade_id': u.id, 'condominio': perfil['nome'],
            'bloco': u.bloco_original, 'unidade': u.unidade_original, 'cota': b.identificador,
            'boleto': b.identificador, 'cota_id': u.id, 'veto_coletivo': veto,
            'motivo_selecao': ('veto_coletivo' if veto else 'valor_original_zero' if zero_cadastral else 'prazo_nao_atingido' if resolucao.situacao == 'excluido'
                              else 'prazo_satisfeito' if resolucao.situacao == 'elegivel_na_simulacao' else 'indeterminado'),
            'vencimento': b.vencimento.isoformat(), 'competencia': b.competencia,
            'valor': format(b.composicao.total_original, '.2f'), 'situacao': status,
            'situacao_financeira': resolucao.situacao,
            'motivos': sorted(set(motivos + [r.motivo_codigo for r in regras] +
                                  ([resolucao.motivo] if resolucao.revisao_humana else []))),
            'origens': [o.model_dump(mode='json') for o in b.origens],
            'regras_avaliadas': [r.model_dump(mode='json') for r in avaliacoes],
            'regras_da_cota': [r.regra_id for r in regras_cota],
            'componentes': [i.model_dump(mode='json') for i in b.composicao.itens],
            'documento': {'estado': list(documento.codigos) if documento else ['TITULAR_AUSENTE']},
            'contato': {'documento': ('revisao' if pendencias_documentais else
                         'disponivel' if documento.valor else 'invalido' if 'DOCUMENTO_INVALIDO' in documento.codigos else 'ausente')
                         if documento else 'ausente',
                        'telefone': bool(pessoa and pessoa.contato.telefones),
                        'email': bool(pessoa and pessoa.contato.emails)},
            'pendencias_documentais': pendencias_documentais,
            'alertas_cadastrais': sorted(set((list(documento.codigos) if documento and not documento.bloqueante else []) +
                [o.codigo for o in efetivas if not o.bloqueante and o.registro_id == u.id and o.codigo in (
                    'DIVERGENCIA_NOME_ENTRE_FONTES','MARCADOR_ADMINISTRATIVO_NO_CABECALHO','CONTATO_COMPLEMENTADO_DA_INADIMPLENCIA','TELEFONE_SEM_DDD','CONTATOS_EXCEDENTES_PRESERVADOS')])),
            'impedimentos_exportacao_operacional': sorted(set(motivos +
                (['SUBTOTAL_BLOCO_DIVERGENTE'] if reconciliadas_diagnostico else []) + ['EXPORTACAO_OPERACIONAL_INDISPONIVEL'])),
            'anomalia_global_reconciliada': bool(reconciliadas_diagnostico),
            'apto_xlsx_diagnostico': status == 'elegivel',
            'bloqueios': motivos})
        if dados_itajuba:
            original_itajuba = dados_itajuba[b.id]
            decisoes[-1]['documento_financeiro_original'] = original_itajuba['documento']
            decisoes[-1]['evidencia_documental_itajuba'] = {k:original_itajuba[k] for k in
                ('tipo','responsavel','inquilino','papel_inquilino','acordo','ordem','ocorrencia')}
        if b.id in dados_c21:
            original_c21 = dados_c21[b.id]
            decisoes[-1]['lancamento_original_condominio21'] = {k: original_c21[k] for k in
                ('unidade_cabecalho', 'sacado', 'mes_ref', 'vencimento', 'componentes')}
        if perfil['familia'] in ('passaredo', 'forest_hill', 'oma', 'lello_vero', 'bn_planner', 'habitacional_beach', 'condominio21', 'oma_nova_klabin', 'brcondominio_pdf', 'almah_pdf', 'cipa_pdf', 'bcf', 'uniondata', 'basis_debitos', 'condofy_pdf', 'ucondo_pdf', 'meta_pdf'):
            decisoes[-1]['alertas_cadastrais'] = sorted(set(decisoes[-1]['alertas_cadastrais'] + [
                r.codigo for r in lote.ressalvas if r.registro_id in (b.id, u.id)
                and r.codigo.startswith(('PASSAREDO_','OMA_','VERO_','ITAJUBA_','BPQ_','C21_','NK_','BRC_','ALMAH_','CIPA_','BCF_','UNION_','BASIS_','CONDOFY_','UCONDO_','META_')) and r.gravidade != 'informativo']))
        if b.id in dados_beach:
            decisoes[-1]['recibo_original'] = dados_beach[b.id]['recibo_original']
        if escopo_destino and repositorio_vinculos:
            membro=next(m for m in escopo_destino.unidades if m.unidade_id==u.id)
            decisoes[-1]['vinculo_destino']=membro.model_dump(mode='json')
    cotas = projetar_cotas(lote, decisoes, avaliacoes_unidade)
    # Uma cota/unidade vetada não afeta outras unidades; linhas são por boleto.
    for u in lote.unidades:
        ds = [d for d in decisoes if d['unidade_id'] == u.id]
        pessoa = pessoas.get(u.id)
        if pessoa is None:
            continue
        identificacao = identificadores[u.id]
        endereco_atual = pessoa.contato.endereco
        endereco_saida, estado_endereco = preencher_endereco(endereco_atual, padrao_endereco)
        conflitos_endereco, campos_substituidos, alertas_endereco = [], [], []
        if padrao_endereco:
            esperado = padrao_endereco.endereco.model_dump(exclude={'complemento'})
            atual = endereco_atual.model_dump(exclude={'complemento'})
            normal = lambda s: ' '.join(s.split()).casefold()
            conflitos_endereco = [k for k in esperado if esperado[k] and atual[k] and normal(esperado[k]) != normal(atual[k])]
            campos_substituidos = [k for k in esperado if esperado[k] != atual[k]]
            if campos_substituidos and any(atual.values()):
                alertas_endereco.append('ENDERECO_CADASTRADO_PRIORIZADO')
            for d in ds:
                d['alertas_cadastrais'] = sorted(set(d['alertas_cadastrais'] + alertas_endereco))
        enderecos_template[u.id] = {'estado': estado_endereco,
            'alertas': alertas_endereco, 'campos_conflitantes': conflitos_endereco,
            'campos_substituidos': campos_substituidos,
            'politica_aplicacao': POLITICA_ENDERECO_CONDOMINIO if padrao_endereco else 'endereco_da_fonte',
            'endereco_origem': endereco_atual.model_dump(mode='json'),
            'endereco_aplicado': endereco_saida.model_copy(update={'complemento': identificacao['complemento']}).model_dump(mode='json'),
            'evidencia': padrao_endereco.evidencia.model_dump(mode='json') if padrao_endereco else None}
        contato = Contato.model_validate(pessoa.contato.model_dump() | {
            'endereco': endereco_saida.model_dump() | {'complemento': identificacao['complemento']}})
        pessoa_saida = Pessoa.model_validate(pessoa.model_dump() | {'contato': contato})
        base = dict(processamento_id=processamento_id, registro_id=u.id,
                    nm_cedente_cedente=identificacao['nome_cedente'], cedente=identificacao['cedente'], pessoa=pessoa_saida)
        boletos_por_id = {b.id: b for b in lote.boletos if b.unidade_id == u.id}
        ordenadas = sorted(ds, key=lambda d: (boletos_por_id[d['id']].vencimento,
                                              boletos_por_id[d['id']].identificador, d['id']))
        parcela = 0
        for d in ordenadas:
            if d['situacao_financeira'] != 'elegivel_na_simulacao':
                continue
            boleto = boletos_por_id[d['id']]
            base_divida = base
            if boleto.id in pessoas_passaredo:
                responsavel = pessoas_passaredo[boleto.id]
                endereco, _ = preencher_endereco(responsavel.contato.endereco, padrao_endereco)
                contato_passaredo = responsavel.contato.model_copy(update={
                    'endereco': endereco.model_copy(update={'complemento': identificacao['complemento']})})
                base_divida = dict(base, pessoa=responsavel.model_copy(update={'contato': contato_passaredo}))
            parcela_final = None
            if d['situacao'] == 'elegivel':
                parcela += 1
                parcela_final = parcela
            nome_divida = boleto.identificador
            base_rotulo = 'identificador_origem'
            if boleto.id in dados_itajuba:
                nome_divida = rotulo_itajuba(dados_itajuba[boleto.id], boleto.vencimento, parcela_final)
                base_rotulo = 'tipo_documental_itajuba_vencimento_apresentacao'
            elif boleto.id in dados_beach:
                base_rotulo = 'historico_original_beach_parque'
                nome_divida, com_mes = rotulo_beach(dados_beach[boleto.id]['componentes'][0]['historico'], boleto.vencimento, parcela_final)
                if com_mes: base_rotulo += '_vencimento_apresentacao'
            elif boleto.id in originais_passaredo:
                base_rotulo = 'descricao_original_passaredo'
                nome_divida = originais_passaredo[boleto.id]['descricao']
                if perfil['id'] == 'forest_hill':
                    nome_divida, com_mes = rotulo_forest_hill(nome_divida, boleto.vencimento, parcela_final)
                    base_rotulo = 'descricao_original_forest_hill' + ('_vencimento_apresentacao' if com_mes else '')
            elif boleto.id in descricoes_recibos:
                base_rotulo = 'natureza_documental_bbz'
                nome_divida = descricoes_recibos[boleto.id].descricao
                descricao_bbz = descricoes_recibos[boleto.id]
                # Sem cota comprovada ou cota sem competência ("COTA CONDOMINIAL" sem mês).
                if (perfil_saida and perfil_saida.rotulo_divida == 'natureza_bbz_ou_vencimento'
                        and (descricao_bbz.estado != 'comprovada' or descricao_bbz.estado_competencia == 'ausente')):
                    # Decisão do responsável (Panorama, 09/12/2026): sem sufixo de parcela (regra BBZ).
                    base_rotulo = 'vencimento_apresentacao_bbz_descricao_neutra'
                    nome_divida = f'COTA {boleto.vencimento:%m/%Y}'
                if perfil_saida and perfil_saida.sufixo_parcela_bbz and parcela_final:
                    # Decisão do responsável por condomínio (template numerado), não regra BBZ geral.
                    nome_divida = f'{nome_divida} - {parcela_final}'
            elif perfil_saida and perfil_saida.rotulo_divida == 'competencia_cond_ou_vencimento':
                sufixo = f' - {parcela_final}' if parcela_final else ''
                competencia_cond = competencia_cond_unica(boleto)
                if competencia_cond:
                    base_rotulo = 'competencia_documental_cond'
                    ano, mes = competencia_cond.split('-')
                    nome_divida = f'COTA {mes}/{ano}' + sufixo
                else:
                    base_rotulo = 'vencimento_apresentacao'
                    nome_divida = f'COTA {boleto.vencimento:%m/%Y}' + sufixo
            elif perfil_saida and perfil_saida.rotulo_divida == 'natureza_george_v_vencimento':
                from conversor.domain.george_v import natureza_recibo
                base_rotulo = 'natureza_documental_george_v_vencimento_apresentacao'
                nome_divida = (f'{natureza_recibo([i.descricao_original for i in boleto.composicao.itens])} '
                               f'{boleto.vencimento:%m/%Y}' + (f' - {parcela_final}' if parcela_final else ''))
            elif perfil_saida and perfil_saida.rotulo_divida == 'natureza_multa_vencimento':
                from conversor.domain.natureza_multa import natureza_cota_ou_multa
                base_rotulo = 'natureza_cota_ou_multa_vencimento_apresentacao'
                nome_divida = (f'{natureza_cota_ou_multa([i.descricao_original for i in boleto.composicao.itens])} '
                               f'{boleto.vencimento:%m/%Y}' + (
                                   f' - {parcela_final}' if parcela_final and perfil_saida.sufixo_parcela_vencimento else ''))
            elif perfil_saida and perfil_saida.rotulo_divida == 'natureza_c21_logo_competencia' and boleto.competencia:
                from conversor.domain.condominio21_rotulo import rotulo_logo
                ano, mes = boleto.competencia.split('-')
                nome_divida, base_rotulo = rotulo_logo([i.descricao_original for i in boleto.composicao.itens], mes, ano)
                nome_divida += f' - {parcela_final}' if parcela_final else ''
            elif perfil_saida and perfil_saida.rotulo_divida == 'natureza_c21_impressa' and boleto.competencia:
                naturezas = {i.descricao_original for i in boleto.composicao.itens}
                ano, mes = boleto.competencia.split('-')
                if len(naturezas) == 1:
                    base_rotulo, nome_divida = 'natureza_c21_impressa', naturezas.pop()
                else:
                    base_rotulo, nome_divida = 'competencia_comprovada', f'COTA {mes}/{ano}'
            elif perfil_saida and perfil_saida.rotulo_divida == 'natureza_c21_competencia' and boleto.competencia:
                from conversor.domain.condominio21_rotulo import natureza_principal
                ano, mes = boleto.competencia.split('-')
                natureza = natureza_principal([i.descricao_original for i in boleto.composicao.itens])
                base_rotulo = 'natureza_c21_competencia' if natureza else 'competencia_comprovada'
                nome_divida = (f'{natureza} ({mes}/{ano})' if natureza else f'COTA {mes}/{ano}') + (
                    f' - {parcela_final}' if parcela_final else '')
            elif perfil_saida and perfil_saida.rotulo_divida == 'vencimento_apresentacao':
                base_rotulo = 'vencimento_apresentacao'
                nome_divida = f'COTA {boleto.vencimento:%m/%Y}' + (
                    f' - {parcela_final}' if parcela_final and perfil_saida.sufixo_parcela_vencimento else '')
            elif boleto.competencia:
                base_rotulo = 'competencia_comprovada'
                ano,mes = boleto.competencia.split('-')
                nome_divida = f'COTA {mes}/{ano}' + (f' - {parcela_final}' if parcela_final and (
                    perfil_saida is None or perfil_saida.sufixo_parcela_vencimento) else '')
            rotulos_template[boleto.id] = {'rotulo': nome_divida, 'base': base_rotulo,
                'identificador_origem': boleto.identificador, 'competencia': boleto.competencia,
                'vencimento': boleto.vencimento.isoformat(), 'origens': [o.model_dump(mode='json') for o in boleto.origens]}
            divida = DividaExportacao(contrato=identificacao['contrato'], produto=identificacao['produto'],
                nome_divida=nome_divida, parcela=parcela_final or 1, vencimento=boleto.vencimento,
                valor=boleto.composicao.total_original) if boleto.composicao.total_original > 0 else None
            bloqueios = d['bloqueios'] or (['CONDICAO_INDETERMINADA'] if d['situacao'] == 'revisao' else [])
            prever('divida', u, base_divida, decisao=d, divida=divida, bloqueios=bloqueios,parcela_final=parcela_final)
            if d['situacao'] == 'elegivel':
                linhas.append(LinhaExportacao(**base_divida, tipo='divida', divida=divida))
                linhas_info.append({'tipo': 'divida', 'unidade_id': u.id, 'boleto_id': boleto.id})
        cadastral_inequivoca = (perfil['familia'] not in ('passaredo', 'forest_hill') or len({
            originais_passaredo[b.id]['responsavel'] for b in boletos_por_id.values()}) == 1)
        if dados_itajuba:
            cadastral_inequivoca = len({dados_itajuba[b.id]['responsavel'] for b in boletos_por_id.values()}) == 1
        if dados_c21:
            cadastral_inequivoca = len({dados_c21[b.id]['sacado'] for b in boletos_por_id.values()}) == 1
        base_cadastral = base
        if pedido.modo == 'B' and any(d['situacao_financeira'] == 'excluido' for d in ds):
            if perfil['familia'] in ('oma', 'lello_vero', 'bn_planner'):
                pessoal, auditoria_b = associacao_cadastral_b(lote,u,pessoa,ds,pessoas_passaredo,cad,
                    papel_perfil='titular_cadastrado_bbz' if perfil.get('oma_subcondominio') else None)
                associacoes_cadastrais_b.append(auditoria_b)
                if pessoal is not None:
                    endereco_b, _ = preencher_endereco(pessoal.contato.endereco, padrao_endereco)
                    contato_b = pessoal.contato.model_copy(update={'endereco':endereco_b.model_copy(
                        update={'complemento':identificacao['complemento']})})
                    base_cadastral = dict(base,pessoa=pessoal.model_copy(update={'contato':contato_b}))
            if perfil['familia'] == 'habitacional_beach':
                pessoal,decisao_b1 = resolver_linha_cadastral(lote,u,pessoa,ds,pessoas_passaredo,cad)
                decisao_b1['exportada'] = cadastral_inequivoca and any(d['situacao']=='nao_elegivel' for d in ds) and not any(d['situacao']=='revisao' for d in ds)
                decisoes_b1.append(decisao_b1)
                if pessoal is not None:
                    contato_b1 = base['pessoa'].contato.model_copy(update={
                        'telefones':pessoal.contato.telefones,'emails':pessoal.contato.emails,
                        'origem':pessoal.contato.origem})
                    saida_b1 = pessoal.model_copy(update={'nome':base['pessoa'].nome,'contato':contato_b1})
                    base_cadastral = dict(base,pessoa=saida_b1)
            pendencias = [m for d in ds if d['situacao'] == 'revisao' for m in d['bloqueios']]
            if not cadastral_inequivoca:
                pendencias.append('ITAJUBA_RESPONSAVEIS_DISTINTOS_LINHA_CADASTRAL_RETIDA' if dados_itajuba else
                    'C21_SACADOS_DISTINTOS_LINHA_CADASTRAL_RETIDA' if dados_c21 else 'PASSAREDO_RESPONSAVEIS_DISTINTOS_LINHA_CADASTRAL_RETIDA')
            if any(d['situacao'] == 'revisao' and not d['bloqueios'] for d in ds):
                pendencias.append('CONDICAO_INDETERMINADA')
            prever('cadastral', u, base_cadastral, bloqueios=pendencias)
        if pedido.modo == 'B' and cadastral_inequivoca and any(d['situacao'] == 'nao_elegivel' for d in ds) and not any(d['situacao'] == 'revisao' for d in ds):
            linhas.append(LinhaExportacao(**base_cadastral, tipo='cadastral'))
            linhas_info.append({'tipo': 'cadastral', 'unidade_id': u.id})
    output = Path(destino)
    output.mkdir(mode=0o700, parents=True, exist_ok=True)
    if linhas:
        progresso('Gerando o arquivo de teste com as 30 colunas')
        with (repositorio_vinculos.conferir_snapshot(snapshot_vinculos) if snapshot_vinculos else nullcontext()):
            escrever_xlsx(linhas, Template(id='mvp_teste', nome='Universal local', versao='1.1', espaco_final_coluna_27=False),
                          output / 'TESTE_LOCAL_NAO_IMPORTAR.xlsx', data_ref=pedido.data_ref,
                          titulo='TESTE LOCAL DIAGNOSTICO - NAO IMPORTAR - SEM APROVACAO OPERACIONAL')
    aviso_fechamento = ('Habita/VG: o subtotal impresso diverge do VG calculado e repete o total geral. '
        'Reconciliação integral comprovada somente para XLSX DIAGNÓSTICO LOCAL. A ocorrência crítica '
        'original permanece preservada; confira o fechamento. Exportação operacional e importação no CRM proibidas.')
    # Conferência pós-escrita: apenas observa o XLSX, sem recalcular elegibilidade.
    validacao = validar_conversao(
        output / 'TESTE_LOCAL_NAO_IMPORTAR.xlsx',
        registros=(materializar(linha).valores for linha in linhas),
        linhas_info=linhas_info, decisoes=decisoes,
        escopo_destino=escopo_destino,
        unidades_contato_retido=retencoes_vinculos,
    )
    escrever_json(output / 'validacao_conversao.json', validacao)
    # Erro crítico bloqueia o endpoint de download; o artefato fica privado para auditoria.
    manifesto = {'versao': 'manifesto_xlsx_diagnostico@1', 'processamento_id': processamento_id,
        'finalidade': 'DIAGNOSTICO_LOCAL_NAO_IMPORTAR', 'autoriza_cobranca': False,
        'permite_exportacao_operacional': False, 'data_ref': pedido.data_ref.isoformat(), 'modo': pedido.modo,
        'integracao_operacional_aprovada': not diagnostico_exp04_sem_integracao,
        'identificadores_sinteticos_nao_integrar': diagnostico_exp04_sem_integracao,
        'fontes': fontes, 'configuracao_hash': sha256(PERFIS_PATH.read_bytes()).hexdigest(),
        'perfil_saida_sha256': None if diagnostico_exp04_sem_integracao else sha256(saida_bytes).hexdigest(),
        'fechamento_habita': fechamento, 'ocorrencias_criticas_preservadas':
            [o.model_dump(mode='json') for o in ocorrencias if o.bloqueante],
        'enderecos_template': enderecos_template,
        'endereco_condominio': {'administradora_id': perfil['administradora_id'], 'condominio_id': perfil['condominio_id'],
            'origem': origem_endereco, 'cadastrado': padrao_endereco is not None,
            'politica_aplicacao': POLITICA_ENDERECO_CONDOMINIO if padrao_endereco else 'endereco_da_fonte',
            'configuracao': padrao_endereco.model_dump(mode='json') if padrao_endereco else None},
        'aviso': aviso_fechamento if reconciliadas_diagnostico else 'Somente diagnóstico local. Não importar no CRM.',
        'validacao_conversao': {'arquivo': 'validacao_conversao.json', 'estado': validacao['estado']},
        'arquivo': {'nome': 'TESTE_LOCAL_NAO_IMPORTAR.xlsx',
            'sha256': sha256((output / 'TESTE_LOCAL_NAO_IMPORTAR.xlsx').read_bytes()).hexdigest(),
            'linhas_divida': sum(l.tipo == 'divida' for l in linhas),
            'linhas_cadastrais': sum(l.tipo == 'cadastral' for l in linhas),
            'colunas': 30, 'aba': 'Dados'} if linhas else None}
    if perfil.get('identidade_integracao'):
        manifesto['identidade_integracao']=perfil['identidade_integracao']
    if descricoes_recibos:
        d = next(iter(descricoes_recibos.values()))
        manifesto['politica_descricoes'] = {'id': d.politica_id, 'versao': d.politica_versao,
                                          'sha256': d.politica_sha256, 'efeito': 'somente_descricao_e_competencia_documental'}
    resumo = dict(Counter(d['situacao'] for d in decisoes))
    resumo.update(unidades=len(lote.unidades), cotas=len(lote.unidades), boletos=len(lote.boletos),
                  cotas_elegiveis_pela_regua=sum(c['situacao_financeira'] == 'elegivel' for c in cotas),
                  cotas_excluidas_por_veto=sum(c['situacao_financeira'] == 'excluida_por_veto' for c in cotas),
                  cotas_sem_boleto_no_prazo=sum(c['situacao_financeira'] == 'sem_boleto_no_prazo' for c in cotas),
                  cotas_indeterminadas=sum(c['situacao_financeira'] == 'pendente_revisao' for c in cotas),
                  cotas_excluidas_centavo=sum(any(x['regra_id'] == 'tree_centavo' for x in c['causas_veto']) for c in cotas),
                  cotas_excluidas_apontamentos=sum(any(x['regra_id'] in ('tree_apontamento_a','tree_apontamento_aj','tree_apontamento_j') for x in c['causas_veto']) for c in cotas),
                  boletos_selecionados_pela_regua=sum(d['situacao_financeira'] == 'elegivel_na_simulacao' for d in decisoes),
                  boletos_nao_selecionados_prazo=sum(d['motivo_selecao'] == 'prazo_nao_atingido' for d in decisoes),
                  boletos_excluidos_por_veto=sum(d['veto_coletivo'] for d in decisoes),
                  cotas_retidas=sum(c['retida_tecnicamente'] for c in cotas),
                  boletos_retidos=sum(d['situacao'] == 'revisao' for d in decisoes),
                  dividas_efetivamente_geradas=sum(l.tipo == 'divida' for l in linhas),
                  elegiveis_pela_regua=sum(d['situacao_financeira'] == 'elegivel_na_simulacao' for d in decisoes),
                  nao_elegiveis_pela_regua=sum(d['situacao_financeira'] == 'excluido' for d in decisoes),
                  indeterminadas_pela_regua=sum(d['situacao_financeira'] not in ('elegivel_na_simulacao', 'excluido') for d in decisoes),
                  cadastros_adicionais=sum(l.tipo == 'cadastral' for l in linhas),
                  linhas_teste=len(linhas), ocorrencias=len(ocorrencias))
    resumo['anomalias_globais_reconciliadas_diagnostico'] = int(bool(reconciliadas_diagnostico))
    if perfil.get('zero_original_cadastral'):
        resumo['boletos_nao_selecionados_zero'] = sum(d['motivo_selecao']=='valor_original_zero' for d in decisoes)
    resultado = {'id': processamento_id, 'condominio': perfil['nome'], 'perfil': perfil['id'],
        'administradora_id': perfil['administradora_id'], 'condominio_id': perfil['condominio_id'],
        'administradora': perfil['administradora'], 'reconhecimento': 'identificado_para_diagnostico',
        'formato_homologado_producao': False, 'data_ref': pedido.data_ref.isoformat(), 'modo': pedido.modo,
        'origem_execucao': origem, 'configuracao_hash': sha256(PERFIS_PATH.read_bytes()).hexdigest(),
        'configuracao_versao': config.versao, 'vigente_de': perfil['vigente_de'], 'vigente_ate': None,
        'aprovacao_formal_plano': False, 'autoriza_cobranca': False,
        'permite_exportacao_operacional': False, 'fontes': fontes, 'resumo': resumo,
        'registros_historicos_carregados': len(historico or ()),
        'historico_tecnico': {'estado': estado_historico, 'registros_carregados': len(historico or ()),
            'aviso': ('Sem histórico anterior: análise limitada aos documentos enviados; não comprova ausência de pendências anteriores.'
                      if estado_historico == 'nao_disponivel' else 'Histórico vinculado ou verificação de integridade registrada.')},
        'previa_template': {'colunas': list(Template(id='previa', nome='Universal', versao='1.1', espaco_final_coluna_27=False).cabecalhos_fisicos),
                           'linhas': previa, 'somente_conferencia': True, 'exportacao_operacional': False},
        'politica_cadastral': 'cadastro_por_unidade@2',
        'associacoes_cadastrais_modo_b': associacoes_cadastrais_b,
        'codificacao_template': {'perfil_id': perfil_saida.id if perfil_saida and not diagnostico_exp04_sem_integracao else None,
            'versao': perfil_saida.versao if perfil_saida and not diagnostico_exp04_sem_integracao else None,
            'configuracao_sha256': None if diagnostico_exp04_sem_integracao else sha256(saida_bytes).hexdigest(),
            'uso': ('diagnostico_com_identificadores_sinteticos_nao_integrar' if diagnostico_exp04_sem_integracao
                    else 'diagnostico_nao_operacional'),
            'evidencia': perfil_saida.evidencia.model_dump(mode='json') if perfil_saida and not diagnostico_exp04_sem_integracao else None,
            'unidades': identificadores, 'pendentes': sum(i['estado'] == 'provisorio' for i in identificadores.values())},
        'reavaliacoes_historicas': reavaliacoes,
        'rotulos_template': rotulos_template, 'enderecos_template': enderecos_template,
        'endereco_condominio': manifesto['endereco_condominio'],
        'fechamento_habita': fechamento, 'manifesto_diagnostico': manifesto,
        'avisos': perfil['ressalvas'] + ['Prévia diagnóstica; não homologada para produção.',
            *(['Relatório de validação com identificadores sintéticos EXP04_NAO_INTEGRAR_; integração operacional pendente.']
              if diagnostico_exp04_sem_integracao else []),
            'Codificação de integração apenas para teste; unidades sem mapa explícito conservam identificadores provisórios. Importação no easyCollector não homologada.',
            'Competências ausentes permanecem ausentes; nenhum dado pessoal é inventado.'] +
            ([aviso_fechamento] if reconciliadas_diagnostico else []),
        'cotas': cotas, 'hierarquia': 'condominio_bloco_unidade_cota_boletos_componentes@1',
        'decisoes': decisoes, 'linhas_teste': linhas_info,
        'ocorrencias': [o.model_dump(mode='json') for o in ocorrencias],
        'arquivo_teste_disponivel': bool(linhas) and validacao['estado'] != 'erro_critico',
        'validacao_conversao': validacao, 'comparacao': None}
    if perfil['id'] == 'do_it_pinheiros':
        resultado['cadastro_do_it_pinheiros'] = {
            'fornecido': cad is not None,
            'associacoes_comprovadas': associacoes_doit.get('ASSOCIACAO_INDIVIDUAL_COMPROVADA', 0),
            'associacoes_retidas': sum(v for k,v in associacoes_doit.items()
                                       if k != 'ASSOCIACAO_INDIVIDUAL_COMPROVADA')}
    if perfil['id'] == 'panorama_diadema_club' and cadastro_nao_reconhecido:
        resultado['cadastro_panorama_diadema_club'] = {
            'fornecido': True, 'reconhecido': False,
            'associacoes_retidas': len(lote.unidades)}
    identidade_portal = (cadastro_bbz or {}).get('identidade_documental') or {}
    if identidade_portal.get('formato') == FORMATO_CADASTRO_WEBMINIO:
        # Lista do portal: o nome comparado indica se o cadastrado ainda é o mesmo
        # responsável do financeiro; contatos só seguem quando unidade e nome conferem.
        auditoria_portal = cadastro_bbz['unidades']
        estados_portal = Counter(i['estado'] for i in auditoria_portal.values())
        chaves_unidades = {u.id: u.chave_normalizada for u in lote.unidades}
        boletos_unidade = Counter(b.unidade_id for b in lote.boletos)
        revisao_portal = [{'unidade': chaves_unidades[uid], 'motivo': 'TITULAR_DIVERGENTE_ENTRE_FONTES',
            'responsavel_inadimplencia': i['financeiro_original']['nome'],
            'responsavel_cadastro': i['cadastro_original']['nome'], 'lancamentos': boletos_unidade[uid]}
            for uid, i in auditoria_portal.items() if 'TITULAR_DIVERGENTE_ENTRE_FONTES' in i['motivos']]
        resumo_portal = cadastro_bbz['resumo']
        resultado['cadastro_' + perfil['id']] = {
            'fornecido': True, 'reconhecido': True, 'formato': FORMATO_CADASTRO_WEBMINIO,
            'identidade': 'titulo_documento_portal', 'impresso_em_original': identidade_portal['impresso_em_original'],
            'unidades_cadastrais_lidas': resumo_portal['unidades_cadastrais_lidas'],
            'unidades_financeiras_localizadas': resumo_portal.get('unidades_financeiras_localizadas', 0),
            'associacoes_vinculadas': estados_portal['vinculado'], 'associacoes_retidas': estados_portal['associacao_retida'],
            'titulares_divergentes': len(revisao_portal), 'unidades_sem_cadastro': estados_portal['sem_cadastro'],
            'telefones_aproveitados': resumo_portal.get('telefones_aproveitados', 0),
            'emails_aproveitados': resumo_portal.get('emails_aproveitados', 0),
            'documentos': 'NAO_INFORMADOS_NA_FONTE',
            'limite': 'Lista do portal sem CPF/CNPJ, código do condomínio ou papel; impressão não comprova titularidade atual.'}
        resultado['revisao_cadastral_' + perfil['id']] = revisao_portal
    if perfil['familia']=='habitacional_beach' and pedido.modo=='B':
        resultado['modo_b_cadastral_beach_parque'] = manifesto['modo_b_cadastral_beach_parque'] = {
            'politica':POLITICA_B1, 'politica_a1':resumo_passaredo['politica'],
            'decisoes':decisoes_b1}
    if resumo_passaredo is not None:
        resultado['politica_cadastral'] = resumo_passaredo['politica']
        chave_cadastro = 'cadastro_' + perfil['id']
        resultado[chave_cadastro] = manifesto[chave_cadastro] = resumo_passaredo
        resultado['revisao_cadastral_' + perfil['id']] = revisao_passaredo
        resultado['identificacao_condominio'] = perfil['identificacao_diagnostica']
    if escopo_destino:
        dados_escopo = escopo_destino.model_dump(mode='json')
        dados_escopo['sha256_conteudo'] = hash_modelo(escopo_destino)
        resultado['escopo_destino'] = dados_escopo
        manifesto['escopo_destino'] = {'arquivo': 'escopo_destino.json',
            'sha256_conteudo': dados_escopo['sha256_conteudo'],
            'unidades_comprovadas': len(escopo_destino.permitidas),
            'unidades_pendentes': len(escopo_destino.unidades)-len(escopo_destino.permitidas)}
        if escopo_destino.regra_bloco:
            manifesto['escopo_destino']['regra_bloco'] = {
                'id': escopo_destino.regra_bloco.id, 'versao': escopo_destino.regra_bloco.versao,
                'sha256': escopo_destino.regra_bloco.sha256, 'blocos': list(escopo_destino.regra_bloco.blocos),
                'unidades_incluidas': sum(1 for u in escopo_destino.unidades if u.regra_bloco_sha256)}
        if snapshot_vinculos or repositorio_vinculos:
            manifesto['escopo_destino']['cadastro_persistente']={k:dados_escopo.get(k)for k in
                ('cadastro_revisao','cadastro_sha256','resumo_cadastro','erro_cadastro')}
        escrever_json(output/'escopo_destino.json', dados_escopo)
    if perfil.get('informar_ausencia_cadastro'):
        resultado['cadastro_complementar'] = manifesto['cadastro_complementar'] = {
            'estado': 'fornecido' if cadastro else 'nao_fornecido',
            'codigo': None if cadastro else 'CADASTRO_GERAL_NAO_FORNECIDO',
            'ausencia_nao_e_falha_de_leitura_nem_conflito': True}
    if referencia:
        progresso('Comparando com a referência, sem ajustar os dados')
        try:
            resultado['comparacao'] = comparar_referencia(referencia, lote, {d['id']: d for d in decisoes}, mapeamento_referencia, identificadores,
                permitir_aba_historica=familia_bbz,recibos_individuais=familia_bbz)
        except ErroLeitura as erro:
            resultado['comparacao'] = {'resumo': {'referencia_nao_avaliavel': 1}, 'linhas': [],
                'codigo': erro.codigo, 'referencia_nao_e_gabarito_absoluto': True,
                'limite': 'Não foi possível confrontar esta referência. A análise do relatório e os bloqueios permanecem preservados.'}
        resultado['fontes'].append({'papel': 'referencia', 'sha256': sha256(referencia).hexdigest()})
        if familia_bbz:
            resultado['comparacao']['contrato_atual']=classificar_historico(referencia,
                linhas=linhas,linhas_info=linhas_info,identificadores=identificadores,
                comparacao=resultado['comparacao'],modo=pedido.modo,descricoes=descricoes_recibos)
    if perfil.get('identidade_integracao'):
        resultado['identidade_integracao']=perfil['identidade_integracao']
    if descricoes_recibos:
        resultado['politica_descricoes'] = manifesto['politica_descricoes']
        resultado['descricoes_recibos'] = {id_: d.model_dump(mode='json') for id_, d in descricoes_recibos.items()}
    if cadastro_bbz is not None:
        resultado['cadastro_bbz']=cadastro_bbz
        manifesto['cadastro_bbz']={'politica':cadastro_bbz['politica'],'resumo':cadastro_bbz['resumo']}
        for d in decisoes:
            c=cadastro_bbz['unidades'][d['unidade_id']];d['associacao_cadastral']=c
            if c.get('conflitos_referencia'):
                codigo='BBZ_DOCUMENTO_HISTORICO_CONFLITANTE_ASSOCIACAO_RETIDA'
                d['contato']['documento']='revisao'
                d['documento']['estado']=[codigo]
                d['pendencias_documentais']=sorted(set(d['pendencias_documentais']+[codigo]))
                d['alertas_cadastrais']=sorted(set(d['alertas_cadastrais']+[codigo]))
                d['impedimentos_exportacao_operacional']=sorted(set(d['impedimentos_exportacao_operacional']+[codigo]))
        escrever_json(output/'cadastro_bbz_original.json',cad.model_dump(mode='json'))
        manifesto['cadastro_bbz']['sha256_canonico']=sha256((output/'cadastro_bbz_original.json').read_bytes()).hexdigest()
    if lote_extraido is not None:
        caminho_extraido = output / 'canonico_extraido.json'
        escrever_json(caminho_extraido, lote_extraido.model_dump(mode='json'))
        manifesto['canonico_extraido'] = {'nome': caminho_extraido.name,
                                         'sha256': sha256(caminho_extraido.read_bytes()).hexdigest()}
    if perfil['familia'] == 'lello_vero' and cad is not None:
        caminho_cadastro = output / 'cadastro_vero_original.json'
        escrever_json(caminho_cadastro, cad.model_dump(mode='json'))
        manifesto['evidencia_cadastral'] = {'arquivo':caminho_cadastro.name,
            'sha256':sha256(caminho_cadastro.read_bytes()).hexdigest(),
            'participantes_individuais':len(cad.pessoas), 'persistencia_permanente':False}
    escrever_json(output / 'manifesto_diagnostico.json', manifesto)
    escrever_json(output / 'auditoria.json', resultado)
    escrever_json(output / 'canonico.json', lote.model_dump(mode='json'))
    return resultado
