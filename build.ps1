$ErrorActionPreference = "Stop"

$projectDirectory = $PSScriptRoot
$versionPath = Join-Path $projectDirectory "VERSION"
$projectFilePath = Join-Path $projectDirectory "breakout\breakout.kicad_pro"
$schematicPath = Join-Path $projectDirectory "breakout\breakout.kicad_sch"
$boardPath = Join-Path $projectDirectory "breakout\breakout.kicad_pcb"
$outputDirectory = Join-Path $projectDirectory "output"
$gerberDirectory = Join-Path $outputDirectory "gerbers\jlcpcb"
$bomPath = Join-Path $projectDirectory "breakout\bom.csv"
$outputBomPath = Join-Path $outputDirectory "bom.csv"
$bomJsonPath = Join-Path $projectDirectory "breakout\bom.json"
$outputBomJsonPath = Join-Path $outputDirectory "bom.json"
$svgScriptPath = Join-Path $projectDirectory "scripts\export-board-svg.py"
$viewerScriptPath = Join-Path $projectDirectory "scripts\create-viewer.py"

if (-not (Test-Path -LiteralPath $versionPath -PathType Leaf)) {
    throw "Version file not found: '$versionPath'."
}
if (-not (Test-Path -LiteralPath $projectFilePath -PathType Leaf)) {
    throw "KiCad project file not found: '$projectFilePath'."
}
if (-not (Test-Path -LiteralPath $schematicPath -PathType Leaf)) {
    throw "KiCad schematic file not found: '$schematicPath'."
}
if (-not (Test-Path -LiteralPath $boardPath -PathType Leaf)) {
    throw "KiCad PCB file not found: '$boardPath'."
}
if (-not (Test-Path -LiteralPath $svgScriptPath -PathType Leaf)) {
    throw "Board SVG export script not found: '$svgScriptPath'."
}
if (-not (Test-Path -LiteralPath $viewerScriptPath -PathType Leaf)) {
    throw "Viewer generation script not found: '$viewerScriptPath'."
}

$python = Get-Command python -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
if (-not $python) {
    throw "Python executable not found. Python is required for board SVG export."
}

$version = (Get-Content -LiteralPath $versionPath -Raw).Trim()
if ([string]::IsNullOrWhiteSpace($version)) {
    throw "Version file '$versionPath' is empty."
}

try {
    $project = Get-Content -LiteralPath $projectFilePath -Raw | ConvertFrom-Json
}
catch {
    throw "Could not read KiCad project file '$projectFilePath': $($_.Exception.Message)"
}

$projectRevision = $project.board.ipc2581.sch_revision
if ([string]::IsNullOrWhiteSpace($projectRevision)) {
    throw "Schematic revision is missing from '$projectFilePath'."
}

$schematicContents = Get-Content -LiteralPath $schematicPath -Raw
$revisionMatches = [regex]::Matches($schematicContents, '(?m)^\s*\(rev\s+"([^"]*)"\)\s*$')
if ($revisionMatches.Count -ne 1 -or [string]::IsNullOrWhiteSpace($revisionMatches[0].Groups[1].Value)) {
    throw "Expected exactly one non-empty title-block revision in '$schematicPath'."
}
$schematicRevision = $revisionMatches[0].Groups[1].Value

$boardContents = Get-Content -LiteralPath $boardPath -Raw
$boardRevisionMatches = [regex]::Matches($boardContents, '(?m)^\s*\(rev\s+"([^"]*)"\)\s*$')
if ($boardRevisionMatches.Count -ne 1 -or [string]::IsNullOrWhiteSpace($boardRevisionMatches[0].Groups[1].Value)) {
    throw "Expected exactly one non-empty title-block revision in '$boardPath'."
}
$boardRevision = $boardRevisionMatches[0].Groups[1].Value

if ($projectRevision -cne $version -or $schematicRevision -cne $version -or $boardRevision -cne $version) {
    throw "Revision mismatch: VERSION='$version', project='$projectRevision', schematic='$schematicRevision', PCB='$boardRevision'."
}

. (Join-Path $projectDirectory "kicad-cli.ps1")
$kicadPath = Get-KiCadCliPath

New-Item -ItemType Directory -Path $outputDirectory -Force | Out-Null
Get-ChildItem -LiteralPath $outputDirectory -Force | Remove-Item -Recurse -Force
New-Item -ItemType Directory -Path $gerberDirectory -Force | Out-Null

function Invoke-KiCad {
    param (
        [Parameter(Mandatory = $true)]
        [string]$Task,

        [Parameter(Mandatory = $true)]
        [string[]]$Arguments
    )

    & $script:kicadPath @Arguments
    $exitCode = $LASTEXITCODE
    if ($exitCode -ne 0) {
        throw "$Task failed with exit code $exitCode."
    }
}

