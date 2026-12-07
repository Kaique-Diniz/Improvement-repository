# AUD-CPF-03-DACL-01 — Preparação de auditoria de isolamento Windows

Data: 01/12/2026 — America/Sao_Paulo.

**DACL-01 PREPARADA — EXECUÇÃO NATIVA ENTRE CONTAS PENDENTE.** Esta entrega conclui somente o Portão A. Nenhum ensaio efetivo por B, alteração de DACL, criação de conta ou integração de política ao produto foi executado ou habilitado.

## 1. Base, evidência e integridade

Base: `53944be459438986d0c48a5350f980bc15156c93`, branch `fix/aud-cpf03-ntfs-nativo`. HEAD e árvore limpa foram conferidos antes das alterações. Os 552 hashes/tamanhos do manifesto publicado corresponderam; sua identificação SHA-256 é `4373051575402e07120c5d39079cbd4f1029a7ebccd8e3c939aaaeded1d6b514`. A árvore base possui 553 arquivos, incluindo o manifesto sem autorreferência.

Nova branch isolada: `audit/aud-cpf03-dacl01-preparacao`. O escopo foi registrado antes das modificações. Somente diretórios novos `tools/aud_cpf_03_dacl01/` e `docs/aud_cpf_03_dacl01/` compõem a alteração; nenhum arquivo preexistente foi modificado. Main, candidatas, relatórios e pacotes anteriores foram preservados. O commit final é identificado na entrega/recibo externo, evitando autorreferência no manifesto.

O usuário informou Windows anterior com 3.037 aprovações, 18 skips, três deseleções e zero falhas; nova sonda NTFS integrada com uma aprovação e suíte nativa com **225 aprovações, oito skips e zero falhas**, retorno 0, 552 hashes conferidos, HEAD correto e worktree limpa. Share3/hardlink tiveram evidências positivas. Esses números são **históricos relatados pelo usuário**, não execução desta etapa. Não foram recuperados JUnit brutos para reatribuir casos. Passar na sonda não homologa DACL entre contas, writer ou symlinks.

## 2. Revisão dos caminhos existentes

Foram inspecionados nove módulos, com hashes, funções, linhas e chamadas em `evidencias/MAPA_CODIGO_INSPECIONADO.json`.

### Verificação de diretórios privados

`private_simulation_json.conferir_local_privado`, linhas 39–50, valida links/tipo e alguns metadados Git. A recusa por `st_mode & 0o077` existe somente em POSIX. No Windows, essa função não consulta a DACL. O mesmo limite aparece em `billing_authority.ler_protegido` e nas verificações da autoridade. Isso confirma ausência de uma garantia DACL nessas verificações; não confirma que uma conta B realmente consegue acessar o conteúdo em um ambiente específico.

`mkdir(mode=0700)` e `chmod(0600)` não foram tratados como equivalentes a uma DACL Windows. Na base não há construção/aplicação de descritor Windows explícito pelos writers examinados.

### Escrita e substituição

`private_json.escrever_json`, linhas 8–20, cria NamedTemporaryFile no pai final, escreve/sincroniza, fecha e substitui via os.replace, com unlink no finally. O docstring menciona 0600, mas a implementação não define explicitamente uma DACL. A proteção depende do SO, diretório pai, token e parâmetros de criação.

`json_repository._gravar`, linhas 47–52, abre com xb e só depois chama chmod(0600), antes de gravar dados. Há um intervalo de arquivo recém-criado ainda vazio; no Windows o chmod não certifica a proteção dos bytes que serão escritos. `RepositorioJSON.salvar` usa gerações temporárias, manifests e current.json, com fsync de diretório somente em POSIX. A substituição do objeto não deve ser presumida como preservação da DACL antiga do destino. É necessário observar temporário vazio/preenchido, fechamento, replace e final.

`RepositorioSimulacoesJSON` grava artefato e recibo em árvores separadas; o recibo HMAC é ponto de commit lógico. A leitura confere assinatura, hash e identidade. Um órfão não deve ser aceito logicamente; sua presença no disco continua exigindo confidencialidade e limpeza. Integridade não equivale a negação de leitura por outra conta.

