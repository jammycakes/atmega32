$ErrorActionPreference = "Stop"

$sourceScript = Join-Path (Split-Path $PSScriptRoot -Parent) "sync-version.ps1"
$sourceBuildScript = Join-Path (Split-Path $PSScriptRoot -Parent) "build.ps1"
$sourceRoot = Split-Path $PSScriptRoot -Parent
$sourceBoard = [System.IO.File]::ReadAllText((Join-Path $sourceRoot "breakout\breakout.kicad_pcb"))
$sourceProject = [System.IO.File]::ReadAllText((Join-Path $sourceRoot "breakout\breakout.kicad_pro"))
$testDirectory = Join-Path ([System.IO.Path]::GetTempPath()) ("sync-version-tests-" + [guid]::NewGuid())
$breakoutDirectory = Join-Path $testDirectory "breakout"
$testScript = Join-Path $testDirectory "sync-version.ps1"
$testBuildScript = Join-Path $testDirectory "build.ps1"
$boardPath = Join-Path $breakoutDirectory "breakout.kicad_pcb"
$schematicPath = Join-Path $breakoutDirectory "breakout.kicad_sch"
$projectPath = Join-Path $breakoutDirectory "breakout.kicad_pro"
$versionPath = Join-Path $testDirectory "VERSION"

