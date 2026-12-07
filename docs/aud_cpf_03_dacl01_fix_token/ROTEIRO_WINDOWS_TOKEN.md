# Revalidação futura de tokens.atual() — somente token atual

**Não executado no Codex.** Este roteiro é para revisão e execução posterior pelo usuário. Não executa DACL-02, preflight, ensaio entre contas, pytest ou integração. Não altera contas, privilégios, ACLs, ExecutionPolicy ou dependências. Não requer elevação.

## 1. Obter e autenticar uma worktree nova

No PowerShell 5.1, indicar o checkout Git existente e o Python 3.12 já instalado. Copiar o **SHA final completo** e o **SHA-256 do manifesto novo** da entrega conferida; não usar o manifesto histórico de DACL-01. Os placeholders abaixo causam interrupção até serem substituídos.

```powershell
$ErrorActionPreference = 'Stop'
$Repo = Read-Host 'Caminho do checkout Git existente'
$Python = Read-Host 'Caminho do python.exe 3.12 existente'
$Commit = '<SHA final completo informado na entrega>'
$HashManifesto = '<SHA-256 do MANIFESTO_SHA256_FIX_TOKEN.json da entrega>'
if ($Commit -cnotmatch '^[0-9a-f]{40}$' -or
    $HashManifesto -cnotmatch '^[0-9a-f]{64}$') { throw 'REFERENCIAS_NAO_CONFERIDAS' }
& $Python --version
if ($LASTEXITCODE -ne 0) { throw 'PYTHON_INDISPONIVEL' }
& git -C $Repo fetch origin refs/heads/fix/aud-cpf03-dacl01-token-size
if ($LASTEXITCODE -ne 0) { throw 'FETCH_FALHOU' }
$Pai = & git -C $Repo rev-parse ($Commit + '^')
if ($LASTEXITCODE -ne 0 -or $Pai -ne '9cd6fc2b8fe484ef436f576a99b2ffeaf985ea12') {
    throw 'BASE_INCORRETA'
}
$Root = Join-Path $env:LOCALAPPDATA ('DACL01-TokenFix-' + [guid]::NewGuid().ToString('N'))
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

O destino deve ficar em volume local controlado e fora de pastas Git/operacionais existentes, clientes e custódias. Não reutilizar diretório anterior. Recusar redirecionamentos, junctions ou symlinks nos componentes; a conferência abaixo também os recusa. O ajuste `-c core.autocrlf=false` é somente desse comando, sem configuração persistente, para preservar bytes LF. Não executar reparos se um hash divergir.

## 2. Conferir manifesto e todos os arquivos

O código ASCII abaixo é enviado por stdin para evitar problemas de quoting nativo PowerShell 5.1. Não grava código na candidata. Mantê-lo em `$Verificar` para a conferência posterior. A saída não contém nomes de arquivos ou caminhos.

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
    name = 'docs/aud_cpf_03_dacl01_fix_token/MANIFESTO_SHA256_FIX_TOKEN.json'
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
$BytecodeAnterior = [Environment]::GetEnvironmentVariable('PYTHONDONTWRITEBYTECODE', 'Process')
$env:PYTHONDONTWRITEBYTECODE = '1'
Push-Location -LiteralPath $C
try {
    $Antes = $Verificar | & $Python -B - $HashManifesto
    if ($LASTEXITCODE -ne 0) { throw 'HASH_INICIAL_DIVERGENTE' }
    $Antes
} finally {
    Pop-Location
    [Environment]::SetEnvironmentVariable('PYTHONDONTWRITEBYTECODE', $BytecodeAnterior, 'Process')
}
```

Essa conferência por caminhos é um snapshot da área controlada, não um mecanismo contra concorrência maliciosa. Não executar com processo externo alterando a worktree. Se ocorrer erro, preservar os resultados e parar. O roteiro nunca corrige arquivos para fazê-los corresponder.

## 3. Consultar somente a identidade atual

