# Plano de ativação futura P1-B — NÃO AUTORIZADA

P1-A não pode ser ativada por configuração. A futura etapa exigirá alteração separada de código, revisão técnica e autorização expressa, mantendo o agente atual bloqueado. Não executar este plano automaticamente.

## Condições anteriores à implementação/ativação

1. Escolher e aprovar um Windows descartável/controlado disponível. A limitação de RAM informada impede presumir VM no computador de trabalho. Alternativas podem ser máquina de laboratório dedicada ou infraestrutura já provisionada, somente após decisão do usuário. Não instalar hipervisor, programas, Hyper-V, mexer em BIOS ou configurar VM nesta tarefa.
2. Designar duas contas padrão já provisionadas, distintas e operadas por suas sessões normais. Não criar usuários, armazenar senhas, alterar grupos, habilitar privilégios, elevar, impersonar ou executar logon programático.
3. Deliberar política real: proprietário, ancestrais, demais identidades do sistema, leitura de conteúdo A permitido/B negado, metadados/travessia separados, poderes implícitos do dono. A proposta anterior não é política aprovada. Provisionar ACL de laboratório exige autorização específica; não se autoriza aqui icacls, Set-Acl ou SetNamedSecurityInfo.
4. Aprovar dados sintéticos, escopo exclusivo fora do Git/custódias anteriores, sentinelas, run/frescor, custódia privada e recuperação. Não reutilizar diretórios ou resíduos de tarefas anteriores.
5. Autenticar versão/manifesto, dependências existentes e Python 3.12. Não atualizar dependências ou mudar ExecutionPolicy para contornar bloqueios.

## Alterações técnicas a revisar antes de carregar DLL

- Implementar loader nativo e controle de autorização como mudança nova, nunca remover só o teste de tipo do modelo. Validar Windows real, escopo descartável, tokens/política e todos os pré-requisitos antes de qualquer acesso.
- Reutilizar tokens.atual e implementar a extensão de sessão/AuthenticationId/atributos de privilégios com limites e tipos oficiais, correlacionando o mesmo token antes/depois. Revisar a representação de LUID, tamanhos de estruturas e arquitetura; a simulação Linux não valida wchar_t/ABI Windows.
- Validar GetFileInformationByHandleEx e FileIdInfo no ambiente. Não usar fallback de 64 para 128 bits. Se as consultas de metadata exigirem direitos além de FILE_READ_DATA, projetar observador A autorizado e separação explícita de direitos. **Não ampliar o pedido de B com GENERIC_READ/READ_ATTRIBUTES para conseguir metadata**. Falha de consulta de atributos não comprova negação de conteúdo.
- Definir estabilidade da identidade durante a janela. Share completo e snapshots não bastam contra troca transitória/maliciosa; revisar tratamento de reparse, ancestrais, identidade por handle e concorrência no laboratório. Repetir somente após comprovar escopo/objeto, sem seguir links.
- Liberar handles conflitantes de diagnóstico antes das operações que possam ser afetadas; preservar writer e pins existentes. Não modificar produção ou flags do writer para fabricar negação ou sucesso.
- Implementar transporte/custódia autenticados e antirreplay durável para relatos A/B, com run, versão, política, instantes e integridade. A memória de uma instância do modelo não oferece essa garantia.

## Ensaio de leitura futuro

A abre com FILE_READ_DATA/OPEN_EXISTING e faz ReadFile integral, com positivo no direito exato e identificação do objeto. B sob outra conta tenta o mesmo arquivo/direito. Registrar API, flags, erro imediato, identidade física, intervalo e fechamentos; não publicar valores privados. Distinguir negação de atributos, travessia e conteúdo. Erro 5 isolado não aprova; 2/3/32/33/87 são causas alternativas. Se B obtiver FILE_READ_DATA contra política negada e contexto real autenticado, preservar o contraexemplo como acesso contrário à política.

Comparar volume/File ID, conteúdo/sentinelas e repetição em cópias novas autorizadas. Um handle negado não fornece File ID consultado por B: correlacionar com observação confiável de A e estabilidade da janela; não fabricar metadata a partir do manifesto.

Parar por qualquer divergência, token não elegível, política/ambiente pendente, API indisponível, sharing artificial, erro de fechamento, concorrência ou custódia insuficiente. Não reparar ambiente ou mudar permissões para obter PASS.

## Fora de P1-B

P2/P3, escrita, replace, renomeação, delete e alteração de DACL dependem de autorizações próprias e cópias descartáveis. WRITE_DAC envolve proprietário; delete envolve DELETE/DELETE_CHILD. Não alterar writers, controles exatos de ACE, dependências, symlinks ou produção. Symlinks sem privilégio continuam NAO_VALIDADO (WinError 1314), sem Developer Mode/elevação automáticos.

Homologação DACL efetiva, integração ao produto, AUD-CPF-02 e conversões reais permanecem bloqueadas até evidências e revisão específicas. A publicação P1-A não executa P1-B.
