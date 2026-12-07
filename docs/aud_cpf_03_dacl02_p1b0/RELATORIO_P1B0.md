# DACL-02/P1-B0 — plano de homologação nativa

Data: 02/12/2026, America/Sao_Paulo.

**DACL-02/P1-B0 PREPARADA — PLANO DE HOMOLOGAÇÃO DOCUMENTADO; EXECUÇÃO NATIVA NÃO AUTORIZADA.**

## Proveniência e base

Repositório Kaique-Diniz/Improvement-repository. Base obrigatória `7aeea31f5e39ecf6a060776c37dba48b830647ce`, branch-base `fix/aud-cpf03-dacl02-abi02-sonda-windows`. Branch documental nova `audit/aud-cpf03-dacl02-p1b0-plano-homologacao`, em worktree isolada. HEAD e árvore limpa conferidos antes da redação. Manifesto ABI-02 autenticado por SHA-256 `398030f0b1cc17a0d8d4c4fa41f6d6b833718739a617470e355d1e13432a8342`: 721 tamanhos/hashes conferidos; os 722 arquivos, incluindo aquele manifesto, devem permanecer byte a byte idênticos.

A instrução P1-B0 anexada pelo usuário é a autorização documental primária. Seu hash está em REGISTRO_PENDENCIAS.json; os bytes brutos permanecem externos ao Git. Foi registrado o escopo antes de criar documentos. Somente os dez arquivos previstos no diretório desta entrega foram adicionados. O manifesto novo inclui a árvore integral, exceto seus próprios bytes; seu hash e o commit final são autenticados externamente na entrega. O diff base/final e o recibo externo fornecem a prova de preservação e publicação. Nenhum módulo, teste, dependência ou documento histórico foi alterado.

## 1. O que já está comprovado e por qual fonte?

| Item | Evidência disponível | Alcance e limite |
|---|---|---|
| Integridade da candidata ABI-02 | Conferência local nesta tarefa dos 721 hashes autenticados e dos 722 arquivos da base Git | Prova dos bytes disponíveis, não execução nativa ou autoria de relatos |
| DACL-01, token Windows | Validação nativa anterior informada pelo usuário na instrução; código/contratos preservados | Consulta de token no escopo anterior; não concede aprovação de isolamento A/B |
| P0 | Infraestrutura/coordenador em modelos e documentação da base | Modelo aprovado não é backend real ou antirreplay durável |
| P1-A e P1-PR | Validações Windows passivas informadas pelo usuário; contratos/versionamento da base | Sem backend nativo; identidades/direitos/custódia modelados não autenticam ensaio real |
| ABI-02 Windows | Relato novo do usuário: Windows 11, build relatado 26300, saída 0, 721 hashes antes/depois, HEAD correto e árvore limpa | Correspondência estrutural relatada; não repetida pelo Codex. JSON/log bruto dessa execução não foi recuperado ou autenticado nesta etapa |
| Layouts relatados | FILE_ID_128=16; FILE_ID_INFO=24; FILE_BASIC_INFO=40; FILE_STANDARD_INFO=24; LUID=8; TOKEN_STATISTICS=56; ponteiro=8; wchar=2 bytes | Tamanho/layout não prova assinatura executada, retorno de API, token operacional ou DACL |
| Linux anterior ABI-02 | Registros preservados: 50 novos, 650 focados, 3.058 suíte, sem falhas/skips; um aviso conhecido nos focados/completa | Resultados anteriores, não novos testes P1-B0; rodadas sobrepostas não se somam |

A distinção da inicialização normal de ctypes (incluindo referência padrão kernel32.GetLastError) continua a de ABI-02. A guarda P1-PR antiga fica intacta. Nenhuma aprovação estrutural/passiva autoriza resolver APIs operacionais. Os 19 vínculos históricos WIN01–WIN19 seguem PROVISORIO_SEM_FONTE; não os reconciliamos por semelhança nem por testes de cleanup.

## 2. O que falta comprovar?