### Persistência documental, chaves e locks

`document_links_json` cria registro, chave, lock, evidências e cabeças imutáveis. Faz verificações de caminhos/reparse/hardlinks, FileLock e HMAC. As cabeças/registro não são um único commit físico; divergência pós-falha causa retenção por integridade. A proteção Windows das chaves/recibos/locks e dos temporários não fica comprovada por esses mecanismos.

`billing_authority` separa a raiz de autoridade dos planos e documenta a necessidade de ACL pelo ambiente. A separação de árvores não prova separação entre tokens. O `filelock==3.20.0` foi preservado; seu risco TOCTOU conhecido não foi corrigido. Um lock pode ser removido normalmente ao liberar no Windows; ausência posterior não é, por si, falha.

### Comparação exata e diagnóstico

`private_permissions.mesmas_regras` permanece byte a byte igual: compara tamanho, ordem, SID, access_mask e todos os ace_flags, incluindo INHERITED_ACE. Suas seis regressões foram executadas. Nenhuma tolerância diagnóstica foi copiada para esse comparador.

A busca AST encontrou uso do comparador diagnóstico no adaptador diagnóstico, mas não demonstrou chamada de `mesmas_regras` nos fluxos de writer/leitor revisados. Não se certifica integração por um comentário que o chame de portão. A busca não prova ausência absoluta de carregamento/chamada dinâmica por alias; a limitação está registrada em `REFERENCIAS_COMPARADORES_ACL.json`.

`windows_acl_evidence.py` permanece diagnóstico, com autorização/aplicação ao leitor falsas. A sonda NTFS Win32 mantém `EXP04_WIN_NTFS@1`, os três indicadores falsos e código DACL_WINDOWS_NAO_VALIDADA. As 107 regressões do seu modelo e a compatibilidade foram repetidas, sem alteração do módulo.

## 3. Riscos classificados e propostas separadas

| ID | Evidência/fato | Classificação atual | Proposta futura, sem implementação |
|---|---|---|---|
| R01 | Gate de modo POSIX omitido no Windows nos caminhos examinados | ALTA — lacuna de garantia estática; acesso B não demonstrado | Medir A/B e deliberar a proteção de raiz/objeto por DACL |
| R02 | Writers sem descritor Windows explícito; temporário/replace têm objetos próprios | ALTA — comportamento de permissões do lifecycle não validado | DACL-02 em temporários e final, antes de proposta Portão C |
| R03 | Chaves/HMAC, recibos e locks dependem de proteção do filesystem | ALTA — sigilo e autoridade local dependem do ambiente | Ensaios próprios de chave sintética e fronteiras de assinatura/leitura |
| R04 | Integração do comparador exato não demonstrada nos caminhos revisados | ALTA — lacuna de comprovação de integração | Mapear chamada real e origem dos ACEs antes de qualquer uso de autorização |
| R05 | rmtree(ignore_errors=True) pode ocultar resíduo; unlink pode falhar | RELEVANTE — descarte físico/completo não comprovado | Injeção de falha e custódia do resíduo em laboratório aprovado |
| R06 | Verificações por caminho antes de abertura e dependência filelock 3.20.0 | RELEVANTE — risco TOCTOU herdado; exploração não realizada | Revisão separada de identidade física, concorrência e dependência |
| R07 | WinError 1314 limita symlinks no Windows do usuário | NAO_VALIDADO — capacidade/controle nativo pendentes | VM descartável preautorizada ou registrar skip explícito |
| R08 | Falha genérica, erro 5 isolado ou sharing 32 não bastam como prova | BLOQUEANTE para aceite de evidência incompleta | Critérios correlacionados de tokens, objeto, operação e controles positivos |
| R09 | Política A/B, proprietário, metadados e ações destrutivas ainda a aprovar | BLOQUEANTE para Portão B | Deliberação expressa; nenhum grant/direito inventado pelo auditor |

Não foi reproduzida vulnerabilidade de leitura por outra conta nesta etapa. Não se converte uma lacuna de garantia em afirmação de exploração real. As correções de produção, se necessárias, dependerão de proposta específica, testes e autorização futura.

