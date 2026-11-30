# AUD-CPF-01-FIX — Correção do arredondamento documental Excel

Data: 30/11/2026, America/Sao_Paulo. Estado: **APTA PARA NOVA AUDITORIA**, com testes Linux concluídos e a ressalva de compatibilidade aprovada abaixo.

## Escopo, versão e preservação

Nova branch `fix/aud-cpf01-fracionarios-excel`, criada do commit `c90d4b15d904ed8c14a561dfa1ceb3866a4890d0` de `fix/mvp-revisao-cpf-cadastral`. Trabalho em `/workspace/work/AUD-CPF-01-FIX/candidata`. A candidata original, main, a base composta e as duas worktrees da auditoria permaneceram preservadas. Os 39 arquivos da auditoria AUD-CPF-01 foram autenticados pelo manifesto antes da correção e reconferidos depois. Não houve atualização de dependências nem alteração de leitor financeiro, associação B, serviço Web, endereço, Beach Parque ou política de origem.

## Causa-raiz demonstrada

No openpyxl 3.1.5, `_cast_number` converte o léxico numérico de `<v>` para `float` quando há ponto decimal ou expoente. Os léxicos sintéticos `191.00000000000001` e `191.0000000000000000001` tornam-se ambos `191.0`. A condição `is_integer()` então aprovava erroneamente a integralidade. A máscara autorizada completava os zeros e o resultado passava nos dígitos verificadores: o checksum não autentica a exatidão da origem.

Antes da edição, as duas reproduções originais foram reexecutadas contra c90d4b1 e falharam novamente. Os logs/XML anteriores permanecem fora da worktree e suas cópias de divulgação são sanitizadas. As mesmas duas entradas, a construção da célula D3 e a asserção de rejeição foram incorporadas ao arquivo permanente `tests/mvp_cpf/test_excel_documento_exato.py`, sem substituir a reprodução por uma fração mais simples.

## Correção mínima

1. `src/conversor/readers/itajuba_cadastro.py::_numeros_documentais_originais`: extrai somente os léxicos documentais da coluna D da única Sheet1 nos mesmos bytes imutáveis já aceitos pelo SondadorLocal. Não extrai arquivos, não acessa URLs, não modifica o workbook e não interpreta valores financeiros. Resolve a relação local de worksheet, recusa ambiguidade de relação/célula/linha e restringe o alvo a `xl/worksheets/<nome>.xml`. Usa a dependência já instalada defusedxml, com DTD proibido.
2. `LeitorCadastroItajuba.ler`: passa o léxico original ao normalizador. Para células numéricas sem comprovação original, não promove documento. Preserva o léxico nas ocorrências privadas de origem/recuperação/invalidez, em lugar da representação arredondada. Não registra esses valores em logs públicos.
3. `src/conversor/readers/passaredo_cadastro.py::normalizar_documento`: o argumento opcional `numero_original` permite validar com Decimal exato. Antes de qualquer `int`, exige gramática fechada, finitude, não negatividade, faixa documental, integralidade matemática e correspondência ao valor carregado. Sem léxico, um float não autoriza a recuperação por máscara. Um int nativo permanece integral por construção; o leitor XLSX exige o léxico também para ele. Os verificadores de CPF/CNPJ e a lista das seis máscaras anteriores permanecem.

A transformação para int serve somente para representação após comprovar a integralidade exata; não é usada como prova. Não se usa `Decimal(str(float))`, round ou is_integer para reconstruir uma fonte perdida.

## Política explícita e limites

- `191.0000` e `1.91000e2` são aceitos com máscara reconhecida porque representam exatamente o inteiro 191. Sua grafia original é preservada na auditoria privada.
- Uma fração não nula, ainda que invisível no float, é recusada. Negativos, não finitos, gramática com separador local, lexemas maiores que 128 caracteres, valores fora da largura, máscaras ambíguas, texto curto e General não comprovam recuperação de zeros.
- Texto completo válido continua pelo contrato textual anterior. A formatação não cria identidade ou proveniência.
- A leitura adicional ocorre somente depois do SondadorLocal: limites existentes de 20 MiB de arquivo, 1.000 entradas ZIP, 100 MiB descompactados, 100.000 linhas, 200 colunas e 200.000 células, demais controles e proibição de entidades/DTD continuam. São relidos apenas workbook, relações e a worksheet local já sondados. Sem extração para disco, resolução remota, novo parser genérico ou ampliação dos limites. O extrator privado pressupõe essa sondagem; testes diretos dele avaliam somente sua restrição de relações.
- Estruturas não comprováveis falham com código técnico seguro, ou retêm o documento quando só a evidência numérica estiver ausente. Não promovem origem.

## Ajuste expressamente aprovado da sonda independente

Uma das 46 sondas anteriormente aprovadas exigia aceitar `normalizar_documento(191.0, máscara)` sem léxico. Essa expectativa contradiz a nova exigência de comprovação exata. O usuário autorizou expressamente, nesta conversa, mudar somente esse resultado esperado para rejeição. A sonda original permanece imutável; uma cópia externa muda exatamente `(191.0,CPF_FMT,True)` para `(191.0,CPF_FMT,False)`. Os outros 45 casos anteriormente aprovados, as duas reproduções primárias e as três barreiras B mantêm entradas e asserções. Não se deve afirmar que a sonda original inteira passou sem essa ressalva. A aceitação com léxico exato está coberta nos novos positivos.

## Barreiras e comparação funcional

