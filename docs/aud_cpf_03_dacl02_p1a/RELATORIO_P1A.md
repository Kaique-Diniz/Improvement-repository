# AUD-CPF-03-DACL-02/P1-A

Data: 02/12/2026 — America/Sao_Paulo.

**DACL-02/P1-A PREPARADA — AGENTE NATIVO NÃO ATIVADO.**

## Base e preservação

Base: `ca7de7147b680c81b7b17821733c5d7e82ec840f`, branch `audit/aud-cpf03-dacl02-p0-executor`, inicialmente limpa. Foram autenticados os 628 hashes/tamanhos do manifesto P0 e o próprio manifesto, SHA-256 `87078ac67862118863958c7df31dd049eca09625a9cb1c1d1a85a653047ec5a0` (629 arquivos na árvore). Branch/worktree nova: `feat/aud-cpf03-dacl02-p1a-agente-nativo`.

Escopo registrado antes da implementação: somente arquivos novos em `tools/aud_cpf_03_dacl02_p1a/` e `docs/aud_cpf_03_dacl02_p1a/`. Nenhum arquivo anterior foi modificado. A prova de preservação compara os 629 arquivos a seus blobs Git. O manifesto novo cobre a candidata inteira, menos ele próprio; o commit final e o ZIP são identificados na entrega e recibo externo, evitando autorreferência.

## Implementação

- `_abi.py`: tipos de largura explícita e estruturas Win32; contratos ctypes de CreateFileW, ReadFile, GetFileInformationByHandleEx, CloseHandle, GetFileType, GetFinalPathNameByHandleW, GetDriveTypeW e GetVolumeInformationByHandleW. O binding admite exclusivamente uma biblioteca concreta de modelo e funções da classe de simulação. **Não há carregador WinDLL**, resolução de DLL real ou opção de backend real.
- `_modelo.py`: APIs exclusivamente simuladas em memória, com handles/arquivos artificiais, buffers ctypes e injeções controladas de erro. Não é um wrapper do sistema operacional. O registro privado de chamadas não é exportado: contém caminhos virtuais e buffers e deve permanecer privado mesmo em modelo.
- `agente.py`: lógica preparada de abertura/leitura, metadata, checagens, erro imediato e fechamento reverso. Só opera através dos bindings concretos de modelo. O corpo privado não constitui autorização ou interface para DLL externa.
- `_contratos.py`: plano/evidência/snapshot imutáveis, projeção pública de lista positiva e bloqueio incondicional `executar_real`. Relatos têm origem MODELO fixa e não podem ser promovidos a NATIVO. Validações locais não inventam códigos Win32: o campo é nulo nessas verificações; códigos inválidos de modelo também não são publicados como inteiros autênticos.
- `_identidade.py`: interface de extensão futura, hoje apenas validação de sessão, AuthenticationId, janela e atributos de privilégios simulados. Não chama tokens.atual nem GetTokenInformation; as estruturas LUID/TOKEN_STATISTICS foram preparadas, sem coletor adicional ativado.
- `exemplo.py`/`__main__.py`: exemplos A e B artificiais. Padrão bloqueado, retorno 2. `--modelo-sintetico` avalia ambos em memória, também retorno 2. Não aceita paths, credenciais, aprovação, modo ativo ou variável de ambiente que libere execução.

## Sequência e limites

A lógica primeiro valida o contexto pelo coordenador P0 preservado, incluindo SID distinto, perfil de token, política **somente no modelo**, run, laboratório, sentinela e duas repetições anteriores modeladas. Confere extensão de identidade e antirreplay nesta instância (não durável). Só depois chama APIs simuladas.

Abre ancestrais com READ_ATTRIBUTES e o alvo com **FILE_READ_DATA=1**, OPEN_EXISTING=3, share=7 e OPEN_REPARSE_POINT/BACKUP_SEMANTICS explícitos. Confere disco local/NTFS, cadeia, caminho final literal, tipos, reparse, links, volume e File ID 128. Leitura parcial é acumulada até o tamanho exato, com EOF posterior e SHA-256; truncamento, excesso ou hash divergente são inconclusivos. Compara snapshots dos handles antes/depois. LastAccessTime não é usado como invariante, pois a própria leitura pode atualizá-lo.

Não há aproximação textual de Unicode/8.3 para autorizar: comparação literal pode bloquear um alias legítimo. Isso é limitação conservadora pendente de revisão nativa, sem alterar os controles anteriores. FileIdInfo indisponível provoca recusa; não há fallback para FileIndex de 64 bits ou padding.