## 4. Ferramentas implementadas, somente em tools

- `tokens.py`: consulta o token atual via APIs oficiais, em Windows real. Verifica SID binário com limites, grupos inclusive deny-only, elevação, tipo, contexto interativo/serviço e privilégios presentes. Recusa impersonação. Usa TOKEN_QUERY, não muda grupos/privilégios e não abre outro processo por identidade. Tokens são fechados inclusive em erro. SIDs ficam em memória, fora de repr/saída, sem hash público persistente.
- `passivo.py`: reutiliza APIs/checagens da infraestrutura NTFS versionada para fixar caminhos sem seguir reparse. Acrescenta leitura limitada por ReadFile do objeto já aberto, nunca criação/escrita/DELETE/WRITE_DAC. Arquivo e manifesto permanecem fixados durante a coleta. Recursos são fechados e divergências bloqueiam.
- `preflight.py`: reconhece somente uma área dedicada filha direta do LocalAppData registrado, dois arquivos conhecidos, manifesto estrito e conteúdo sintético fixo. Recusa Git/bare, marcadores operacionais, extras, links/reparse/hardlinks, hashes/tipos divergentes e inventário incompleto. Erro de metadado não significa ausência de Git/arquivo. Não cria a área nem reconhece arquivos de clientes por nome parecido.
- `modelo.py`: comparação de identidades simuladas e contrato lógico de futura observação. Dois objetos/processos com os mesmos bytes de SID não viram identidades diferentes. Até um modelo coerente retorna NAO_VALIDADO e não homologa isolamento. Relatos marcados NATIVO não são aceitos por essa função de modelo.
- `__main__.py`: CLI JSON sanitizada, sem arquivo de saída automático, solicitação de senha ou executor entre contas. `--ativo` sempre é recusado antes das consultas. O retorno é sempre 2 nesta preparação, inclusive quando os pré-requisitos locais passam: B não foi observado e o Portão B é falso.

O preflight registra pré-requisitos de token, escopo e inventário local; não autentica a autoria/frescor do manifesto sintético nem substitui a conferência externa de HEAD/manifesto da candidata. O procedimento futuro exige isso antes de executar o código. O backend é interno ao diagnóstico, não uma biblioteca de autorização ou API de acesso operacional. As verificações são snapshots de uma área controlada: não certificam estabilidade contra outro processo malicioso sob o SID de A ou contra alguém que já possa escrever na própria área durante o diagnóstico. Os pins 0x3 fixam rename/delete; não são uma implementação de isolamento entre contas. A concorrência adversarial exige protocolo e revisão específicos no Portão B, sem usar este resultado passivo como prova.

A allowlist conservadora de privilégios comuns pode bloquear contextos legítimos mais amplos; não os classifica automaticamente como vulneráveis. Exige revisão separada em vez de mudar a conta para obter aprovação. O preflight não verifica SID de B, correlação entre sessões, AuthenticationId ou política efetiva entre contas: esses itens são do coordenador futuro ainda não implementado.

## 5. Plano, política e critérios

`MODELO_AMEACAS_DACL.md` separa contas padrão A/B de administradores, serviços, privilégios especiais e controle do SO. `MATRIZ_ACESSO_ENTRE_CONTAS.csv` é proposta, não política aplicada; renomear/excluir/alterar DACL, metadados e travessia têm decisões explícitas a deliberar.

`MAPA_FLUXO_ARQUIVOS.md` cobre os dez estágios pedidos, inclusive recuperação, locks e resíduos. `PLANO_WINDOWS_DACL02.md` define o futuro ambiente, dois tokens distintos, coordenação e chamadas reais, compartilhamento/rights mínimos, sentinelas, repetição, critérios de parada e custódia. Contém um plano complementar de symlinks separado de junction/hardlink.

Um negativo por B exigirá identificação, existência, positivo A, mesmo objeto, tentativa real, erro contextualizado, ausência de causas alternativas, integridade e repetição. Simulação de AccessCheck, testes sob um único SID ou pins 0x3 causando sharing violation não satisfazem isso. Nenhum desses ensaios foi habilitado.

## 6. Evidências Linux desta entrega

