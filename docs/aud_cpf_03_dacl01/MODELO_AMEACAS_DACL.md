# Modelo de ameaças — proposta DACL-01

Data: 01/12/2026. Modelo proposto para revisão; não é política aplicada ou aprovada.

## Cenário principal

Mesmo computador Windows real e volume NTFS. Conta A é a identidade autorizada responsável pelos objetos sintéticos; conta B é uma identidade local distinta, sem autorização para eles. Ambas devem ser contas padrão, não administrativas, com tokens reais inspecionados. Não são suficientes nomes diferentes de processo, PID, janela, sessão, nome textual ou arquivo de evidência: os SIDs de usuário devem ser verificados e diferentes.

O ensaio usa apenas diretórios descartáveis criados exclusivamente para uma execução autorizada, sem documentos reais. Não existe execução entre contas nesta entrega. Conta B, ambiente e política deverão ser definidos em DACL-02. Ausência de B exige `SEGUNDA_IDENTIDADE_NAO_DISPONIVEL`.

## Ativos e fronteiras

Ativos: conteúdo sintético representativo de arquivo privado, temporários antes do commit, arquivos finais, recibos, chaves sintéticas de assinatura, evidências, locks, gerações e ponteiros. Chaves merecem proteção própria: HMAC não oferece sigilo e perde seu fundamento de autenticidade se um atacante puder ler a chave e modificar os objetos correspondentes.

Fronteiras distintas:

1. Autorização lógica da aplicação e validade dos contratos/HMAC.
2. Autorização de leitura por ID/hash de fonte.
3. DACL do diretório e dos objetos, herança, proprietário e token efetivo.
4. Namespace/caminhos, reparse, hardlinks, identidade física e concorrência.
5. Custódia dos brutos e publicação somente de cópias sanitizadas.

A aprovação de uma fronteira não comprova as demais. O inventário NTFS não autoriza acesso; comparação exata de ACEs não prova sua conexão ao fluxo nem acesso efetivo. O isolamento de sessão Web não comprova isolamento contra outra conta local.

## Ameaças do cenário principal

B tenta ler, enumerar, criar, acrescentar, sobrescrever, renomear, excluir ou alterar permissões dos objetos de A. Considerar caminhos conhecidos, caminhos alternativos, nomes curtos 8.3, substituição concorrente, links e recuperação após falha. Nenhuma tentativa real por B é realizada agora.

A enumeração e a travessia são controles diferentes. `SeChangeNotifyPrivilege`, comum em contas padrão, pode dispensar determinadas verificações de travessia sem conceder enumeração ou leitura do arquivo. Ler atributos não equivale a ler conteúdo. Ocultar o nome de um arquivo não deve ser a única barreira. Um caminho B não existente, uma letra de unidade inacessível ou um handle de A que bloqueie compartilhamento também não demonstram negação por DACL.

## Tokens e exclusões

O diagnóstico novo consulta somente o token do processo atual. Recusa impersonação de thread, grupo administrativo mesmo deny-only/UAC filtrado, elevação, token não primário, contexto não interativo/serviço e privilégios fora do perfil conservador. A allowlist de privilégios presentes é ChangeNotify, Shutdown, Undock, IncreaseWorkingSet e TimeZone; qualquer outro privilégio presente, mesmo desabilitado, exige revisão de outro cenário. Não habilita, remove ou ajusta privilégios.

São excluídos do cenário principal administradores, SYSTEM, LocalService, NetworkService, serviços, privilégios de backup/restauração/alteração de propriedade, debug/impersonação e adversários com controle do kernel, driver ou máquina. Não se promete proteção contra administradores ou comprometimento do próprio processo A. Esses cenários precisam de modelos e autorizações separados.

O dono de um objeto pode ter direitos implícitos de READ_CONTROL/WRITE_DAC; não basta omitir uma ACE para prometer que A não pode alterar sua DACL. A decisão sobre proprietário, administração e renomeação/exclusão precisa ser deliberada antes de DACL-02. O diagnóstico atual não muda essa política.

## Proposta de política a deliberar

A recebe apenas operações de dados e lifecycle necessárias ao papel autorizado; alterações de DACL/proprietário são decisões separadas, considerando direitos implícitos do dono. B não recebe leitura de conteúdo, enumeração privada, criação, modificação, sobrescrita, rename/delete ou alteração de DACL dos ativos. Metadados e travessia têm decisões explícitas e teste separado. Permissões de SYSTEM/serviços e manutenção são temas próprios, não aprovação automática por esta proposta.

Para chaves, o papel autorizado deve limitar-se ao componente assinador/custodiante; acesso de UI ou outros consumidores não é consequência de autorização sobre dados. A matriz atual usa A/B como papéis do ensaio, sem conceder direitos reais a contas.

## Limites da preparação

Os SIDs são usados internamente para identificação; não são impressos nem persistidos pelas ferramentas novas. Não são criadas contas, senhas, grupos, serviços ou concessões. A ferramenta não lança processos sob outra identidade. Modelos recebem identidades simuladas e sempre mantêm o isolamento `NAO_VALIDADO`. A posse de um manifesto autodeclarado não autentica sua criação nem autoriza um ensaio.
