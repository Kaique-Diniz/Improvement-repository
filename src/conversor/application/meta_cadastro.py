"""META CONTABILIDADE: documento e contatos da "Lista de unidades e pessoas" pelo bloco e unidade do relatório.

O relatório de inadimplentes imprime o devedor, mas não documento nem contatos; o nome financeiro é sempre preservado.
Só o registro "Proprietário" do mesmo bloco e unidade fornece documento e contatos (vínculo estrutural inequívoco por
condomínio + bloco + unidade); Inquilino, Dependente e Imobiliária nunca são usados. Nome do proprietário diferente
do devedor é informativo. Mais de um proprietário na unidade: com documentos válidos distintos a associação é retida
para revisão (alerta); sem conflito, contatos dos proprietários com o nome do devedor, ou de todos se nenhum tiver o
nome, nunca misturando unidades.
"""
from collections import Counter, defaultdict

from conversor.domain.canonical import Contato, EvidenciaDocumento, RessalvaLeitura, documento_validado
from conversor.domain.recognition import normalizar_assinatura
from conversor.readers.text_support import ErroLeitura

POLITICA = 'meta_proprietario_da_unidade@1'
PROPRIETARIO = 'Proprietário'


def _juntar(registros):
    documentos = {r.documento for r in registros if r.documento is not None and documento_validado(r.documento)}
    telefones, emails = [], []
    for r in registros:
        telefones += [t for t in r.telefones if t not in telefones]
        emails += [e for e in r.emails if e not in emails]
    return documentos, tuple(telefones[:5]), tuple(emails[:3]), len(telefones) > 5 or len(emails) > 3


def associar(lote, cadastro=None):
    if cadastro is not None and (cadastro.boletos or cadastro.unidades):
        raise ErroLeitura('CADASTRO_NAO_PODE_CRIAR_BOLETOS')
    ressalvas = list(lote.ressalvas)
    stats, detalhes = Counter(), []
    por_unidade = defaultdict(list)
    for r in (cadastro.registros if cadastro is not None else ()):
        por_unidade[r.unidade].append(r)
    pessoa_da_unidade = {p.unidade_id: p for p in lote.pessoas}
    boletos_da_unidade = defaultdict(list)
    for b in lote.boletos:
        boletos_da_unidade[b.unidade_id].append(b)
    novas, revisao = {}, set()
    for u in lote.unidades:
        p = pessoa_da_unidade[u.id]
        codigo = f'{u.bloco_original}-{u.unidade_original}'
        candidatos = por_unidade.get(codigo, [])
        proprietarios = [r for r in candidatos if r.original.get('funcao') == PROPRIETARIO]
        mesmo_nome = [r for r in proprietarios if normalizar_assinatura(r.nome) == normalizar_assinatura(p.nome)]
        escolhidos = mesmo_nome or proprietarios
        if cadastro is not None and not candidatos:
            stats['unidades_sem_cadastro'] += 1
            ressalvas.append(RessalvaLeitura(codigo='META_CADASTRO_SEM_A_UNIDADE', gravidade='informativo',
                registro_id=u.id, origens=(p.origem,), valores_originais=(codigo,)))
        elif candidatos and not proprietarios:
            stats['unidades_sem_proprietario'] += 1
            ressalvas.append(RessalvaLeitura(codigo='META_CADASTRO_SEM_PROPRIETARIO', gravidade='informativo',
                registro_id=u.id, origens=(p.origem,) + tuple(r.origem for r in candidatos[:3]),
                valores_originais=(codigo, str(len(candidatos)))))
        elif escolhidos:
            documentos, telefones, emails, excedentes = _juntar(escolhidos)
            if len(documentos) > 1:
                revisao.add(u.id)
                stats['associacoes_retidas'] += 1
                ressalvas += [RessalvaLeitura(codigo='META_CADASTRO_DOCUMENTOS_DISTINTOS', registro_id=b.id,
                                              origens=(p.origem, escolhidos[0].origem), valores_originais=(codigo,))
                              for b in boletos_da_unidade[u.id]]
                detalhes.append({'unidade': codigo, 'motivo': 'META_CADASTRO_DOCUMENTOS_DISTINTOS'})
            else:
                documento = next(iter(documentos), None)
                origem_doc = next((r.origem for r in escolhidos if r.documento == documento), None) if documento else None
                p = p.model_copy(update={
                    'documento': documento, 'documento_origem': origem_doc,
                    'evidencias_documentais': (EvidenciaDocumento(documento=documento, origem=origem_doc, titular_id=p.id),)
                    if documento else (),
                    'contato': Contato(telefones=telefones, emails=emails, origem=escolhidos[0].origem)})
                stats['unidades_associadas'] += 1
                stats['documentos_validos_vinculados'] += documento is not None
                if excedentes:
                    ressalvas.append(RessalvaLeitura(codigo='CONTATOS_EXCEDENTES_PRESERVADOS', gravidade='informativo',
                        registro_id=u.id, origens=tuple(r.origem for r in escolhidos[:3]), valores_originais=(codigo,)))
                if not mesmo_nome:
                    stats['nomes_divergentes_informativos'] += 1
                    ressalvas.append(RessalvaLeitura(codigo='META_NOME_DIFERENTE_NO_CADASTRO', gravidade='informativo',
                        registro_id=u.id, origens=(p.origem, escolhidos[0].origem),
                        valores_originais=(p.nome,) + tuple(r.nome for r in escolhidos)))
            if len(proprietarios) > 1:
                stats['unidades_com_varios_proprietarios'] += 1
                ressalvas.append(RessalvaLeitura(codigo='META_CADASTRO_VARIOS_PROPRIETARIOS', gravidade='informativo',
                    registro_id=u.id, origens=tuple(r.origem for r in proprietarios[:3]),
                    valores_originais=(codigo, str(len(proprietarios)), str(len(escolhidos)))))
        outros = Counter(r.original.get('funcao') for r in candidatos if r.original.get('funcao') != PROPRIETARIO)
        if outros:
            stats['unidades_com_outras_funcoes_nao_usadas'] += 1
        novas[u.id] = p
    pessoas = {b.id: novas[b.unidade_id] for b in lote.boletos}
    resumo = {'politica': POLITICA, 'fornecido': cadastro is not None,
              'unidades_associadas': stats['unidades_associadas'],
              'unidades_sem_cadastro': stats['unidades_sem_cadastro'],
              'unidades_sem_proprietario': stats['unidades_sem_proprietario'],
              'unidades_com_varios_proprietarios': stats['unidades_com_varios_proprietarios'],
              'unidades_com_outras_funcoes_nao_usadas': stats['unidades_com_outras_funcoes_nao_usadas'],
              'documentos_validos_vinculados': stats['documentos_validos_vinculados'],
              'associacoes_retidas': stats['associacoes_retidas'],
              'nomes_divergentes_informativos': stats['nomes_divergentes_informativos'],
              'registros_no_cadastro': len(cadastro.registros) if cadastro is not None else 0,
              'nomes_financeiros_preservados': True, 'unidades_em_revisao': len(revisao)}
    lote = lote.model_copy(update={'ressalvas': tuple(ressalvas),
                                   'pessoas': tuple(novas[u.id] for u in lote.unidades)})
    return lote, pessoas, resumo, detalhes
