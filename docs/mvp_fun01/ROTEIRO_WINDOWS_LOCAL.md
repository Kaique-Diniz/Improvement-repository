# MVP-FUN-01 — roteiro Windows local posterior

Preparado em 04/12/2026. **Não executado em Windows pelo Codex.** Uma máquina e uma sessão Windows normal, Python 3.12 existente. Sessões HTTP dos testes são cookies da aplicação, não contas Windows. Não usar administrador, criar conta/VM, mudar ACL/DACL, privilégios ou ExecutionPolicy. Não executar scripts DACL ou ensaio P1-B. Os documentos e testes abaixo são somente sintéticos.

## 1. Autenticar versão e nova worktree

Copiar commit final e hash do manifesto da entrega autenticada; os placeholders abaixo são recusados. Usar checkout/Python/venv já disponíveis, sem pip install/update. O parâmetro autocrlf vale somente para este comando. Não reutilizar candidatas/destinos antigos. Os temporários de pytest propostos são filhos exclusivos de uma raiz nova/curta, não pastas de cliente ou diretório de evidências.

```powershell
$ErrorActionPreference = 'Stop'
$Repo = Read-Host 'Checkout Git existente'
$Python = Read-Host 'python.exe 3.12 do ambiente existente'
$Commit = '<SHA completo final MVP-FUN-01>'
$HashManifesto = '<SHA-256 autenticado do manifesto MVP-FUN-01>'
if ($Commit -cnotmatch '^[0-9a-f]{40}$' -or $HashManifesto -cnotmatch '^[0-9a-f]{64}$') { throw 'REFERENCIAS_NAO_AUTENTICADAS' }
@'
import sys
raise SystemExit(0 if sys.platform == 'win32' and sys.version_info[:2] == (3, 12) else 2)
'@ | & $Python -B -
if ($LASTEXITCODE -ne 0) { throw 'WINDOWS_PYTHON312_NECESSARIOS' }
& $Python -B -m pip check
if ($LASTEXITCODE -ne 0) { throw 'DEPENDENCIAS_INCONSISTENTES_NAO_ATUALIZAR' }
& git -C $Repo fetch origin refs/heads/feat/mvp-fun01-conferencia-por-unidade
if ($LASTEXITCODE -ne 0) { throw 'FETCH_FALHOU' }
$Pai = & git -C $Repo rev-parse ($Commit + '^')
if ($LASTEXITCODE -ne 0 -or $Pai -ne '9a0b4dbfdf520fd1cf8ed6d12a2068fb298f61be') { throw 'BASE_DIVERGENTE' }
$Root = Join-Path $env:LOCALAPPDATA ('FN-' + [guid]::NewGuid().ToString('N').Substring(0,12))
if (Test-Path -LiteralPath $Root) { throw 'DESTINO_EXISTENTE' }
$C = Join-Path $Root 'c'
$Run = Join-Path $Root 'evidencias'
New-Item -ItemType Directory -Path $Root | Out-Null
& git -C $Repo -c core.autocrlf=false worktree add --detach $C $Commit
if ($LASTEXITCODE -ne 0) { throw 'WORKTREE_FALHOU' }
$Head = & git -C $C rev-parse HEAD
if ($LASTEXITCODE -ne 0 -or $Head -ne $Commit) { throw 'HEAD_DIVERGENTE' }
$Status = & git -C $C status --porcelain
if ($LASTEXITCODE -ne 0 -or $Status) { throw 'ARVORE_NAO_LIMPA' }
New-Item -ItemType Directory -Path $Run | Out-Null
```

## 2. Hashes antes/depois

Somente leituras de integridade, sem importar o conversor, ctypes, token ou DACL. Confere árvore completa, tamanhos/hashes, arquivos extras e links/reparse. Não repara origem. Snapshot não exclui escritor hostil concorrente: executar somente na área controlada sem outros escritores. Usar o manifesto NOVO: o manifesto ROB-01 autentica a base anterior aos três assets modificados na FUN-01.

