# AUD-CPF-03-DACL-02/P0 — Executor de modelos

Data: 02/12/2026 — America/Sao_Paulo.

**DACL-02/P0 PREPARADA — ENSAIO REAL ENTRE CONTAS PENDENTE.**

## Base e escopo

Base obrigatória: `5278a49f3686a73035862b2a586f0c1160cda3bc`, branch `fix/aud-cpf03-dacl01-token-size`, árvore inicialmente limpa. Foram autenticados os 598 arquivos registrados no manifesto anterior e o próprio manifesto, SHA-256 `96f862e6f5c04f29eaed845555b17bf2e5e9c07f3a4a6ebfa671ad1e620f42f2` (599 arquivos na árvore). A nova worktree está na branch `audit/aud-cpf03-dacl02-p0-executor`.

O escopo registrado antes da implementação contém somente diretórios novos `tools/aud_cpf_03_dacl02/` e `docs/aud_cpf_03_dacl02_p0/`. Nenhum arquivo preexistente foi alterado. O manifesto novo cobre a candidata integral, exceto ele próprio; o SHA do commit final e o SHA do ZIP constam da entrega/recibo externo, evitando autorreferência.

A instrução informa token Windows real lido em Python 3.12.10, saída 0, primário/interativo, sem administração/elevação/privilégios especiais, 598 hashes e worktree limpa. Essa é evidência histórica **fornecida pelo usuário**, não execução de P0. A mesma instrução mantém dois skips de symlink sem validação nativa. Os números Linux anteriores (64/274/3.058) não são transferidos aos módulos novos.

## Arquitetura implementada

- `contratos.py`: DTOs imutáveis de modelo, estados, operações, códigos seguros e validação de tipos. Campos privados não têm representação textual automática. Não há carregador de JSON/JUnit/credenciais ou mecanismo de autenticação de relatos nativos.
- `identidade.py`: agente de projeção que reutiliza o DTO `Identidade` do coletor DACL-01 aprovado, sem modificá-lo ou chamar `tokens.atual()` nesta execução. Verifica o contrato de modelo, SID binário em memória, primariedade, contexto interativo, administração/deny-only agregados, elevação, privilégios especiais, impersonação, sessão, AuthenticationId e janela temporal declarados no modelo. Projeta somente aliases/booleanos. O desenho de coleta real futura usa o coletor validado; as extensões necessárias continuam pendentes.
- `acesso.py`: interface do agente de acesso, backend simulado concreto e recursos simulados com fechamento verificável. `BackendRealIndisponivel` recusa a própria construção incondicionalmente. Nenhum método nativo de arquivo, executor de processo ou API de mudança de segurança foi implementado. O coordenador aceita somente a classe concreta de modelo e não chama callbacks externos injetados.
- `coordenador.py`: valida execução, política, laboratório virtual, identidades A/B distintas, eventos de duas repetições A/B, objeto/volume/File ID/hash e sentinela, direitos/flags, leituras, erros e liberação de recursos. Trata reuso dentro da mesma instância; não alega registro durável. Nenhuma operação de filesystem é realizada.
- `exemplo.py`: cenário exclusivamente artificial em memória. Não cria arquivo JSON no disco, contas ou laboratório. SIDs/identificadores de sessão/File IDs são marcadores de modelo, sem origem no computador.
- `__main__.py`: sem argumentos, bloqueia por `AMBIENTE_DACL02_NAO_AUTORIZADO`. A opção `--modelo-sintetico` avalia apenas esse exemplo, sem aceitar paths, tokens ou resultados externos. Não existe flag ativa/backend real. Retorna sempre 2, inclusive em modelo coerente; ajuda estática do argparse não é resultado de homologação.

## Resultado lógico e segurança

`APROVADO` consta do vocabulário reservado à etapa futura, mas **não é produzido por P0**. Modelo coerente retorna `NAO_VALIDADO/CRITERIOS_COERENTES_SOMENTE_NO_MODELO`. Contradição de acesso B retorna `REPROVADO` **no modelo**, não uma vulnerabilidade Windows demonstrada. Contrato/pré-requisito ausente resulta em `BLOQUEADO`; evidência insuficiente/erro alternativo, em `INCONCLUSIVO`. Todas as saídas mantêm DACL efetiva, política real aprovada, P1, integração ao escritor e ensaio real falsos.

As duas identidades não são consideradas distintas por PID, nome ou sessão. A comparação usa bytes de SID, em memória, e exige contextos de autenticação correlacionados diferentes no cenário modelado. Dois processos/sessões do mesmo SID são recusados. Isso é lógica de modelo, não validação Win32 desses marcadores.

