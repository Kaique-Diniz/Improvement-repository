"""Nattur Nova Klabin: responsável financeiro associado a proprietário do cadastro.

Política (decisões do responsável, 11/12/2026): bloco A = PRAÇA, B = AQUÁRIO; na mesma
unidade, somente pessoa com função Proprietário e nome idêntico (normalizado) ao responsável
da inadimplência. Inquilino nunca é usado. Registros repetidos da mesma pessoa somam
contatos; documentos válidos distintos ou lista de responsáveis retêm a associação com
alerta, sem alterar elegibilidade. Leva CPF/CNPJ, telefones e e-mails.
"""
from collections import Counter

from conversor.domain.canonical import Contato, EvidenciaDocumento, Pessoa, RessalvaLeitura, documento_validado
from conversor.domain.nova_klabin import BLOCOS_CADASTRO
from conversor.domain.recognition import normalizar_assinatura
from conversor.readers.oma_xlsx import originais
from conversor.readers.text_support import ErroLeitura, id_estavel
from .passaredo_cadastro import responsabilidade_multipla_sem_vinculo_empresarial

POLITICA = 'nova_klabin_proprietario_nome_identico_na_unidade@1'


def associar(lote, cadastro=None):
    dados = originais(lote)
    unidades = {u.id: u for u in lote.unidades}
    ressalvas = list(lote.ressalvas)
    stats, revisao, detalhes = Counter(), set(), {}
    por_unidade = {}
    if cadastro is not None:
        if cadastro.boletos or cadastro.unidades:
            raise ErroLeitura('CADASTRO_NAO_PODE_CRIAR_BOLETOS')
        for r in cadastro.registros:
            por_unidade.setdefault((r.bloco, r.unidade), []).append(r)
    pessoas = {}
    for b in lote.boletos:
        u, responsavel = unidades[b.unidade_id], dados[b.id]['responsavel']
        p = Pessoa(id=id_estavel('responsavel_nova_klabin', u.id, responsavel), unidade_id=u.id, nome=responsavel,
                   origem=b.origens[0], relacao_unidade='responsavel_informado_na_inadimplencia')
        chave = (BLOCOS_CADASTRO.get(u.bloco_original), u.unidade_original)
        mesmos = [r for r in por_unidade.get(chave, []) if r.funcao == 'Proprietário'
                  and normalizar_assinatura(r.nome) == normalizar_assinatura(responsavel)]
        codigo = None
        if cadastro is None or chave not in por_unidade:
            stats['lancamentos_sem_cadastro'] += 1
        elif not mesmos:
            codigo = 'NK_RESPONSAVEL_NAO_E_PROPRIETARIO_COM_NOME_IDENTICO'
        else:
            documentos = {r.documento for r in mesmos if r.documento is not None and documento_validado(r.documento)}
            if len(documentos) > 1:
                codigo = 'NK_DOCUMENTOS_CONFLITANTES_NO_CADASTRO'
            elif responsabilidade_multipla_sem_vinculo_empresarial(responsavel, tuple(
                    EvidenciaDocumento(documento=d, origem=mesmos[0].origem, titular_id=p.id) for d in documentos)):
                codigo = 'NK_RESPONSAVEL_MULTIPLO_DOCUMENTO_RETIDO'
            else:
                documento = next(iter(documentos), None)
                origem_doc = next((r.origem for r in mesmos if r.documento == documento), None) if documento else None
                telefones, emails = [], []
                for r in mesmos:
                    telefones += [t for t in r.telefones if t not in telefones]
                    emails += [e for e in r.emails if e not in emails]
                p = p.model_copy(update={
                    'documento': documento, 'documento_origem': origem_doc,
                    'evidencias_documentais': (EvidenciaDocumento(documento=documento, origem=origem_doc,
                                                                  titular_id=p.id),) if documento else (),
                    'contato': Contato(telefones=tuple(telefones[:5]), emails=tuple(emails[:3]), origem=mesmos[0].origem)})
                stats['associacoes_concordantes'] += 1
                stats['documentos_validos_vinculados'] += documento is not None
        if codigo:
            revisao.add(u.id)
            stats['associacoes_retidas'] += 1
            origens = (p.origem,) + tuple(r.origem for r in (mesmos or por_unidade[chave])[:1])
            ressalvas.append(RessalvaLeitura(codigo=codigo, registro_id=b.id, origens=origens,
                                             valores_originais=(responsavel,)))
            detalhe = detalhes.setdefault((u.id, codigo), {'unidade': f'{u.bloco_original}/{u.unidade_original}',
                                                           'motivo': codigo, 'lancamentos': 0})
            detalhe['lancamentos'] += 1
        pessoas[b.id] = p
    resumo = {k: stats[k] for k in ('lancamentos_sem_cadastro', 'associacoes_concordantes',
                                     'documentos_validos_vinculados', 'associacoes_retidas')}
    resumo.update(politica=POLITICA, unidades_em_revisao=len(revisao), fornecido=cadastro is not None,
                  registros_no_cadastro=len(cadastro.registros) if cadastro is not None else 0,
                  nomes_financeiros_preservados=True)
    # Linha cadastral (modo B): a pessoa associada substitui a do cabeçalho somente se for a mesma
    # responsável (mesmo nome); nunca mistura pessoas de unidades distintas.
    por_unidade_pessoa = {}
    for b in lote.boletos:
        q = pessoas[b.id]
        if q.contato.telefones or q.contato.emails or q.documento:
            por_unidade_pessoa.setdefault(b.unidade_id, q)
    pessoas_lote = tuple(por_unidade_pessoa[x.unidade_id] if x.unidade_id in por_unidade_pessoa and
                         normalizar_assinatura(por_unidade_pessoa[x.unidade_id].nome) == normalizar_assinatura(x.nome)
                         else x for x in lote.pessoas)
    return (lote.model_copy(update={'ressalvas': tuple(ressalvas), 'pessoas': pessoas_lote}), pessoas, resumo,
            list(detalhes.values()))
