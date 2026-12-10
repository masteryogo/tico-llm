# Atalho para o PowerShell: roda scripts/dev/main.sh no Git Bash.
#   .\scripts\dev\main.ps1 terminal   daemon + chat
#   .\scripts\dev\main.ps1 desktop    daemon + app
#   .\scripts\dev\main.ps1 all        daemon + app + chat
# Porta alternativa: $env:TICO_PORT = "8001"
param(
    [Parameter(Position = 0)]
    [ValidateSet('terminal', 'desktop', 'all')]
    [string]$Mode
)

if (-not $Mode) {
    Write-Error "Uso: .\scripts\dev\main.ps1 {terminal|desktop|all}"
    exit 2
}

# `bash` no PATH do Windows costuma ser o WSL; os scripts precisam do Git Bash.
function Find-GitBash {
    $git = Get-Command git -ErrorAction SilentlyContinue
    if ($git) {
        $candidate = Join-Path (Split-Path (Split-Path $git.Source)) 'bin\bash.exe'
        if (Test-Path $candidate) { return $candidate }
    }
    foreach ($p in @("$env:ProgramFiles\Git\bin\bash.exe", "${env:ProgramFiles(x86)}\Git\bin\bash.exe")) {
        if ($p -and (Test-Path $p)) { return $p }
    }
    return $null
}

$bash = Find-GitBash
if (-not $bash) {
    Write-Error "Git Bash não encontrado. Instale o Git for Windows (https://git-scm.com)."
    exit 1
}

# Roda da raiz do repositório, de onde quer que o atalho seja chamado.
Push-Location (Resolve-Path (Join-Path $PSScriptRoot '..\..'))
try {
    & $bash 'scripts/dev/main.sh' $Mode
    exit $LASTEXITCODE
}
finally {
    Pop-Location
}
