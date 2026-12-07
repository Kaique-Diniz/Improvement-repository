# Custódia e autenticidade nativas — desenho proposto, não implementado

## Três propriedades e seu estado atual

| Propriedade | Exigência futura | O que existe hoje |
|---|---|---|
| Integridade | Bytes confrontados com valores de referência autenticados; código/política/envelopes sem divergência | Manifestos e conferência de bytes, mais modelos de digest; não prova autoria de eventos |
| Autenticidade | Vínculo verificável entre observação, agente/código, identidade real e autoridade do laboratório | Contratos/modelos P1-PR e autoridade artificial de expectativas; sem canal nativo ou identidade do assinante demonstrada |
| Frescor | Desafio autorizado novo, sequência causal e antirreplay que sobrevivam a queda/reinício/rollback | Nonces e consumo em memória nos modelos; sem diário real durável |

Um hash calculado pelo remetente não prova origem; assinatura válida não prova veracidade de medição; timestamp não prova frescor; JSON `confiavel=true`, origem NATIVO ou resultado de um mock não autentica execução. Não publicar o corpo privado nem seu digest identificável como suposta anonimização de tokens.

## Autoridade e desafio — proposta para G4

O responsável pelo laboratório deve designar uma autoridade independente dos agentes A/B e do arquivo sob teste, com identidade, versão de código e políticas autenticadas previamente. Após G1–G3 e revisão G4, essa autoridade poderá emitir autorização contextual: laboratório, janela, política exata, manifestos, objeto/sentinelas, A/B esperados e ordem. Nesta entrega não há chaves, emissor, canal, arquivo de laboratório ou serviço criado.

Proposta: run ID não reutilizado e nonces imprevisíveis de execução/evento de pelo menos 256 bits gerados por CSPRNG em fonte aprovada da autoridade; não derivados só do run público, tempo ou marcadores determinísticos da fixture. Antes de cada etapa, a autoridade reserva desafio específico para papel/ordinal e contexto; somente emite o próximo após recibo válido/terminal do anterior. A entrega deverá ser autenticada ao agente correto por canal existente revisado ou bundles offline sob custódia humana independente. Nome da conta/PID de destino não é autenticação.

A escolha concreta de canal, autenticação, vinculação do desafio ao processo/identidade e timeout ainda está PENDENTE_DE_DELIBERACAO. Não criar listener/serviço ou transmitir credenciais. A ausência de canal aprovado mantém G4 fechado.

## Envelope e assinatura — requisitos da futura revisão

O envelope privado versionado deve vincular todos os campos do PROTOCOLO_ENSAIO_AB.md: código/manifesto, política aprovada, identidade/token antes/depois, run/desafios, sequência causal, resultado de APIs e captura de erros, objeto/janela, bytes/sentinelas e recursos. Definir codificação canônica única, UTF-8, duplicações proibidas, sem NaN/Infinity, limites de tamanho, campos e nulidade estritos. Não alterar o payload após assiná-lo ou verificar representação diferente da assinada. Incluir identificação de chave/esquema/contexto para impedir confusão entre aplicações ou versões.

Possíveis mecanismos sujeitos a revisão: assinatura destacada de cada bundle por chave de agente vinculada a identidade e atestado independente do operador/observador; ou selagem de captura por autoridade independente em infraestrutura existente. Escolher formato, algoritmo/provedor suportados e verificação pública em autorização própria, sem inventar criptografia ou instalar biblioteca agora. O verificador deverá conferir assinatura real, cadeia/raiz de confiança, autorização da chave para agente/run/código e revogação, não aceitar um booleano fornecido pelo evento.

Chaves futuras: geração/provisionamento fora do Git, mínimo acesso, preferência por provedor não exportável autorizado; custodiante, recuperação, rotação, revogação e destruição definidos. Não em argumento de shell, variável/log, fixture, pasta testada ou custódia cuja proteção dependa da própria DACL em prova. Material de confiança do verificador precisa de distribuição/autenticação independente. Sem chave/raiz/canal concretamente revisados, nenhum evento pode ser considerado autenticamente nativo.

