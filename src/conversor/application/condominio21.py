"""Condomínio21 (OTAC): sacado por boleto e cadastro de proprietários associado por nome.

Política (decisão do responsável, 11/12/2026): o cadastro não tem unidade; a pessoa é
associada ao sacado de cada boleto somente por nome idêntico (normalizado) e único no
cadastro. Nome repetido com documentos distintos, documento conflitante ou lista de
responsáveis retém a associação individual (alerta), preserva evidências e não altera
elegibilidade. Leva CPF/CNPJ, telefones e e-mails comprovados.
"""
from collections import Counter, defaultdict

from conversor.domain.canonical import Contato, EvidenciaDocumento, Pessoa, RessalvaLeitura, documento_validado
from conversor.domain.recognition import normalizar_assinatura
from conversor.readers.condominio21_pdf import originais
from conversor.readers.text_support import ErroLeitura, id_estavel
from .passaredo_cadastro import responsabilidade_multipla_sem_vinculo_empresarial

POLITICA = 'condominio21_nome_identico_unico_por_sacado@1'


def _juntar(registros):
    """Registros do mesmo nome: um documento válido e contatos sem repetição."""
    documentos = {r.documento for r in registros if r.documento is not None and documento_validado(r.documento)}
    telefones, emails = [], []
    for r in registros:
        telefones += [t for t in r.telefones if t not in telefones]
        emails += [e for e in r.emails if e not in emails]
    return documentos, tuple(telefones[:5]), tuple(emails[:3])


def associar(lote, cadastro=None):
    dados = originais(lote)
    ressalvas = list(lote.ressalvas)
    stats, detalhes, revisao = Counter(), {}, set()
    por_nome = defaultdict(list)
    if cadastro is not None:
        if cadastro.boletos or cadastro.unidades:
            raise ErroLeitura('CADASTRO_NAO_PODE_CRIAR_BOLETOS')
        for r in cadastro.registros:
            por_nome[normalizar_assinatura(r.nome)].append(r)
    pessoas, unidade_pessoa = {}, {}
    for b in lote.boletos:
        sacado = dados[b.id]['sacado']
        p = Pessoa(id=id_estavel('sacado_condominio21', b.unidade_id, sacado), unidade_id=b.unidade_id, nome=sacado,
                   origem=b.origens[0], relacao_unidade='sacado_informado_na_inadimplencia')
        codigo = None
        registros = por_nome.get(normalizar_assinatura(sacado), []) if cadastro is not None else []
        if cadastro is None or not registros:
            stats['lancamentos_sem_cadastro'] += 1
        else:
            documentos, telefones, emails = _juntar(registros)
            if len(documentos) > 1:
                codigo = 'C21_NOME_REPETIDO_COM_DOCUMENTOS_DISTINTOS_NO_CADASTRO'
            elif responsabilidade_multipla_sem_vinculo_empresarial(sacado, tuple(
                    EvidenciaDocumento(documento=d, origem=registros[0].origem, titular_id=p.id) for d in documentos)):
                codigo = 'C21_RESPONSAVEL_MULTIPLO_DOCUMENTO_RETIDO'
            else:
                documento = next(iter(documentos), None)
                origem_doc = next((r.origem for r in registros if r.documento == documento), None) if documento else None
                p = p.model_copy(update={
                    'documento': documento, 'documento_origem': origem_doc,
                    'evidencias_documentais': (EvidenciaDocumento(documento=documento, origem=origem_doc, titular_id=p.id),)
                    if documento else (),
                    'contato': Contato(telefones=telefones, emails=emails, origem=registros[0].origem)})
                stats['associacoes_concordantes'] += 1
                stats['documentos_validos_vinculados'] += documento is not None
            if codigo:
                revisao.add(b.unidade_id)
                stats['associacoes_retidas'] += 1
                ressalvas.append(RessalvaLeitura(codigo=codigo, registro_id=b.id,
                    origens=(p.origem, registros[0].origem), valores_originais=(sacado,)))
                detalhe = detalhes.setdefault((b.unidade_id, sacado, codigo), {
                    'unidade': dados[b.id]['unidade_cabecalho'], 'motivo': codigo, 'lancamentos': 0})
                detalhe['lancamentos'] += 1
        pessoas[b.id] = p
        # Linha cadastral (modo B): a primeira pessoa do sacado inicial da unidade.
        unidade_pessoa.setdefault(b.unidade_id, p)
    pessoas_lote = tuple(unidade_pessoa[p.unidade_id] if p.unidade_id in unidade_pessoa
                         and unidade_pessoa[p.unidade_id].id == p.id else p for p in lote.pessoas)
    resumo = {k: stats[k] for k in ('lancamentos_sem_cadastro', 'associacoes_concordantes',
                                     'documentos_validos_vinculados', 'associacoes_retidas')}
    resumo.update(politica=POLITICA, unidades_em_revisao=len(revisao), fornecido=cadastro is not None,
                  registros_no_cadastro=len(cadastro.registros) if cadastro is not None else 0,
                  documentos_rejeitados_no_cadastro=sum(r.codigo == 'C21_CADASTRO_DOCUMENTO_INVALIDO_NAO_ATRIBUIDO'
                                                        for r in cadastro.ressalvas) if cadastro is not None else 0,
                  telefones_rejeitados_no_cadastro=sum(r.codigo == 'C21_CADASTRO_TELEFONE_INVALIDO_NAO_ATRIBUIDO'
                                                       for r in cadastro.ressalvas) if cadastro is not None else 0,
                  nomes_financeiros_preservados=True)
    return (lote.model_copy(update={'ressalvas': tuple(ressalvas), 'pessoas': pessoas_lote}), pessoas, resumo,
            list(detalhes.values()))


