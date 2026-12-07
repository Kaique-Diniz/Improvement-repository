# Contrato DACL02_ABI02@1

## Entrada e fases

CLI: `python -B -m tools.aud_cpf_03_dacl02_abi02`. A única opção adicional de diagnóstico é `--modelo-estrutural`, que nunca valida Windows. Não existem parâmetros de caminho, DLL, token, conta, privilégio ou modo ativo. A saída é stdout JSON, sem gravação automática de evidências.

1. Validar ambiente antes da importação: CPython 3.12 e, no modo de plataforma, processo AMD64/little-endian e Windows workstation 10.0/build >=22000. Não inferir arquitetura física somente do nome de máquina; marcador de compilação e larguras conferem o perfil do processo.
2. Pedir explicitamente ao importador padrão somente ctypes e registrar solicitação/conclusão/preexistência. É permitida sua inicialização normal Windows, inclusive referência GetLastError, sem chamada pela sonda.
3. Definir classes independentes em memória e medir larguras/alinhamentos, signedness, offsets, Unicode e ponteiros. Não resolver endereços de APIs nem dereferenciar handles/pointers de usuário. Observações de tipo inválido não são publicadas como dados de layout.
4. Comparar ao perfil SDK fixo. Em observação Windows local, requerer adicionalmente wchar nativo de dois bytes. No modo modelo, larguras/offsets do host são somente modelos e não habilitam sucesso da plataforma.

As dependências privadas `_ambiente`/`_importador` existem para testes; sua utilização marca origem MODELO. Não são flags de autorização nem garantia contra código malicioso dentro do processo. No teste unitário do fluxo de sucesso, o ambiente/importador são substituídos como parte do teste, sem evidência Windows real.

## Saída

| Campo | Semântica |
|---|---|
| schema/perfil_alvo | DACL02_ABI02@1 / CPYTHON312_WINDOWS11_AMD64 |
| origem | OBSERVACAO_LOCAL ou MODELO |
| estado/codigo | Classificação estrutural ou bloqueio seguro |
| correspondencia_estrutural_na_plataforma | Verdadeiro somente no ramo de plataforma compatível com medições correspondentes |
| medicoes | Mapas de nomes fixos e números/booleanos estruturais; sem conteúdo de objeto real |
| ctypes_importacao_solicitada/concluida/preexistente | Estado da importação padrão; não prova ausência/presença de novas imagens DLL |
| inicializacao_padrao_ctypes_pode_referenciar_kernel32_GetLastError | Potencial documentado da biblioteca padrão Windows, não chamada operacional pela sonda |
| bindings_operacionais_criados_pela_sonda | Sempre falso |
| DLLs_adicionais_solicitadas_deliberadamente_pela_sonda | Sempre falso no código da sonda; inicialização normal de ctypes é categoria separada |
| DLLs_do_processo_inventariadas | Sempre falso; não houve inventário do loader |

Obrigatoriamente falsos em toda saída, inclusive sucesso:

- interoperabilidade_API_comprovada
- DACL_efetiva_homologada
- P1B_autorizado
- ensaio_real_AB_executado

Não são publicados usuário, hostname, PID, SID, AuthId, token, path pessoal, conteúdo ou descritor de segurança. Uma exceção de importação/ambiente/medição gera apenas código constante, sem traceback ou mensagem privada. Os dados do ambiente publicados são mínimos e não incluem o sys.version bruto.

## Retorno e interpretação

- 0 / CORRESPONDENCIA_ESTRUTURAL / ABI_WINDOWS_X64_CORRESPONDENTE: somente layout correspondente na plataforma examinada. Não é APROVADO operacional ou homologação DACL.
- 2 / DIVERGENCIA_ESTRUTURAL / LAYOUT_ABI_DIVERGENTE: layout/signedness/wchar incompatível; parar sem corrigir fonte/ambiente.
- 2 / NAO_VALIDADO / MODELO_ESTRUTURAL_NAO_VALIDA_WINDOWS: estruturas do host apenas como modelo.
- 2 / BLOQUEADO: ambiente não suportado, importação/observação falhou ou argumento inválido. Não contornar por DLL adicional, elevação, variável ou alteração de políticas.

A ajuda estática `--help` pode terminar com código 0 do argparse, sem executar medição. Não confundir essa ajuda com o resultado JSON da sonda. A execução Windows, ainda não realizada, depende da revisão do roteiro e autorização separada. P1-B e demais operações continuam bloqueadas.
