# Interoperabilidade funcional Win32 — plano futuro, não implementado

## Delimitação e referências

ABI-02 verificou layout estrutural conforme relato do usuário, não execução destas APIs. A fase futura precisa de autorização de implementação, G3 revisado e G5 antes do ensaio A/B. P1-A/P1-PR e suas guardas ficam preservados; não ativar backend por flag ou substituir MODELO por NATIVO. A inicialização padrão de ctypes autorizada em ABI-02 não autoriza novos bindings operacionais nesta entrega.

Contratos preservados: ../aud_cpf_03_dacl02_p1pr/MATRIZ_DIREITOS_E_METADADOS.md; REVISAO_ABI_WINDOWS.md; ../aud_cpf_03_dacl02_p1a/CONTRATO_EVIDENCIAS_NATIVAS.md. Referência documental primária futura: Microsoft Learn, páginas `CreateFileW`, `ReadFile`, `GetFileInformationByHandleEx`, `GetFileType`, `GetFinalPathNameByHandleW`, `GetVolumeInformationByHandleW` e `CloseHandle` nas seções fileapi.h/handleapi.h/winbase.h; índices SDK/CPython autenticados preservados em ../aud_cpf_03_dacl02_abi02/FONTES_REFERENCIA.json. URLs não foram usadas para realizar chamadas nativas nesta tarefa.

## Papéis dos handles

**PROVA_A/PROVA_B:** abertos em cada processo/conta real; DesiredAccess exatamente FILE_READ_DATA=0x1; dwCreationDisposition OPEN_EXISTING=3; dwShareMode=7 (FILE_SHARE_READ|WRITE|DELETE), sem bloqueio exclusivo; segurança do handle sem herança. Proposta de flags: FILE_FLAG_OPEN_REPARSE_POINT=0x00200000 para não seguir reparse final, sem OVERLAPPED/backup semantics/backup intent. A exclusão de reparse nos ancestrais exige método próprio revisado: essa flag isolada não o garante. Qualquer flag diferente precisa de justificativa e nova revisão. Nunca combinar GENERIC_READ, READ_ATTRIBUTES, READ_CONTROL ou SYNCHRONIZE ao pedido de prova para facilitar metadata.

**OBSERVADOR:** processo autorizado executado como A, finalidade independente de conteúdo: FILE_READ_ATTRIBUTES=0x80, OPEN_EXISTING=3, share=7 e flags declarados; snapshot antes/depois e relação com alvo/namespace. Não usa o resultado da prova B para fabricar um handle. Caso seja necessária consulta de descritor, usar coletor/handle próprio com READ_CONTROL autorizado; não ampliar o observador nem a prova silenciosamente. Autoridade, integridade e isolamento do processo observador são precondições de G3/G4, não derivadas de um PID ou alias.

O observador de atributos não lê bytes e não calcula hash de conteúdo; essas provas vêm de A. Se uma API não funcionar com 0x80, registrar a indisponibilidade por classe/API/código real, interromper a inferência correspondente e submeter o direito adicional a revisão separada. Não afirmar que todas as classes Win32 têm o mesmo direito mínimo. O modelo P1-PR distingue requisitos NT de contratos Win32; não trocar enumeração ou API para contornar falha.

## Matriz técnica para futura implementação/revisão

