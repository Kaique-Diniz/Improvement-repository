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

## Atualização — cadastro do portal do Panorama (08/12/2026)

O `cadastro.pdf` de novembro do Panorama é a lista de unidades impressa do portal
Webmínio, e não o Relatório BBZ. Agora ele é reconhecido pelo leitor
`webminio_cadastro_unidades_pdf_v1`, habilitado só para este perfil. A identidade
vem do título interno e a associação segue a política BBZ por papel. Com os
arquivos reais: 113/113 unidades localizadas, 110 com nome conferido e contatos
aproveitados, 3 com nome divergente em revisão; as 733 dívidas não mudam. Detalhes
em [CADASTRO_PORTAL_WEBMINIO.md](CADASTRO_PORTAL_WEBMINIO.md).

## Desempenho do PDF financeiro BBZ (08/12/2026)

O PDF de novembro do Panorama tem 296 páginas, e cada passada completa de extração
de texto custa cerca de 15 s. A mesma conversão refazia essa extração cerca de oito
vezes: sondagem do upload, sondagem do reconhecimento e, em `carregar_pdf`,
sondagem, texto simples e texto `layout`, duas vezes, na identificação e na leitura.
Agora `escopo_extracao()` (`adapters/pdf_texto.py`) reaproveita, dentro de uma
única conversão, a sondagem e o texto `layout` de cada conteúdo, e o texto simples
passa a vir da própria sondagem. O cache fica só em memória durante a conversão e
é descartado ao final. Com os arquivos reais, a análise caiu de cerca de 151 s para
65 s no modo A e de 183 s para 72 s no modo B, e os sete arquivos gerados em cada
modo, inclusive o XLSX, são idênticos byte a byte. A identificação pela primeira
página foi descartada porque o PDF Habita também traz `Condominio: N -`, o que
poderia desviar o reconhecimento.

## Panorama — descrições, histórico do PDF e identificadores (09/12/2026)

**Histórico do PDF BBZ.** O relatório quebra históricos longos em 2 ou 3 linhas,
centralizadas verticalmente em torno da linha que traz os valores; por exemplo,
`COND.` fica na linha dos valores e `OUTUBRO/2026` na linha de baixo. O leitor
cortava o texto por posição fixa de coluna e descartava as linhas de continuação.
Agora `carregar_pdf` faz o seguinte:
- delimita o histórico da linha de valores entre a conta numérica e o `R$`;
- anexa cada linha alinhada à coluna do histórico ao lançamento mais próximo do
  mesmo bloco, sem cruzar subtotal, unidade ou cabeçalho;
- ignora o widget flutuante `Atendimento` do portal;
- junta sem espaço quando a quebra de linha ocorre logo após um hífen.

Em caso de empate de distância, a linha não é atribuída e o histórico fica
incompleto, com descrição neutra. Uma linha monetária solta continua falhando com
`BBZ_LINHA_NAO_RECONHECIDA`.

Com os arquivos reais, os 5.026 itens dos 620 recibos comuns ao PDF de novembro e
ao XLSX de outubro têm histórico idêntico (antes, 0%). On Brooklin e Citzy
Paulista tinham o mesmo corte. Nos dois, os valores financeiros continuam
idênticos (1.954 e 2.507 itens) e 1.414 e 1.985 históricos passam a vir
completos, por exemplo `FUNDO DE` vira `FUNDO DE RESERVA` e `COTA` vira
`COTA CONDOMINIAL`.

**Política de descrição.** A versão `descricao_obrigacao_bbz_condominio@1.2.0`
acrescenta a grafia `COND. MÊS/AAAA`, com mês por extenso ou numérico e ano de
quatro dígitos, como competência explícita da cota. Somente o Panorama adota essa
versão, e as versões anteriores continuam reproduzíveis. Um `COND.` truncado ou
ilegível conta como cota inconclusiva e gera descrição neutra. No template de
outubro, o mês do rótulo coincide com o `COND. MÊS/AAAA` e com o mês do
vencimento em 591 de 591 recibos.

Resultado com o PDF de novembro e a data de referência 08/12/2026: 701 dívidas
`COTA MM/AAAA` e 32 `RECIBO nnnnnnnn`. Esses 32 recibos não têm item `COND.`:
são só gás, multa, troca de vidro e outros. O template de outubro rotula esses
casos pelo vencimento (21 deles aparecem nele), mas a regra BBZ vigente exige
representação neutra quando a natureza principal não está comprovada.

**Conflito registrado.** O template usa `COTA MM/AAAA - N` e o cabeçalho
`NM_DIVIDA_CEDENTE ` com espaço final. A regra BBZ vigente do AGENTS manda usar
`COTA MM/AAAA` sem sufixo e o cabeçalho literal sem espaço, e foi mantida.

**Régua e identificadores.** A origem da régua é a de 08/12/2026, aba "RÉGUA DE
COBRANÇA", linha 239, campo EXTRAJUDICIAL (30 dias), sha256 `ba43decc…`. O
conteúdo da célula não é copiado porque contém dados de acesso. Por decisão do
responsável em 09/12/2026, o perfil passa a `integracao_status: APROVADA`, com
`adm_graiche_2` e o perfil de saída `panorama_diadema_template_diagnostico`,
documentado no template de outubro:
- nome do cedente `GRAICHE_2` e produto `COND. PANORAMA DIADEMA CLUB`;
- CEDENTE `BL{bloco}-UNID{4 dígitos}-653` e complemento sem sufixo;
- blocos A1, A2, B1, B2, C1 e C2 comprovados.

O bloco 0 com unidades `VG` não tem evidência e continua provisório. O endereço
vazio é aceito, porque o responsável não o cadastrou.

Comparação com o template de outubro:
- 560 dívidas coincidem em cedente, vencimento e valor;
- o complemento coincide em 560 de 560;
- a descrição coincide em 539, e as 21 restantes são os recibos sem `COND.`;
- 40 dívidas do template estão ausentes em novembro, provavelmente pagas;
- 25 têm o mesmo vencimento com valor atualizado;
- 1 unidade do template não aparece em novembro.

**Decisão do responsável (09/12/2026): recibos sem cota comprovada.** No
Panorama, o recibo cuja descrição BBZ seria neutra (sem item `COND. MÊS/AAAA`
comprovado) passa a usar o mês/ano do vencimento como rótulo de apresentação
`COTA MM/AAAA`, sem sufixo de parcela, como o template. A regra é do perfil de saída
(`rotulo_divida: natureza_bbz_ou_vencimento`), e a base do rótulo fica registrada como
`vencimento_apresentacao_bbz_descricao_neutra`. A competência continua ausente;
o identificador do recibo e os alertas da política continuam na auditoria. A cota
comprovada pelo histórico continua prevalecendo. Com os arquivos reais, as 733
dívidas saem como `COTA MM/AAAA`, e as 560 em comum com o template têm descrição
idêntica, sem considerar o sufixo `- N`.
