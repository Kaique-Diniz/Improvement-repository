# Conversor Inteligente de Inadimplência

Aplicação local que converte relatórios de inadimplência de condomínios (PDF ou XLSX das administradoras), com
cadastro opcional, em um Excel **diagnóstico** no template universal de 30 colunas (aba `Dados`).

Fluxo: **upload → reconhecimento → leitura → regras do condomínio → Excel diagnóstico → download**, sem guardar os
documentos enviados. O Excel gerado é para conferência: não é importado no easyCollector, não envia nada a CRM e
não automatiza cobrança. A exportação operacional continua indisponível.

## Executar

Python 3.12 ou superior. Na pasta do repositório (PowerShell):

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[test,web]"
.\.venv\Scripts\python.exe -m conversor.web --port 8000
```

Abra `http://127.0.0.1:8000`. O servidor escuta somente em `127.0.0.1` e a sessão é automática por navegador.
O comando `conversor-web` (instalado pelo pacote) é equivalente. Opções:

- `--enderecos-dir <pasta>`: pasta local, fora do Git, onde ficam os endereços cadastrados dos condomínios;
- `--sem-enderecos-persistentes`: endereços só durante a sessão.

Retenção, limites e descarte dos temporários: [docs/MVP_EFEMERO_LOCAL.md](docs/MVP_EFEMERO_LOCAL.md).
Interface: [docs/UX_01_CLASSICO_LOCAL.md](docs/UX_01_CLASSICO_LOCAL.md).

## Testes

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

Os testes usam somente documentos sintéticos (geradores em `tests/sinteticos/` e `fixtures.py` de cada família).
Nunca adicione PDFs, planilhas, CPFs ou contatos reais ao repositório (ver [AGENTS.md](AGENTS.md)).

## Estrutura

| Caminho | Conteúdo |
|---|---|
| `src/conversor/readers/` | Leitores por formato/administradora (BBZ, Habita, Superlógica, Zangari, OMA, Vero, Condomínio21, Condofy, uCondo, Meta etc.) |
| `src/conversor/application/` | Associação de cadastro por família, preparação EXP04, validação da conversão |
| `src/conversor/domain/` | Modelo canônico, identidade, regras de cobrança e descrições de dívida |
| `src/conversor/export/` | Codificação de identificadores e escrita do template de 30 colunas |
| `src/conversor/rules/` | Condições das regras de elegibilidade |
| `src/conversor/web/` | Servidor local (`ephemeral.py`), serviço de conversão (`service.py`), perfis dos condomínios (`perfis.json`, `perfis_saida.json`) e interface (`static/`) |
| `tests/` | Testes por família de leitor e da aplicação web |

Cada condomínio é um perfil em `src/conversor/web/perfis.json` (família do leitor, régua, exclusões, ressalvas e
homologação) com o formato de saída em `perfis_saida.json`.

## Documentação

- Normas do produto: [02_ESPECIFICACAO_PRODUTO.md](02_ESPECIFICACAO_PRODUTO.md),
  [04_DICIONARIO_TEMPLATE.md](04_DICIONARIO_TEMPLATE.md), [05_PENDENCIAS_TESTES_ACEITE.md](05_PENDENCIAS_TESTES_ACEITE.md);
  roteiro em [01_PLANO_ETAPAS.md](01_PLANO_ETAPAS.md); modelo de dados em [03_MODELO_DADOS_JSON.md](03_MODELO_DADOS_JSON.md);
  fontes em [FONTES_E_IMPORTACAO.md](FONTES_E_IMPORTACAO.md).
- Condomínios implementados, decisões e homologações: [docs/HOMOLOGACAO_CONDOMINIOS.md](docs/HOMOLOGACAO_CONDOMINIOS.md).
- Documentos por família/condomínio em `docs/` (BBZ, Beach Parque, Forest Hill, Itajubá, Passaredo, Parque Santa
  Mônica, Vero Encanto, EXP04, integrações INT-01/INT-02, CPF/CNPJ e central de validação).