| API | Uso e critério verificável | Falha e limite |
|---|---|---|
| CreateFileW | Tipos Unicode/pointer/DWORD corretos; sete argumentos e retorno HANDLE/INVALID_HANDLE_VALUE; A/B pedem 0x1 exato no alvo existente; observador 0x80 separado | INVALID_HANDLE_VALUE: capturar Win32 imediatamente, antes de log, outra API, fechamento ou asserção. API indisponível não equivale a erro 5. Não seguir fallback |
| ReadFile | Apenas handle de prova válido; buffers e DWORD de bytes lidos com tamanho verificado; leitura síncrona limitada, acumulação integral e EOF; comparar tamanho e todos os bytes sintéticos conhecidos | BOOL falso: capturar erro antes de qualquer outra operação. Quantidade > capacidade/inconsistente, leitura incompleta, erro ou falta de EOF não são positivo A. Não chamar com handle B negado |
| GetFileInformationByHandleEx | Observador: classes simbólicas FileIdInfo/FileBasicInfo/FileStandardInfo, buffers exatos conforme ABI, offsets e resultados verificados | Preservar FILE_ID_128 de 16 bytes e serial do volume; não promover índice de 64 bits a File ID 128. Falha de metadata não é negação de conteúdo; não copiar valores anteriores como consulta atual |
| GetFileType | Handle observador válido, exigir arquivo em disco no contexto; tratar retorno FILE_TYPE_UNKNOWN com regra específica de last-error | UNKNOWN pode ter erro zero; distinguir desconhecido de falha. Não concluir NTFS/DACL só por FILE_TYPE_DISK |
| GetFinalPathNameByHandleW | Observador: flags de nome normalizado/volume explicitamente aprovados, buffers Unicode e crescimento limitado pelo tamanho retornado; nome privado correlacionado ao alvo autorizado | Nome final não garante estabilidade do caminho ou ausência de substituição. Capacidade insuficiente deve respeitar contrato, sem leitura truncada ou fallback lexical |
| GetVolumeInformationByHandleW | Observador autorizado e handle aceito pela API; buffers/parâmetros exatos, volume local NTFS e capacidades avaliados com contexto | Não presumir que todo handle de arquivo/direito serve para a consulta. Indisponibilidade impede a prova de volume; não abrir volume/raiz com direito ampliado silenciosamente |
| CloseHandle | Fechar todo handle válido próprio em finally, uma vez segundo estado de ownership; registrar sucesso/falha antes do descarte da evidência | Capturar Win32 imediato em BOOL falso; não inventar sucesso, fazer double-close ou reexecutar cegamente em valor possivelmente reutilizado. Falha comprometedora bloqueia rodada |

Assinaturas/restype/argtypes e convenção Windows x64 deverão ser conferidos independentemente dos sizeof; não basta `ctypes.windll.<nome>` sem contrato. O desenho futuro deverá escolher um único mecanismo consistente de last-error, por exemplo bindings com `use_last_error=True` e captura imediata por ctypes.get_last_error na mesma thread. Não misturar cópia privada de last-error com leitura tardia do kernel. Inicializar last-error somente onde a semântica da API requer (por exemplo GetFileType), antes da chamada, nunca depois de sua falha. Em sucesso, não atribuir um erro residual como falha. Erros de validação local usam Win32 nulo, não 5 inventado.

## Protótipos que a revisão futura deve conferir

Referência de interface, sem código de binding nesta entrega. BOOL/DWORD e enums Win32 têm 32 bits; HANDLE/ponteiros têm 64 bits no perfil AMD64; WCHAR é UTF-16 de 16 bits. Distinguir ponteiro nulo, INVALID_HANDLE_VALUE do tamanho correto e valor válido; não truncar em c_int ou confundir retorno BOOL com HANDLE.

| Função | Argumentos na ordem do SDK | Retorno |
|---|---|---|
| CreateFileW | LPCWSTR, DWORD, DWORD, LPSECURITY_ATTRIBUTES, DWORD, DWORD, HANDLE | HANDLE, sete argumentos |
| ReadFile | HANDLE, LPVOID, DWORD, LPDWORD, LPOVERLAPPED | BOOL, cinco argumentos |
| GetFileInformationByHandleEx | HANDLE, FILE_INFO_BY_HANDLE_CLASS, LPVOID, DWORD | BOOL, quatro argumentos |
| GetFileType | HANDLE | DWORD, um argumento |
| GetFinalPathNameByHandleW | HANDLE, LPWSTR, DWORD, DWORD | DWORD, quatro argumentos |
| GetVolumeInformationByHandleW | HANDLE, LPWSTR, DWORD, LPDWORD, LPDWORD, LPDWORD, LPWSTR, DWORD | BOOL, oito argumentos |
| CloseHandle | HANDLE | BOOL, um argumento |

