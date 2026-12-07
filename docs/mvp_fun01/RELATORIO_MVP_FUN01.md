# MVP-FUN-01 — conferência financeira por unidade

Preparação de 04/12/2026. Base `9a0b4dbfdf520fd1cf8ed6d12a2068fb298f61be` (MVP-ROB-01), branch nova `feat/mvp-fun01-conferencia-por-unidade`, worktree isolada. Manifesto-base SHA-256 `98f3f82e17a04b1a76a3f7ab7b6850c963538473347dd9c24a747950de89c7ad`: 852 hashes autenticados e 853 arquivos incluindo o manifesto, árvore inicialmente limpa. Snapshot de 44 worktrees anteriores preservado fora do Git.

**MVP-FUN-01 PREPARADA — CONFERÊNCIA FINANCEIRA POR UNIDADE IMPLEMENTADA; VALIDAÇÃO WINDOWS PENDENTE.**

## Implementação e escopo

Somente os três assets `src/conversor/web/static/classico.html`, `classico.css` e `classico.js` mudam em produção. Foram acrescentados tests/mvp_fun01 e esta documentação/evidências. Nenhuma alteração no backend, formato de payload, endpoints, leitores, reconhecimento, codificação, CPF/CNPJ, A1/B1, modo B, políticas financeiras/cadastrais, escritor, endereços persistentes, projeção VAL-01, processamento/limpeza ROB-01, DACL ou dependências.

O resultado passa a incluir Conferência por unidade: bloco/unidade originais, quantidades analisadas/incluídas no plano/excluídas/retidas, situações mistas, ocorrência cadastral ligada de modo inequívoco e pendência documental explícita. A ausência de ocorrência ligada não é rotulada como cadastro aprovado. O detalhe mostra o ID e vencimento do lançamento, valor original, situação da régua, decisão efetiva, motivos/alertas recebidos e reutiliza Detalhes do boleto.

Busca por bloco/unidade, filtros independentes e páginas de até 100 unidades funcionam só sobre dados já recebidos. Lançamentos da unidade selecionada também têm páginas de 100; não se cria uma lista de milhares de elementos no DOM. Novo filtro/busca/página limpa a seleção anterior, preservando contagens do motor. Todos os rótulos dinâmicos usam textContent, sem HTML interpretado, persistência de página ou requisições adicionais.

A ligação visual à prévia exige uma única linha com tipo divida e os mesmos IDs internos de boleto e unidade. Ao navegar, a prévia existente apresenta só essa linha; Mostrar prévia geral restaura seu comportamento normal de 50 linhas iniciais. Não associa por ordem, valor, nome ou texto. Linha cadastral não ganha link de dívida; ligação ausente/ambígua produz aviso, sem aproximação.

## Diagnóstico prévio e contrato observado

Inspecionados assets clássicos, ephemeral.py, validation_view.py, testes VAL-01/UX-02/ROB-01/INT-02 e as referências normativas do produto/template. `details.decisoes` já possui id, unidade_id, bloco/unidade originais, valor original como decimal textual, vencimento, situacao_financeira, situacao, motivos e pendências/alertas. `codificacao_template.unidades` informa originais por ID; `previa_template.linhas` tem unidade_id/boleto_id/tipo. O resumo HTTP traz a revisão cadastral do perfil. Esses campos foram suficientes: nenhuma impossibilidade concreta exigiu mudar o backend.

A projeção nova agrupa somente por unidade_id, nunca pelo rótulo. Códigos textuais iguais com IDs diferentes continuam separados. A classificação é cópia dos estados emitidos, sem aplicar prazo/CPF/reconhecimento. No caso de inconsistência de origem/ID, o painel conserva a limitação; a tabela e rastreabilidade anteriores continuam disponíveis. O contrato completo de agrupamento, deduplicação conservadora e associação cadastral está em CONTRATO_CONFERENCIA_UNIDADES.md.

## Separação de eixos