```powershell
$Verificar = @'
import hashlib, json, os, pathlib, stat, sys
try:
    if os.name != 'nt' or sys.platform != 'win32' or sys.version_info[:2] != (3, 12):
        raise ValueError()
    root = pathlib.Path.cwd()
    for p in (root, *root.parents):
        s = p.lstat()
        if stat.S_ISLNK(s.st_mode) or getattr(s, 'st_file_attributes', 0) & 0x400:
            raise ValueError()
    name = 'docs/mvp_fun01/MANIFESTO_SHA256_MVP_FUN01.json'
    mpath = root / name
    # Check each component before reading the manifest.
    for p in (mpath, *mpath.parents):
        s = p.lstat()
        if stat.S_ISLNK(s.st_mode) or getattr(s, 'st_file_attributes', 0) & 0x400:
            raise ValueError()
    raw = mpath.read_bytes()
    if hashlib.sha256(raw).hexdigest() != sys.argv[1]:
        raise ValueError()
    m = json.loads(raw.decode('utf-8'))
    expected = {e['arquivo']: e for e in m['arquivos']}
    if len(expected) != len(m['arquivos']) or name in expected:
        raise ValueError()
    found = set()
    for parent, dirs, files in os.walk(root, followlinks=False):
        for leaf in dirs + files:
            p = pathlib.Path(parent) / leaf
            s = p.lstat()
            if stat.S_ISLNK(s.st_mode) or getattr(s, 'st_file_attributes', 0) & 0x400:
                raise ValueError()
            if leaf in files:
                if not stat.S_ISREG(s.st_mode) or s.st_nlink != 1:
                    raise ValueError()
                rel = p.relative_to(root).as_posix()
                if rel != '.git':
                    found.add(rel)
    if found != set(expected) | {name}:
        raise ValueError()
    for rel, item in expected.items():
        p = pathlib.PurePosixPath(rel)
        if p.is_absolute() or '..' in p.parts:
            raise ValueError()
        data = (root / rel).read_bytes()
        if len(data) != item['tamanho_bytes'] or hashlib.sha256(data).hexdigest() != item['sha256']:
            raise ValueError()
    print(json.dumps({'estado': 'HASHES_CONFERIDOS', 'arquivos': len(expected)}))
except Exception:
    print(json.dumps({'estado': 'BLOQUEADO', 'codigo': 'CONFERENCIA_DIVERGENTE'}))
    sys.exit(2)
'@
```

## 3. Testes focados com logs fora do Git

O bloco abaixo altera variáveis apenas do processo, restaura ao terminar, mantém UTF-8 e evita bytecode/cache. Não muda configurações persistentes. Cada basetemp precisa estar ausente antes da execução; pytest pode remover seu próprio basetemp, portanto nunca apontar para pastas existentes/terceiras. Não aplicar o motor de limpeza experimental a um diretório escolhido manualmente.

Persistir o log local antes de interpretar o retorno. Em falha, parar, preservar diagnóstico e conferir integridade no finally. Skips não são aprovação. A suíte Linux desta entrega não homologa Windows. Não corrigir permissões/links ou dependências durante a rodada.