function Invoke-RuleCheck {
    param (
        [Parameter(Mandatory = $true)]
        [ValidateSet("erc", "drc")]
        [string]$Name,

        [Parameter(Mandatory = $true)]
        [string]$InputPath
    )

    $reportPath = Join-Path $outputDirectory "$Name.rpt"
    if (Test-Path -LiteralPath $reportPath) {
        Remove-Item -LiteralPath $reportPath -Force
    }

    if ($Name -eq "erc") {
        $command = @("sch", "erc")
    }
    else {
        $command = @("pcb", "drc")
    }

    $arguments = $command + @(
        "--output", $reportPath,
        "--severity-error",
        "--severity-warning",
        "--exit-code-violations",
        $InputPath
    )
    $commandOutput = & $script:kicadPath @arguments 2>&1
    $exitCode = $LASTEXITCODE
    if ($commandOutput) {
        $commandOutput | Out-Host
    }

    if (-not (Test-Path -LiteralPath $reportPath)) {
        if ($commandOutput) {
            $commandOutput | Set-Content -LiteralPath $reportPath
        }
        else {
            "KiCad $Name check exited with code $exitCode without creating a report." |
                Set-Content -LiteralPath $reportPath
        }
        if ($exitCode -eq 0) {
            $exitCode = 1
        }
    }

    return $exitCode
}

$ercExitCode = Invoke-RuleCheck -Name "erc" -InputPath $schematicPath
$drcExitCode = Invoke-RuleCheck -Name "drc" -InputPath $boardPath

if ($ercExitCode -ne 0 -or $drcExitCode -ne 0) {
    throw "ERC or DRC reported errors or warnings. Review '$outputDirectory\erc.rpt' and '$outputDirectory\drc.rpt'."
}

Invoke-KiCad -Task "BOM export" -Arguments @(
    "sch", "export", "bom",
    "--output", $bomPath,
    "--fields", "Reference,QUANTITY,Value,DNP,EXCLUDE_FROM_BOM,EXCLUDE_FROM_BOARD,EXCLUDE_FROM_SIM,`${EXCLUDE_FROM_POS_FILES},Footprint,Datasheet,Source",
    "--labels", "Reference,Qty,Value,DNP,Exclude from BOM,Exclude from Board,Exclude from Simulation,Exclude from Position Files,Footprint,Datasheet,Source",
    "--group-by", "Value,DNP,EXCLUDE_FROM_BOM,EXCLUDE_FROM_BOARD,EXCLUDE_FROM_SIM,`${EXCLUDE_FROM_POS_FILES},Footprint,Datasheet,Source",
    "--ref-range-delimiter=",
    $schematicPath
)
Copy-Item -LiteralPath $bomPath -Destination $outputBomPath -Force

$bomRows = Import-Csv -LiteralPath $bomPath
$bomJsonRows = @(
    foreach ($row in $bomRows) {
        $jsonRow = [ordered]@{}
        foreach ($field in $row.PSObject.Properties) {
            if (-not [string]::IsNullOrEmpty($field.Value)) {
                $jsonRow[$field.Name] = $field.Value
            }
        }
        $jsonRow
    }
)
$bomJson = ConvertTo-Json -InputObject $bomJsonRows -Depth 10
Set-Content -LiteralPath $bomJsonPath -Value $bomJson -Encoding UTF8
Copy-Item -LiteralPath $bomJsonPath -Destination $outputBomJsonPath -Force

foreach ($side in @("front", "back")) {
    & $python.Source $svgScriptPath $side
    if ($LASTEXITCODE -ne 0) {
        throw "Board SVG export for '$side' failed with exit code $LASTEXITCODE."
    }
    $svgPath = Join-Path $outputDirectory "board-$side.svg"
    if (-not (Test-Path -LiteralPath $svgPath -PathType Leaf)) {
        throw "Board SVG export for '$side' did not create '$svgPath'."
    }
}

& $python.Source $viewerScriptPath
if ($LASTEXITCODE -ne 0) {
    throw "Viewer generation failed with exit code $LASTEXITCODE."
}
if (-not (Test-Path -LiteralPath (Join-Path $outputDirectory "viewer.html") -PathType Leaf)) {
    throw "Viewer generation did not create '$outputDirectory\viewer.html'."
}

$copperLayers = [regex]::Matches(
    $boardContents,
    '(?m)^\s*\(\d+ "((?:F|B|In\d+)\.Cu)" signal\)\s*$'
) | ForEach-Object { $_.Groups[1].Value }

if (-not $copperLayers) {
    throw "No copper layers were found in '$boardPath'."
}

$gerberLayers = @($copperLayers) + @(
    "F.Mask",
    "B.Mask",
    "F.Silkscreen",
    "B.Silkscreen",
    "F.Paste",
    "B.Paste",
    "Edge.Cuts"
)

Invoke-KiCad -Task "Gerber export" -Arguments @(
    "pcb", "export", "gerbers",
    "--output", $gerberDirectory,
    "--layers", ($gerberLayers -join ","),
    "--check-zones",
    $boardPath
)

Invoke-KiCad -Task "Drill file export" -Arguments @(
    "pcb", "export", "drill",
    "--output", $gerberDirectory,
    "--format", "excellon",
    "--drill-origin", "absolute",
    "--excellon-zeros-format", "decimal",
    "--excellon-oval-format", "alternate",
    "--excellon-units", "mm",
    "--excellon-separate-th",
    $boardPath
)

$gerberFiles = Get-ChildItem -LiteralPath $gerberDirectory -File
if (-not $gerberFiles) {
    throw "No Gerber or drill files were generated in '$gerberDirectory'."
}

$archivePath = Join-Path (Split-Path -Parent $gerberDirectory) "jlcpcb.zip"
Compress-Archive -Path (Join-Path $gerberDirectory "*") -DestinationPath $archivePath -Force
