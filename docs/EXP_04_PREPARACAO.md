# EXP-04 — preparação técnica dos quatro perfis

## Atualização de decisão — ON BROOKLIN e CITZY PAULISTA

Em 07/12/2026, o responsável confirmou para uso diagnóstico os únicos critérios
financeiros destes dois perfis: o campo **Cobrança Extrajudicial**, com atraso
estritamente superior a 31 dias para ON BROOKLIN e superior a 30 dias para CITZY
PAULISTA. Os demais campos da régua não são filtros. A observação relativa à
Construtora Vitacon não se aplica porque a emissora informada é Directa.

Em 08/12/2026, o responsável confirmou a comparação estrita `> X` e, para
Panorama Diadema Club e Do It Pinheiros, o limite de 30 dias da cobrança
extrajudicial, sem exceções adicionais. O atraso é calculado entre a data de
referência e `Vencimento`; no Do It, `Valor Original` é preservado como valor da
cota. A referência indicada para a análise é 08/12/2026.

Os perfis registram essa decisão e a origem da régua de 03/12/2026, incluindo a
aba e a linha correspondentes. Isso permite montar a regra determinística e
reproduzir pré-análises. **Não aprova integração nem habilita conversão MVP ou
exportação operacional**: os vínculos de destino continuam pendentes.

Para validar os retornos de ON e CITZY, a aplicação gera uma planilha de
diagnóstico local com identificadores sintéticos `EXP04_NAO_INTEGRAR_`. A regra
confirmada pode ser conferida nos 30 campos, mas o arquivo não contém a
codificação de destino e não pode ser importado. Do It Pinheiros agora permite
diagnóstico com identificadores sintéticos. O PDF de Panorama é textual e agora
reconcilia 113 unidades e 733 recibos. Subtotais com a coluna `Total` cortada à
direita são conferidos pelas somatórias dos lançamentos nas mesmas colunas,
incluindo a recomposição de R$ 1.676,41 no exemplo da página 18. O adapter também
separa a anotação sobreposta `Atendimento` dos valores financeiros e recompõe
totais parciais pela soma dos componentes. A prévia com referência 08/12/2026 e
prazo estrito `>30` inclui 733 cotas. O perfil está disponível para diagnóstico
local com IDs sintéticos; integração e exportação operacional continuam
pendentes. A conversão completa foi conferida: 733 linhas financeiras e estado
`conforme` no XLSX diagnóstico, inclusive pela rota HTTP. O cadastro complementar
`cadastro.pdf` não tem formato cadastral reconhecido; a fonte fica retida e não
associa dados pessoais, sem bloquear o teste financeiro.

O Do It Pinheiros também conclui a conversão completa com o cadastro recebido:
134 unidades, 808 recibos e 808 linhas financeiras, estado `conforme`, também
pela rota HTTP. A associação de titulares ambígua fica retida como ressalva e
não exclui as cotas. O fluxo EXP-04 BBZ agora usa a associação BBZ por papel e a
interpretação de históricos da família, em vez dos cruzadores genéricos.

O arquivo `DIAGNOSTICO_Pinheiros.xlsx` recebido foi comparado célula a célula
com uma nova saída A do relatório de origem: 808 linhas e 30 colunas, sem
divergências. As saídas A e B recriadas também são idênticas; não há linha
cadastral adicional porque os 808 boletos foram selecionados pela regra.

Em 08/12/2026, a validação pela API também concluiu On Brooklin com 101 unidades,
314 recibos e estado `conforme`. Os arquivos diagnósticos Citzy recebidos têm 30
colunas: A contém 374 dívidas; B contém as mesmas 374 linhas financeiras e mais
83 linhas cadastrais, com soma de dívidas de R$ 237.677,10 em ambos. A rota HTTP
dos perfis EXP-04 foi ajustada para não exigir campos de revisão cadastral que
esses perfis não produzem; antes, a exceção era convertida na mensagem genérica
de falha.