```powershell
$Utf8Anterior = [Environment]::GetEnvironmentVariable('PYTHONUTF8','Process')
$BytecodeAnterior = [Environment]::GetEnvironmentVariable('PYTHONDONTWRITEBYTECODE','Process')
$PathAnterior = [Environment]::GetEnvironmentVariable('PYTHONPATH','Process')
$env:PYTHONUTF8 = '1'
$env:PYTHONDONTWRITEBYTECODE = '1'
$env:PYTHONPATH = (Join-Path $C 'src') + [IO.Path]::PathSeparator + $C
$Utf8SemBom = New-Object System.Text.UTF8Encoding($false)
Push-Location -LiteralPath $C
try {
    $Antes = $Verificar | & $Python -B - $HashManifesto
    $CodigoAntes = $LASTEXITCODE
    [IO.File]::WriteAllText((Join-Path $Run 'integridade_antes.json'),($Antes -join "`n"),$Utf8SemBom)
    if ($CodigoAntes -ne 0) { throw 'HASH_INICIAL_DIVERGENTE' }
    $Escopos = @(
        @{ Nome='novos'; Alvos=@('tests/mvp_fun01') },
        @{ Nome='rob01'; Alvos=@('tests/mvp_rob01') },
        @{ Nome='val01'; Alvos=@('tests/mvp_val01') },
        @{ Nome='seis'; Alvos=@('tests/passaredo','tests/oma','tests/vero','tests/itajuba','tests/beach_parque','tests/int02') },
        @{ Nome='focados'; Alvos=@('tests/mvp_fun01','tests/mvp_rob01','tests/mvp_val01','tests/test_conversion_validation.py','tests/web','tests/mvp_f1','tests/mvp_ux02','tests/test_private_permissions_regression.py','tests/integrated_processing/test_security.py') }
    )
    foreach ($Escopo in $Escopos) {
        $Temp = Join-Path $Root ('t-' + $Escopo.Nome)
        if (Test-Path -LiteralPath $Temp) { throw 'TEMP_EXISTENTE_NAO_REUTILIZAR' }
        $Xml = Join-Path $Run ($Escopo.Nome + '.xml')
        $Log = Join-Path $Run ($Escopo.Nome + '.log')
        $Alvos = $Escopo.Alvos
        $Saida = & $Python -B -m pytest @Alvos -q -p no:cacheprovider --tb=short ('--basetemp=' + $Temp) ('--junitxml=' + $Xml)
        $Codigo = $LASTEXITCODE
        [IO.File]::WriteAllText($Log,($Saida -join "`n"),$Utf8SemBom)
        [IO.File]::WriteAllText((Join-Path $Run ($Escopo.Nome + '-retorno.txt')),[string]$Codigo,$Utf8SemBom)
        if ($Codigo -ne 0) { throw 'PYTEST_FALHOU_PRESERVAR_EVIDENCIAS' }
    }
} finally {
    try {
        $Depois = $Verificar | & $Python -B - $HashManifesto
        $CodigoDepois = $LASTEXITCODE
        [IO.File]::WriteAllText((Join-Path $Run 'integridade_depois.json'),($Depois -join "`n"),$Utf8SemBom)
        $StatusFinal = & git -C $C status --porcelain
        if ($LASTEXITCODE -ne 0 -or $StatusFinal -or $CodigoDepois -ne 0) { throw 'INTEGRIDADE_FINAL_DIVERGENTE' }
    } finally {
        Pop-Location
        [Environment]::SetEnvironmentVariable('PYTHONUTF8',$Utf8Anterior,'Process')
        [Environment]::SetEnvironmentVariable('PYTHONDONTWRITEBYTECODE',$BytecodeAnterior,'Process')
        [Environment]::SetEnvironmentVariable('PYTHONPATH',$PathAnterior,'Process')
    }
}
```

PYTHONPATH aponta explicitamente para a nova worktree e é restaurado depois; isso evita testar uma instalação editable da candidata antiga. Não somar as rodadas sobrepostas. Quantidades esperadas e comandos reais Linux constam em RESULTADOS_TESTES.json. Os XML são evidência primária da rodada futura; registrar falhas/skips individualmente. Erro de execução antes do pytest é BLOQUEADO, não teste reprovado nem skip aprovado. stdout/log de falha pode conter dados sintéticos e caminhos locais: preservar sob custódia e sanitizar antes de compartilhar. Nenhum documento real é necessário.

## 4. Fontes fictícias para a conferência manual

Nenhum arquivo real é necessário. Criar apenas fontes de fixtures já versionadas em diretório novo fora do Git; não homologar novos hashes nem modificar configuração de perfil. Gerar as fontes não executa uma conversão. Os XLSX/PDF resultantes não são documentos históricos de cliente.

```powershell
$Fontes = Join-Path $Root 'fontes-ficticias'
if (Test-Path -LiteralPath $Fontes) { throw 'FONTES_EXISTENTES_NAO_SOBRESCREVER' }
$PathFontesAnterior = [Environment]::GetEnvironmentVariable('PYTHONPATH','Process')
$env:PYTHONPATH = (Join-Path $C 'src') + [IO.Path]::PathSeparator + $C
Push-Location -LiteralPath $C
try {
@'
from pathlib import Path
import json, sys
from tests.int02.fixtures import PERFIS, caso
root = Path(sys.argv[1])
root.mkdir(exist_ok=False)
meta = []
for perfil in PERFIS:
    c = caso(perfil, nome_cad='Outra Pessoa Integralmente Ficticia')
    (root / (perfil + '-financeiro.' + c.ext)).write_bytes(c.financeiro)
    (root / (perfil + '-cadastro.' + c.ext_cad)).write_bytes(c.cadastro)
    meta.append({'perfil': perfil, 'data_ref': str(c.ref), 'tipo': 'SOMENTE_SINTETICO'})
(root / 'REFERENCIAS_SINTETICAS.json').write_text(json.dumps(meta, indent=2), encoding='utf-8')
print('FONTES_INTEIRAMENTE_FICTICIAS_CRIADAS')
'@ | & $Python -X utf8 -B - $Fontes
    if ($LASTEXITCODE -ne 0) { throw 'GERACAO_SINTETICA_FALHOU' }
} finally {
    Pop-Location
    [Environment]::SetEnvironmentVariable('PYTHONPATH',$PathFontesAnterior,'Process')
}
```

Para Itajubá, a fonte cadastral sintética não tem hash homologado no fluxo normal: sua recusa é esperada. A execução positiva A/B desse perfil ocorre só no teste isolado com monkeypatch temporário da fixture. Não inserir o hash gerado no produto nem tratar confirmação humana como prova de origem.

## 5. Iniciar somente localhost em porta escolhida

Usar uma sessão Windows normal. Escolher porta livre válida; não ampliar bind para rede. Para conferir conflito entre duas sessões HTTP com endereço salvo, usar uma pasta de configuração NOVA e exclusiva desta demonstração, fora de clientes/candidatas/custódias. Não usar a pasta real de endereços do usuário. Isso utiliza o armazenamento existente sem mudar sua implementação/política.

```powershell
[int]$Porta = Read-Host 'Porta localhost livre (por exemplo 8011)'
if ($Porta -lt 1 -or $Porta -gt 65535) { throw 'PORTA_INVALIDA' }
$EnderecosSinteticos = Join-Path $Root 'enderecos-sinteticos'
if (Test-Path -LiteralPath $EnderecosSinteticos) { throw 'CONFIGURACAO_EXISTENTE_NAO_REUTILIZAR' }
$PathServidorAnterior = [Environment]::GetEnvironmentVariable('PYTHONPATH','Process')
$env:PYTHONPATH = (Join-Path $C 'src') + [IO.Path]::PathSeparator + $C
Push-Location -LiteralPath $C
try {
    & $Python -X utf8 -B -m conversor.web.ephemeral --port $Porta --enderecos-dir $EnderecosSinteticos
} finally {
    Pop-Location
    [Environment]::SetEnvironmentVariable('PYTHONPATH',$PathServidorAnterior,'Process')
}
```

Abrir http://127.0.0.1:PORTA com a porta escolhida. Não instalar dependências ou alterar ExecutionPolicy se houver bloqueio. Para demonstração sem persistência de endereço, usar o argumento existente `--sem-enderecos-persistentes` em vez de `--enderecos-dir`; nesse caso, sessões HTTP distintas não compartilham endereço salvo e não servem ao conflito persistente abaixo.

## 6. Checklist manual de interface, sessão e revisão

1. Sem arquivo, Aguardando arquivo e análise desabilitada. Escolher Passaredo financeiro fictício. Aguardar carregamento; se a estrutura exigir confirmação, conferir opções separadas e aviso de limite. Nenhum candidato é selecionado automaticamente. Somente confirmar Passaredo porque a fixture está explicitamente identificada como tal nesta demonstração.
2. Conferir status com condomínio/administradora após resposta válida, foco no status e botão de análise coerente. Trocar para Forest Hill durante identificação ou depois: confirmação anterior/contexto devem ser invalidados; nunca transferir o perfil pelo nome do arquivo. Nova opção exige nova ação explícita quando compatível.
3. Carregar cadastro divergente do mesmo perfil e a data de REFERENCIAS_SINTETICAS.json. Analisar A. A dívida continua incluída pelo motor; contatos/documentos retidos permanecem retidos. Conferir Central Excel conforme e painel cadastral com ocorrência, códigos e aviso de independência. Tags de unidade podem indicar simultaneamente dívida incluída e outros lançamentos excluídos/retidos, sem mudar decisões.
4. Filtrar motivo, buscar unidade (por exemplo 007 no Passaredo), zerar busca e conferir contagem de ocorrências versus total. Busca é por unidade, não por nome/documento/contato. Os testes Linux de browser cobrem milhares de registros, limite 100, grupo residual de motivos e HTML malicioso; não importar registros reais para estressar a UI.
5. Conferir ausência de aprovação automática ou liberação. Excel crítico continua bloqueado; não adulterar escritor/produto para simular o crítico. A suíte MVP-VAL-01 cobre os cenários adversariais de conferência/download por fixtures.
6. Baixar diagnóstico, conferir Dados/30 colunas, quantidades/valores esperados da fixture; após download, quadro, filtros e contexto visual devem ser limpos. Reconsulta do resultado consumido fica indisponível. Repetir B: preservar a dívida e linhas adicionais previstas, sem promover CPF da dívida à linha extra AUTO GESTÃO.
7. Descartar e repetir sem ocorrências para conferir a mensagem de lista vazia (exemplo sintético do MVP). Conferir também expiração, encerramento e ausência de histórico em localStorage/sessionStorage. Configuração salva tem política própria e não é apagada pelo descarte visual.
8. Uma aba/janela HTTP separada, por exemplo janela privada, pode representar outra sessão da mesma máquina/conta Windows. Não usar outra conta Windows. Resultado/contexto de uma sessão não é consultável pela outra; os testes de API cobrem a recusa 404.
9. Para conflito de configuração, sessão A identifica Passaredo e consulta endereço; sessão B identifica o mesmo perfil e salva endereço INTEIRAMENTE fictício na pasta sintética escolhida. Em A, editar campos sem recarregar e tentar salvar: exigir conflito sem sobrescrever B e sem apagar o rascunho. Recarregar deve pedir decisão; Manter conserva o formulário, Substituir carrega a revisão atual sem salvar automaticamente.
10. Conferir Forest Hill, mesma administradora mas outro condomínio, sem herdar endereço/propostas de Passaredo. Endereço já salvo deve ser apenas apresentado no perfil correto. A confirmação não libera cadastro Itajubá sem origem comprovada: a recusa continua no backend.
11. Em falha de prévia com ID conhecido, Consultar resultado existente não envia documentos outra vez. Se POST perdeu a resposta/ID, não repetir cliques: encerrar sessão antes de reiniciar. Se o download foi interrompido, ele pode já ter consumido o resultado; consultar estado, sem retry automático. Os testes Linux usam interceptações de rede controladas para provar esses casos; não provocar falhas em documentos reais.
12. Navegar por Tab/Enter, confirmar somente por gesto explícito, conferir foco, mensagens aria-live, filtro acessível, desktop e largura aproximada 390 px sem overflow global. Tabela de 30 colunas pode rolar internamente.

Os harnesses tests/mvp_ux02/run_browser.py e tests/mvp_val01/run_browser.py foram executados e relatado como ensaio Linux nesta entrega; seus resultados não devem ser rotulados como Windows ou reutilizados como prova nativa. O roteiro Windows é a validação manual posterior e pytest focado com fixtures, sem instalação automática de Node/Playwright/browser.

## 7. Integridade final e parada

Após Ctrl+C no servidor próprio, repetir o verificador da seção 2 no diretório C e conferir HEAD/árvore limpa. Guardar JSONs de integridade, JUnit/logs e relatório manual por caso com APROVADO_SINTETICO, FALHOU ou NÃO_EXECUTADO; skips individualizados nunca viram aprovação. Logs locais podem conter caminhos e dados sintéticos: sanitizar antes de divulgar, preservando brutos/hashes sob custódia privada.

Qualquer divergência financeira, de identidade/endereços, invasão de sessão, resposta obsoleta aceita, sobrescrita silenciosa ou download crítico liberado exige parada e revisão, sem modificar regras/permissões para obter sucesso. Não remover resíduos antigos nem pastas de clientes. Não executar P1-B/sondas DACL, alterar contas/ACLs/privilégios/políticas ou liberar conversões reais. Esta central não homologa produção ou cobrança. Encerrar a rodada e entregar evidências ao revisor.

## 8. Critérios específicos ROB-01 e parada

Executar somente os alvos sintéticos acima, sem sondas DACL ou laboratório G1. O teste de link pode ignorar apenas criação negada com WinError1314; registrar esse nodeid/motivo como NÃO_VALIDADO nativo, sem mudar privilégios. As injeções PermissionError são testes de tratamento, não prova de bloqueio Win32. Nunca abrir arquivos de cliente para forçar falha de limpeza. Não executar retries pela UI nem varrer/remover temporários antigos.

Exigir: cancelamentos sincronizados sem slot duplicado/cache órfão comprovado; envio de corpo incerto preserva TTL; duas operações e terceira recusada; bytes ativos preservados até finally; falha obrigatória de cleanup impede publicação e permanece pendente; cache inclui resumo e recusa excesso; reinício sem herança; Host/Origin/CSRF/autenticação/critico/operacional intactos. Se shutdown sinalizar LIMPEZA_TEMPORARIA_PENDENTE, registrar falha, não declarar descarte nem remover raiz manualmente. Uma falha de leitura deve retornar código sanitizado, sem stack trace privado.

Rodadas Linux finais e comparação dos 12 XLSX constam no JSON de resultados; não transferir aprovação para Windows. Não exigir igualdade de bytes ZIP contra a base: comparar células, 30 colunas, valores e cadastro. As quatro conversões novas EXP-04 continuam bloqueadas. Controles DACL não executados, sem homologação Windows nesta preparação. Verificar HEAD novamente após demonstração com git rev-parse HEAD e comparar a $Commit, além do manifesto/status. Preservar toda evidência e parar para auditoria.

## 9. Conferência FUN-01 na interface local

Após gerar somente as fontes fictícias acima e iniciar localhost, analisar o modo A. Conferir a seção Conferência por unidade, originais de bloco/unidade, quantidades, estados coexistentes e pendências independentes. Buscar bloco/unidade, aplicar cada filtro, navegar entre páginas e abrir lançamentos/Detalhes do boleto. Valores e vencimentos devem corresponder aos originais, sem soma ou recálculo; decisão do motor e régua aparecem separadas.

No modo B, linhas cadastrais não aumentam dívidas. Com cadastro divergente, a dívida válida permanece incluída e a pendência não é promovida a aprovação. Identificadores iguais em blocos distintos não podem ser agrupados pelo texto. Revisão sem vínculo literal único é anunciada e deve ser consultada no painel cadastral anterior. A fixture Itajubá não ganha autorização de origem fora dos testes isolados.

Ver prévia vinculada somente existe com um par exato de IDs de boleto/unidade e uma única linha financeira. Conferir a situação da linha; voltar pela opção Mostrar prévia geral. Sem link inequívoco, exigir mensagem de limitação. Central, tabela geral, rastreabilidade e download diagnóstico permanecem independentes. Não manipular dados reais para simular erros.

Após descarte, expiração, download confirmado, logout, troca e reload: filtros zerados, lista/detalhe removidos e nenhuma nova persistência. Se comunicação/download ficar incerto, usar Consulta de resultado existente da UX-02, sem reenvio. Respostas ativas e limpeza seguem ROB-01, não repetir operações para forçar conclusão.

Os ensaios automatizados de milhares de unidades/HTML hostil são só fixtures sintéticas. Se Node/Chromium/Playwright não estiverem disponíveis no Windows, registrar os testes dependentes como NÃO_EXECUTADO/skip justificado e fazer o checklist manual; não instalar automaticamente ou alegar equivalência com Linux. Backend/ROB/DACL não mudaram. Exigir integridade final, HEAD igual ao commit autenticado e status Git limpo. Encerrar e entregar evidências para revisão, sem PR/merge/liberação operacional.
