# Política proposta — NÃO APROVADA, NÃO APLICADA

Referência preservada: `docs/aud_cpf_03_dacl01/MATRIZ_ACESSO_ENTRE_CONTAS.csv`. Nenhuma célula da matriz anterior foi promovida a APROVADO. O atributo de aprovação **somente no modelo** dos exemplos não é deliberação do custodiante.

Papéis propostos: A e B são contas padrão distintas, primárias e interativas, sem administração inclusive deny-only, elevação, impersonação ou privilégios especiais. A é responsável pelo artefato sintético; B não tem autorização de leitura de seu conteúdo. Não presumir política para administradores, serviços, SYSTEM, proprietário ou outras identidades do sistema: declarar os descritores/ancestrais e os limites antes do laboratório. Não se promete resistência a controle administrativo do SO.

| Objeto/operação futura | Direito específico de referência | A proposta | B proposta | Deliberação pendente |
|---|---|---|---|---|
| Arquivo existente, abrir/ler conteúdo | FILE_READ_DATA (1) e ReadFile | PERMITIDO | NEGADO | Aprovar instância/laboratório e contexto dos ancestrais |
| Arquivo, ler atributos | FILE_READ_ATTRIBUTES (0x80) | A_DELIBERAR | A_DELIBERAR | Não equivale a conteúdo |
| Diretório, enumerar nomes | FILE_LIST_DIRECTORY (1, em diretório) | A_DELIBERAR | NEGADO proposto | Separar de travessia |
| Ancestrais, travessia | FILE_TRAVERSE / SeChangeNotifyPrivilege | A_DELIBERAR | A_DELIBERAR | Declarar bypass e direitos reais |
| Diretório, criar cópia nova | FILE_ADD_FILE e criação exclusiva | PERMITIDO proposto | NEGADO proposto | Autorização P3, sem arquivos existentes |
| Cópia sintética, escrever/acrescentar | FILE_WRITE_DATA / FILE_APPEND_DATA | PERMITIDO proposto | NEGADO proposto | P2/P3 e integridade antes/depois |
| Substituir arquivo | Fluxo real de writer, temporário/replace | CONFORME_FLUXO a aprovar | NEGADO proposto | Lifecycle, propriedade e herança |
| Cópia sintética, renomear | DELETE no objeto / direitos no pai | A_DELIBERAR | NEGADO proposto | DELETE_CHILD do pai e sharing |
| Cópia sintética, excluir | DELETE / FILE_DELETE_CHILD do pai | A_DELIBERAR | NEGADO proposto | Cópia descartável e recuperação |
| Consultar DACL | READ_CONTROL | A_DELIBERAR | A_DELIBERAR | Privacidade dos descritores; não escrita |
| Solicitar WRITE_DAC | WRITE_DAC | A_DELIBERAR | NEGADO proposto | Proprietário e direitos implícitos |
| Alterar DACL efetivamente | Não autorizado | A_DELIBERAR | NEGADO proposto | Fora de P0/P1; autorização específica |
| Alias/8.3/junction/hardlink | Contrato e identidade física próprios | A_DELIBERAR | NEGADO proposto para conteúdo | Não generalizar política de todos os módulos |

Antes de P1, aprovar explicitamente proprietário, política do arquivo e de cada ancestral, demais identidades/grupos do sistema, metadados, travessia e critério de isolamento esperado. Diferenciar observação da DACL existente de provisionamento de uma DACL de laboratório: aprovar um teste não autoriza aplicar uma configuração. Acesso negado no ancestral demonstra barreira do caminho; não prova isoladamente a DACL do arquivo.

Direitos do proprietário podem permitir READ_CONTROL/WRITE_DAC sem uma ACE Allow explícita. Não apresentar A como incapaz de modificar sua própria segurança sem examinar esses direitos. DELETE_CHILD no pai também impede concluir proteção de delete apenas olhando a DACL do arquivo. A capacidade/negativa deve ser ensaiada na operação exata e no objeto certo, com controles positivos.

P0 não usa icacls, SetNamedSecurityInfo, Set-Acl, criação de conta, alteração de grupo ou elevação. Não realiza consultas DACL novas. A matriz é proposta de decisão, não configuração pronta para aplicar nem autorização operacional.
