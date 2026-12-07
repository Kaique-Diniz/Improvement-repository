# MVP-VAL-01 — roteiro Windows local posterior

Preparado em 03/12/2026. **Não executado em Windows pelo Codex.** Uma máquina e uma sessão Windows normal, Python 3.12 existente. Sessões HTTP dos testes são cookies da aplicação, não contas Windows. Não usar administrador, criar conta/VM, mudar ACL/DACL, privilégios ou ExecutionPolicy. Não executar scripts DACL ou ensaio P1-B. Os documentos e testes abaixo são somente sintéticos.

## 1. Autenticar versão e nova worktree

Copiar commit final e hash do manifesto da entrega autenticada; os placeholders abaixo são recusados. Usar checkout/Python/venv já disponíveis, sem pip install/update. O parâmetro autocrlf vale somente para este comando. Não reutilizar candidatas/destinos antigos. Os temporários de pytest propostos são filhos exclusivos de uma raiz nova/curta, não pastas de cliente ou diretório de evidências.

```powershell
$ErrorActionPreference = 'Stop'
$Repo = Read-Host 'Checkout Git existente'
$Python = Read-Host 'python.exe 3.12 do ambiente existente'
$Commit = '<SHA completo final MVP-VAL-01>'
$HashManifesto = '<SHA-256 autenticado do manifesto MVP-VAL-01>'
if ($Commit -cnotmatch '^[0-9a-f]{40}$' -or $HashManifesto -cnotmatch '^[0-9a-f]{64}$') { throw 'REFERENCIAS_NAO_AUTENTICADAS' }
@'
import sys
raise SystemExit(0 if sys.platform == 'win32' and sys.version_info[:2] == (3, 12) else 2)
'@ | & $Python -B -
if ($LASTEXITCODE -ne 0) { throw 'WINDOWS_PYTHON312_NECESSARIOS' }
& $Python -B -m pip check
if ($LASTEXITCODE -ne 0) { throw 'DEPENDENCIAS_INCONSISTENTES_NAO_ATUALIZAR' }
& git -C $Repo fetch origin refs/heads/feat/mvp-val01-painel-validacao-efemero
if ($LASTEXITCODE -ne 0) { throw 'FETCH_FALHOU' }
$Pai = & git -C $Repo rev-parse ($Commit + '^')
if ($LASTEXITCODE -ne 0 -or $Pai -ne '3fc769e9c664752888cea72f75be32a724091bb9') { throw 'BASE_DIVERGENTE' }
$Root = Join-Path $env:LOCALAPPDATA ('MV-' + [guid]::NewGuid().ToString('N').Substring(0,12))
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

Somente leituras de integridade, sem importar o conversor, ctypes, token ou DACL. Confere árvore completa, tamanhos/hashes, arquivos extras e links/reparse. Não repara origem. Snapshot não exclui escritor hostil concorrente: executar somente na área controlada sem outros escritores. Usar o manifesto NOVO: o manifesto P1-B0 representa a base anterior aos quatro arquivos modificados.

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
    name = 'docs/mvp_val01/MANIFESTO_SHA256_MVP_VAL01.json'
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
        @{ Nome='novos'; Alvos=@('tests/mvp_val01') },
        @{ Nome='seis'; Alvos=@('tests/passaredo','tests/oma','tests/vero','tests/itajuba','tests/beach_parque','tests/int02') },
        @{ Nome='focados'; Alvos=@('tests/mvp_val01','tests/test_conversion_validation.py','tests/web','tests/mvp_f1','tests/test_private_permissions_regression.py','tests/integrated_processing/test_security.py') }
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

## 4. Inspeção manual do painel e modos A/B

Depois de hashes corretos, usando o mesmo Python já conferido e uma porta localhost livre (por exemplo 8010, se disponível), abrir terminal normal na nova worktree. Não alterar bind para rede externa. O modo abaixo mantém endereços apenas nesta sessão de ensaio e não toca a configuração persistente anterior.

```powershell
$PathServidorAnterior = [Environment]::GetEnvironmentVariable('PYTHONPATH','Process')
$env:PYTHONPATH = (Join-Path $C 'src') + [IO.Path]::PathSeparator + $C
Push-Location -LiteralPath $C
try {
    & $Python -X utf8 -B -m conversor.web.ephemeral --port 8010 --sem-enderecos-persistentes
} finally {
    Pop-Location
    [Environment]::SetEnvironmentVariable('PYTHONPATH',$PathServidorAnterior,'Process')
}
```

Abrir http://127.0.0.1:8010 somente no computador do ensaio. Usar **Experimentar exemplo sintético**, nunca fontes reais:

1. Modo A: Conferir Central de validação, estado Conforme, seis indicadores; no exemplo, três boletos analisados, duas dívidas, nenhum cadastro adicional e duas linhas conferidas. A data explícita do exemplo é 21/10/2026. Não interpretar como dados históricos de condomínio real.
2. Baixar apenas o Excel diagnóstico: conferir aba Dados/30 colunas e dois valores sintéticos; o resultado/painel deve desaparecer depois do download. Outra tentativa do resultado consumido fica indisponível.
3. Modo B: repetir o exemplo; conferir as mesmas dívidas e uma linha cadastral adicional sem campos financeiros (três linhas conferidas). Não comparar hash binário ZIP para exigir determinismo; comparar células/valores/datas e indicadores.
4. Descartar: painel/indicadores devem ser limpos; não voltar via histórico do browser ou endpoint. Expiração em até 15 minutos deve remover o resultado (o backend é autoridade). Encerrar a sessão descarta as análises.
5. Redimensionar para aproximadamente 390 px: painel legível, sem overflow do documento; tabela pode rolar dentro de sua área. Não há histórico de conversões em localStorage/sessionStorage.

Para um caso Sem arquivo, os testes novos já o exercitam. Se desejar conferência manual adicional, gerar **somente** o PDF financeiro da demonstração em pasta nova externa ao Git (biblioteca padrão e gerador sintético já existente), identificá-lo na UI, escolher explicitamente 01/01/2026 e analisar no modo A; não há dívida elegível nessa data. O painel deve informar Sem arquivo gerado e bloquear o download, sem erro técnico. Não usar esse caso para inventar proveniência de cadastro Itajubá.

Ressalvas/críticos são reproduzidos com o motor existente nos testes, incluindo corrupção pós-escrita exclusivamente no harness. Não há endpoint do produto para corromper XLSX. Não alterar código/planilha de produção para obter esses estados. Os testes Windows focados verificam a recusa HTTP independentemente do botão.

## 5. Browser automatizado opcional, só se já disponível

Se Node, pacote Playwright e Chromium/Chrome já estiverem instalados e revisados, usar o harness sintético do repositório em diretório novo fora do Git; ele sobe servidores de teste somente em 127.0.0.1, em portas livres, sem clientes reais. `--chromium` recebe o caminho do executável existente. Não instalar nada para realizar esta opção. O flag -X utf8 vale somente para o processo do ensaio; não altera configuração do Windows.

```powershell
$PathBrowserAnterior = [Environment]::GetEnvironmentVariable('PYTHONPATH','Process')
$env:PYTHONPATH = (Join-Path $C 'src') + [IO.Path]::PathSeparator + $C
Push-Location -LiteralPath $C
try {
    $Chrome = Read-Host 'Executável Chromium/Chrome existente e conferido'
    $BrowserRun = Join-Path $Root 'browser-sintetico'
    if (Test-Path -LiteralPath $BrowserRun) { throw 'DESTINO_BROWSER_EXISTENTE' }
    & $Python -X utf8 -B -m tests.mvp_val01.run_browser --evidencias $BrowserRun --chromium $Chrome
    if ($LASTEXITCODE -ne 0) { throw 'BROWSER_FALHOU_PRESERVAR_RESULTADOS' }
} finally {
    Pop-Location
    [Environment]::SetEnvironmentVariable('PYTHONPATH',$PathBrowserAnterior,'Process')
}
```

A fábrica em tests/mvp_val01/browser_app.py e seus hooks são APENAS testes. O cenário ressalva acrescenta um boleto artificial de revisão na entrada do conferidor, sem alterar seleção financeira; o crítico adultera cabeçalho após escrita só naquele processo. O teste de DOM também insere texto artificial para conferir escape. Nenhum resultado equivale a documento real ou autorização de cobrança. O harness Linux já passou; a execução no Windows continua pendente. Se software não existir, registrar NÃO_EXECUTADO, sem instalação automática ou falso PASS.

## 6. Encerramento e alcance

Parar o servidor próprio com Ctrl+C, conferir novamente manifesto/HEAD/árvore e preservar XML/logs/versões/resultados dos quatro estados. Remover somente resíduos próprios após revisão/autorização; não tocar custódias/temporários antigos. Não publicar logs brutos contendo caminhos locais ou dados pessoais; fornecer cópias sanitizadas com vínculo de hashes preservado privadamente.

Recusar homologação se houver erro crítico liberando download, mistura de sessão, falta de descarte/expiração, vazamento, divergência financeira/30 colunas ou mudança de bloqueio Itajubá/operacional. Ressalvas legítimas não são exclusões financeiras. A ausência de falhas nesta central não aprova DACL, fontes privadas, política financeira histórica ou produção. Encerrar para revisão técnica sem iniciar correções fora do escopo.
