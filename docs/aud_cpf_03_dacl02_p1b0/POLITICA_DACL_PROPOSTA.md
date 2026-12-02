# Proposta de política DACL P1-B — NÃO APROVADA, NÃO APLICADA

## Hipótese e limites

A deve conseguir abrir e ler integralmente o arquivo sintético. B, uma conta padrão distinta, deve receber negação de FILE_READ_DATA=1 **no mesmo alvo**, por política autenticada do arquivo. Acesso a atributos, controle do descritor, travessia e enumeração são direitos diferentes. A aprovação documental desta proposta não autoriza aplicá-la. Não há SDDL ou comando de aplicação executável nesta entrega.

Proposta de perfis: proprietário A; A/B não administrativos inclusive grupos deny-only; SYSTEM e grupo administrativo do laboratório são identidades confiadas de manutenção/recuperação, expressamente excluídas do teste A/B. Nenhum privilégio ou ACE de manutenção é concedido a A/B. A/B não podem ser SYSTEM, serviço, token de impersonação ou membros administrativos, nem compartilhar SID. Não se promete bloquear SYSTEM/administradores ou um proprietário hostil.

## Máscaras e objetos propostos para revisão

A tabela é uma proposta específica para a fase de leitura. Não aprova escrita, criação de cópia, replace, rename ou delete de P2/P3.

| Objeto/papel | Proposta de acesso no momento selado | Restrição/justificativa |
|---|---|---|
| Arquivo: proprietário A | A conserva os direitos implícitos de proprietário conforme política Windows | Não afirmar que omitir WRITE_DAC de ACE impede A de mudar segurança; qualquer mudança durante a janela bloqueia |
| Arquivo: A | Allow explícito FILE_READ_DATA (0x1), FILE_READ_ATTRIBUTES (0x80), READ_CONTROL (0x20000), máscara proposta 0x20081 | O handle de prova solicita somente 0x1; direitos disponíveis não ampliam o pedido |
| Arquivo: B | Deny explícito FILE_READ_DATA (0x1); Allow explícito FILE_READ_ATTRIBUTES e READ_CONTROL, máscara de allow proposta 0x20080 | Metadata/descritor observáveis não significam conteúdo permitido; negar READ_DATA não equivale a negar tudo |
| Arquivo: SYSTEM | Allow explícito de manutenção estritamente aprovado; proposta inicial controle total no objeto descartável | Parte da confiança do laboratório, não participante da prova; registrar máscara exata na política aprovada |
| Arquivo: administradores necessários | Allow explícito de manutenção aprovado; proposta inicial controle total no objeto descartável | Sem presença dessas identidades nos tokens A/B; não prova segurança contra administradores |
| Arquivo: outros grupos/identidades | Nenhuma concessão de conteúdo proposta; eliminar grants amplos/inherited do alvo antes de selar, somente se autorizado | Ausência de Allow não é uma ACE Deny; registrar todas as ACEs reais, não só entradas escolhidas |
| Diretório de laboratório: A/B | Proposta Allow FILE_LIST_DIRECTORY (0x1), FILE_TRAVERSE (0x20), FILE_READ_ATTRIBUTES (0x80) e READ_CONTROL (0x20000), máscara 0x200A1 | Permite contexto de existência e caminho; nenhum bloqueio ancestral pode servir como evidência da DACL do alvo |
| Diretório de laboratório: A/B | Sem concessão explícita FILE_ADD_FILE/ADD_SUBDIRECTORY, DELETE_CHILD, DELETE, WRITE_DAC ou WRITE_OWNER | Proprietário/direitos implícitos permanecem ressalva; fase selada sob supervisão, sem mutação concorrente autorizada |
| Diretório: manutenção | SYSTEM e responsáveis administrativos previamente aprovados | Provisionamento/limpeza fora da janela e sob outra autorização; não ampliar A/B |
| Ancestrais fora da raiz nova | Existentes e elegíveis para ambas as identidades; travessia do caminho e causa alternativa verificadas | Não alterar ancestrais reais/clientes; se não adequados, selecionar outro laboratório |
| Sentinelas | Objetos sintéticos separados, só leitura durante a janela; proprietário/ACEs inventariados | Conteúdo integral comparado antes/depois; não usar sentinela para substituir identificação do alvo |
| Custódia/chaves/diário | Política independente e aprovada em G4 | Fora do arquivo/diretório sob teste; não reutilizar automaticamente esta DACL |

