# Cadastro complementar — lista de unidades do portal Webmínio

Leitor `webminio_cadastro_unidades_pdf_v1`
([src/conversor/readers/webminio_cadastro.py](../src/conversor/readers/webminio_cadastro.py)).
Habilitado somente para **PANORAMA DIADEMA CONDOMINIO CLUBE**
(`"cadastro_portal_webminio": true` em `perfis.json`).

## Motivo

Em 08/12/2026, o `cadastro.pdf` enviado com o financeiro de novembro do Panorama
não era o "Relatório de Unidades - Completo" da BBZ. Era a página
`u_unidade.asp` do portal, impressa pelo navegador. Por isso o arquivo caía em
`FORMATO_DESCONHECIDO`, ficava retido e nenhuma das 113 unidades financeiras
recebia nome conferido ou contato. O responsável pediu que o cadastro fosse
reconhecido mesmo sem CPF, para conferir se o cadastrado ainda é o mesmo
responsável e aproveitar telefone e e-mail.

## Layout reconhecido

- Moldura de impressão em todas as páginas: data/hora, título, URL
  `*.webware.com.br/bin/aplic/u_unidade.asp` e paginação `n/total`. O botão
  flutuante do portal (ícone + rótulo) é ignorado, no máximo um por página.
- Colunas `Unidade | Nome | E-mail | Telefone`. As posições vêm do primeiro
  cabeçalho, e colunas deslocadas nos cabeçalhos seguintes bloqueiam a leitura.
- Blocos com rótulo `Bloco` + `: X`. O primeiro bloco pode não ter rótulo; nesse
  caso, o bloco vem do rodapé `N Unidades no Bloco : X`, que fecha cada bloco e
  tem a contagem conferida.
- `Total Geral de N Unidades em M Blocos.` na última página, conferido contra as
  unidades e os blocos lidos.
- Nome quebrado em até três linhas é reunido na ordem original; cada linha
  mantém sua origem.

Linha não reconhecida, bloco repetido, contagens divergentes, título impresso
diferente do metadado ou paginação incompleta bloqueiam a leitura inteira, sem
associação parcial.

## Identidade e associação

- A lista não traz CPF/CNPJ, código do condomínio, endereço ou papel. A
  identidade vem do **título interno** (metadado `/Title` igual ao título impresso
  em todas as páginas), conferido contra os aliases do perfil habilitado. O nome
  do arquivo não é usado. Título sem perfil habilitado continua
  `FORMATO_DESCONHECIDO`, com o comportamento anterior preservado.
- O cruzamento usa a política BBZ por papel (`cruzar_cadastro_bbz`): contatos
  só são aproveitados quando unidade **e** nome conferem com o financeiro.
  Nome divergente gera `TITULAR_DIVERGENTE_ENTRE_FONTES`, retém documento e
  contatos e lista a unidade em `revisao_cadastral_panorama_diadema_club`. A
  seleção de dívidas não muda.
- Telefone de 8/9 dígitos fica com DDD vazio (`TELEFONE_SEM_DDD` informativo),
  sem herdar DDD. A coluna `CPF` continua vazia, com documento ausente informativo.
- A data de impressão é preservada; ela não comprova titularidade atual.

## Evidência com os arquivos reais (fora do Git)

| Item | Resultado |
|---|---|
| Lista do portal (23 páginas, impressa em 01/12/2026) | 658 unidades em 7 blocos; chaves idênticas às do Cadastro BBZ de agosto |
| Financeiro PDF de novembro, ref. 08/12/2026, `> 30` dias | 113 unidades, 733 dívidas, estado `conforme` em A e B, igual ao resultado sem cadastro |
| Unidades financeiras localizadas | 113/113 |
| Nome conferido / contatos aproveitados | 110 unidades; 20 telefones e 108 e-mails |
| Nome divergente (retido para revisão) | 3 unidades |

## Testes

`tests/exp04/test_webminio_cadastro.py`, somente com PDFs fabricados: leitura,
nomes quebrados, telefone sem DDD, reconhecimento por título habilitado, título
não habilitado, perfil informado conflitante, quatro bloqueios estruturais, e
análise completa com contatos no XLSX e com nome divergente retido.

## Limites

Somente diagnóstico. Não aprova integração, exportação operacional ou
titularidade. Habilitar outro condomínio exige evidência própria e alteração
explícita do perfil.
