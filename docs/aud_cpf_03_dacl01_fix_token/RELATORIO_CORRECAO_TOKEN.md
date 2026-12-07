# AUD-CPF-03-DACL-01-FIX-TOKEN

Data: 01/12/2026 — America/Sao_Paulo.

**CORREÇÃO PREPARADA — REVALIDAÇÃO DO TOKEN WINDOWS PENDENTE.**

## Base e proveniência

Base obrigatória: `9cd6fc2b8fe484ef436f576a99b2ffeaf985ea12`, branch anterior `audit/aud-cpf03-dacl01-preparacao`. A base estava limpa. Os 581 arquivos cobertos por seu manifesto corresponderam integralmente aos tamanhos/hashes; o manifesto histórico, SHA-256 `18ab97d6a530d9b05da377afff5297be819fdb0f208f7a1dba77ae3632403d76`, completa os 582 arquivos da árvore.

Nova worktree e branch: `fix/aud-cpf03-dacl01-token-size`. A entrega altera somente `tools/aud_cpf_03_dacl01/tokens.py`, seu `test_tokens.py` e documentos/evidências novos neste diretório. Os artefatos anteriores permanecem históricos: seu manifesto não deve ser usado para aprovar os dois arquivos agora corrigidos. O novo manifesto cobre a candidata inteira, excluindo somente ele próprio. O SHA final é informado no recibo externo e no link imutável de publicação, sem autorreferência documental.

### Evidência Windows fornecida pelo usuário

Windows real/Python 3.12.10: recusa de `tokens.atual()`, com traceback nas linhas 89/148 da base. Na consulta sem buffer, classe 20 retornou erro 24/comprimento 4; classe 8 retornou erro 122/comprimento 4. Com buffer válido de quatro bytes, ambas tiveram sucesso/comprimento 4. São resultados relatados pelo usuário; não foram executados nem autenticados por novo JUnit Windows nesta rodada. O nome sanitizado da exceção efetivamente existente no código é `TOKEN_ATUAL_NAO_VERIFICADO`.

### Reprodução controlada Linux

O modelo sintético passou a reproduzir erro 24 na sondagem sem buffer da classe 20. Antes da correção do módulo, o teste positivo preexistente falhou em `info(20)` nas mesmas linhas da base. Essa execução é uma reprodução em modelo, não observação Win32 real. O JUnit e log `REPRODUCAO_BASE_MODELO` foram preservados separadamente dos resultados finais.

## Alteração exata

- Declaração `TokenElevation` como estrutura `TOKEN_ELEVATION` contendo `DWORD` (`c_uint32`), total de quatro bytes.
- Declaração `TokenType` como enum Win32 em `c_int32`, total de quatro bytes.
- Função interna `info_fixo`: fornece diretamente o objeto tipado por referência a `GetTokenInformation`, exige tamanho quatro, sucesso da API e `ReturnLength` exatamente igual ao buffer. Não usa sondagem nula, nova tentativa, fallback, valor presumido ou aceitação genérica do erro 24.
- `TokenElevation` interpreta o DWORD inteiro: zero significa não elevado; **qualquer valor não zero é elevado**, conforme o contrato Win32. Não há truncamento a um bit nem exigência inventada de que o DWORD elevado seja somente 1. Os testes cobrem também valores não canônicos não zero.
- `TokenType` admite somente `TokenPrimary=1` ou `TokenImpersonation=2`. Valor diferente produz `TokenIndisponivel`. O valor 2 continua representado como `primario=false`, sem alteração do contrato anterior; o preflight rejeita esse token antes de qualquer consulta de pasta. Um token de thread de impersonação continua sendo rejeitado diretamente pela função, sem consultar o token do processo como substituto.
- O helper dinâmico `info` e as leituras de `TokenUser`, `TokenGroups` e `TokenPrivileges` permanecem textualmente idênticos. Continuam exigindo erro 122, limites e igualdade do comprimento na segunda chamada. Erro 24 nessas classes continua bloqueante.

Buffers são interpretados somente após sucesso e comprimento exato informados pela API. A inicialização de memória do ctypes não é usada como fallback. Falha da API ou retorno incompleto nunca produz identidade. Como qualquer consulta nativa, isso pressupõe o contrato de preenchimento de `GetTokenInformation` quando ela afirma sucesso; mocks não certificam o kernel.