Em 08/12/2026, o XLSX `relatorio (73).xlsx` do Panorama também foi identificado e
convertido: 177 unidades, 792 recibos e 792 dívidas, estado `conforme`. Com o
cadastro PDF de agosto junto, a prévia JSON excedia o limite de 32 MiB e a UI
mostrava erro genérico. A prévia efêmera agora é comprimida em gzip para
armazenamento/transporte, sem remover detalhes; a rota HTTP com ambos os arquivos
retornou `conforme` e a tela de detalhes foi lida com sucesso.

Na conferência privada dos anexos recebidos, os XLSX ON BROOKLIN e CITZY foram
confirmados pelos hashes históricos como templates, com 275 linhas financeiras
para ON e 387 linhas financeiras mais três cadastrais para CITZY. O leitor BBZ
de cadastro reconheceu os PDFs `RelatorioUnidades` correspondentes, com códigos
de origem 1343/1704 e totais de 434/298 unidades. Após esclarecimento do usuário,
os PDFs de ON e CITZY são os relatórios financeiros correntes; os XLSX são apenas
templates de referência. O sistema agora reconhece os dois formatos BBZ para os
dois perfis, valida identidade, reconcilia recibos e unidades e registra
proveniência por página/linha. As amostras reais conferidas reconciliaram 101
cabeçalhos de unidade e 314 recibos para ON, e 105 cabeçalhos e 457 recibos para
CITZY. O PDF de ON não imprime total geral monetário; a conferência fecha por
recibo e por unidade. Outros perfis BBZ em PDF ainda exigem homologação própria.

O histórico abaixo descreve a decisão de escopo anterior à confirmação acima;
onde houver conflito, esta atualização posterior prevalece.

Baseline obrigatório: `770d062d29c4361d6932592883df9339bb4089bc`.
Worktree isolada EXP-04, HEAD destacado no baseline, sem commit ou publicação.

## Decisão de escopo confirmada pelo usuário

O usuário informou que **nenhum dos quatro condomínios possui política de
cobrança formalmente aprovada comprovada**. Também não há comprovação definitiva
da administradora/vínculo de integração de Panorama e Do It. Por isso a entrega
prepara reconhecimento, leitura, identidade, associação conservadora e comparação
hipotética. **Os quatro perfis são reconhecidos pelo MVP, mas a conversão HTTP e
a configuração da régua permanecem bloqueadas**, com HTTP 422 e código seguro
`EXP04_POLITICA_COBRANCA_NAO_APROVADA`.

Isso limita expressamente o item de conversão HTTP dos dez perfis: os seis
anteriores continuam convertendo e disponibilizando download; nos quatro novos,
o teste comprova reconhecimento e recusa controlada, não geração autorizada.
Não há homologação, cobrança, exportação operacional ou importação no destino.

## Arquitetura e identidade

| Perfil | Origem interna | Destino histórico | Administradora no template | Estado da integração |
|---|---|---|---|---|
| On Brooklin | 1343 | 3132 | BBZ | Pendente de aprovação |
| Citzy Paulista | 1704 | 3310 | BBZ | Pendente de aprovação |
| Panorama Diadema Club | 1991 | 653 | GRAICHE_2 | Administradora/vínculo não comprovados |
| Do It Pinheiros | Sem código numérico comprovado | 3224 | GRAICHE | Administradora/vínculo não comprovados |

Os códigos de destino não substituem os códigos de origem. A identidade das
fontes BBZ exige nome/alias interno e código de origem concordantes. Seleção
explícita e nome de arquivo não substituem essa verificação. Financeiro e cadastro
de outro perfil são recusados. Hash conhecido é evidência de bytes, não aprovação
da política ou de segurança do sistema operacional.

O cadastro Do It não contém identidade interna suficiente: somente o SHA-256
documental conhecido o vincula a esse perfil. Outro cadastro exige revisão e
atualização documental, mesmo com seleção explícita do condomínio. O financeiro
Do It tem assinatura própria com nome interno, cabeçalhos e posição.