As sondas de proveniência e serviço A/B voltaram a recusar a amostra Itajubá, sem substituir o hash. Esperado: `969989cd7072baf839d95499abe0cadf1ef0cd2a5d1b2bc3c9ff471f891613fc`; observado: `87720bcffc28c7bf9f4954124339532d490ebe8adeb7a62534572b04fe82172d`. Nenhum anexo privado foi copiado para o repositório. A autorização de leitura da amostra não equivale a homologação.

O corpus diferencial de 124 observações A/B dos seis perfis ficou idêntico em todas as chaves agregadas à candidata c90d4b1: quantidades, valores, hashes das linhas/financeiro/cabeçalho, documentos preenchidos e bloqueios. São observações com algumas referências repetidas, não 124 cenários únicos. As regressões de 30 colunas, endereços/complemento, INT-02 e Beach BPQ-02/03/04 foram reexecutadas. As sondas de conflito/papéis/unidade preservam o uso exclusivo das associações aprovadas. As três barreiras adicionais continuam exigindo que associação comprovada não contorne uma ocorrência crítica de exportação.

## Testes e evidências

Os resultados finais, códigos de retorno, comandos e duração constarão do fechamento abaixo e de RESULTADOS.json. Execuções são Linux/Python 3.12.14, com dependências já instaladas e conferidas. O aviso conhecido é a depreciação anyio em Starlette; não representa evidência Windows.

Comandos executados a partir da worktree, usando `/workspace/work/win01a-venv/bin/python -B`, PYTHONPATH=src:. e sem cacheprovider:

```bash
# Antes: contra a versão c90d4b1, antes de editar
python -B -m pytest /workspace/work/AUD-CPF-01/sondas/test_auditoria_independente.py -k fonte_fracionaria -c pyproject.toml -q -p no:cacheprovider --tb=short --junitxml=../evidencias/ANTES_REPRODUCOES.xml
# Aceite adversarial e novas regressões
python -B -m pytest tests/mvp_cpf/test_excel_documento_exato.py ../sondas/test_auditoria_independente_revisada.py ../sondas/test_bloqueio_exportacao.py -c pyproject.toml -q -p no:cacheprovider --tb=short --junitxml=../evidencias/ACEITE_INDEPENDENTE.xml
# Focados
python -B -m pytest tests/mvp_cpf tests/int02 tests/oma tests/vero tests/itajuba tests/beach_parque tests/mvp_f1 -q -p no:cacheprovider --tb=short --junitxml=../evidencias/FOCADOS.xml
# Integral
python -B -m pytest tests -q -p no:cacheprovider --tb=short --junitxml=../evidencias/SUITE_COMPLETA.xml
```

A sonda de precisão original e o corpus diferencial foram reexecutados sem mudar seus scripts. As entradas privadas usadas nos três casos de proveniência requerem os anexos autorizados sob custódia; não devem ser sintetizadas como substituição de comprovação real. As regressões permanentes da precisão são inteiramente sintéticas e independentes desses anexos. Os focados e novos testes são subconjuntos da suíte integral; não somar contagens como testes únicos.

## Limites e ponto de parada

Nenhum teste Windows/DACL foi executado. DACL permanece NÃO_VALIDADO e conversões reais permanecem BLOQUEADAS. Não se autoriza uso operacional por aprovação sintética, nem recuperação histórica, AUD-CPF-02 ou mudança da dependência filelock. Nenhuma regra financeira, prazo, valor, cadastro de outros perfis ou política de associação foi alterada. A publicação está limitada à nova branch isolada após o aceite; sem merge ou PR. A antiga auditoria e seus logs não foram reescritos para alterar seu parecer histórico.

## Fechamento real desta rodada

| Execução | Casos | Aprovados | Falhas | Erros | Skips |
|---|---:|---:|---:|---:|---:|
| Duas reproduções antes da edição | 2 | 0 | 2 | 0 | 0 |
| Aceite independente + 87 regressões permanentes + três barreiras B | 138 | 138 | 0 | 0 | 0 |
| Sete grupos focados | 716 | 716 | 0 | 0 | 0 |
| Suíte Linux completa | 3.056 | 3.056 | 0 | 0 | 0 |

A integral passou em 236,85 s de console; os focados em 88,82 s. JUnit registra tempos próprios em RESULTADOS.json. Os 87 novos testes estão incluídos na integral. As duas reproduções passam após a correção e permanecem como regressões permanentes; as instâncias do módulo independente também passaram. Todas as 45 expectativas antigas inalteradas passaram, junto à expectativa conservadora aprovada para float sem léxico (46 controles revisados), às duas reproduções e às três barreiras adicionais. Nenhuma falha foi convertida em skip/xfail. A rodada exploratória inicial e a primeira versão de 76 regressões permanecem no registro local; não substituem a coleção final de 87.

`pip check`, parsing sintático dos três arquivos e `git diff --check` passaram. Os dois leitores são os únicos arquivos de produção alterados; nenhum teste original foi editado. O novo arquivo de testes não modifica os critérios financeiros ou documentais existentes. O diff de código/testes acompanha as evidências; o diff integral da entrega é conservado externamente para evitar autorreferência.

Manifestos novos distinguem a árvore candidata atual dos manifestos históricos preservados de c90d4b1. O manifesto da árvore exclui apenas a si próprio e informa cada tamanho/hash; seu próprio hash consta do recibo externo de publicação. Logs e JUnit públicos têm cópias sanitizadas autenticadas, com os hashes dos brutos locais registrados. Não contêm os anexos reais. A publicação terá um commit nesta branch isolada, sem PR/merge, identificado no recibo externo e na entrega em conversa.
