function Get-KiCadCliPath {
    $command = Get-Command kicad-cli -ErrorAction Ignore
    if ($command) {
        return $command.Source
    }

    $searchRoots = @(
        ${env:ProgramFiles},
        ${env:ProgramFiles(x86)}
    ) | Where-Object { $_ } | Sort-Object -Unique

    $candidates = foreach ($root in $searchRoots) {
        $installRoot = Join-Path $root "KiCad"
        if (Test-Path -LiteralPath $installRoot) {
            Get-ChildItem -LiteralPath $installRoot -Directory | ForEach-Object {
                $installedVersion = $null
                if ([version]::TryParse($_.Name, [ref]$installedVersion)) {
                    $candidatePath = Join-Path $_.FullName "bin\kicad-cli.exe"
                    if (Test-Path -LiteralPath $candidatePath) {
                        [pscustomobject]@{
                            Version = $installedVersion
                            Path    = $candidatePath
                        }
                    }
                }
            }
        }
    }

    $path = $candidates | Sort-Object Version -Descending | Select-Object -First 1 -ExpandProperty Path
    if (-not $path) {
        throw "KiCad command line tool not found."
    }
    return $path
}