Os masks usam direitos de arquivo/diretório correspondentes: o bit 0x1 significa READ_DATA no arquivo e LIST_DIRECTORY no diretório, nunca inferir equivalência de conteúdo. Se direito de sincronização ou outro for tecnicamente necessário para um componente auxiliar, justificar e revisar separadamente; não o acrescentar ao handle de prova. Compartilhamento proposto READ|WRITE|DELETE=7, OPEN_EXISTING=3. Não usar GENERIC_READ, locks ou sharing exclusivo para fabricar a negação de B.

## Herança, ACEs e proprietário

Proposta para o arquivo selado e raiz descartável: DACL protegida contra herança não deliberada, ACEs explícitas canônicas (deny específico B antes dos allows), sem NULL DACL, sem ACEs não interpretadas, condicionais/callbacks ou grants amplos surpresa. Qualquer ACE herdada retida precisa de aprovação individual, origem e efeito documentados. Não converter silenciosamente herança em concessão equivalente. A política deve listar máscaras numéricas, flags, tipo, SID privado e objeto/herança exatos antes da autorização de aplicação.

A ausência de uma ACE allow explícita não elimina direitos de proprietário, privilégios, grants por grupos ou acesso por DELETE_CHILD no pai. A é o proprietário proposto e pode ter READ_CONTROL/WRITE_DAC implícitos; portanto, o modelo de ameaça inclui A como participante confiado e supervisionado na janela, não atacante capaz de modificar sua DACL sem ser observado. B não é proprietário, não recebe WRITE_DAC/WRITE_OWNER, criação/substituição ou acesso administrativo. Não há afirmação de resistência a tomada de posse por administrador.

Se forem propostas OWNER RIGHTS ACEs, deny adicional, política diferente para proprietário ou redução dos direitos de manutenção, isso é nova versão de política a revisar; não aplicar para tornar um teste verde. A proposta não replica automaticamente uma política operacional dos escritores.

## Prova contextual futura e ausência de causas alternativas

Antes da janela, confirmar política efetiva do alvo e de cada ancestral por mecanismo autorizado separado (READ_CONTROL/consulta de descritor não é FILE_READ_DATA). Registrar descritor bruto em custódia privada, comparação exata de ACEs e versão/hash da política aprovada. Um hash do descritor sem origem autenticada ou sem confronto com a política não é aprovação. Não implementar nem modificar o comparador de ACEs nesta fase.

Verificar caminho existente/regular, NTFS, sem reparse/links inesperados; permitir que ambas as identidades alcancem o alvo por caminho conhecido, sem restrição ancestral de conteúdo confundida com travessia. Considerar grupos, atributos, privilégios realmente habilitados e eventual bypass de travessia; presença de SeChangeNotifyPrivilege não comprova seu estado/efeito. Não habilitar/desabilitar privilégio para o ensaio.

É proibido manter handle/lock com compartilhamento que impeça artificialmente a abertura mínima de B. Observador deve ser separado, autorizado e compatível com share=7 dos handles de prova. Qualquer mecanismo de estabilidade que restrinja rename/delete precisa de revisão e demonstração de que não produz sharing violation na leitura; não modificar pins/flags existentes para esse fim.

Se B abrir com 0x1 sob política e objeto autenticados, preservar o fato como acesso contrário à hipótese mesmo que ReadFile ou metadata falhe depois. Se B receber 5 sem correlação do alvo/política/ancestrais, a observação é inconclusiva. Sem política aprovada, G2/G5 permanecem fechados. Nenhuma DACL foi lida, escrita ou homologada nesta entrega.
