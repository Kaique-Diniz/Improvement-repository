# Requisitos verificáveis do laboratório — proposta, nada provisionado

## Escolha e fronteira

Prioridade: (1) computador Windows dedicado existente e autorizado; (2) VM Windows descartável em infraestrutura separada autorizada; (3) outro Windows isolado que cumpra todos os requisitos. A máquina de trabalho não é selecionada automaticamente. Windows 11 Pro e cerca de 7,5 GB de RAM total/ausência de VM são relatos históricos; não houve nova medição, WMI ou inventário de configuração.

O laboratório deve excluir documentos de clientes, credenciais operacionais, pastas sincronizadas, custódias anteriores e candidatas auditadas. O plano não promete resistência a administrador/kernel/hipervisor hostil: esses operadores são parte da confiança a aprovar. Contas A/B não podem controlar o coletor independente ou o diário. Se o objetivo exigir resistência a esses atores, o desenho atual é insuficiente e G1/G4 não abrem.

| Requisito | Evidência futura mínima e custódia | Impedimento |
|---|---|---|
| Ambiente identificado e consentido | Identificador privado, responsável, período e fronteira autorizados | Máquina não identificada/aprovada: G1 fechado |
| Windows suportado | Windows 11 x64 suportado, build/edição e patch registrados privadamente; diferenciar metadado declarado de confirmação operacional | SO fora do perfil: bloqueio, sem shim/fallback |
| Python existente | CPython 3.12 AMD64 suportado no escopo, executável/stdlib/código autenticados e dependências registradas sem atualização automática | Intérprete/manifesto divergente: bloqueio |
| NTFS local | Volume fixo local NTFS conferido futuramente por APIs autorizadas; não SMB, rede, FAT, nuvem ou redirecionamento | Volume/capacidade incertos: bloqueio |
| Duas identidades | A/B padrão já provisionadas, SID distintos, sessões normais independentes, token primário interativo estável | Sem segunda conta autorizada: G1 fechado |
| Sem bypass administrativo | Não elevado; sem grupo administrativo inclusive deny-only; sem impersonação/token de thread; privilégios presentes/habilitados/removidos avaliados pelo contrato conservador P1-PR | Token incompleto, instável ou não elegível: bloqueio |
| Caminho do ensaio | Raiz nova/exclusiva, ancestrais e alvo sem reparse, aliases inesperados ou hardlinks; inventário e identidade conferidos sem seguir redirecionamentos | Objeto externo, substituição ou origem ambígua: bloqueio |
| Política revisada | Proprietário, grupos reais, ACEs, herança, ancestrais e máscaras exatas aprovados (G2) | Política não aprovada/aplicação não autorizada: não iniciar |
| Artefato positivo | Conteúdo sintético não vazio, tamanho/bytes esperados conhecidos, sentinelas fora do alvo; nenhuma fonte financeira | Fonte real/privada ou sentinela desconhecida: bloqueio |
| Independência do observador | Processo/identidade/relação temporal, direitos e mecanismo de estabilidade aprovados sem mascarar direito de B | Hash/snapshot isolado: insuficiente |
| Isolamento de hospedeiro/rede | Revisão prévia das fronteiras, compartilhamentos, clipboard/pastas montadas, sincronização, acesso remoto e tarefas concorrentes | Não assumir que VM ou localhost bastam |
| Recursos e duração | RAM/espaço/tempo suficientes documentados pelo responsável antes da janela | Pressão de recursos/interrupção: preservar e encerrar |
| Custódia privada | Área independente do objeto sob teste e do Git, acesso restrito e recuperação/autenticidade/antirreplay aprovados (G4) | Proteção circular pela DACL testada: bloqueio |
| Retenção e recuperação | Responsável, prazo, backup/rollback do laboratório, diagnóstico e remoção autorizada de resíduos próprios | Sem protocolo de parada: não abrir G5 |

Dados de conta, SID, AuthenticationId, sessão, caminhos, volume/File ID, tokens e DACL reais ficam privados. A versão pública só apresenta aliases, quantidades, estados e códigos seguros. Não usar hash de SID como anonimização suficiente.

## Precondições sem contornos

As futuras verificações são especificação, não comandos executáveis ou autorização para realizá-las. Não criar conta, instalar hipervisor, habilitar Developer Mode, elevar privilégios, executar logon programático ou mudar ExecutionPolicy para satisfazê-las. Provisionamento, se necessário, deverá ocorrer sob autorização separada por operador habilitado. O agente de prova roda como a conta padrão real; o executor não deve receber senha ou trocar de identidade.

Se o ambiente não permitir symlink, registrar a capacidade como NÃO_VALIDADO com causa, sem elevar privilégio e sem transferir aprovação de junction/8.3/hardlink. O primeiro ensaio de leitura não autoriza criar links adversariais. Não alterar o motor de cleanup, pins aprovados ou sonda NTFS para facilitar P1-B.

## Interrupção e recuperação futura

Suspender novas operações ao perder precondição, identidade, política, estabilidade ou custódia. Não modificar ACLs/direitos para obter resultado. Encerrar/liberar apenas recursos próprios com resultado de cada fechamento, persistir o parcial e marcar a rodada abortada sem reciclar nonces. Recolher sentinelas e evidências antes de limpeza. Remoção/restore só depois de autorização específica e prova de propriedade dos resíduos; nunca acessar contêineres residuais/custódias antigas. Não fazer retry ilimitado nem continuar uma rodada incompleta como se não tivesse ocorrido.

O isolamento do hospedeiro é condição de G1, não demonstrado pelo planejamento. Todos os requisitos acima estão PENDENTES_DE_VERIFICACAO para o futuro laboratório.