O cenário P1 modelado exige `FILE_READ_DATA=1`, `OPEN_EXISTING=3` e compartilhamento completo `7`, sem substituir o teste por GENERIC_READ ou leitura de atributos. A precisa abrir, executar a leitura modelada e obter todos os bytes fixos; B deve ter a abertura negada. Conceder a abertura FILE_READ_DATA a B já contradiz a negação proposta, mesmo que uma leitura posterior falhe. Erros 2/3/32/33/87 não são negação DACL; erro 5 sem contexto também é inconclusivo. Origem ancestral coerente é identificada como barreira do caminho, sem atribuir proteção à DACL própria do arquivo.

Recursos de modelo fecham em finally; falha de fechamento impede conclusão coerente. Não há handle Windows de auditoria a provocar sharing nesta entrega. Os pins reais 0x3 existentes não foram modificados.

## O que permanece apenas projetado

O agente real de identidade deverá chamar `tokens.atual()` preservado e obter adicionalmente sessão, AuthenticationId, privilégios habilitados e a correlação temporal, sob autorização específica. O DTO atual não oferece todas essas evidências; P0 não inventa sua coleta. A elegibilidade histórica de A não substitui a futura verificação de A/B no laboratório.

O backend de acesso nativo, assinatura/autenticidade e custódia durável de eventos, observação DACL, correlação física durante a janela real e sincronização entre sessões **não foram implementados**. Pre/post File ID e hash em relatos não provam ausência de troca transitória: o protocolo real terá de demonstrar estabilidade no laboratório controlado e excluir escritores/redirecionamentos concorrentes. Não há sandbox contra código Python malicioso no mesmo processo; o limite publicado é a ausência de capacidade nativa nesta implementação e sua CLI fechada, não uma barreira contra reescrita deliberada do programa.

Os contratos enumeram P2/P3 para revisão, mas o coordenador só aceita o cenário lógico de leitura P1. Não implementa criação, escrita, replace, rename, delete, WRITE_DAC ou aplicação de ACL.

## Validação e preservação

As execuções finais e comandos estão em `RESULTADOS_TESTES.json`, com JUnit/logs sanitizados vinculados por hashes aos brutos locais. A primeira rodada de desenvolvimento detectou IDs artificiais com tamanho de 17 em vez de 16 bytes no exemplo/sonda; as validações recusaram o contrato. Foram corrigidos somente esses dados sintéticos novos, sem enfraquecer asserções. Os registros intermediários ficaram preservados fora do Git; não são aprovação final.

A prova `evidencias/PRESERVACAO_BASE.json` compara integralmente os 599 arquivos preexistentes aos blobs da base. Preservam-se produção, testes históricos, tokens.py, escritores, sonda NTFS, comparador exato de ACEs, dependências, matrizes DACL-01 e hashes homologados. O diff dos arquivos de ferramenta/teste novos acompanha a entrega; a comparação base/final fornece o diff integral incluindo documentos. Nenhuma conta, ACL, política ou arquivo de cliente foi acessado/modificado pelo executor P0.

### Resultados finais reais em Linux

| Escopo | Aprovados | Falhas | Skips | Erros | Avisos |
|---|---:|---:|---:|---:|---:|
| Modelos novos P0 | 142 | 0 | 0 | 0 | 0 |
| P0 + DACL-01/token + NTFS/ACEs/compatibilidade | 416 | 0 | 0 | 0 | 1 |
| Suíte completa `tests/` | 3.058 | 0 | 0 | 0 | 1 |

Os focados incluem as 274 regressões anteriores (135 casos DACL-01, incluindo 64 de token; 107 NTFS; 6 comparador exato; 12 ACL; 14 compatibilidade). O aviso conhecido é DeprecationWarning de anyio.abc.BlockingPortal em Starlette. As rodadas se sobrepõem e não devem ser somadas como casos únicos. A suíte de `tests/` não coleta automaticamente os testes em `tools/`, executados explicitamente nos focados. AST e `pip check` concluídos, sem instalação. A CLI Linux foi conferida nos modos padrão, modelo e argumento ativo recusado, sempre com retorno 2. Os snippets Python do roteiro foram apenas analisados sintaticamente, não executados em Windows.

## Parecer e parada

O plano da VM, a política proposta e o roteiro P0 são para revisão. A publicação autorizada se limita à nova branch, sem PR/merge/rebase ou mudança de main. Não executar P1 automaticamente. Homologação DACL efetiva, integração aos escritores, AUD-CPF-02, conversões operacionais e symlinks nativos ainda pendentes continuam bloqueados.
