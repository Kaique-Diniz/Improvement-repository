"""CONDOFY: documento e contatos do cadastro pela unidade impressa no relatório de devedores.

O relatório imprime o nome do cliente, mas não documento nem contatos; o nome financeiro é sempre preservado.

- Planilha de proprietários por unidade (Imigrantes; sem condomínio impresso, aceita só pelo perfil comprovado
  no financeiro): o único registro da unidade fornece CPF/CNPJ válido e e-mails; nome diferente é informativo.
- Tela "Pessoas" do CRM Sila (Osório Franco; condomínio impresso), com política "nome_e_unidade": a lista traz
  sobretudo "Usuários" do sistema, não necessariamente o devedor. Só o registro da mesma unidade com nome
  completo (não truncado) igual ao nome do relatório fornece documento e contatos; registros iguais com
  documentos válidos distintos retêm a associação (alerta). Unidade sem nome correspondente fica só com o nome
  do relatório, com informativo; nada é inferido de nome truncado.
- Tela do CRM Sila com política "proprietario_da_unidade" (Shopping Maria Paula: o nome no CRM é o fantasia da
  loja, não o do devedor): só registros do tipo "Proprietário" ou "Proprietário e Usuário" da mesma unidade fornecem
  documento e contatos; documentos válidos distintos retêm a associação; "Usuário" nunca é usado; nome diferente é
  informativo e o nome financeiro é preservado.
- Unidade com bloco/torre no relatório ("Torre 1-242") e cadastro que só imprime o número ("HORIZONS 242", sem
  torre): o número se repete entre as torres, então nenhuma associação é feita (nem por nome); informativo com
  a quantidade de registros do mesmo número, para revisão.
"""
from collections import Counter, defaultdict

from conversor.domain.canonical import Contato, EvidenciaDocumento, RessalvaLeitura, documento_validado
from conversor.domain.recognition import normalizar_assinatura
from conversor.readers.text_support import ErroLeitura

POLITICAS = {'registro_unico_da_unidade': 'condofy_proprietario_da_unidade_sem_condominio_impresso@1',
             'nome_e_unidade': 'condofy_sila_nome_e_unidade_comprovados@1',
             'proprietario_da_unidade': 'condofy_sila_proprietario_da_unidade@1'}


def _juntar(registros):
    documentos = {r.documento for r in registros if r.documento is not None and documento_validado(r.documento)}
    telefones, emails = [], []
    for r in registros:
        telefones += [t for t in r.telefones if t not in telefones]
        emails += [e for e in r.emails if e not in emails]
    return documentos, tuple(telefones[:5]), tuple(emails[:3])


