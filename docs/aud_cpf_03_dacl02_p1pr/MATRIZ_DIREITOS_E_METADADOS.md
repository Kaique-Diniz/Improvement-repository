# Matriz de direitos — contrato documental e modelo, não teste Windows

A referência [GetFileInformationByHandleEx](https://learn.microsoft.com/en-us/windows/win32/api/winbase/nf-winbase-getfileinformationbyhandleex) define classes/buffer/sucesso, mas não uma garantia universal de todas as consultas sob FILE_READ_DATA. A documentação primária [NtQueryInformationFile](https://learn.microsoft.com/en-us/windows-hardware/drivers/ddi/ntifs/nf-ntifs-ntqueryinformationfile) explicita READ_ATTRIBUTES para FileBasicInformation e FileAttributeTagInformation; para FileStandardInformation não exige um direito específico. São classes da camada NT: não confundir seus números com a enumeração Win32. A transferência exata do comportamento ao fluxo Win32/versão/filesystem precisa de validação futura.

| Operação | Direito/contrato de referência | Handle proposto | Limite e pendência |
|---|---|---|---|
| Abrir arquivo existente para prova de leitura | FILE_READ_DATA=1, OPEN_EXISTING=3 | PROVA, A ou B em seu próprio contexto | Nunca OR com READ_ATTRIBUTES/GENERIC_READ para obter metadata |
| ReadFile | Leitura de dados pelo handle concedido | PROVA | Abrir não significa ler; positivo A confere bytes integrais |
| FileBasicInfo / dados básicos | READ_ATTRIBUTES na classe NT correspondente | OBSERVADOR A autorizado, 0x80 no modelo | Não assumir que handle mínimo de B atende esse direito |
| FileStandardInfo | Classe NT padrão documenta ausência de requisito específico de DesiredAccess | OBSERVADOR A proposto | Ainda validar camada Win32/objeto/driver; não generalizar para outras classes |
| FileIdInfo | FILE_ID_INFO, ID 128 + serial; direito mínimo não estabelecido aqui como universal | OBSERVADOR A | Prova nativa de capacidade pendente; sem fallback 64/128 |
| GetFileType | Identifica tipo pelo handle, não conteúdo | OBSERVADOR/handle válido | Não é DACL nem substitui contexto físico |
| GetFinalPathNameByHandleW | Nome final do handle e flags declarados | OBSERVADOR A | Não comprova estabilidade temporal/travessia, especialmente em cadeias/aliases |
| GetVolumeInformationByHandleW/GetDriveTypeW | Metadados de volume/raiz | OBSERVADOR autorizado | Local NTFS e capacidade da API precisam de verificação futura |
| Consulta de DACL | READ_CONTROL, distinto de conteúdo/atributos | Fora da execução atual | Sem inspeção nova; política e custódia privadas pendentes |

Os [direitos de arquivo Microsoft](https://learn.microsoft.com/en-us/windows/win32/fileio/file-access-rights-constants) distinguem acesso de dados, atributos e descritor. Adotar um observador não concede direito novo a B. Um handle A de atributos também não lê conteúdo nem produz sozinho um hash de dados; o controle positivo A de conteúdo é separado.

## Separação modelada

`ProvaModelo` solicita exatamente 1, share 7 e OPEN_EXISTING. `ObservadorModelo` é A e solicita 0x80. Seus snapshots antes/depois precisam concordar em volume e 16 bytes de File ID. As contagens/metadata são declarações sintéticas; não consultas de kernel.

No modelo, a consulta de BasicInfo com direito mínimo é indisponível. Isso não impede que a abertura FILE_READ_DATA por B tenha sido concedida: trata-se de acesso contrário à hipótese de política, não de negação de conteúdo. Se o observador não conseguir metadata ou a janela não estiver correlacionada, o resultado é inconclusivo. Quando B não abriu, não fabricar File ID obtido de um handle de B inexistente; correlacionar futuramente pelo observador autorizado e estabilidade da janela.

Negar READ_ATTRIBUTES em ancestral não comprova negação de travessia ou de FILE_READ_DATA. Erros 2/3/32/33/87 não demonstram DACL; erro 5 isolado também não. Compartilhamento e acesso são eixos separados. Os pins/flags do writer aprovado permanecem intactos, sem alterações para facilitar a auditoria.

A separação corrige a especificação/modelagem da lacuna, sem corrigir P1-A silenciosamente ou declarar a interoperabilidade resolvida. P1-B deverá revisar esse desenho em nova branch antes de implementar/ativar qualquer acesso real.
