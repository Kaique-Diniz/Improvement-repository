# Plano DACL-02 — proposta para aprovação posterior

**Portão B não autorizado.** Este plano não inicia inspeção nativa, acesso entre contas ou alteração de ACL. A ferramenta de preparação não possui modo ativo utilizável. O usuário precisará aprovar explicitamente o ambiente, a política e cada grupo de operações futuras.

## 1. Decisões e pré-requisitos antes de executar

1. Selecionar máquina/VM Windows descartável e um volume NTFS local/fixo, sem diretórios de clientes, produção ou custódias anteriores. Registrar versão, Python 3.12, dependências fixadas, commit final aprovado e manifesto. Sem atualizar dependências.
2. Designar duas contas **já disponíveis**, padrão, distintas e não administrativas. Não criar contas, alterar grupos ou pedir/armazenar senhas pelo executor. Se B não estiver disponível: `SEGUNDA_IDENTIDADE_NAO_DISPONIVEL`; não substituir por outro processo de A.
3. Aprovar a política por papel, objeto e operação da matriz. Resolver as células A_DELIBERAR, o proprietário, direitos implícitos do dono, metadados e travessia. Escolher se a rodada observará a DACL existente ou uma configuração de laboratório previamente provisionada sob autorização específica. Aprovar ensaio não autoriza genericamente aplicar DACLs ou integrar uma política ao produto.
4. Aprovar o procedimento de criação das cópias sintéticas, pausas do harness, sincronização, recuperação, custódia e limpeza. Modificar, sobrescrever, renomear, excluir e testar WRITE_DAC são ações potencialmente destrutivas: dependem de autorização explícita e de cópias descartáveis diferentes por cenário.
5. Confirmar tokens reais em ambos os contextos: TokenUser, tipo primário, elevação, grupos inclusive deny-only, privilégios presentes/habilitados/removidos, token de thread, sessão e AuthenticationId para correlação. Nenhum privilégio pode ser habilitado para facilitar o teste. O verificador desta entrega cobre o token atual, não a orquestração/verificação cruzada de B, sessão ou AuthenticationId.
6. Reservar identificador novo por rodada. O identificador e os manifests não provam sozinhos autoria, autorização ou frescor; a custódia deve recusar execuções reutilizadas e evidências anteriores. Criar a área futura com falha se já existir. Não reutilizar basetemp.

No cenário principal, a ferramenta passiva é conservadora: recusa token administrativo, elevado, de serviço/não interativo, impersonação e privilégios fora do perfil padrão monitorado. Se um contexto legítimo precisar de outro perfil, parar para revisão; não alterar o token ou o verificador para obter aprovação.

## 2. Preparação sintética proposta

Uma área por rodada, filha direta do LocalAppData obtido pelo Windows, com nome `DACL01-<32 hex>`. O preflight atual reconhece exatamente dois objetos, ambos criados **somente na futura preparação autorizada**:

- `.dacl01-sintetico.json`: contrato `DACL01_AREA_SINTETICA@1`, run ID, nome fixo `amostra_sintetica.json`, SHA-256 real dos bytes desta amostra, `documento_real=false`, `proposito=AUDITORIA_DESCARTAVEL`.
- `amostra_sintetica.json`: apenas `tipo=DACL01_AMOSTRA_SINTETICA` e `documento_real=false`, em JSON UTF-8 estrito. Nenhum nome, documento ou contato real.

O programa não cria esses objetos. Recusa extras, links quebrados, hardlinks/reparse, Git/bare, marcadores de candidata/área operacional nos ancestrais, hashes divergentes, placeholders, chaves duplicadas ou JSON não finito. A declaração é autodeclarada; seu propósito sintético tem de ser conferido pelo custodiante. Não é prova de proveniência nem autorização.

Invocação futura, apenas diagnóstica e depois da preparação/revisão autorizada:

```text
<Python 3.12 existente> -B -m tools.aud_cpf_03_dacl01 --area <area sintética aprovada>
```

