# Requisitos de laboratório P1-B — nenhuma preparação ativa autorizada

## Situação informada e escolha futura

A instrução relata Windows 11 Pro na máquina de trabalho, cerca de 7,5 GB de RAM total e 0,8 GB disponíveis em diagnóstico anterior, sem VM e sem segunda identidade autorizada. Esses são dados históricos fornecidos pelo usuário, não medições novas. Não executar WMI, inspeções DACL, criação de VM ou novas sondas do computador para atualizar esses números nesta tarefa.

Preferência: máquina Windows de laboratório dedicada, já disponível e aprovada; alternativamente, VM descartável em infraestrutura externa e separadamente autorizada. Não presumir que Hyper-V/VirtualBox possam ser instalados. Não criar VM, habilitar recurso, alterar BIOS, instalar software ou usar automaticamente o computador de trabalho.

## Portão de autorização antes de P1-B

- Ambiente/arquitetura de processo explicitamente suportados. O perfil estrutural atual é CPython 3.12 Windows AMD64; estrutura compatível não prova comportamento das APIs.
- Volume local/fixo NTFS, diretório descartável novo, sem documentos de clientes, produção ou custódias anteriores. Escopo, extras, aliases/hardlinks e todos os reparse/ancestrais precisam ser tratados no protocolo aprovado.
- Duas contas padrão distintas já provisionadas. Sessões normais, sem credenciais no auditor, logon programático, impersonação, elevação ou mudança de grupos/privilégios. Confirmar identidade/token no instante do ensaio, não por nomes/PIDs.
- Política real aprovada por objeto e operação. Declarar proprietário, identidades do sistema, herança/ancestrais, metadados e travessia. A leitura A permitida/B negada é proposta; aplicar uma DACL exige autorização própria e não é autorizado por este documento.
- Código, manifesto, parâmetros, ABI e direitos sob teste autenticados. Se metadata precisar de observador, ele deve ser autorizado separado; não ampliar B para READ_ATTRIBUTES/GENERIC_READ.
- Procedimento de provas A/B, sentinelas e identidade física durante a janela, com causas alternativas de ausência/sharing excluídas. Snapshots e File ID coincidente não eliminam sozinhos troca transitória.
- Custódia privada dos brutos A/B e suas chaves/autorizações, separada do produto, do diretório descartável e do Git. Frescor e antirreplay duráveis precisam de implementação/revisão; o modelo em memória não basta.
- Isolamento de rede/hospedeiro aprovado: sem compartilhamentos/clipboard/pastas de clientes, credenciais operacionais ou canais desnecessários. Essas configurações não são aplicadas aqui. Definir fronteiras, supervisão e como preservar dados caso o ensaio falhe.
- Recuperação e limpeza formalmente autorizadas. Somente resíduos próprios identificados, após preservar evidências; nenhuma remoção de raízes/custódias antigas. Não apagar vestígios para obter sucesso.

## Parada obrigatória

Bloquear por ambiente/segunda identidade/política ausentes; código/manifesto/ABI divergente; token não verificado/alterado; SID igual; privilégio fora do cenário; reparse/caminho externo/objeto extra; alteração de File ID/volume/hash/sentinela; API indisponível; erro 2/3/32/33/87 inconclusivo; erro 5 sem contexto; falha de fechamento, custódia, autenticação, frescor ou limpeza. Preservar diagnóstico, sem reparar permissões/contas e sem fallback para outro direito.

A validação estrutural de ctypes tem pré-requisito próprio de revisão de inicialização no Windows. Um processo novo pode ser bloqueado antes de importar ctypes; não vencer a guarda por pré-carregamento manual. Não tratar isso como autorização para qualquer API de arquivo.

P2/P3, DACL efetiva, integração aos escritores, AUD-CPF-02, conversões reais e symlinks pendentes continuam bloqueados. Não habilitar Developer Mode/privilégio para eliminar WinError 1314. Não atualizar filelock 3.20.0 nesta tarefa.