Limite essencial: B com sua própria chave pode assinar uma mentira. Assinar somente prova controle da chave, não que CreateFileW foi chamado por aquele código/token ou que o last-error foi capturado a tempo. G4 também precisa de supervisão/captura independente, binário/ambiente confiados, associação verificável do processo/token e isolamento do observador; definir o modelo de ameaça e limites antes de aprovar. Nenhuma assinatura criada em modelo faz atestação do kernel.

## Diário durável e recuperação — especificação futura

Proposta de estados: AUTORIZADO → RESERVADO → RECEBIDO → ACEITO ou FALHOU/ABORTADO, e FECHADO somente após completude/recursos. Cada transição mantém referência à anterior e recibo da autoridade. Reservar run/nonce de execução e evento de forma exclusiva antes de liberá-los; consumir também tentativa inválida de execução já autorizada sem permitir substituição silenciosa do relato. Autenticar solicitação antes de comprometer recursos, com proteção contra abuso/DoS.

O mecanismo futuro deve suportar gravação atômica e durável, serialização de emissores/recebedores concorrentes, confirmação de persistência antes de responder e recuperação de queda em cada transição. Apenas renomear um JSON, usar set em memória, mutex local ou hash encadeado não demonstra durabilidade/antirrollback. O projeto deve escolher e revisar transação/armazenamento e provas de falha antes de G4; nenhuma opção foi implementada aqui.

Índice de runs/nonces consumidos deve sobreviver a reinício; timeout/falha/interrupção não libera reutilização. Na recuperação, comparar diário com recibo/checkpoint autenticado mantido fora da área restaurável do laboratório; se não houver âncora independente que detecte rollback, declarar antirrollback NÃO_VALIDADO e manter portão fechado. Backup que restaura nonces a estado disponível é inadmissível. Retenção/expiração não poderá reabrir IDs antigos aceitos.

Eventos contraditórios, duplicados, fora de ordem ou de outro código/política/objeto ficam em quarentena com bytes/recibo preservados. Um evento novo não sobrescreve o anterior; um atacante recalcular o hash não corrige falta de origem. Falha parcial encerra a janela como abortada/consumida, sem continuar como rodada fresca. Nova tentativa exige autorização, run/desafios novos e vínculo ao diagnóstico anterior.

## Custódia privada e projeção pública

Brutos: SID/AuthenticationId/TokenId/ModifiedId, sessão, descritores/ACEs, caminho, volume/File ID, conteúdo sintético/buffers de trabalho, assinaturas/recibos e versões ficam em área privada aprovada, separada do Git e do alvo. Código do coletor deve permitir evidências parciais mesmo se assert/API/CloseHandle falhar. Guardar primeiras falhas e erros subsequentes separadamente. Retenção, responsáveis e acesso de auditoria precisam de aprovação prévia; nenhuma custódia anterior é aberta nesta tarefa.

Projeção pública por lista positiva: aliases A/B, código constante de etapa/API, resultado agregado, contadores e limites, versão/commit, portões e estados. Não expor nomes, SID nem hash de SID, AuthenticationId, IDs físicos, caminhos/hostnames privados, senhas, tokens, descritores, URL autenticada ou chave. Não usar mensagem arbitrária da exceção como diagnóstico público. Quando compartilhar cópia sanitizada, produzir seu hash/tamanho e registrar, sob custódia, vínculo/transformações com o bruto autenticado; nunca substituir ou editar silenciosamente o original.

Registro sanitizado pode ter integridade verificável sem conter toda a prova primária: auditoria completa requer acesso privado autorizado aos brutos. Não promover sua ausência a aprovação. A escolha de formato criptográfico, canal, armazenamento, âncora antirrollback, supervisão e retenção são pendências explícitas G4, não funcionalidades existentes.
