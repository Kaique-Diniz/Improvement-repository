# Verificação futura P0 em Windows — sem ensaio A/B

**Não executado no Codex.** Após revisão, o usuário poderá conferir a infraestrutura de modelos em Windows real com Python 3.12 existente e uma worktree nova. Este roteiro não consulta token/DACL, não abre arquivos sob B, não executa preflight ou pytest e não altera permissões, contas, política PowerShell ou dependências.

## 1. Autenticar uma cópia nova

Copiar o SHA final completo e o hash do **novo manifesto P0** da entrega autenticada. Os placeholders não são evidência e impedem continuar. Informar checkout existente e python.exe 3.12 já disponível; não instalar nem atualizar nada.

```powershell
$ErrorActionPreference = 'Stop'
$Repo = Read-Host 'Caminho do checkout Git existente'
$Python = Read-Host 'Caminho do python.exe 3.12 existente'
$Commit = '<SHA final completo da entrega>'
$HashManifesto = '<SHA-256 do novo manifesto DACL02_P0>'
if ($Commit -cnotmatch '^[0-9a-f]{40}$' -or $HashManifesto -cnotmatch '^[0-9a-f]{64}$') {
    throw 'REFERENCIAS_NAO_AUTENTICADAS'
}
& $Python --version
if ($LASTEXITCODE -ne 0) { throw 'PYTHON_INDISPONIVEL' }
& git -C $Repo fetch origin refs/heads/audit/aud-cpf03-dacl02-p0-executor
if ($LASTEXITCODE -ne 0) { throw 'FETCH_FALHOU' }
$Pai = & git -C $Repo rev-parse ($Commit + '^')
if ($LASTEXITCODE -ne 0 -or $Pai -ne '5278a49f3686a73035862b2a586f0c1160cda3bc') { throw 'BASE_INCORRETA' }
$Root = Join-Path $env:LOCALAPPDATA ('DACL02P0-' + [guid]::NewGuid().ToString('N'))
if (Test-Path -LiteralPath $Root) { throw 'DESTINO_EXISTENTE' }
$C = Join-Path $Root 'candidata'
$Run = Join-Path $Root 'evidencias'
New-Item -ItemType Directory -Path $Root | Out-Null
& git -C $Repo -c core.autocrlf=false worktree add --detach $C $Commit
if ($LASTEXITCODE -ne 0) { throw 'WORKTREE_FALHOU' }
$HeadConferido = & git -C $C rev-parse HEAD
if ($LASTEXITCODE -ne 0 -or $HeadConferido -ne $Commit) { throw 'HEAD_DIVERGENTE' }
$StatusInicial = & git -C $C status --porcelain
if ($LASTEXITCODE -ne 0 -or $StatusInicial) { throw 'ARVORE_NAO_LIMPA' }
New-Item -ItemType Directory -Path $Run | Out-Null
```

Usar volume local controlado, sem redirecionamentos e fora de produção, clientes e custódias anteriores. O comando Git usa autocrlf=false apenas nessa invocação, sem alteração persistente. Não substituir destinos existentes ou normalizar arquivos para fazê-los passar no manifesto.

## 2. Conferência de hashes antes e depois

O verificador abaixo, derivado do roteiro anterior e adaptado somente ao novo manifesto, recebe código por stdin para evitar quoting problemático do PowerShell 5.1. Confere o hash externo do manifesto, todos os hashes/tamanhos, extras e reparse nos componentes. É um snapshot de uma área controlada, sem proteção contra escritor malicioso concorrente; interromper se houver essa possibilidade. Não lê DACLs ou identidade Windows.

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
    name = 'docs/aud_cpf_03_dacl02_p0/MANIFESTO_SHA256_DACL02_P0.json'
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

## 3. Executar somente as duas modalidades P0

A CLI tem retorno **2 esperado**, mesmo quando o modelo está coerente. Esse código não é falha de pytest e não é aprovação de segurança. A modalidade padrão deve ser BLOQUEADO/AMBIENTE_DACL02_NAO_AUTORIZADO; a modalidade de exemplo, NAO_VALIDADO/CRITERIOS_COERENTES_SOMENTE_NO_MODELO. Nenhum parâmetro permite informar contas, caminhos ou backend real.