Após conferir o código e a integridade, executar uma vez. Não imprimir `repr(t)`, `t.sid`, SID convertido, SDDL ou dados de conta. Não fazer diagnóstico por introspecção que imprima buffers nativos. Os únicos dados públicos são os booleanos e códigos seguros abaixo.

```powershell
$Consulta = @'
import json, os, sys
out = {'schema': 'DACL01_FIX_TOKEN_WINDOWS@1', 'estado': 'BLOQUEADO',
       'codigo': 'TOKEN_ATUAL_NAO_VERIFICADO', 'dacl_efetiva_homologada': False,
       'portao_B_autorizado': False, 'ensaio_entre_contas_executado': False}
exit_code = 2
try:
    if os.name != 'nt' or sys.platform != 'win32' or sys.version_info[:2] != (3, 12):
        raise ValueError()
    from tools.aud_cpf_03_dacl01.tokens import atual
    token = atual()
    out.update(token.resumo())
    eligible = (token.primario and token.interativo and not token.servico
                and not token.administrador and not token.elevado
                and not token.privilegios_especiais)
    out.update(estado='CONSULTA_REALIZADA', codigo='CONSULTA_TOKEN_CONCLUIDA',
               token_dentro_do_cenario_padrao=eligible)
    exit_code = 0 if eligible else 2
except Exception:
    pass
print(json.dumps(out, sort_keys=True))
sys.exit(exit_code)
'@
$BytecodeAnterior = [Environment]::GetEnvironmentVariable('PYTHONDONTWRITEBYTECODE', 'Process')
$env:PYTHONDONTWRITEBYTECODE = '1'
Push-Location -LiteralPath $C
try {
    $Saida = $Consulta | & $Python -B -
    $CodigoConsulta = $LASTEXITCODE
    $Utf8SemBom = New-Object System.Text.UTF8Encoding($false)
    [IO.File]::WriteAllText((Join-Path $Run 'consulta_token.json'), ($Saida -join "`n"), $Utf8SemBom)
    $Saida
    # Compare hashes even when token consultation failed.
    $Depois = $Verificar | & $Python -B - $HashManifesto
    $CodigoIntegridade = $LASTEXITCODE
    [IO.File]::WriteAllText((Join-Path $Run 'integridade_final.json'), ($Depois -join "`n"), $Utf8SemBom)
    $Depois
    $StatusFinal = & git -C $C status --porcelain
    if ($LASTEXITCODE -ne 0 -or $StatusFinal -or $CodigoIntegridade -ne 0) { throw 'INTEGRIDADE_FINAL_DIVERGENTE' }
    if ($CodigoConsulta -ne 0) { throw 'TOKEN_NAO_ELEGIVEL_OU_NAO_VERIFICADO_CONSULTE_JSON' }
} finally {
    Pop-Location
    [Environment]::SetEnvironmentVariable('PYTHONDONTWRITEBYTECODE', $BytecodeAnterior, 'Process')
}
```

Se o JSON mostrar `CONSULTA_REALIZADA` e `token_dentro_do_cenario_padrao=false`, a consulta funcionou mas o contexto não é elegível: não elevar, trocar grupos ou ajustar privilégios para obter aprovação. Exceção mantém `BLOQUEADO`, sem identidade aparentemente válida. O código 0 representa somente a consulta do token elegível, nunca homologação DACL.

## 4. Evidência e ponto de parada

Preservar commit completo, SHA-256 do manifesto, tamanho/hash do JSON, saída inicial/final de integridade, Python/Windows e códigos de retorno. O script não altera ACLs da pasta de evidências: conferir a custódia privada apropriada antes de guardar dados, sem alegar proteção implementada por este roteiro. Não compartilhar caminhos pessoais ou acrescentar SID/nomes/token bruto aos arquivos públicos.

Em falha de consulta ou divergência, interromper sem fallback, nova política ou ensaio com outra conta. Em sucesso, enviar apenas os resultados sanitizados para revisão. Não executar preflight, suíte de segurança, operações entre contas ou DACL-02 automaticamente. DACL efetiva, integração aos escritores, AUD-CPF-02 e conversões reais continuam bloqueadas.