Sem `.ps1`, alteração de ExecutionPolicy ou elevação. A CLI não escreve evidências: imprime JSON sanitizado, sempre com portão B falso e retorno 2. Mesmo com todos os pré-requisitos locais conferidos, retorna `SEGUNDA_IDENTIDADE_NAO_DISPONIVEL`: não executa B, não conhece B e não homologa DACL. `--ativo` é sempre recusado, antes de consultas de arquivo/token.

O read-only preflight não substitui o plano de ensaio completo: aceita um caso mínimo, não uma área de produto real nem toda a coleção de chaves/locks. Para o lifecycle completo será necessário o coordenador futuro aprovado, com escopos distintos por cenário; não ampliar o manifesto atual silenciosamente.

## 3. Desenho do executor futuro — ainda não implementado

- Dois agentes/terminais humanos de teste, autenticados pelo mecanismo normal do Windows fora do auditor, um sob A e outro sob B. Nenhum LogonUser/CreateProcessWithLogonW/impersonação/runas com credenciais persistidas no executor.
- Coordenador com run ID, aliases públicos A/B/OBJETO-01, política versionada, hashes e identidade física do objeto. A relação real SID/token/sessão fica sob custódia privada autorizada. Os IDs públicos não substituem comparação dos SIDs reais em memória/evidência privada.
- Obter pré-observação DACL e integridade pelo contexto autorizado. Fechar todos os handles/pins de diagnóstico que possam criar conflitos de compartilhamento antes das tentativas. Uma barreira de sincronização não deve mudar o acesso esperado.
- A verifica a existência e faz a operação positiva apropriada. B realiza chamada real sobre **o mesmo objeto**. Registrar API, desired access, disposition, share flags, Win32 capturado imediatamente e resultado, sem caminhos/conteúdo/SIDs públicos.
- Preferir OpenExisting para leitura/modificação de objeto existente. Selecionar e registrar o menor conjunto de direitos realmente necessário à operação. GENERIC_READ inclui direitos adicionais: uma negação por READ_CONTROL/atributos não comprova negação de FILE_READ_DATA. Avaliar direitos de conteúdo e metadados separadamente, com controle positivo para o mesmo conjunto de flags. Abrir para leitura não significa que o conteúdo tenha sido lido: confirmar ReadFile e contagem/bytes esperados no positivo, sem imprimi-los. B deve ser testado no direito exato em discussão.
- Separar leitura de dados, atributos, listagem, travessia, WRITE_DAC e DELETE/rename. `AccessCheck` ou simulação pode auxiliar diagnóstico, mas não substitui tentativa real pela segunda identidade.
- Distinguir a barreira efetiva do caminho completo da política do arquivo isolado. Uma negação de um ancestral pode comprovar negação no caminho observado, mas não prova por si só a DACL própria do arquivo; investigar em subcenário aprovado sem modificar pastas reais.
- Repetir em cópias e objetos novos, incluindo temporário vazio, temporário preenchido, arquivo final pré-existente, objeto após replace, recibo, chave sintética, lock em uso e resíduo após falha. A janela observada deve ser identificada; ensaio apenas do final não cobre o temporário.

Rename/delete exigem também considerar o direito DELETE do objeto e a via DELETE_CHILD do diretório pai; não deduzir proteção apenas da ACE do arquivo. A política e os controles devem cobrir ambos.

Durante a gravação, o handle real do writer pode negar sharing e produzir erro 32 em vez de negação DACL. Não alterar suas flags ou antecipar fechamento para produzir um resultado desejado. Registrar essa limitação e observar separadamente a janela após o fechamento do temporário e antes do replace, usando somente hooks do laboratório futuramente autorizados.

A coleta passiva atual usa share 0x3 para fixar objetos. Não manter esses pins durante testes de rename/delete de B: isso produziria erro 32 em vez de testar a DACL. Um eventual handle observador com share completo precisa ser validado no harness futuro, correlacionando File ID/volume antes/depois, sem mascarar trocas. Nenhuma alteração dessas flags é feita nesta entrega.

## 4. Critérios para interpretar cada resultado

O acesso só poderá ser classificado APROVADO quando todos os requisitos forem comprovados e correlacionados: A e B reais/distintos; tokens elegíveis; objeto sintético existente e idêntico; positivo de A; tentativa real de B; política esperada definida; negação de segurança identificada; exclusão de ausência/configuração/sharing; bytes e identidade preservados quando deveriam permanecer; DACL/evidências sanitizadas e repetição coerente.

