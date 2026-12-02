# Plano de VM Windows — revisão prévia, não executar P1

## Portão de autorização

P0 não autoriza preparar contas, permissões ou executar A/B. Antes de P1, o usuário precisa aprovar a VM descartável, política esperada, dados sintéticos, duas contas já provisionadas, procedimentos de criação/recuperação/limpeza e custódia. Nenhum comando de contas, ACL ou privilégio faz parte desta entrega. Não usar o computador de trabalho, custódias anteriores ou diretórios de clientes como laboratório.

## Pré-requisitos futuros

- Windows real em VM descartável aprovada, volume local/fixo NTFS, Python 3.12 existente e dependências já conferidas. Sem atualização automática.
- Duas contas padrão existentes e distintas. Sessões normais operadas pelo responsável, sem senhas no auditor, logon programático, runas, impersonação ou elevação.
- Confirmar SID binário, tipo primário, interatividade, administração inclusive deny-only, elevação, privilégios presentes/habilitados, token de thread, sessão e AuthenticationId em ambas as observações. Nome/PID/sessão não substituem SID. Não modificar tokens para alcançar o perfil.
- Autenticar commit final e manifesto da versão que for autorizada para P1. P0 não contém backend nativo de acesso: a futura implementação é outra etapa de revisão e testes, não instalação de flag/plug-in neste pacote.
- Reservar run novo e diretório sintético exclusivo fora do Git, produção e arquivos pessoais; não reutilizar basetemp ou raízes das custódias anteriores. Definir evidências em árvore separada e sob custódia privada aprovada, sem mudar sua ACL nesta etapa.
- Declarar proprietário, DACLs e herança do arquivo e ancestrais, demais identidades e direitos. Aprovar metadados e travessia separadamente, inclusive SeChangeNotifyPrivilege. Falta de VM: AMBIENTE_DACL02_NAO_AUTORIZADO. Falta de B: SEGUNDA_IDENTIDADE_NAO_DISPONIVEL.

## Incremento P1 — leitura

1. Após autorização específica, criar somente um JSON artificial e metadados sintéticos novos, sem documentos de clientes. Registrar bytes/SHA-256, volume e representação explícita de File ID, com sentinela externa também sintética.
2. Conferir toda a cadeia de caminhos/reparse e identidade dos objetos. Definir estabilidade da janela contra substituição concorrente; apenas snapshots antes/depois não excluem troca transitória. Suspender diante de concorrência não controlada, redirecionamento ou impossibilidade de correlacionar o objeto.
3. Conferir se handles do diagnóstico interferem na operação. Encerrar pins conflitantes 0x3 de forma comprovada; sua falha de fechamento impede continuar. O writer não pode ser modificado. Um eventual observador com share completo exige validação própria e não pode transformar negação DACL em sharing.
4. A executa positivo com FILE_READ_DATA, OPEN_EXISTING, share explicitamente registrado e ReadFile; compara bytes integralmente sem imprimi-los. B, realmente sob outro token, faz a tentativa contra o mesmo objeto e direito. Não usar GENERIC_READ nem atributos como substitutos do direito de conteúdo.
5. Capturar sucesso/erro imediatamente na API correspondente; correlacionar token, objeto, política e janela. Erros 2/3/32/33/87 são inconclusivos para DACL. Erro 5 também exige excluir ausência, erro de configuração, sharing e negação de outra operação/direito.
6. Registrar se a barreira foi ancestral ou do objeto. O segundo caso exige ancestrais acessíveis segundo política aprovada; não mudar permissões do computador atual para fabricar esse resultado.
7. Repetir em novos objetos/cópias aprovados e conferir objeto, volume, File ID, hashes e sentinelas antes/depois. Uma negação coerente não comprova genericamente todos os caminhos, volumes ou contextos.

## Incrementos P2/P3 — somente planejamento

P2 examina temporário recém-criado, preenchido, fechado, após replace, recibo, chave sintética, lock e resíduo após falha. Deve prever pausas/hooks de laboratório revisados, sem modificar produção nesta entrega. Proteção do final não cobre intervalos anteriores.

P3 separa criação, escrita, sobrescrita, rename, delete e solicitação/alteração de segurança. Exige cópias descartáveis novas e autorização específica por operação. WRITE_DAC demanda análise do proprietário; DELETE e DELETE_CHILD do pai precisam ser considerados. Solicitar um direito não autoriza aplicar uma DACL. Não executar nenhuma dessas operações em P0/P1 automaticamente.

## Symlinks e outros caminhos

Manter file/directory symlink, quebrado, ancestral redirecionado e caminho externo separados de junction, hardlink e 8.3. Usar sentinelas sintéticas e contratos próprios. Sem Developer Mode, elevação ou concessão automática de privilégio. WinError 1314: registrar WIN01_SYMLINK_SEM_PRIVILEGIO_1314; NAO_VALIDADO. Junction/hardlink aprovados em outra rodada não aprovam os skips de symlink.

## Custódia e parada

Guardar brutos assinados/autenticados, mapeamentos reais de identidade/DACL e evidência temporal sob custódia privada, com hashes, versões, parâmetros e run ID. Publicar apenas projeções revisadas sem nomes, SIDs, SDDL, caminhos pessoais, conteúdo ou credenciais. O transporte entre agentes, autenticidade e antirreplay durável não foram implementados por P0.

Parar em ausência de identidade/token elegível, política pendente, divergência de código/hash/objeto, erro de API, sharing artificial, alteração concorrente, falha de fechamento ou custódia/limpeza não comprovada. Preservar evidências e resíduos próprios; não apagar resíduos antigos. Limpeza futura exige escopo/identidade comprovados e autorização separada; nunca remover raízes recursivamente para obter sucesso.

DACL efetiva, integração ao writer, AUD-CPF-02 e conversões reais continuam bloqueadas. O resultado P0 não inicia P1 nem provisiona a VM.
