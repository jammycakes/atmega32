param (
    [Parameter()]
    [ValidateSet("major", "minor", "release")]
    [string]$Bump
)

$ErrorActionPreference = "Stop"

$projectDirectory = $PSScriptRoot
$versionPath = Join-Path $projectDirectory "VERSION"
$projectFilePath = Join-Path $projectDirectory "breakout\breakout.kicad_pro"
$schematicPath = Join-Path $projectDirectory "breakout\breakout.kicad_sch"

foreach ($path in @($versionPath, $projectFilePath, $schematicPath)) {
    if (-not (Test-Path -LiteralPath $path -PathType Leaf)) {
        throw "Required version file not found: '$path'."
    }
}

$version = (Get-Content -LiteralPath $versionPath -Raw).Trim()
if ($version -notmatch '^\d+\.\d+\.\d+$') {
    throw "VERSION must contain exactly three numeric components (major.minor.release); found '$version'."
}

$components = $version.Split(".")
$major = [long]0
$minor = [long]0
$release = [long]0
if (
    -not [long]::TryParse($components[0], [ref]$major) -or
    -not [long]::TryParse($components[1], [ref]$minor) -or
    -not [long]::TryParse($components[2], [ref]$release)
) {
    throw "VERSION components exceed the supported integer range."
}

if ($Bump) {
    switch ($Bump) {
        "major" {
            if ($major -eq [long]::MaxValue) { throw "Major version cannot be incremented further." }
            $major++
            $minor = 0
            $release = 0
        }
        "minor" {
            if ($minor -eq [long]::MaxValue) { throw "Minor version cannot be incremented further." }
            $minor++
            $release = 0
        }
        "release" {
            if ($release -eq [long]::MaxValue) { throw "Release version cannot be incremented further." }
            $release++
        }
    }
}

$newVersion = "$major.$minor.$release"

try {
    $projectContents = [System.IO.File]::ReadAllText($projectFilePath)
    $project = $projectContents | ConvertFrom-Json
}
catch {
    throw "Could not read KiCad project file '$projectFilePath': $($_.Exception.Message)"
}

if ($null -eq $project.board -or $null -eq $project.board.ipc2581) {
    throw "Schematic revision field not found in '$projectFilePath'."
}

$projectRevisionPattern = '(?m)^([ \t]*"sch_revision"[ \t]*:[ \t]*")[^"]*("[ \t]*,?[ \t]*\r?)$'
$projectRevisionMatches = [regex]::Matches($projectContents, $projectRevisionPattern)
if ($projectRevisionMatches.Count -ne 1) {
    throw "Expected exactly one schematic revision field in '$projectFilePath'."
}
$projectContents = [regex]::Replace(
    $projectContents,
    $projectRevisionPattern,
    [System.Text.RegularExpressions.MatchEvaluator]{
        param($match)
        $match.Groups[1].Value + $newVersion + $match.Groups[2].Value
    }
)

$schematicContents = [System.IO.File]::ReadAllText($schematicPath)
$schematicRevisionPattern = '(?m)^([ \t]*\(rev[ \t]+")[^"]*("[ \t]*\)[ \t]*\r?)$'
$schematicRevisionMatches = [regex]::Matches($schematicContents, $schematicRevisionPattern)
if ($schematicRevisionMatches.Count -ne 1) {
    throw "Expected exactly one title-block revision in '$schematicPath'."
}
$schematicContents = [regex]::Replace(
    $schematicContents,
    $schematicRevisionPattern,
    [System.Text.RegularExpressions.MatchEvaluator]{
        param($match)
        $match.Groups[1].Value + $newVersion + $match.Groups[2].Value
    }
)

[System.IO.File]::WriteAllText($projectFilePath, $projectContents)
[System.IO.File]::WriteAllText($schematicPath, $schematicContents)
[System.IO.File]::WriteAllText($versionPath, "$newVersion$([Environment]::NewLine)")

Write-Output "Synchronized project and schematic version to $newVersion."