function Set-Fixture {
    param([string]$Board)
    [System.IO.File]::WriteAllText($versionPath, "1.2.3`n")
    [System.IO.File]::WriteAllText($projectPath, [regex]::Replace($sourceProject, '("sch_revision"\s*:\s*")[^"]*(")', '${1}old${2}'))
    [System.IO.File]::WriteAllText($schematicPath, "(kicad_sch`n`t(title_block`n`t`t(rev `"old`")`n`t)`n)`n")
    [System.IO.File]::WriteAllText($boardPath, $Board)
}

function Assert-Equal {
    param([string]$Actual, [string]$Expected, [string]$Message)
    if ($Actual -cne $Expected) {
        throw "$Message`nExpected: $Expected`nActual: $Actual"
    }
}

function Assert-FailsWithoutWrites {
    param([string]$ExpectedError)
    $versionBefore = [System.IO.File]::ReadAllText($versionPath)
    $projectBefore = [System.IO.File]::ReadAllText($projectPath)
    $schematicBefore = [System.IO.File]::ReadAllText($schematicPath)
    $boardBefore = if (Test-Path -LiteralPath $boardPath) { [System.IO.File]::ReadAllText($boardPath) } else { $null }
    $failure = $null
    try { & $testScript -Bump release | Out-Null } catch { $failure = $_ }
    if ($null -eq $failure -or $failure.Exception.Message -notlike "*$ExpectedError*") {
        throw "Expected error containing '$ExpectedError'; got '$failure'."
    }
    Assert-Equal ([System.IO.File]::ReadAllText($versionPath)) $versionBefore "VERSION changed after validation failed."
    Assert-Equal ([System.IO.File]::ReadAllText($projectPath)) $projectBefore "Project changed after validation failed."
    Assert-Equal ([System.IO.File]::ReadAllText($schematicPath)) $schematicBefore "Schematic changed after validation failed."
    if ($null -ne $boardBefore) {
        Assert-Equal ([System.IO.File]::ReadAllText($boardPath)) $boardBefore "PCB changed after validation failed."
    }
}

try {
    New-Item -ItemType Directory -Path $breakoutDirectory -Force | Out-Null
    Copy-Item -LiteralPath $sourceScript -Destination $testScript
    Copy-Item -LiteralPath $sourceBuildScript -Destination $testBuildScript
    Copy-Item -LiteralPath (Join-Path $sourceRoot "kicad-cli.ps1") -Destination $testDirectory

    . (Join-Path $testDirectory "kicad-cli.ps1")
    $installedCli = Get-KiCadCliPath
    $installRoot = Join-Path $env:ProgramFiles "KiCad"
    if ($installedCli.StartsWith($installRoot, [StringComparison]::OrdinalIgnoreCase)) {
        $originalPath = $env:PATH
        try {
            $env:PATH = $testDirectory
            $Error.Clear()
            $fallbackCli = Get-KiCadCliPath
            if ($Error.Count -ne 0) {
                throw "KiCad fallback lookup left an error in PowerShell's error history."
            }
            if (-not (Test-Path -LiteralPath $fallbackCli -PathType Leaf)) {
                throw "KiCad fallback lookup did not return an executable."
            }
        }
        finally {
            $env:PATH = $originalPath
        }
    }

    $board = [regex]::Replace($sourceBoard, '(?m)(^\s*\(rev ")[^"]*("\))', '${1}old${2}')
    Set-Fixture $board
    & $testScript -Bump minor | Out-Null
    $savedBoard = [System.IO.File]::ReadAllText($boardPath)
    if ($savedBoard -notmatch '\(rev "1\.3\.0"\)' -or $savedBoard -notmatch '\(render_cache "Revision 1\.3\.0"') {
        throw "PCB revision or rendered revision cache was not synchronized."
    }
    $oldCache = [regex]::Match($board, '(?s)\(render_cache "Revision [^"]*".*?(?=\r?\n\t\))').Value
    $newCache = [regex]::Match($savedBoard, '(?s)\(render_cache "Revision [^"]*".*?(?=\r?\n\t\))').Value
    if (-not $oldCache -or -not $newCache -or
        ($oldCache -replace 'Revision [^"]*', 'Revision') -ceq ($newCache -replace 'Revision [^"]*', 'Revision')) {
        throw "PCB revision polygon geometry was not regenerated."
    }
    Assert-Equal ([System.IO.File]::ReadAllText($versionPath).Trim()) "1.3.0" "VERSION was not bumped."
    if ([System.IO.File]::ReadAllText($projectPath) -notmatch '"sch_revision": "1\.3\.0"' -or
        [System.IO.File]::ReadAllText($schematicPath) -notmatch '\(rev "1\.3\.0"\)') {
        throw "Project or schematic revision was not synchronized."
    }
    & $testScript | Out-Null
    Assert-Equal ([System.IO.File]::ReadAllText($boardPath)) $savedBoard "Synchronization is not idempotent."

    Set-Fixture ($board.Replace('Revision ${REVISION}', 'Revision ${REVISION} ${TITLE}'))
    & $testScript | Out-Null
    if ([System.IO.File]::ReadAllText($boardPath) -notmatch '\(render_cache "Revision 1\.2\.3 James''s ATmega32 breakout board"') {
        throw "PCB title variable was not regenerated in the text render cache."
    }

    Set-Fixture ($board.Replace("`t`t(rev `"old`")", "`t`t(rev `"old`")`n`t`t(rev `"other`")"))
    Assert-FailsWithoutWrites "exactly one title-block revision"
    Set-Fixture ([regex]::Replace($board, '(?m)^[ \t]*\(rev "old"\)\r?\n', ''))
    Assert-FailsWithoutWrites "exactly one title-block revision"
    Set-Fixture $board
    Remove-Item -LiteralPath $boardPath
    Assert-FailsWithoutWrites "Required version file not found"

    Set-Fixture $board
    $mockDirectory = Join-Path $testDirectory "mock-bin"
    New-Item -ItemType Directory -Path $mockDirectory | Out-Null
    [System.IO.File]::WriteAllText((Join-Path $mockDirectory "kicad-cli.cmd"), "@exit /b 31`r`n")
    $originalPath = $env:PATH
    try {
        $env:PATH = "$mockDirectory;$originalPath"
        Assert-FailsWithoutWrites "exit code 31"
    }
    finally {
        $env:PATH = $originalPath
    }

    Set-Fixture $board
    & $testScript | Out-Null
    [System.IO.File]::WriteAllText($boardPath, $board.Replace('(rev "old")', '(rev "9.8.7")'))
    $failure = $null
    try { & $testBuildScript | Out-Null } catch { $failure = $_ }
    if ($null -eq $failure -or $failure.Exception.Message -notlike "*PCB='9.8.7'*") {
        throw "Expected the build to reject the mismatched PCB revision; got '$failure'."
    }

    Write-Output "sync-version tests passed."
}
finally {
    if (Test-Path -LiteralPath $testDirectory) {
        Remove-Item -LiteralPath $testDirectory -Recurse -Force
    }
}
