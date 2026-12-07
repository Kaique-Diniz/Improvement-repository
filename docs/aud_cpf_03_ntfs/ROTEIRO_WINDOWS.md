# Validação Windows posterior — comandos diretos

Usar Windows real, Python 3.12 e as dependências já disponíveis. Não alterar a política de execução nem executar arquivo `.ps1`. Os blocos abaixo são comandos interativos no PowerShell 5.1; não usam PowerShell filho, stdin, EncodedCommand ou elevação. Não foram executados pelo Codex/Linux.

O commit completo e o SHA-256 do ZIP constam da entrega em conversa. Primeiro conferir o ZIP baixado por `Get-FileHash -Algorithm SHA256`. O manifesto extraído desse ZIP autenticado fornece a referência SHA-256 para a árvore. Não usar o manifesto da candidata anterior.

Não utilizar o executor legado `executar.py`, que exige outro HEAD. Este procedimento executa pytest diretamente e conserva seus guardas de resultado. Não usar documentos de clientes.

## 1. Entradas e worktree nova

Informar caminhos existentes do repositório e Python; o restante usa diretórios novos no LocalAppData. Os valores solicitados não têm defaults ou placeholders aceitos silenciosamente.

```powershell
$ErrorActionPreference = 'Stop'
$Repo = Read-Host 'Caminho do checkout Git existente'
$Python = Read-Host 'Caminho completo do Python 3.12 existente'
$Commit = Read-Host 'SHA completo do commit publicado nesta entrega'
$HashManifesto = Read-Host 'SHA-256 do manifesto novo extraido do ZIP autenticado'
if ($Commit -notmatch '^[0-9a-f]{40}$' -or $HashManifesto -notmatch '^[0-9a-f]{64}$') {
    throw 'REFERENCIAS_NAO_INFORMADAS'
}
if (-not (Test-Path -LiteralPath $Python -PathType Leaf)) { throw 'PYTHON_AUSENTE' }
$VersaoPython = & $Python --version
if ($LASTEXITCODE -ne 0 -or $VersaoPython -notmatch '^Python 3\.12\.') {
    throw 'PYTHON_312_OBRIGATORIO'
}
# Somente conferir; nunca instalar/atualizar automaticamente.
& $Python -B -m pip check
if ($LASTEXITCODE -ne 0) { throw 'DEPENDENCIAS_INCONSISTENTES' }
& $Python -B -m pip list --format=json
# Conferir as versoes fixadas em pyproject.toml antes de prosseguir.

$Id = [guid]::NewGuid().ToString('N')
$Root = Join-Path $env:LOCALAPPDATA ('AN-' + $Id.Substring(0, 12))
$C = Join-Path $Root 'c'
$Run = Join-Path $Root 'evidencias'
if (Test-Path -LiteralPath $Root) { throw 'DESTINO_JA_EXISTE' }
# Conferir ancestrais antes de criar evidencias; sem chamar Git fora de repositorio.
$Cursor = [IO.Path]::GetFullPath($env:LOCALAPPDATA)
while ($Cursor) {
    $ItemRaiz = Get-Item -LiteralPath $Cursor -Force
    if (($ItemRaiz.Attributes -band [IO.FileAttributes]::ReparsePoint) -ne 0) { throw 'RAIZ_REDIRECIONADA' }
    if (Test-Path -LiteralPath (Join-Path $Cursor '.git')) { throw 'EVIDENCIAS_DENTRO_GIT' }
    $Marcadores = @('HEAD','objects','refs','config') | Where-Object { Test-Path -LiteralPath (Join-Path $Cursor $_) }
    if (@($Marcadores).Count -ge 2) { throw 'EVIDENCIAS_DENTRO_GIT' }
    $ParentInfo = [IO.Directory]::GetParent($Cursor)
    if ($null -eq $ParentInfo) { break }
    $Cursor = $ParentInfo.FullName
}
$VolumeLocal = New-Object System.IO.DriveInfo ([IO.Path]::GetPathRoot($env:LOCALAPPDATA))
if ($VolumeLocal.DriveType -ne [IO.DriveType]::Fixed) { throw 'RAIZ_NAO_LOCAL_FIXA' }
New-Item -ItemType Directory -Path $Root | Out-Null
New-Item -ItemType Directory -Path $Run | Out-Null

& git -C $Repo fetch origin fix/aud-cpf03-ntfs-nativo
if ($LASTEXITCODE -ne 0) { throw 'FETCH_FALHOU' }
& git -c core.autocrlf=false -c core.eol=lf -C $Repo worktree add --detach $C $Commit
if ($LASTEXITCODE -ne 0) { throw 'WORKTREE_NAO_CRIADA' }
```

Os parâmetros Git `-c` valem somente para a criação desta worktree, preservando os bytes LF sem alterar configurações persistentes do usuário.

A saída do pip deve ser confrontada com as versões fixadas no projeto; `pip check` sozinho verifica compatibilidade de requisitos, não comprova o pin exato. Se houver divergência, parar e registrar, sem atualização nesta rodada. Nenhuma das operações muda a branch do checkout original.