def associar(lote, cadastro=None, *, politica='registro_unico_da_unidade'):
    if politica not in POLITICAS:
        raise ErroLeitura('CONDOFY_POLITICA_DE_CADASTRO_DESCONHECIDA')
    if cadastro is not None and (cadastro.boletos or cadastro.unidades):
        raise ErroLeitura('CADASTRO_NAO_PODE_CRIAR_BOLETOS')
    ressalvas = list(lote.ressalvas)
    stats, revisao, detalhes = Counter(), set(), []
    por_unidade = defaultdict(list)
    for r in (cadastro.registros if cadastro is not None else ()):
        por_unidade[r.unidade].append(r)
    pessoa_da_unidade = {p.unidade_id: p for p in lote.pessoas}
    boletos_da_unidade = defaultdict(list)
    for b in lote.boletos:
        boletos_da_unidade[b.unidade_id].append(b)
    novas = {}
    for u in lote.unidades:
        p = pessoa_da_unidade[u.id]
        # Código impresso no relatório: "11", "Casa 02" ou "Bloco 1-102" (bloco + unidade).
        codigo = f'{u.bloco_original}-{u.unidade_original}' if u.bloco_original else u.unidade_original
        candidatos = por_unidade.get(codigo, [])
        if politica == 'nome_e_unidade':
            escolhidos = [r for r in candidatos if not r.original.get('nome_truncado')
                          and normalizar_assinatura(r.nome) == normalizar_assinatura(p.nome)]
        elif politica == 'proprietario_da_unidade':
            escolhidos = [r for r in candidatos if r.original.get('tipo', '').startswith('Proprietário')]
        else:
            escolhidos = candidatos
        sem_torre = por_unidade.get(u.unidade_original, []) if u.bloco_original and not candidatos else []
        if sem_torre:
            # O cadastro não imprime a torre/bloco: número igual não comprova a unidade.
            stats['unidades_sem_torre_no_cadastro'] += 1
            ressalvas.append(RessalvaLeitura(codigo='CONDOFY_CADASTRO_SEM_TORRE_NAO_ASSOCIADO', gravidade='informativo',
                registro_id=u.id, origens=(p.origem,) + tuple(r.origem for r in sem_torre[:3]),
                valores_originais=(codigo, str(len(sem_torre)))))
        elif not candidatos:
            stats['unidades_sem_cadastro'] += 1
        elif not escolhidos:
            stats['unidades_sem_nome_correspondente'] += 1
            ressalvas.append(RessalvaLeitura(codigo='CONDOFY_CADASTRO_SEM_PROPRIETARIO' if politica == 'proprietario_da_unidade'
                else 'CONDOFY_CADASTRO_SEM_NOME_CORRESPONDENTE', gravidade='informativo',
                registro_id=u.id, origens=(p.origem,) + tuple(r.origem for r in candidatos[:3]),
                valores_originais=(codigo, str(len(candidatos)))))
        else:
            documentos, telefones, emails = _juntar(escolhidos)
            if len(documentos) > 1:
                revisao.add(u.id)
                stats['associacoes_retidas'] += 1
                ressalvas += [RessalvaLeitura(codigo='CONDOFY_CADASTRO_DOCUMENTOS_DISTINTOS', registro_id=b.id,
                                              origens=(p.origem, escolhidos[0].origem), valores_originais=(codigo,))
                              for b in boletos_da_unidade[u.id]]
                detalhes.append({'unidade': codigo, 'motivo': 'CONDOFY_CADASTRO_DOCUMENTOS_DISTINTOS'})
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
                nomes = {normalizar_assinatura(r.nome) for r in escolhidos}
                if normalizar_assinatura(p.nome) not in nomes:
                    stats['nomes_divergentes_informativos'] += 1
                    ressalvas.append(RessalvaLeitura(codigo='CONDOFY_NOME_DIFERENTE_NO_CADASTRO', gravidade='informativo',
                        registro_id=u.id, origens=(p.origem, escolhidos[0].origem),
                        valores_originais=(p.nome,) + tuple(r.nome for r in escolhidos)))
        novas[u.id] = p
    if cadastro is not None and not cadastro.condominio_impresso:
        ressalvas.append(RessalvaLeitura(codigo='CONDOFY_CADASTRO_SEM_CONDOMINIO_IMPRESSO', gravidade='informativo',
            origens=(cadastro.registros[0].origem,), valores_originais=(
                'planilha aceita pelo perfil comprovado no relatório financeiro do mesmo envio',)))
    pessoas = {b.id: novas[b.unidade_id] for b in lote.boletos}
    resumo = {'politica': POLITICAS[politica], 'fornecido': cadastro is not None,
              'unidades_associadas': stats['unidades_associadas'],
              'unidades_sem_cadastro': stats['unidades_sem_cadastro'],
              'unidades_sem_nome_correspondente': stats['unidades_sem_nome_correspondente'],
              'unidades_sem_torre_no_cadastro': stats['unidades_sem_torre_no_cadastro'],
              'documentos_validos_vinculados': stats['documentos_validos_vinculados'],
              'associacoes_retidas': stats['associacoes_retidas'],
              'nomes_divergentes_informativos': stats['nomes_divergentes_informativos'],
              'registros_no_cadastro': len(cadastro.registros) if cadastro is not None else 0,
              'nomes_financeiros_preservados': True, 'unidades_em_revisao': len(revisao)}
    lote = lote.model_copy(update={'ressalvas': tuple(ressalvas),
                                   'pessoas': tuple(novas[u.id] for u in lote.unidades)})
    return lote, pessoas, resumo, detalhes