`elegivel` significa inclusão na seleção/plano do motor. Não comprova que o arquivo foi gerado, que passou na Central ou está liberado para download. Por isso o cabeçalho diz Incluídos no plano do Excel e remete à Central. `nao_elegivel` e `revisao` representam respectivamente exclusão da seleção e retenção efetiva. A situação da régua é mostrada separadamente por lançamento. Uma revisão cadastral pode coexistir com inclusão; não aumenta a retenção financeira nem a desfaz.

Cadastro antecipado do modo B não cria decisões financeiras e não entra nas quantidades de dívidas. Uma unidade apenas presente nos metadados pode aparecer com zero lançamentos. O painel não totaliza valores monetários; exibe cada decimal original com o formatador textual existente, inclusive acima do limite de precisão de inteiros JavaScript. Não usa aritmética binária para somas, nem recalcula encargos.

## Ciclo efêmero e compatibilidade

A nova projeção não altera objetos recebidos; regressões executam o código JavaScript real com entradas congeladas recursivamente. Referências derivadas, Maps, seleção, filtros, DOM e foco de prévia são limpos em clearResult, troca de resultado, descarte, expiração, download confirmado, encerramento/reload, pagehide e erro de sessão identificado. Não há serialização persistente nem histórico. Uma resposta de download incerta segue a orientação UX-02 já existente: consultar o resultado sem reenviar; 404 confirmado encerra a prévia. Nenhuma alteração nos contadores, cancelamento, semáforos, workers, temporários ou cache ROB-01.

Central, pendências cadastrais, tabela de boletos, detalhes/rastreabilidade, 30 colunas e download diagnóstico continuam disponíveis. A navegação de prévia é apenas visual e opcional; renderização geral anterior preservada. Backend e testes anteriores ficam byte a byte iguais à base. Nenhum teste anterior foi removido, relaxado, condicionado ou convertido em skip.

## Evidências e limitações

RESULTADOS_TESTES.json identifica as rodadas finais, sobreposições, tempos, comandos e XML/logs. Testes novos exercitam o JavaScript real em Node instalado e HTTP sintético A/B dos seis perfis, incluindo divergência cadastral. Comparações em processos separados com a base/candidata mostraram os mesmos hashes de todas as células/cabeçalho XLSX e os mesmos resumos/cadastros/revisões em 12 cenários A/B, com endereço fictício configurado. Não se exige igualdade dos bytes ZIP/timestamps. Não representa reconciliação privada ou homologação financeira histórica.

Chromium real, desktop 1440 px e mobile 390 px, cobre filtros/páginas, detalhes, HTML hostil, valores exatos, IDs distintos, mistas/retenção, vínculos à prévia, DOM limitado, descarte/TTL/logout/download/sessões e ausência de persistência. Casos com dados injetados são explicitamente sintéticos e separados dos caminhos HTTP do exemplo e do Passaredo A/B. Os harnesses antigos UX-02/VAL-01 não foram editados. Capturas REAL mostram somente fontes sintéticas e respostas HTTP locais.

Intermediárias são preservadas: um GET de auditoria sem CSRF recebeu corretamente 403, embora o harness esperasse 404; o teste foi corrigido para exigir tanto 403 sem token quanto 404 com CSRF válido após consumo. Outra checagem leu a transição A/B antes de terminar a requisição; agora aguarda modo e processamento concluídos. Tentativas dos harnesses antigos sob carga simultânea não ficaram prontas no prazo e foram interrompidas pelo próprio harness; repetidas com menor concorrência sem editar produção/guardas/harness antigo. Os registros não são apresentados como falhas corrigidas de produto nem misturados aos finais.

Manifesto novo cobre toda a candidata, exceto ele próprio; seu hash externo e commit final autenticam a entrega. Diff completo no compare GitHub da base ao commit final/patch externo. Brutos/caminhos de custódia ficam fora do Git; cópias públicas sanitizadas mantêm hashes de origem e saída. Windows real, DACL e conversões operacionais continuam pendentes/bloqueados. Não há PR, merge, rebase, alteração de main ou próxima etapa automática.