## Preservação dos controles

Foram mantidos TOKEN_QUERY, recusa de impersonação, limites de SID/grupos/privilégios, sinalização administrativa inclusive deny-only, elevação, perfil de privilégios, primariedade, contexto interativo/serviço e fechamento de handles em todos os caminhos. Falha de fechamento invalida o resultado. Nenhuma API de ajuste de privilégio, logon, criação de conta ou execução como outra identidade foi acrescentada.

O modelo foi ajustado para usar o ponteiro de buffer tipado, reproduzir o erro 24 e injetar falhas/comprimentos. Todas as funções e asserções preexistentes de testes foram preservadas. As novas regressões comprovam os dois tamanhos fixos, falhas sem fallback, retornos menores/maiores, estruturas truncadas, enum inválido, elevação não mascarada, manutenção das consultas dinâmicas, bloqueio no preflight e saídas sem SID.

`PRESERVACAO_E_ESCOPO.json` documenta a comparação integral com a base e os helpers preservados. Produção, escritores, comparação exata de ACEs, sonda NTFS, dependências, symlinks/hardlinks e políticas operacionais permaneceram intactos. Não foi aplicado DACL, alterado privilégio ou acessado Windows real.

## Validação e entrega

`RESULTADOS_TESTES.json` registra os comandos e resultados finais reais, sem somar rodadas sobrepostas. Logs e JUnit públicos são cópias sanitizadas; os brutos permanecem fora do Git e seus hashes são vinculados no registro de custódia. `DIFF_TOKEN_E_TESTES.patch` contém a alteração integral dos dois arquivos; a comparação entre os commits base/final e o patch externo da entrega incluem também todos os documentos novos.

O roteiro Windows prepara uma worktree nova e utiliza o Python 3.12 existente, sem instalar pacotes, alterar políticas PowerShell, consultar DACLs ou executar o preflight. Primeiro deve ser autenticado o commit/manifesto novo. A consulta proposta lê somente o token atual e publica apenas o resumo booleano já existente.

Referências contratuais Win32: [GetTokenInformation](https://learn.microsoft.com/en-us/windows/win32/api/securitybaseapi/nf-securitybaseapi-gettokeninformation), [TOKEN_ELEVATION](https://learn.microsoft.com/en-us/windows/win32/api/winnt/ns-winnt-token_elevation), [TOKEN_TYPE](https://learn.microsoft.com/en-us/windows/win32/api/winnt/ne-winnt-token_type). Os exemplos/modelos desta entrega não são evidência de execução dessas APIs no Windows.

### Resultados finais em Linux

| Escopo | Aprovados | Falhas | Skips | Erros | Avisos |
|---|---:|---:|---:|---:|---:|
| Token, 20 casos anteriores e 44 novos | 64 | 0 | 0 | 0 | 0 |
| Focados DACL-01 e regressões relacionadas | 274 | 0 | 0 | 0 | 1 |
| Suíte completa de `tests/` | 3.058 | 0 | 0 | 0 | 1 |

O aviso é o já conhecido de `anyio.abc.BlockingPortal` em Starlette. As rodadas se sobrepõem, não são somadas como casos únicos. O escopo focado inclui todos os 135 casos de DACL-01 em `tools/`; a suíte de `tests/` não os coleta automaticamente. A reprodução anterior teve uma falha esperada no teste positivo com o módulo-base, registrada como diagnóstico, não como resultado final da correção. Os dois arquivos Python alterados e os snippets Python do roteiro passaram em análise sintática, sem execução dos snippets. `pip check` não encontrou requisitos quebrados. Nenhum código foi modificado após a suíte final.

## Pendências e parada

A revalidação real de `tokens.atual()` no Windows está **NÃO_VALIDADO**. Mesmo uma consulta nativa bem-sucedida não homologa DACL, isolamento entre duas contas ou política integrada ao escritor. DACL-02 e Portões B/C não foram autorizados. Symlinks nativos continuam sujeitos ao WinError 1314; `filelock 3.20.0` não foi atualizado. AUD-CPF-02 e conversões operacionais seguem bloqueados.

Publicação limitada à nova branch autorizada. Sem PR, merge, rebase ou alteração de main. Parar após a entrega para auditoria e futura revalidação do token.