Com Python 3.12.14 e dependências já disponíveis, foram executados os novos testes e as regressões exatas de permissões/diagnóstico/NTFS. Os resultados finais estão em `RESULTADOS_TESTES.json` e nos JUnit/logs sanitizados. Os testes novos residem em tools, fora de testpaths=tests; por isso a integral do projeto mantém sua contagem e eles são executados separadamente.

Comandos, a partir da worktree, com `PYTHONDONTWRITEBYTECODE=1`, `PYTHONPATH=src:.` e o Python 3.12 existente:

```bash
python -B -m pytest tools/aud_cpf_03_dacl01 tests/test_private_permissions_regression.py tests/test_acl_evidence.py tools/exp04_win/test_ntfs_native.py tools/exp04_win/test_compatibilidade.py -q -p no:cacheprovider --tb=short --junitxml=<evidencias>/FOCADOS_FINAL.xml
python -B -m pytest tests -q -p no:cacheprovider --tb=short --junitxml=<evidencias>/SUITE_COMPLETA.xml
```

A CLI foi também executada efetivamente no Linux, sem mocks: o diagnóstico devolveu WINDOWS_REAL_NAO_DISPONIVEL e `--ativo` devolveu MODO_ATIVO_NAO_AUTORIZADO, ambos com saída 2 e sem consulta de conta B. As simulações das APIs/token/identidades são explicitamente modelos em memória, não execução Windows. Nenhum teste de produto ou infraestrutura preexistente foi editado.

As rodadas intermediárias foram preservadas no registro local, incluindo um erro de coleta por sintaxe em teste novo, corrigido antes das execuções finais. A suíte foi repetida após a revisão de falha fechada de metadados do preflight. Somente resultados finais são usados para o Portão A; execuções sobrepostas não são somadas como testes únicos.

### Resultados finais desta candidata em Linux

| Escopo | Aprovados | Reprovados | Ignorados | Erros | Avisos |
|---|---:|---:|---:|---:|---:|
| Focados, incluindo 91 testes novos | 230 | 0 | 0 | 0 | 1 |
| Suíte completa de `tests/` | 3.058 | 0 | 0 | 0 | 1 |

O aviso conhecido é a referência depreciada a `anyio.abc.BlockingPortal` em Starlette. São duas execuções com sobreposição; não se somam como casos únicos. Os testes novos em `tools/` foram executados explicitamente no escopo focado. Nenhum teste preexistente foi removido, relaxado ou condicionado à plataforma nesta entrega. Parsing AST dos nove arquivos novos e `pip check` também foram concluídos. As cópias públicas de logs/JUnit possuem hashes de custódia vinculados aos brutos locais.

`evidencias/PRESERVACAO_PRODUCAO.json` comprova a igualdade integral dos 553 arquivos preexistentes com seus blobs da base (incluindo o manifesto dos 552 restantes). O diff de ferramentas e testes novos está em `DIFF_FERRAMENTAS_E_TESTES.patch`; o diff completo entre os commits base/final fica disponível pela comparação Git e é preservado também como arquivo local externo. O manifesto completo relaciona a árvore entregue, exceto ele próprio.

## 7. Limitações e ponto de parada

O ambiente Codex é Linux. Os novos acessos nativos de token/leitura, a precondição Windows completa, symlinks nativos e a interação de dois tokens não foram validados em Windows real. A sonda NTFS anterior tem a evidência Windows histórica fornecida pelo usuário; isso não transfere aprovação aos módulos novos. DACL efetiva, integração ao escritor, filelock e reconciliação histórica continuam pendentes.

Foi concluída a preparação para revisão independente, com integridade, contratos, testes sintéticos e escopo preservados. O manifesto novo cobre a candidata entregue sem autorreferência; os hashes de produção preservada permitem compará-la diretamente à base. A publicação autorizada limita-se à nova branch e ZIP, sem PR/merge/rebase.

**Portão A preparado. Portões B e C bloqueados.** Não houve criação de conta, senha, ajuste de ACL/privilégio/política, conversão operacional ou reabertura da AUD-CPF-02. Parar após a entrega; DACL-02 depende de aprovação explícita posterior.
