# Protocolo futuro A1 → B1 → A2 → B2 — não autorizado

## Precondição absoluta

G1–G5 aprovados independentemente e autorização de execução vinculada ao laboratório/código/política/janela. Não usar a publicação desta branch como autorização. Não iniciar processos, contas ou backend nesta etapa. A/B operam em sessões normais como contas reais, sem logon programático, impersonação, credenciais no executor ou ampliação de privilégios.

Cada evento é uma observação nova. Repetição de um log ou reaproveitamento de resultado não é A2/B2. Não trocar a ordem, executar em paralelo ou reemitir evento após falha para obter aprovação. Alterar um parâmetro invalida a janela e requer nova deliberação/run, preservando o anterior.

## Identidade e material de contexto

Preparar futuramente, sob G4: run ID não reutilizado, desafio imprevisível do coordenador autorizado, nonces por execução/evento, referência autenticada do código/manifesto, política aprovada e permissões de provisionamento. O contexto privado vincula volume/File ID, nome autorizado, conteúdo sintético esperado, tamanho e sentinelas. O mapeamento A/B para SID e AuthenticationId é privado e autenticado; nome/PID/usuário digitado não o substituem.

Token antes/depois por evento deve refletir o mesmo token efetivo: TokenUser, AuthenticationId, TokenId, ModifiedId, sessão, primariedade, interatividade, elevação, thread token/impersonação, grupos e atributos de privilégios. DACL-01 consulta anterior não garante que o novo agente já implemente todos os campos: extensão e autenticidade de aquisição são pendências G3. Recusar identidade não verificada, SID A=B, contexto de autenticação incompatível, administração inclusive deny-only, elevação/serviço/impersonação ou privilégio especial incompatível. Preservar distinção presente/habilitado/removido, sem mudar privilégios. Campos incompletos não recebem default de elegibilidade.

## Janela e eventos

| Etapa | Observação futura requerida | Consequência se incompleta |
|---|---|---|
| Preparação selada | Política efetiva/ancestrais conferidos; objeto regular/NTFS/reparse/links e observador; código/manifesto; conteúdo sintético não vazio e sentinelas; custódia durável reservada | G5 não inicia |
| A1 | Token A antes/depois; CreateFileW 0x1/share7/OPEN_EXISTING; leitura integral/EOF/bytes corretos; resultado/código; objeto/janela; fechamento | Falta de positivo A: INCONCLUSIVA, sem atribuir negação a B |
| B1 | Token B antes/depois; mesma abertura exata sobre alvo correlacionado; resultado e erro real imediato; leitura apenas se abriu; fechamento se válido | 5 isolado é insuficiente; concessão 0x1 autenticada é contradição preservada |
| A2 | Nova observação completa A com conteúdo e contexto ainda iguais | Divergência de bytes/objeto/política/identidade não é repetição aprovada |
| B2 | Nova observação completa B nas mesmas precondições; coerência com B1 | Reutilização/contradição bloqueia a rodada; preservar acesso indevido se observado |
| Encerramento | Observador antes/depois/de cada evento e vínculo contínuo aprovados; alvo/sentinelas integrais; todos os recursos fechados; diário fechado; código/manifesto finais | Falha/contexto insuficiente impede aprovação |

Não usar erro de ancestral como tentativa no arquivo. A mensagem de falha precisa identificar etapa/API por código seguro, sem nome de usuário/path privado. O handle de prova nunca recebe READ_ATTRIBUTES ou GENERIC_READ para facilitar uma consulta. B negado não tem File ID próprio; registrar o campo nulo e `origem_correlacao=OBSERVADOR_AUTORIZADO` somente se a janela foi demonstrada. Não copiar token, hash ou snapshot anterior como observação presente.

## Registro privado por evento e fechamento

O contrato nativo futuro precisa conter todos os campos abaixo, com tipos/limites e regras de nulidade revisados em G3, sem serializar brutos aqui:

- Identificador/versão do envelope, run ID, nonce da execução, ID/nonce do evento, papel e ordinal (1 a 4).
- Agente, código/manifesto e referência da autorização/política autenticados; origem real demonstrável, sem booleano autodeclarado como autoridade.
- Identidade/token antes/depois, SID e AuthenticationId privados; origem da coleta e sua ligação temporal/processual.
- Direito solicitado exato, flags, share e disposição; API efetivamente chamada; tentativa executada; handle concedido ou negação, sem inventar handle válido.
- Leitura tentada ou motivo de não execução, bytes solicitados/lidos, EOF, resultado da comparação integral e tamanho/hash sintético privado. Abertura não implica leitura concluída.
- Código Win32 capturado imediatamente em falha; API/etapa; em validação local erro Win32 nulo; sucesso não herda código residual.
- Objeto de cada handle válido, observador antes/depois, namespace e método aprovado da correlação quando B não abriu; ausência de File ID B explícita.
- Instantes com fonte/qualidade registradas e sequência causal confirmada independentemente; timestamps do cliente sozinhos não autenticam ordem/frescor.
- Handles adquiridos, ownership, tentativas/resultados de fechamento e código original de eventual falha; nenhum fechamento silencioso.
- Vínculo aos artefatos/sentinelas, assinatura/atestado revisado, recibo de custódia durável e estado parcial/terminal do diário.

Persistir diagnóstico antes das asserções/classificação e conservar a primeira falha sem sobrescrever por erro de cleanup. Um erro subsequente tem registro separado. Em falha de CloseHandle, registrar o estado de ownership incerto; não prometer liberação nem repetir o fechamento cegamente. A rodada comprometida fica BLOQUEADA.

## Conteúdo e sentinelas

Usar conteúdo artificial conhecido, não vazio e de tamanho limitado definido na autorização. A1/A2 devem ler todos os bytes e EOF e comparar integralmente (não apenas exists/tamanho/hash). Sentinelas sintéticas independentes dentro e fora da área manipulada servem a detectar modificação indevida: comparar todos os bytes e hashes antes/depois sob observador autorizado, sem acessar arquivos terceiros reais. A localização/ACEs das sentinelas e autoridade para lê-las devem ser aprovadas antes. Não é teste de limpeza/delete; não remover nada para provar descarte.

Se B conseguir abrir, não ocultar a concessão porque falhou ReadFile/metadata: essa concessão já é fato crítico sob contexto autenticado. Eventual leitura B usa apenas o arquivo sintético; preservar resultado antes da parada, sem ampliar permissões ou tentar novos caminhos. Não exigir B ler para reconhecer uma violação de autorização de abertura.

## Abortamento, retomada e decisão

Qualquer troca/reparse/corrida, identidade inválida, política não aprovada, evidência contraditória/reusada ou falha comprometedora de fechamento bloqueia continuidade. Erros 2/3/32/33 ou erro 5 sem contexto são INCONCLUSIVA quanto à negação por DACL, não reprovação automática do isolamento. A que não lê integralmente também torna a prova inconclusiva. Resultados graves já observados permanecem registrados mesmo se a rodada for bloqueada depois.

Não retomar a mesma janela após queda, trocar automaticamente direito ou obter outra conta. Marcar o run como abortado/consumido, preservar parcial/sentinelas e produzir proposta de nova rodada após revisão. A classificação geral considera todos os eixos; bloqueio de custódia não apaga uma abertura B indevida autenticada. Ver matriz e protocolo de custódia.

Sem ensaio autorizado/executado nesta entrega, manter `ensaio_real_AB_executado=false`, `P1B_autorizado=false`, `interoperabilidade_API_comprovada=false`, `DACL_efetiva_homologada=false`. Qualquer futura aprovação vale apenas para a política, objeto, identidades, versão e janela comprovados; não integra automaticamente escritores nem libera operações financeiras.

## Leitura da matriz de decisão

Os IDs D01–D21 são critérios de decisão deste plano, não os controles WIN01–WIN19 ou a lista histórica de falhas. Todas as linhas estão NAO_EXECUTADO_PLANEJAMENTO. D19 é apenas a regra de nulidade/correlação, subordinada integralmente a D01; não basta receber uma negação para ser candidata a aprovação. Sem G1–G5, nem iniciar o procedimento.

Avaliar e preservar três eixos: resultado funcional, observação de segurança e homologação DACL. Uma violação B autenticada (D02) continua REPROVADA no escopo da observação mesmo se CloseHandle/custódia posterior bloquear a rodada. Nesse caso a rodada é BLOQUEADA e o fato crítico não é apagado; não emitir aprovação. Se nem origem/objeto/política forem autenticados, o relato de violação não pode receber essa qualificação comprovada e fica retido. Inconclusões coexistentes não sobrescrevem violações demonstradas. Na ausência de violação comprovada, qualquer bloqueador impede aceite; sem bloqueador mas com causa alternativa ou positivo insuficiente, INCONCLUSIVA. Apenas o conjunto completo D01, sem nenhuma pendência impeditiva, pode ser CANDIDATA_A_APROVACAO para revisão humana, nunca homologação automática.