`perfis_saida.json` e `identidades_integracao.json` **não foram alterados**. Esses
catálogos representam vínculos aprovados; não foi criada decisão de responsável
fictícia para satisfazer seu schema. Os vínculos de integração dos quatro perfis
seguem pendentes. Os limites de diagnóstico confirmados estão registrados em
`perfis.json`; destinos históricos e seus hashes
ficam em `exp04_historicos.json`, marcado como evidência sem autorização.
O nome legado `fontes_homologacao_sha256` identifica fontes conhecidas; para
EXP-04, seus hashes não significam homologação.

## Leitura e cadastro

Três perfis reutilizam diretamente os leitores BBZ financeiro/PDF, a interpretação
de históricos e a associação cadastral BBZ existentes. Do It usa leitores próprios
de financeiro e cadastro XLSX. Todos preservam valores originais com Decimal,
ajustes negativos, origem documental, recibos e componentes.

O leitor Do It concilia seis colunas monetárias por recibo, unidade e total geral.
A cauda repetida de subtotais é validada contra a ordem e os valores originais,
sem gerar novas dívidas. O campo opaco de emissão é preservado na evidência em
memória, sem transformá-lo em data. Identificadores de recibos repetidos têm
ocorrências técnicas distintas e alerta de revisão, sem deduplicação silenciosa.

A associação Do It exige contexto, divisão/unidade, nome, papel titular e CPF/CNPJ
válido. Cônjuge, parente, locatário, imobiliária e procurador não são promovidos a
titular. Multiplicidade/conflito retém dados pessoais, preservando dívidas. Não há
mapeamento autorizado de `SETOR RESIDENCIAL` para bloco 1 ou `LOJAS` para bloco 2;
os arquivos atuais ficam com essa associação pendente. `LOJA01` permanece textual.
Uma linha cadastral órfã é retida sem atribuição; participantes não criam boletos.

## Comparação hipotética

`application/exp04_preparation.py` exige prazo e referência explícitos. Não há
prazo operacional padrão. A prévia usa identificador técnico `EXP04_NAO_INTEGRAR`,
não código histórico de destino. Modo B preserva todas as dívidas do A e acrescenta
uma linha por unidade com recibo fora da hipótese de prazo, sem valores líquidos
em revisão na unidade; não força os totais
históricos de linhas cadastrais. Valores líquidos não positivos ficam em revisão,
com contagem explícita; componentes negativos dos demais recibos são preservados.

O utilitário privado só emite agregados, não XLSX real nem relatório por morador.
A comparação financeira com template usa multiconjunto de unidade/data/valor,
preservando repetições. Codificações históricas de unidade não compreendidas são
marcadas como pareamento limitado, sem equivalências inferidas. Contagens iguais
não comprovam titularidade, endereço, procedência independente ou política.

## Preservação e pendências

- WIN-01-D2, REC-01-R1, seus pacotes e worktrees anteriores são preservados.
- EXP-04 parte do baseline exigido; não incorpora automaticamente as correções
  Windows de C/D2. O roteiro explicita que compatibilidade nativa desta árvore
  ainda exige execução Windows e revisão de eventual integração separada.
- Sem mudança na régua dos seis perfis, ACLs, bind local, exportador universal,
  persistência, descarte ou ADDR-01.
- Nenhum anexo privado ou endereço real foi incluído no Git/pacote. Evidências
  canônicas individuais são transitórias em memória; apenas agregados saem do
  utilitário. Manifesto com caminhos privados é externo e não integra a entrega.
- Falta aprovar prazo, operador, vigência, exclusões, identidade de integração,
  endereço por condomínio, atualização cadastral e mapeamentos Do It/comerciais.

Consulte `EXP_04_MATRIZ_LEITORES.md`, `EXP_04_PRE_RECONCILIACAO.md`,
`EXP_04_WINDOWS.md` e `EXP_04_ENTREGA.md` para evidências e limites.
