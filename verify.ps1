param(
    [ValidatePattern('^(tiny|sf[1-9][0-9]{0,2})$')][string]$Scale = 'sf1',
    [ValidateRange(1, 10)][int]$Repeats = 3,
    [ValidateRange(1, 5)][int]$WriteRuns = 2
)

$ErrorActionPreference = 'Stop'
$previousEncoding = [Console]::OutputEncoding
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
Push-Location $PSScriptRoot
$log = [System.Collections.Generic.List[string]]::new()
$log.Add('# Docker evidence')
$log.Add('')
$log.Add("Run at $(Get-Date -Format o)")
$log.Add("Scale: $Scale, query trials: $Repeats, write trials: $WriteRuns")

function Invoke-DockerStep {
    param([string[]]$Arguments, [switch]$AllowFailure)

    $log.Add('')
    $log.Add('## docker ' + ($Arguments -join ' '))
    $log.Add('')
    $log.Add('~~~text')
    $ErrorActionPreference = 'Continue'
    $PSNativeCommandUseErrorActionPreference = $false
    & docker @Arguments 2>&1 | ForEach-Object {
        $line = "$_"
        $log.Add($line)
        Write-Host $line
    }
    $status = $LASTEXITCODE
    $log.Add('~~~')
    $log.Add('')
    $log.Add("Exit code: $status")
    if ($status -ne 0 -and -not $AllowFailure) {
        throw "Docker step failed with exit code $status"
    }
}

try {
    New-Item -ItemType Directory -Path 'results' -Force | Out-Null
    Invoke-DockerStep -Arguments @('compose', 'up', '-d', '--wait', '--wait-timeout', '180', 'postgres', 'silo', 'trino')
    Invoke-DockerStep -Arguments @('compose', 'ps', '-a')
    Invoke-DockerStep -Arguments @('ps', '--filter', 'label=com.docker.compose.project=vk-p1-q16')
    Invoke-DockerStep -Arguments @('compose', 'port', 'trino', '8080')
    Invoke-DockerStep -Arguments @('compose', 'run', '--rm', '--no-deps', '--build', '-T', 'bench', 'python', 'run.py', '--scale', $Scale, '--repeats', "$Repeats", '--write-runs', "$WriteRuns")
    $log.Add('')
    $log.Add('Result: pipeline and benchmark passed.')
}
catch {
    $log.Add('')
    $log.Add('Result: run stopped with an error.')
    $log.Add($_.Exception.Message)
    Invoke-DockerStep -Arguments @('compose', 'logs', '--no-color', '--tail=45', 'trino', 'postgres', 'silo') -AllowFailure
    throw
}
finally {
    try {
        $log | Set-Content -Encoding utf8 -LiteralPath 'results/docker-evidence.md'
        Write-Host 'Saved results/docker-evidence.md'
    }
    finally {
        Pop-Location
        [Console]::OutputEncoding = $previousEncoding
    }
}
