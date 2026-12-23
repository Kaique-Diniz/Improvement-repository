"""CIPA: associação do "Relatorio de Condomino" ao relatório de devedores.

O financeiro traz o nome do condômino por unidade; o cadastro traz uma ficha por pessoa, com
uma ou mais unidades (às vezes vários condôminos na mesma unidade). Política (templates de
outubro e dezembro/2026 do Soho Residence): na MESMA unidade, a única ficha cujo nome é igual ao
do financeiro (sem acentos, caixa e espaços) fornece CPF/CNPJ, telefones e e-mails. Nenhuma
ficha com esse nome, ou mais de uma com documentos distintos, retém a associação individual
(alerta por título) sem alterar elegibilidade; o nome financeiro é sempre mantido. Fichas de
outros condôminos da unidade ficam só na auditoria, sem transferência.
"""
from collections import Counter
import unicodedata

from conversor.domain.canonical import Pessoa, RessalvaLeitura, documento_validado
from conversor.readers.text_support import ErroLeitura

POLITICA = 'cipa_nome_e_unidade_comprovados@1'


def _nome(texto):
    sem_acento = unicodedata.normalize('NFKD', texto).encode('ascii', 'ignore').decode()
    return ' '.join(sem_acento.split()).casefold()


def associar(lote, cadastro=None, *, prefixo='CIPA', politica=POLITICA, chave_nome=_nome, ficha_elegivel=None,
             mesclar_contato=None):
    """Também usada pela BCF (prefixo, comparação de nome, papéis elegíveis e mescla de contatos próprios)."""
    if cadastro is not None and cadastro.boletos:
        raise ErroLeitura('CADASTRO_NAO_PODE_CRIAR_BOLETOS')
    financeiras = {p.unidade_id: p for p in lote.pessoas}
    unidades_cadastro = {u.id for u in cadastro.unidades} if cadastro is not None else set()
    fichas = {}
    for p in (cadastro.pessoas if cadastro is not None else ()):
        if ficha_elegivel is None or ficha_elegivel(p):
            fichas.setdefault(p.unidade_id, []).append(p)
    ressalvas, stats, detalhes, por_unidade = list(lote.ressalvas), Counter(), [], {}
    for u in lote.unidades:
        atual = financeiras[u.id]
        codigo = None
        if u.id not in unidades_cadastro:
            codigo = prefixo + '_UNIDADE_SEM_CADASTRO'
        else:
            iguais = [p for p in fichas.get(u.id, ()) if chave_nome(p.nome) == chave_nome(atual.nome)]
            documentos = {documento_validado(e.documento) for p in iguais for e in p.evidencias_documentais
                          if documento_validado(e.documento)}
            if not iguais:
                codigo = prefixo + '_CADASTRO_SEM_FICHA_DO_CONDOMINO'
            elif len(iguais) > 1 and (len(documentos) > 1 or len({p.contato.model_dump_json() for p in iguais}) > 1):
                codigo = prefixo + '_CADASTRO_FICHAS_HOMONIMAS_DIVERGENTES'
            else:
                ficha = iguais[0]
                contato = mesclar_contato(atual.contato, ficha.contato) if mesclar_contato else ficha.contato
                atual = Pessoa.model_validate(ficha.model_dump() | {'contato': contato.model_dump()} | {
                    'id': atual.id, 'nome': atual.nome, 'origem': atual.origem, 'relacao_unidade': 'condomino_nome_e_unidade_comprovados',
                    'evidencias_documentais': tuple(e.model_copy(update={'titular_id': atual.id})
                                                    for e in ficha.evidencias_documentais)})
                stats['unidades_associadas'] += 1
                stats['documentos_validos_vinculados'] += atual.documento is not None
                stats['documentos_invalidos_preservados'] += bool(ficha.evidencias_documentais) and atual.documento is None
                if len(fichas[u.id]) > 1 or (ficha_elegivel is not None and len(
                        [p for p in cadastro.pessoas if p.unidade_id == u.id]) > len(fichas[u.id])):
                    stats['unidades_com_outros_condominos_nao_transferidos'] += 1
                ressalvas.append(RessalvaLeitura(codigo=prefixo + '_CADASTRO_ASSOCIADO_POR_NOME_E_UNIDADE', gravidade='informativo',
                    registro_id=u.id, origens=(u.origem, ficha.origem)))
        if codigo:
            # Alerta por título: retém só a associação individual, sem alterar elegibilidade.
            ressalvas += [RessalvaLeitura(codigo=codigo, registro_id=b.id, origens=(u.origem,),
                                          valores_originais=(u.unidade_original,))
                          for b in lote.boletos if b.unidade_id == u.id]
            detalhes.append({'unidade_id': u.id, 'unidade': u.unidade_original, 'bloco': u.bloco_original, 'motivo': codigo})
        por_unidade[u.id] = atual
    pessoas = {b.id: por_unidade[b.unidade_id] for b in lote.boletos}
    resumo = {'politica': politica, 'fornecido': cadastro is not None,
              'unidades_associadas': stats['unidades_associadas'],
              'documentos_validos_vinculados': stats['documentos_validos_vinculados'],
              'documentos_invalidos_preservados': stats['documentos_invalidos_preservados'],
              'unidades_com_outros_condominos_nao_transferidos': stats['unidades_com_outros_condominos_nao_transferidos'],
              'unidades_em_revisao': len(detalhes),
              'fichas_no_cadastro': len(cadastro.pessoas) if cadastro is not None else 0}
    lote = lote.model_copy(update={'ressalvas': tuple(ressalvas), 'pessoas': tuple(por_unidade[u.id] for u in lote.unidades)})
    return lote, pessoas, resumo, detalhes
