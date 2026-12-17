param(
    [switch]$Setup,
    [switch]$ConfigureOnly,
    [switch]$DryRun,
    [switch]$DiscoverOnly,
    [string[]]$Network,
    [string]$Ports = '11434,1234,8000,8080,5000',
    [string]$FreefallDirectory = (Join-Path (Split-Path $PSScriptRoot -Parent) 'freefall'),
    [string]$ProfileDirectory = (Join-Path $PSScriptRoot '.freefall-profile'),
    [ValidateRange(1, 16)][int]$Display = 1,
    [ValidateRange(320, 3840)][int]$MaxEdge = 1280,
    [Parameter(ValueFromRemainingArguments = $true)][string[]]$ChatArguments
)
$ErrorActionPreference = 'Stop'
$repo = $PSScriptRoot
$freefallRepo = (Resolve-Path -LiteralPath $FreefallDirectory).Path
$freefallPython = Join-Path $freefallRepo '.venv\Scripts\python.exe'
$savedEnvironment = @{}
Get-ChildItem Env: | ForEach-Object { $savedEnvironment[$_.Name] = $_.Value }
Push-Location $repo
try {
    $env:HERMES_HOME = [IO.Path]::GetFullPath($ProfileDirectory)
    $env:HERMES_RUNTIME_DIR = Join-Path $repo '.freefall-runtime'
    $env:UV_PYTHON_INSTALL_DIR = Join-Path $env:HERMES_RUNTIME_DIR 'bootstrap-python'
    # Use the project's official package manager; keep its pins separate from Freefall's.
    if ($Setup) {
        & (Join-Path $freefallRepo 'scripts\setup-desktop.ps1')
        if ($LASTEXITCODE -ne 0) { throw 'Freefall setup failed.' }
        & (Join-Path $repo 'setup-hermes.ps1') -RuntimeOnly
        if ($LASTEXITCODE -ne 0) { throw 'Hermes setup failed.' }
    }
    if (-not (Test-Path -LiteralPath $freefallPython)) { throw 'Freefall is not prepared. Run .\Start-Oxytocin.ps1 -Setup.' }
    $bootstrapRoot = Join-Path $env:HERMES_RUNTIME_DIR 'bootstrap-python'
    $bootstrap = Get-ChildItem -LiteralPath $bootstrapRoot -Directory -Filter 'cpython-*-windows-*-none' -ErrorAction SilentlyContinue |
        Sort-Object Name -Descending | ForEach-Object { Join-Path $_.FullName 'python.exe' } |
        Where-Object { Test-Path -LiteralPath $_ } | Select-Object -First 1
    if (-not $bootstrap) { throw 'Hermes is not prepared. Run .\Start-Oxytocin.ps1 -Setup.' }
    $env:PYTHONPATH = $repo
    Remove-Item Env:PYTHONHOME -ErrorAction SilentlyContinue
    Remove-Item Env:VIRTUAL_ENV -ErrorAction SilentlyContinue
    if ($Setup) {
        & $bootstrap -m pm.cli install --extra mcp
        if ($LASTEXITCODE -ne 0) { throw 'Preparing the Hermes MCP client failed.' }
    }
    $environmentJson = (& $bootstrap -m pm.environments) -join "`n"
    if ($LASTEXITCODE -ne 0) { throw 'Reading the Hermes runtime failed. Run with -Setup.' }
    $composed = $environmentJson | ConvertFrom-Json
    foreach ($property in $composed.PSObject.Properties) { Set-Item "Env:$($property.Name)" $property.Value }
    $mode = if ($DryRun) { 'dry-run' } else { 'drive' }
    & $bootstrap (Join-Path $repo 'integrations\freefall\configure.py') --freefall-python $freefallPython --mode $mode --display $Display --max-edge $MaxEdge
    if ($LASTEXITCODE -ne 0) { throw 'Configuring the Freefall integration failed.' }
    if (-not $ConfigureOnly) {
        $discoveryArgs = @('--ports', $Ports)
        foreach ($subnet in $Network) { $discoveryArgs += @('--network', $subnet) }
        if (-not $DiscoverOnly) { $discoveryArgs += '--configure' }
        & $bootstrap (Join-Path $repo 'integrations\freefall\discovery.py') @discoveryArgs
        if ($LASTEXITCODE -ne 0) { throw 'No usable local vision/tool model was discovered. See .freefall-profile\freefall-models.json.' }
    }
    if (-not $ConfigureOnly -and -not $DiscoverOnly) {
        Write-Host "Oxytocin (Hermes + Freefall): $mode on display $Display. Type your request. Esc twice stops desktop input."
        & $bootstrap (Join-Path $repo 'hermes') chat --toolsets 'freefall,skills,clarify' --skills freefall-desktop @ChatArguments
        if ($LASTEXITCODE -ne 0) { throw 'Hermes chat exited with an error.' }
    }
} finally {
    Pop-Location
    foreach ($item in @(Get-ChildItem Env:)) {
        if (-not $savedEnvironment.ContainsKey($item.Name)) { Remove-Item "Env:$($item.Name)" -ErrorAction SilentlyContinue }
    }
    foreach ($name in $savedEnvironment.Keys) { Set-Item "Env:$name" $savedEnvironment[$name] }
}