POLITICA_CONTATOS = 'condominio21_contatos_por_bloco_apartamento@1'


def associar_contatos(lote, cadastro, *, condominio_impresso=False):
    """Contatos por bloco/apartamento: planilha sem condomínio impresso (perfil que declara o formato) ou
    "Unidades por Proprietários/Locatários" do Condomínio21 (condomínio impresso; só o Proprietário).

    Vínculo pela unidade impressa no relatório ("BB-AAA"), igual à da planilha. O nome financeiro
    (sacado) é preservado; nome diferente na planilha fica como informativo. Documento só quando a
    unidade tem um único documento válido; documentos distintos retêm a associação (alerta).
    """
    dados = originais(lote)
    if cadastro.boletos or cadastro.unidades:
        raise ErroLeitura('CADASTRO_NAO_PODE_CRIAR_BOLETOS')
    ressalvas = list(lote.ressalvas)
    stats, detalhes, revisao = Counter(), {}, set()
    por_unidade = defaultdict(list)
    for r in cadastro.registros:
        por_unidade[r.unidade].append(r)
    pessoas, unidade_pessoa, nomes_avisados = {}, {}, set()
    for b in lote.boletos:
        sacado, cabecalho = dados[b.id]['sacado'], dados[b.id]['unidade_cabecalho']
        p = Pessoa(id=id_estavel('sacado_condominio21', b.unidade_id, sacado), unidade_id=b.unidade_id, nome=sacado,
                   origem=b.origens[0], relacao_unidade='sacado_informado_na_inadimplencia')
        registros = por_unidade.get(cabecalho, [])
        if not registros:
            stats['lancamentos_sem_cadastro'] += 1
        else:
            documentos, telefones, emails = _juntar(registros)
            if len(documentos) > 1:
                revisao.add(b.unidade_id)
                stats['associacoes_retidas'] += 1
                codigo = 'C21_CONTATOS_DOCUMENTOS_DISTINTOS_NA_UNIDADE'
                ressalvas.append(RessalvaLeitura(codigo=codigo, registro_id=b.id,
                    origens=(p.origem, registros[0].origem), valores_originais=(cabecalho,)))
                detalhe = detalhes.setdefault((b.unidade_id, codigo), {'unidade': cabecalho, 'motivo': codigo,
                                                                        'lancamentos': 0})
                detalhe['lancamentos'] += 1
            else:
                documento = next(iter(documentos), None)
                origem_doc = next((r.origem for r in registros if r.documento == documento), None) if documento else None
                p = p.model_copy(update={
                    'documento': documento, 'documento_origem': origem_doc,
                    'evidencias_documentais': (EvidenciaDocumento(documento=documento, origem=origem_doc, titular_id=p.id),)
                    if documento else (),
                    'contato': Contato(telefones=telefones, emails=emails, origem=registros[0].origem)})
                stats['associacoes_concordantes'] += 1
                stats['documentos_validos_vinculados'] += documento is not None
                if (normalizar_assinatura(sacado) not in {normalizar_assinatura(r.nome) for r in registros}
                        and (b.unidade_id, sacado) not in nomes_avisados):
                    nomes_avisados.add((b.unidade_id, sacado))
                    stats['nomes_divergentes_informativos'] += 1
                    ressalvas.append(RessalvaLeitura(codigo='C21_CONTATOS_NOME_DIFERENTE_DO_SACADO', gravidade='informativo',
                        registro_id=b.unidade_id, origens=(p.origem, registros[0].origem),
                        valores_originais=(sacado,) + tuple(r.nome for r in registros)))
        pessoas[b.id] = p
        unidade_pessoa.setdefault(b.unidade_id, p)
    pessoas_lote = tuple(unidade_pessoa[p.unidade_id] if p.unidade_id in unidade_pessoa
                         and unidade_pessoa[p.unidade_id].id == p.id else p for p in lote.pessoas)
    if not condominio_impresso:
        ressalvas.append(RessalvaLeitura(codigo='C21_CONTATOS_SEM_CONDOMINIO_IMPRESSO', gravidade='informativo',
            origens=(cadastro.registros[0].origem,), valores_originais=(
                'planilha aceita pelo perfil comprovado no relatório financeiro do mesmo envio',)))
    resumo = {k: stats[k] for k in ('lancamentos_sem_cadastro', 'associacoes_concordantes',
                                     'documentos_validos_vinculados', 'associacoes_retidas',
                                     'nomes_divergentes_informativos')}
    resumo.update(politica=POLITICA_CONTATOS, unidades_em_revisao=len(revisao), fornecido=True,
                  registros_no_cadastro=len(cadastro.registros),
                  documentos_rejeitados_no_cadastro=sum(r.codigo == 'CONTATOS_DOCUMENTO_INVALIDO_NAO_ATRIBUIDO'
                                                        for r in cadastro.ressalvas),
                  telefones_rejeitados_no_cadastro=sum(r.codigo == 'CONTATOS_TELEFONE_INVALIDO_NAO_ATRIBUIDO'
                                                       for r in cadastro.ressalvas),
                  nomes_financeiros_preservados=True)
    return (lote.model_copy(update={'ressalvas': tuple(ressalvas), 'pessoas': pessoas_lote}), pessoas, resumo,
            list(detalhes.values()))