No fluxo síncrono proposto, lpOverlapped é nulo e não se configura FILE_FLAG_OVERLAPPED. Terminação/tamanho de strings e buffers precisam obedecer a cada API; não inferir que o mesmo retorno DWORD tem a mesma semântica. A documentação e assinatura devem ser conferidas na revisão do código nativo futuro, incluindo condições de erro/compatibilidade, sem resolver uma função nesta tarefa.

## Sequência técnica mínima futura

1. Rever ABI já relatada e verificar bytes do novo código/assinaturas; não repetir a sonda anterior sem divergência ou justificativa. Assinaturas funcionais são trabalho novo a autorizar.
2. Autorizar somente arquivo sintético regular não vazio e sentinelas, caminho controlado, no NTFS aprovado. Confirmar token/política/contexto e criar registro durável da janela.
3. Abrir observador autorizado, identificar volume/File ID 128, tipo, atributos, links, tamanho, tempos e nome final; conferir política em canal autorizado separado. Atributos e quantidade de links integram o contexto, não substituem o conteúdo.
4. Realizar evento no processo da identidade correta: token antes; CreateFileW exato; captura imediata do resultado; ReadFile somente se houve handle válido; preservar tudo antes de asserts; token depois; fechar handle; observador e diário vinculam evento/janela.
5. Após quatro eventos, comparar alvo e sentinelas, política/token/contexto e integridade do executor; registrar todos os fechamentos, mesmo em interrupção. Aplicar matriz só após validação de custódia.

As operações de arquivo são especificação futura, não foram exercitadas nesta entrega. A implementação poderá exigir aquisições adicionais de token/descritor autenticadas; essas APIs não são implicitamente autorizadas pela lista acima e precisam constar da autorização G3/G5 e do inventário de código futuro.

## Mesmo objeto e janela — lacuna que deve ser resolvida antes de G3

Snapshots de volume/File ID iguais antes/depois e SHA-256 coincidente não excluem troca transitória, hardlink ou substituição do path entre observação e abertura. Um observador que retenha o handle do objeto antigo não prova que o nome usado por B apontou para ele. Sem handle B válido, `file_id_obtido_pelo_handle_B` deve ser ausente/nulo, nunca preenchido pelo observador. O vínculo é uma correlação independente explicitamente rotulada.

Proposta para revisão: diretório exclusivo selado sem concessão de criação/substituição/delete a B e sem escritores concorrentes autorizados; supervisão independente da janela; identificação por handle dos positivos A e observador; inspeção de ancestrais/reparse/aliases por mecanismo nativo revisado; registro da associação de namespace e de quaisquer mudanças. Mesmo assim, pressupostos de ausência de mutador confiado hostil precisam ser delimitados. A poderia mudar sua DACL como proprietária; operador/OS confiados são uma limitação declarada.

O método exato de estabilidade ainda **não está implementado nem aprovado**. G3 permanece fechado até revisão demonstrar ligação suficiente entre caminho/objeto/política durante cada tentativa. Se forem necessários handles de guarda que impeçam rename/delete, a revisão deverá demonstrar separadamente que não impedem FILE_READ_DATA e não geram erro 32/33 artificial; nenhuma mudança ao sharing de prova=7, pins ou motor existente é autorizada aqui. Indício de troca/reparse/corrida bloqueia, sem retry silencioso.

## Critério de fechamento

Metadado indisponível é pendência contextual, nunca sucesso de segurança. Uma abertura B concedida com 0x1 sob objeto/política autenticados contradiz a hipótese mesmo se a leitura posterior falhar. Uma abertura negada por 5 só é candidata a negação contextualizada quando identidade, alvo, ancestralidade, política e causas alternativas estiverem comprovados. A matriz separa resultado de acesso de completude da rodada; nenhuma chamada de sucesso isolada homologa DACL.