```powershell
$BytecodeAnterior = [Environment]::GetEnvironmentVariable('PYTHONDONTWRITEBYTECODE', 'Process')
$env:PYTHONDONTWRITEBYTECODE = '1'
$Utf8SemBom = New-Object System.Text.UTF8Encoding($false)
Push-Location -LiteralPath $C
try {
    $Antes = $Verificar | & $Python -B - $HashManifesto
    if ($LASTEXITCODE -ne 0) { throw 'INTEGRIDADE_INICIAL_DIVERGENTE' }
    [IO.File]::WriteAllText((Join-Path $Run 'integridade_inicial.json'), ($Antes -join "`n"), $Utf8SemBom)
    foreach ($Nome in @('padrao', 'modelo')) {
        $Argumentos = @()
        if ($Nome -eq 'modelo') { $Argumentos = @('--modelo-sintetico') }
        $Saida = & $Python -B -m tools.aud_cpf_03_dacl02 @Argumentos
        $Codigo = $LASTEXITCODE
        # Persistir antes das assercoes. Nao imprimir dados adicionais de token.
        [IO.File]::WriteAllText((Join-Path $Run ($Nome + '.json')), ($Saida -join "`n"), $Utf8SemBom)
        $Objeto = ($Saida -join "`n") | ConvertFrom-Json
        if ($Codigo -ne 2 -or $Objeto.ambiente -ne 'MODELO' -or
            $Objeto.dacl_efetiva_homologada -ne $false -or
            $Objeto.P1_autorizado -ne $false -or $Objeto.backend_real_disponivel -ne $false) {
            throw 'SAIDA_P0_INESPERADA'
        }
        if ($Nome -eq 'padrao' -and ($Objeto.estado -ne 'BLOQUEADO' -or
            $Objeto.codigo -ne 'AMBIENTE_DACL02_NAO_AUTORIZADO')) { throw 'PADRAO_DIVERGENTE' }
        if ($Nome -eq 'modelo' -and ($Objeto.estado -ne 'NAO_VALIDADO' -or
            $Objeto.codigo -ne 'CRITERIOS_COERENTES_SOMENTE_NO_MODELO')) { throw 'MODELO_DIVERGENTE' }
        $Saida
    }
} finally {
    try {
        $Depois = $Verificar | & $Python -B - $HashManifesto
        $CodigoFinal = $LASTEXITCODE
        [IO.File]::WriteAllText((Join-Path $Run 'integridade_final.json'), ($Depois -join "`n"), $Utf8SemBom)
        $StatusFinal = & git -C $C status --porcelain
        if ($LASTEXITCODE -ne 0 -or $StatusFinal -or $CodigoFinal -ne 0) { throw 'INTEGRIDADE_FINAL_DIVERGENTE' }
    } finally {
        Pop-Location
        [Environment]::SetEnvironmentVariable('PYTHONDONTWRITEBYTECODE', $BytecodeAnterior, 'Process')
    }
}
```

Executar somente em contexto elegível para a verificação passiva já aprovado, sem elevação. O programa não aplica ACL na pasta de evidências; sua custódia apropriada deve ser previamente conferida, sem alegar proteção fornecida pelo roteiro. Não gravar tokens reais, SIDs, contas, caminhos pessoais, SDDL ou conteúdo privado nos JSON públicos.

## 4. Critérios e parada

Autenticar código, hash do manifesto, contagens e integridade antes/depois; observar as duas saídas esperadas, ausência de backend real e worktree limpa. Manter resultado **MODELO** e homologação DACL **NÃO_VALIDADO**. O sucesso verifica portabilidade da infraestrutura de modelos, não duas identidades ou controle NTFS.

Em erro de comando/API/contrato ou divergência de hash, preservar evidências e interromper. Não corrigir ambiente, criar conta, mudar grupo/ExecutionPolicy, habilitar Developer Mode, chamar icacls/Set-Acl ou iniciar P1. Uma falha nativa da infraestrutura nova exige diagnóstico separado. A futura execução A/B depende do plano da VM, política aprovada, implementação/revisão nativa e autorização expressa.