- Acesso indevido de B efetivamente observado e autenticado: REPROVADO para a operação/objeto; não apagar o contraexemplo.
- Erros 2/3 (ausência/caminho), 32/33 (sharing/lock), 87 (parâmetro) ou mensagem genérica: INCONCLUSIVO/EVIDENCIA_INSUFICIENTE, não negação DACL comprovada.
- Win32 5 sozinho também é insuficiente. Deve ser relacionado ao token, objeto, operação e controles positivos.
- Pré-requisito ausente: BLOQUEADO. Cenário não executado/skip: NAO_VALIDADO, com motivo literal.
- Resultado de modelo: NAO_VALIDADO para isolamento, mesmo quando os critérios lógicos são coerentes. Não importar as aprovações dos testes de infraestrutura para a matriz entre contas.

Uma execução positiva comprova somente os objetos, caminhos, tokens, volume e versão examinados. Não generalizar para qualquer raiz configurável, serviço, usuário administrativo, volume remoto ou ambiente de cliente.

## 5. Symlinks e caminhos alternativos

Plano complementar, separado de junction/hardlink e do cenário A/B principal:

| Cenário | Evidência exigida |
|---|---|
| Symlink de arquivo | Rejeição do link e preservação integral da sentinela do destino |
| Symlink de diretório | Nenhum percurso ao destino; controle positivo no objeto regular separado |
| Link quebrado | Recusa explícita, sem criação no caminho alvo |
| Ancestral redirecionado | Recusa antes de leitura de conteúdo ou gravação |
| Link/caminho externo | Nenhum acesso fora da área autorizada; sentinelas externas sintéticas |
| Junction | Ensaio próprio de reparse, sem tratá-lo como prova dos symlinks |
| Hardlink | Contrato específico do leitor/adaptador, File ID/link count e preservação; não presumir política única para todo módulo |
| 8.3/case/alias | Comparação nativa apropriada e objeto correto; não aproximação textual para autorizar dados |

Não habilitar Developer Mode, elevar conta ou conceder privilégio no computador atual. Se a capacidade continuar ausente: `WIN01_SYMLINK_SEM_PRIVILEGIO_1314; NAO_VALIDADO`. Uma VM descartável alternativa, já provisionada e expressamente autorizada, pode ser proposta para uma rodada separada. Um token com privilégio fora da allowlist não passa a ser cenário principal só porque consegue criar links.

## 6. Custódia, recuperação e parada

Guardar brutos, JUnit e snapshots de segurança em diretório privado de evidências distinto do produto e da área destrutiva, fora do Git. Vincular SHA-256, versão do coletor, run ID, parâmetros e identidades privadas; publicar somente aliases, números/códigos e hashes não pessoais previamente revisados. A ferramenta atual não persiste SIDs, tokens ou mapeamentos entre contas e não implementa esse coordenador/custódia.

Snapshots completos de DACL/SDDL e identidades reais exigem custódia privada aprovada; não entram em CSV/log público. Preserve os hashes de brutos e cópias sanitizadas, motivos de skips e falhas. Logs stdout/stderr de subprocessos não podem ser perdidos por NativeCommandError; coleta futura deve capturá-los de forma estruturada.

Parar se houver divergência de hash/HEAD, identidade, privilégio, reparse, objeto inesperado, falta de B, falha de API, alteração concorrente, conflito de compartilhamento, impossibilidade de localizar o ponto do lifecycle ou limpeza não comprovada. Não reparar o ambiente, alterar políticas ou eliminar evidências para continuar.

Nenhum resíduo antigo deve ser acessado/removido. Limpeza futura só no escopo próprio comprovado, após preservar evidências e sob procedimento aprovado; sem rmtree/Remove-Item recursivo genérico. Uma falha de limpeza preserva o diagnóstico e impede declarar descarte completo.

Portão C permanece bloqueado: um resultado DACL-02 não autoriza automaticamente alterar writers, copiar tolerâncias do diagnóstico para produção, trocar dependências, integrar main ou liberar conversões reais.