Falhas de API capturam o código imediatamente antes de metadados/cleanup. Todos os handles abertos recebem tentativa de fechamento em ordem reversa. Falha de CloseHandle bloqueia a rodada e preserva o erro anterior separadamente. Não se repete fechamento cegamente nem se alega recurso liberado após falha.

Erro 5 ao abrir o alvo sob B, com contexto de modelo coerente, resulta somente em NAO_VALIDADO; contexto insuficiente é INCONCLUSIVO. Erros 2/3/32/33/87 não comprovam DACL. Se a abertura FILE_READ_DATA por B foi concedida e o objeto foi correlacionado, erro posterior de ReadFile não apaga a concessão contrária à política no modelo. Falhas de integridade/fechamento mantêm suas barreiras e os fatos da abertura nos campos de evidência.

**Negação de READ_ATTRIBUTES de um ancestral não comprova negação de travessia/conteúdo.** Esse caso é inconclusivo e registra que o alvo não chegou a ser tentado. A origem OBJETO/CAMINHO_OBSERVADO da evidência P0 é preservada como **contexto simulado**, não diagnóstico nativo deduzido da sequência de APIs.

## Lacunas obrigatórias antes de qualquer ativação

O modelo não prova que as consultas de metadata sobre um handle com somente FILE_READ_DATA estarão disponíveis em todos os Windows/volumes. Se a API requerer direitos adicionais ou falhar, não acrescentar GENERIC_READ/READ_ATTRIBUTES ao pedido de leitura para obter sucesso. P1-B deverá revisar e validar um observador de identidade autorizado separado, mantendo o direito testado de B exato. Uma negação de metadata não é prova de negação de conteúdo.

Pins com share completo e snapshots não excluem trocas transitórias ou escrita maliciosa concorrente. A ativação requer protocolo de estabilidade/autenticidade, validação de reparse em cadeia e observação física durante a janela real; não basta mudar o carregador para WinDLL. Não se confere segurança contra código Python malicioso já executando no próprio processo.

Faltam coleta real suplementar de token, autenticação/correlação entre agentes, aprovação de política e ambiente, observação DACL, custódia durável e ensaio real. Os resultados são de modelos Linux, sem teste de interoperabilidade Win32 real, arquitetura Windows ou diferenças de wchar_t. A memória ctypes do host é simulação de ABI, não prova da chamada nativa.

Não foi criada VM ou instalada ferramenta. A limitação de RAM informada impede presumir um laboratório virtual disponível. Qualquer ambiente alternativo dependerá de escolha e autorização posterior; não utilizar automaticamente o computador de trabalho.

## Evidências e parada

`RESULTADOS_TESTES.json` e os JUnit/logs sanitizados registram somente execuções efetivas em Linux. Os números Windows da instrução são históricos fornecidos pelo usuário, sem novo ensaio nesta tarefa. O diff de ferramentas/testes acompanha a entrega; a comparação dos commits base/final inclui integralmente os documentos. Os brutos intermediários foram preservados externamente e não somados às execuções finais.

### Resultados finais reais em Linux

| Escopo | Aprovados | Falhas | Skips | Erros | Avisos |
|---|---:|---:|---:|---:|---:|
| APIs simuladas e agente novo P1-A | 73 | 0 | 0 | 0 | 0 |
| P1-A + regressões DACL-01/P0/NTFS/ACEs | 489 | 0 | 0 | 0 | 1 |
| Suíte completa `tests/` | 3.058 | 0 | 0 | 0 | 1 |

Os focados contêm as 416 regressões anteriores, incluindo 64 casos de token, 142 P0, 107 NTFS, comparador exato e compatibilidade. O aviso conhecido é DeprecationWarning de anyio.abc.BlockingPortal em Starlette. Rodadas sobrepostas não são somadas; a suíte de `tests/` não coleta automaticamente `tools/`, executado explicitamente nos focados. A suíte completa foi repetida após a revisão final da distinção atributos/travessia. Nenhum código foi alterado depois da última suíte. AST, estruturas/offsets de memória do host e pip check foram conferidos sem instalação. A CLI Linux foi executada só nos modos bloqueado/modelo, sem DLL real. O roteiro Windows teve apenas seu snippet Python analisado sintaticamente; não foi executado em Windows.

Publicar somente a nova branch, sem PR/merge/rebase ou mudança de main. P1-B, P2/P3, integração aos escritores, DACL efetiva, AUD-CPF-02 e conversões reais permanecem bloqueados; symlinks nativos pendentes continuam não validados. Encerrar após a entrega para revisão.