## 2. Integridade antes e depois

A função interativa abaixo não executa scripts de arquivo. Ela confere HEAD, árvore limpa, tamanho/hash dos arquivos e ausência de reparse nos componentes. Uma falha gera código estável. O manifesto exclui explicitamente a si mesmo; seu hash é conferido separadamente.

```powershell
function Confirmar-Candidata {
    $Head = & git -C $C rev-parse HEAD
    if ($LASTEXITCODE -ne 0 -or $Head -ne $Commit) { throw 'HEAD_DIVERGENTE' }
    $Status = & git -C $C status --porcelain
    if ($LASTEXITCODE -ne 0 -or $Status) { throw 'ARVORE_GIT_NAO_LIMPA' }
    $MP = Join-Path $C 'docs\aud_cpf_03_ntfs\MANIFESTO_SHA256_AUD_CPF_03_FIX_NTFS.json'
    if ((Get-FileHash -LiteralPath $MP -Algorithm SHA256).Hash.ToLowerInvariant() -ne $HashManifesto) {
        throw 'MANIFESTO_NAO_AUTENTICADO'
    }
    $M = Get-Content -LiteralPath $MP -Raw -Encoding UTF8 | ConvertFrom-Json
    $Total = 0
    foreach ($Entry in $M.arquivos.PSObject.Properties) {
        $Nome = $Entry.Name
        if ($Nome -match '^[/\\]' -or $Nome -match ':' -or
            $Nome -match '(^|[/\\])\.\.?([/\\]|$)') { throw 'CAMINHO_MANIFESTO_INVALIDO' }
        $Target = Join-Path $C $Nome
        $Cursor = $Target
        while ($Cursor) {
            $Item = Get-Item -LiteralPath $Cursor -Force
            if (($Item.Attributes -band [IO.FileAttributes]::ReparsePoint) -ne 0) {
                throw 'REPARSE_NAO_PERMITIDO'
            }
            $ParentInfo = [IO.Directory]::GetParent($Cursor)
            if ($null -eq $ParentInfo) { break }
            $Cursor = $ParentInfo.FullName
        }
        $Item = Get-Item -LiteralPath $Target -Force
        if ($Item.PSIsContainer -or $Item.Length -ne $Entry.Value.tamanho_bytes -or
            (Get-FileHash -LiteralPath $Target -Algorithm SHA256).Hash.ToLowerInvariant() -ne $Entry.Value.sha256) {
            throw 'CONTEUDO_CANDIDATA_DIVERGENTE'
        }
        $Total++
    }
    [pscustomobject]@{ estado='HASHES_CONFERIDOS'; arquivos=$Total }
}
Confirmar-Candidata | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $Run 'integridade_antes.json') -Encoding UTF8
```

As verificações são leitura. Não flexibilizar a recusa de reparse para passar por uma pasta redirecionada; registrar o bloqueio. Preservar o ZIP, manifesto e JUnit originais sob custódia privada. Nenhum diretório de cliente ou custódia anterior deve ser usado como área de ensaio.

## 3. Executor interativo de pytest e custódia

Há um contêiner temporário curto e novo por escopo. O processo Python recebe UTF-8 e stdout/stderr são redirecionados a arquivos pelo Start-Process, sem passar stderr pelo pipeline nativo do PowerShell 5.1. Isso evita que o diagnóstico seja perdido por NativeCommandError. Nenhum código é passado por stdin.

