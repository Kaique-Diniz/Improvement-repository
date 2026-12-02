# Identidade suplementar — somente modelo

`TokenModelo` mantém privadamente TokenUser/SID binário, AuthenticationId, TokenId, ModifiedId, sessão, primariedade, interatividade, elevação, serviço, verificação, token de thread/impersonação, grupos e privilégios, e momento de aquisição. O coletor tokens.atual aprovado não foi alterado ou chamado. O desenho nativo futuro deverá vinculá-lo às novas consultas, sem presumir que já ofereça esses campos.

Tipos: SID bytes 8–68 somente de modelo; LUID como dois padrões uint32; sessão uint32; flags booleanos exatos; listas privadas limitadas a 128 grupos/privilégios. LUID.HighPart da ABI é LONG assinado: qualquer conversão futura ao padrão uint32 deve preservar explicitamente os bits. Não converter nomes/PIDs/sessões em SID. SIDs do exemplo são marcadores artificiais, não SIDs Win32 autenticados.

Grupos têm SID/atributos e classificação administrativa no modelo. A presença administrativa é recusada inclusive deny-only, sem filtrar pelo bit enabled. A fonte real dessa classificação exigirá coleta confiável e verificação de SID/grupo, não autodeclaração de B.

Privilégios têm LUID, atributos e classificação especial modelada. ENABLED é diferente de presença e de REMOVED; duplicações e combinações inconsistentes são recusadas. Privilégio especial presente, mesmo desabilitado, permanece fora do perfil conservador anterior, salvo removido. A projeção pública conta presentes/habilitados/removidos, sem nomes ou LUIDs. Não inferir bypass de travessia apenas pela presença de SeChangeNotifyPrivilege.

## Correlação

- Verificação deve existir; contexto padrão exige token primário/interativo, não elevado/serviço, sem thread token ou impersonação e sem grupo administrativo/privilégio especial disponível.
- A e B têm SIDs distintos; AuthenticationId também deve ser compatível com duas contas/sessões de autenticação distintas. Nome/PID não são campos de prova; duas sessões com o mesmo SID falham. Sessões iguais não anulam sozinhas SID diferente, conforme política do cenário.
- A aquisição anterior ocorre antes da operação; a posterior, depois, ambas na janela. SID, AuthId, TokenId/ModifiedId, sessão, grupos e atributos de privilégio têm de coincidir no par e com o agente esperado. ModifiedId ou atributos alterados causam retenção, não reautorização automática.
- Todos os checks atuais são modelos. O futuro coletor terá de consultar o mesmo token e autenticar origem/tempo; timestamps autodeclarados e um hash não bastam.

A saída contém aliases A/B e indicadores/counts de modelo. Nunca publica SID, hash de SID, AuthenticationId, TokenId, sessão, conta, credencial ou token bruto. O corpo canônico privado que inclui essas informações não é relatório público e não deve ser serializado fora da custódia aprovada. Nenhum contrato atual se promove a NATIVO.
