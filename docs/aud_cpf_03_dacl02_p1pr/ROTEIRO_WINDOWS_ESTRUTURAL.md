# Roteiro Windows estrutural — preparação para revisão separada

**NÃO EXECUTAR NESTA ENTREGA.** Não é P1-B e não executa o agente de acesso. A futura autorização deve revisar expressamente o limite de importação ctypes descrito abaixo. Não modificar P1-A, criar conta, aplicar DACL, instalar software/VM ou mudar política para usar o roteiro.

## Limite conhecido antes de começar

Em CPython 3.12.10 Windows, importar ctypes inicializa referência a kernel32.GetLastError. A sonda desta entrega não inicia ctypes nesse cenário. Se o processo novo não o tem previamente presente, o resultado esperado é **BLOQUEADO / IMPORTACAO_CTYPES_WINDOWS_REQUER_REVISAO**, saída 2, sem prosseguir. Não executar import ctypes para forçar passagem, não remover a guarda nem mudar sitecustomize/ambiente.

Se um host de inspeção já possuir ctypes por uma razão independente aprovada, a sonda mede somente sizeof/alignment/offsets e reporta a preexistência. Ela não inventaria módulos do processo e não promete ausência global de DLLs. Código 0 nesse caso só indica correspondência estrutural no perfil do processo, nunca teste de chamada Win32, DACL ou autenticação A/B. A definição de host/forma de execução continua decisão pendente da revisão, não um contorno autorizado.

## 1. Código e diretórios novos, somente após aprovação futura

Utilizar checkout existente e Python 3.12 já instalado. Copiar SHA final e hash do manifesto da entrega autenticada, sem placeholders. Criar worktree nova e evidências separadas, fora de clientes/custódias/produção, em volume local controlado. O parâmetro autocrlf=false vale só para o comando Git, sem configuração persistente.

```powershell
$ErrorActionPreference = 'Stop'
$Repo = Read-Host 'Caminho do checkout Git existente'
$Python = Read-Host 'Caminho do python.exe 3.12 existente'
$Commit = '<SHA final completo da entrega>'
$HashManifesto = '<SHA-256 do novo manifesto P1PR>'
if ($Commit -cnotmatch '^[0-9a-f]{40}$' -or $HashManifesto -cnotmatch '^[0-9a-f]{64}$') {
    throw 'REFERENCIAS_NAO_AUTENTICADAS'
}
& $Python --version
if ($LASTEXITCODE -ne 0) { throw 'PYTHON_INDISPONIVEL' }
& git -C $Repo fetch origin refs/heads/audit/aud-cpf03-dacl02-p1pr-preparacao
if ($LASTEXITCODE -ne 0) { throw 'FETCH_FALHOU' }
$Pai = & git -C $Repo rev-parse ($Commit + '^')
if ($LASTEXITCODE -ne 0 -or $Pai -ne 'b0cfab3b2dc127f78022db4936d4080247af7266') { throw 'BASE_INCORRETA' }
$Root = Join-Path $env:LOCALAPPDATA ('DACL02P1PR-' + [guid]::NewGuid().ToString('N'))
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

## 2. Conferir todos os hashes

O seguinte código de conferência lê somente os arquivos da candidata para integridade. Não importa ctypes, coletores, agentes, DACL ou interfaces operacionais Win32. É snapshot de área controlada, sem garantia contra escritor malicioso concorrente. Não reparar arquivos para fazê-los passar.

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
    name = 'docs/aud_cpf_03_dacl02_p1pr/MANIFESTO_SHA256_P1PR.json'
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

## 3. Medição estrutural ou parada controlada

Persistir o JSON/código antes da classificação. Mesmo uma correspondência estrutural não libera operações. Não executar CLI de agentes, preflight, pytest ou testes de acesso entre contas como continuação.

```powershell
$BytecodeAnterior = [Environment]::GetEnvironmentVariable('PYTHONDONTWRITEBYTECODE', 'Process')
$env:PYTHONDONTWRITEBYTECODE = '1'
$Utf8SemBom = New-Object System.Text.UTF8Encoding($false)
Push-Location -LiteralPath $C
try {
    $Antes = $Verificar | & $Python -B - $HashManifesto
    if ($LASTEXITCODE -ne 0) { throw 'INTEGRIDADE_INICIAL_DIVERGENTE' }
    [IO.File]::WriteAllText((Join-Path $Run 'integridade_inicial.json'), ($Antes -join "`n"), $Utf8SemBom)
    $Saida = & $Python -B -m tools.aud_cpf_03_dacl02_p1pr.sonda_estrutural
    $Codigo = $LASTEXITCODE
    [IO.File]::WriteAllText((Join-Path $Run 'sonda_estrutural.json'), ($Saida -join "`n"), $Utf8SemBom)
    [IO.File]::WriteAllText((Join-Path $Run 'codigo_sonda.txt'), [string]$Codigo, $Utf8SemBom)
    $Saida
    $Objeto = ($Saida -join "`n") | ConvertFrom-Json
    if ($Objeto.codigo -eq 'IMPORTACAO_CTYPES_WINDOWS_REQUER_REVISAO' -and $Codigo -eq 2) {
        throw 'SONDA_BLOQUEADA_AGUARDAR_REVISAO_SEM_PRECARREGAR_CTYPES'
    }
    if ($Codigo -ne 0 -or $Objeto.perfil_Windows_observado -ne $true -or
        $Objeto.estruturas_correspondem_ao_perfil -ne $true -or
        $Objeto.interoperabilidade_API_comprovada -ne $false -or
        $Objeto.DACL_efetiva_homologada -ne $false -or $Objeto.P1B_autorizado -ne $false -or
        $Objeto.bindings_operacionais_criados_pela_sonda -ne $false) { throw 'ESTRUTURA_NAO_CONFERIDA' }
    Write-Host 'Correspondencia estrutural somente; interoperabilidade e DACL NAO_VALIDADO.'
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

## 4. Custódia e parada

A pasta de evidências deve ter custódia previamente aprovada; o roteiro não cria uma política DACL nem a homologa. Guardar JSON, código, manifesto/hash, versão do processo, integridade antes/depois e estado Git, sem nomes, SIDs, tokens ou caminhos pessoais nos relatórios públicos. Qualquer erro, ambiente não suportado ou guarda de importação exige parada e diagnóstico, sem tentativas de contorno.

Esta sonda não pode provar convenção de chamada em execução, marshalling com DLL, direito de metadata, identidade real, ausência de reparse durante uma janela, assinatura/autoria, frescor durável ou DACL. P1-B/P2/P3 e conversões continuam bloqueados. Nenhuma parte deste roteiro foi executada em Windows pelo Codex.