```powershell
function Invoke-NtfsPytest([string]$Nome, [string[]]$Alvos) {
    $Temp = Join-Path $env:LOCALAPPDATA ('N3-' + [guid]::NewGuid().ToString('N').Substring(0, 12))
    if (Test-Path -LiteralPath $Temp) { throw 'TEMP_JA_EXISTE' }
    New-Item -ItemType Directory -Path $Temp | Out-Null
    $Xml = Join-Path $Run ($Nome + '.xml')
    $Out = Join-Path $Run ($Nome + '.stdout.log')
    $Err = Join-Path $Run ($Nome + '.stderr.log')
    if ((Test-Path -LiteralPath $Xml) -or (Test-Path -LiteralPath $Out) -or (Test-Path -LiteralPath $Err)) {
        throw 'EVIDENCIA_JA_EXISTE'
    }
    $ArgsPy = @('-B', '-m', 'pytest', '-q', '-p', 'no:cacheprovider', '-ra', '--tb=short')
    $ArgsPy += $Alvos
    $ArgsPy += ('"--junitxml={0}"' -f $Xml)
    $ArgsPy += ('"--basetemp={0}"' -f (Join-Path $Temp 't'))
    $P = Start-Process -FilePath $Python -ArgumentList $ArgsPy -WorkingDirectory $C `
        -RedirectStandardOutput $Out -RedirectStandardError $Err -NoNewWindow -Wait -PassThru
    try { $P.WaitForExit(); $Code = $P.ExitCode } finally { $P.Dispose() }
    $Resumo = [ordered]@{
        etapa=$Nome; exitcode=$Code; junit_gerado=(Test-Path -LiteralPath $Xml)
        coletados=$null; aprovados=$null; falhas=$null; erros=$null; skips=$null
        dacl_efetiva_homologada=$false; conversoes_operacionais='BLOQUEADAS'
    }
    if ($Resumo.junit_gerado) {
        $Settings = New-Object System.Xml.XmlReaderSettings
        $Settings.DtdProcessing = [System.Xml.DtdProcessing]::Prohibit
        $Settings.XmlResolver = $null
        $Reader = [System.Xml.XmlReader]::Create($Xml, $Settings)
        try {
            $Doc = New-Object System.Xml.XmlDocument
            $Doc.XmlResolver = $null
            $Doc.Load($Reader)
        } finally { $Reader.Dispose() }
        $Cases = @($Doc.SelectNodes('//testcase'))
        $Resumo.coletados = $Cases.Count
        $Resumo.falhas = @($Cases | Where-Object { $_.SelectSingleNode('failure') }).Count
        $Resumo.erros = @($Cases | Where-Object { $_.SelectSingleNode('error') }).Count
        $Resumo.skips = @($Cases | Where-Object { $_.SelectSingleNode('skipped') }).Count
        $Resumo.aprovados = $Resumo.coletados - $Resumo.falhas - $Resumo.erros - $Resumo.skips
    }
    $Resumo | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $Run ($Nome + '.resumo.json')) -Encoding UTF8
    $Resumo | ConvertTo-Json
    if ($Code -ne 0 -or -not $Resumo.junit_gerado -or $Resumo.falhas -or $Resumo.erros) {
        throw 'TESTES_FALHARAM_OU_EVIDENCIA_AUSENTE'
    }
    if ($Nome -eq 'ntfs-isolado' -and ($Resumo.coletados -ne 1 -or $Resumo.aprovados -ne 1 -or $Resumo.skips)) {
        throw 'NTFS_ISOLADO_NAO_EXECUTADO_INTEGRALMENTE'
    }
}

$OldUtf8 = $env:PYTHONUTF8
$OldIo = $env:PYTHONIOENCODING
$OldBytecode = $env:PYTHONDONTWRITEBYTECODE
$OldPath = $env:PYTHONPATH
try {
    $env:PYTHONUTF8 = '1'
    $env:PYTHONIOENCODING = 'utf-8'
    $env:PYTHONDONTWRITEBYTECODE = '1'
    $env:PYTHONPATH = $C + ';' + (Join-Path $C 'src')
    Invoke-NtfsPytest 'ntfs-isolado' @('tools/exp04_win/test_nativo.py::test_inventario_ntfs_da_escrita_preserva_pendencia')
    # Somente se o isolado passar; cada rodada usa evidência e temporário novos.
    Invoke-NtfsPytest 'nativos-e-regressoes' @('tools/exp04_win', 'tests/test_acl_evidence.py')
} finally {
    $env:PYTHONUTF8 = $OldUtf8
    $env:PYTHONIOENCODING = $OldIo
    $env:PYTHONDONTWRITEBYTECODE = $OldBytecode
    $env:PYTHONPATH = $OldPath
    Confirmar-Candidata | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $Run 'integridade_depois.json') -Encoding UTF8
}
```

Os temporários exclusivos não são apagados por um `Remove-Item -Recurse` genérico. O pytest e seus ensaios realizam a limpeza própria; o basetemp pode permanecer com dados **somente sintéticos** para auditoria. Não reutilizar essa pasta nem apontar basetemp para diretório preexistente. Se houver resíduo, conservar sua custódia e usar apenas um procedimento de limpeza separadamente conferido; não acessar resíduos de rodadas antigas.

## 4. Critérios de avaliação e compartilhamento

O primeiro teste só passa se houver NTFS, JSON sintético íntegro, SHA-256 preservado e os três campos de homologação falsos. Uma falha encerra a sequência e preserva stdout/stderr/XML. A conferência final da candidata ocorre inclusive após falha, sem alterar arquivos para fazê-la passar.

Na segunda etapa, classificar cada skip pelo motivo registrado no JUnit. WinError 1314 não é aprovação da rejeição de symlink. DACL efetiva e acesso entre contas permanecem NÃO_VALIDADO, inclusive se toda a suíte passar sem falhas. O resumo não usa ausência de JUnit como zero falhas.

Os logs brutos e o JUnit podem conter nomes/caminhos locais por mensagens do pytest ou do SO. Mantê-los privados e conservar seus hashes. Antes de enviar cópias, sanitizar nomes de usuários, caminhos, hostname, SIDs e SDDL, sem substituir o bruto nem perder os motivos/códigos de falha. Compartilhar primeiro os resumos agregados, o resultado do inventário e os hashes; nenhuma publicação é automática.

Os comandos acima são uma preparação revisada por leitura, **não uma execução PowerShell 5.1 comprovada**. Bloqueios de caminho, dependências, integridade ou APIs devem ser devolvidos com códigos sanitizados, sem alterar políticas, contornar verificações ou corrigir a candidata durante a coleta.
