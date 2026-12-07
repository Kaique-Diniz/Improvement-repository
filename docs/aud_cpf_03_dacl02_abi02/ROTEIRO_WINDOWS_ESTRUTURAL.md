# ABI-02 — roteiro Windows exclusivamente estrutural

**Preparado em 02/12/2026. NÃO EXECUTADO. Aguardar revisão e autorização separada.** Não executar P1-B, agente A/B, pytest, preflight operacional ou qualquer ensaio de arquivos/token/DACL como continuação.

## Limite da inspeção

Nesta sonda nova, a importação explícita da biblioteca padrão ctypes está no escopo: sua inicialização CPython pode carregar/referenciar kernel32 e resolver GetLastError. Isso não é a criação manual de bindings operacionais pela sonda. Não alegar ausência global de DLLs. A guarda da sonda P1-PR antiga permanece intacta; não usar pré-carregamento para contorná-la.

Usar instalação CPython 3.12 AMD64 existente e confiável, biblioteca padrão sem modificações, sem sitecustomize ou módulos locais que sombreiem ctypes. Confirmar Windows 11 x64 na máquina antes de autorizar. O gate do programa observa o perfil do processo (NT 10.0, workstation, build >=22000, marcador AMD64, little-endian); não autentica sistema/hardware ou configurações adulteradas. Conferir também ponteiros de 8 bytes, wchar host de 2 bytes e todos os layouts. Python/Linux, simulações e emulação não comprovam Windows nativo.

O código da sonda não abre arquivos-alvo, resolve APIs operacionais, consulta tokens/DACL ou modifica permissões. O roteiro de integridade, separadamente, lê os arquivos de código e grava evidências JSON: não confundir essas leituras administrativas com ensaio operacional. Não instalar dependências nem alterar ExecutionPolicy, políticas, ACLs ou privilégios.

## 1. Preparação futura isolada

Obter o SHA completo do commit final e o hash do manifesto na entrega autenticada. Os placeholders abaixo são intencionais e recusados; substituí-los pelas referências publicadas. Selecionar checkout existente e Python 3.12 já conferido. Destino local novo, controlado, fora de clientes, custódias e candidatas anteriores. Evidências em pasta separada da worktree, sem supor DACL homologada. A configuração autocrlf é somente do comando.