Interoperabilidade funcional das sete APIs listadas no plano; tokens A/B distintos e estáveis na janela; política efetiva e ancestralidade; negação do direito exato FILE_READ_DATA no mesmo objeto; leitura integral A; causa contextualizada do erro B; identidade física e estabilidade temporal sem troca/reparse; fechamento completo; origem/frescor dos eventos e diário durável. DACL efetiva, integração aos escritores e homologação operacional continuam NÃO_VALIDADO/BLOQUEADAS.

## 3. O que depende de laboratório externo?

G1 requer máquina Windows dedicada autorizada, preferencialmente; alternativamente VM descartável em infraestrutura separada autorizada, ou outro Windows isolado com requisitos equivalentes. Não presumir VM na máquina de trabalho (Windows 11 Pro, cerca de 7,5 GB de RAM total, sem VM segundo relato). Duas contas padrão reais já provisionadas, sessões interativas independentes, volume local NTFS e custódia privada precisam de confirmação futura. Nenhum recurso foi provisionado nesta tarefa.

## 4. Quais alterações de código serão necessárias futuramente?

Em autorização própria: backend nativo separado e revisado; bindings com tipos/assinaturas/erros; complemento de identidade ao mesmo token e instante; prova/observador separados; correlação robusta de objeto/caminho e janela; gestão de handles; transporte/autenticidade real; diário transacional antirreplay; geração verificável de evidências privadas e sanitizadas. Reutilizar apenas os contratos adequados, sem mudar MODELO para NATIVO por flag ou promover uma tabela de expectativas a autoridade real. Não é necessário alterar produção nem os escritores para preparar o primeiro ensaio de laboratório. Nenhuma dessas implementações foi criada aqui.

## 5. Quais autorizações serão exigidas?

G1 ambiente identificado e isolado; G2 política exata aprovada por papel/objeto e autorização específica para provisionamento futuro; G3 código nativo e gestão de recursos revisados; G4 custódia/autenticidade/antirreplay aprovados; G5 execução A1/B1/A2/B2 no laboratório identificado, escopo e parada assinados pelo responsável. Todos permanecem FECHADOS. Aprovar documentação ou estrutura não abre qualquer portão. Contas, aplicação de DACL, chaves ou eventual infraestrutura exigem autorização própria; não são consequência automática de G1 ou G2.

## 6. Sequência mínima futura

1. Rever estes documentos, resolver as pendências e identificar laboratório elegível (G1).
2. Deliberar política, ancestrais, observador e limites de confiança; aprovar provisionamento separado, sem aplicar antecipadamente (G2).
3. Autorizar desenvolvimento isolado e revisar backend/direitos/correlação/erros/recursos (G3); sem ensaio A/B ainda.
4. Implementar sob autorização e aprovar origem de confiança, mecanismos de evidência e recuperação durável (G4).
5. Autenticar código, política, desafios e objetos; obter autorização expressa G5. Só então realizar a sequência A1 → B1 → A2 → B2 com observação contínua autorizada.
6. Preservar evidências e sentinelas; aplicar a matriz, entregar para revisão e parar. Candidata a aprovação exige decisão humana independente; não libera produção, P2/P3 ou conversões.

G3/G4 podem ser projetados em paralelo documentalmente, mas sua ordem não dispensa os cinco aceites independentes. Falta de laboratório ou confiança temporal/autenticidade encerra como bloqueio, sem improvisar uma conta/processo.

## Verificação desta entrega

Não executados: pytest, sonda ABI, preflight Windows, APIs operacionais, consulta DACL, ensaio A/B, criação de contas/chaves/serviços/VM. A nova suíte Linux completa é **dispensada pela instrução P1-B0, seção 12**, porque não houve alteração executável, teste ou dependência. A regra geral do AGENTS de verificar o trabalho é atendida por conferência documental, CSV/JSON de entrega, hashes, escopo, diff e preservação; nenhuma aprovação de teste é inventada.

A política proposta, o protocolo e a matriz são critérios futuros. Ver REGISTRO_PENDENCIAS.json e MANIFESTO_SHA256_P1B0.json para resultados da conferência. Git de escrita limita-se à worktree/branch documental autorizada e sua publicação. Nenhum PR, merge, rebase ou mudança de main. Parar após publicar a documentação e aguardar revisão técnica.