```powershell
$ErrorActionPreference = 'Stop'
$Repo = Read-Host 'Caminho do checkout Git existente'
$Python = Read-Host 'Caminho do python.exe 3.12 AMD64 existente'
$Commit = '<SHA completo do commit final ABI-02>'
$HashManifesto = '<SHA-256 autenticado do manifesto ABI-02>'
if ($Commit -cnotmatch '^[0-9a-f]{40}$' -or $HashManifesto -cnotmatch '^[0-9a-f]{64}$') {
    throw 'REFERENCIAS_NAO_AUTENTICADAS'
}
& $Python --version
if ($LASTEXITCODE -ne 0) { throw 'PYTHON_INDISPONIVEL' }
& git -C $Repo fetch origin refs/heads/fix/aud-cpf03-dacl02-abi02-sonda-windows
if ($LASTEXITCODE -ne 0) { throw 'FETCH_FALHOU' }
$Pai = & git -C $Repo rev-parse ($Commit + '^')
if ($LASTEXITCODE -ne 0 -or $Pai -ne '983007f3ea4197ed2c041764203ae0fe8aeb03ee') { throw 'BASE_INCORRETA' }
$Root = Join-Path $env:LOCALAPPDATA ('DACL02ABI02-' + [guid]::NewGuid().ToString('N'))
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

## 2. Conferência de bytes, antes e depois

Este trecho apenas verifica a candidata. Recusa symlinks/reparse, hardlinks, arquivos extras/ausentes e divergência de tamanho/hash. A `.git` regular da worktree é a única exceção de inventário. Não usar diretório com escritores não confiáveis: é um snapshot de integridade, não uma garantia de exclusão de corrida hostil. Não alterar a origem para fazê-la passar.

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
    name = 'docs/aud_cpf_03_dacl02_abi02/MANIFESTO_SHA256_ABI02.json'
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

## 3. Única execução futura: medição estrutural

Persistir saída e código antes das asserções. Não redirecionar stderr arbitrário para relatório público; preservar eventuais falhas sob custódia local e sanitizar antes de compartilhar. Qualquer código 2 interrompe; não tentar outra DLL, pré-carregar ctypes para a sonda antiga, elevar privilégios ou ampliar o escopo.

```powershell
$BytecodeAnterior = [Environment]::GetEnvironmentVariable('PYTHONDONTWRITEBYTECODE', 'Process')
$env:PYTHONDONTWRITEBYTECODE = '1'
$Utf8SemBom = New-Object System.Text.UTF8Encoding($false)
Push-Location -LiteralPath $C
try {
    $Antes = $Verificar | & $Python -B - $HashManifesto
    $CodigoAntes = $LASTEXITCODE
    [IO.File]::WriteAllText((Join-Path $Run 'integridade_inicial.json'), ($Antes -join "`n"), $Utf8SemBom)
    if ($CodigoAntes -ne 0) { throw 'INTEGRIDADE_INICIAL_DIVERGENTE' }
    $Saida = & $Python -B -m tools.aud_cpf_03_dacl02_abi02
    $Codigo = $LASTEXITCODE
    [IO.File]::WriteAllText((Join-Path $Run 'abi02_estrutural.json'), ($Saida -join "`n"), $Utf8SemBom)
    [IO.File]::WriteAllText((Join-Path $Run 'codigo_sonda.txt'), [string]$Codigo, $Utf8SemBom)
    $Objeto = ($Saida -join "`n") | ConvertFrom-Json
    if ($Codigo -ne 0 -or $Objeto.estado -cne 'CORRESPONDENCIA_ESTRUTURAL' -or
        $Objeto.codigo -cne 'ABI_WINDOWS_X64_CORRESPONDENTE' -or
        $Objeto.origem -cne 'OBSERVACAO_LOCAL' -or
        $Objeto.correspondencia_estrutural_na_plataforma -ne $true -or
        $Objeto.interoperabilidade_API_comprovada -ne $false -or
        $Objeto.DACL_efetiva_homologada -ne $false -or $Objeto.P1B_autorizado -ne $false -or
        $Objeto.ensaio_real_AB_executado -ne $false -or
        $Objeto.ctypes_importacao_concluida -ne $true -or
        $Objeto.bindings_operacionais_criados_pela_sonda -ne $false -or
        $Objeto.DLLs_adicionais_solicitadas_deliberadamente_pela_sonda -ne $false) {
        throw 'CORRESPONDENCIA_ESTRUTURAL_NAO_CONFERIDA'
    }
    Write-Host 'Somente correspondencia estrutural; API, DACL e P1-B continuam NAO_VALIDADO/BLOQUEADO.'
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

## 4. Critérios de aceitação e parada

Só aceitar correspondência estrutural com commit/manifesto autenticados, todos os hashes antes/depois corretos, worktree limpa, perfil real confirmado e saída 0 com os quatro flags obrigatoriamente falsos. O modo opcional `--modelo-estrutural` devolve 2/NAO_VALIDADO: serve a modelos, não à aceitação Windows. `--help` é ajuda estática, não resultado da sonda.

Guardar JSON/códigos, referência do commit/manifesto, versão do processo e integridade; não incluir caminhos de usuário, SID, conta ou conteúdo privado em relatórios públicos. O roteiro não autentica assinatura/autoria, conta A/B, convenção de chamada em execução, marshalling Win32, identidade física de arquivo, token, isolamento efetivo, frescor durável ou DACL. Encerrar após entregar a observação para revisão, sem iniciar P1-B/P2/P3, integração de escritores, AUD-CPF-02 ou conversões operacionais.
