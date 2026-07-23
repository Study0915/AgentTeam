param(
    [string]$OutputDirectory = ".patchflow-run\acceptance"
)

$ErrorActionPreference = "Stop"
$repository = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot "..")).Path
$python = Join-Path $repository "..\.venv\Scripts\python.exe"
$runner = Join-Path $repository "scripts\run_demo.ps1"
$output = [System.IO.Path]::GetFullPath((Join-Path $repository $OutputDirectory))

if (-not (Test-Path -LiteralPath $python)) {
    throw "未找到工作区隔离 Python: $python"
}

New-Item -ItemType Directory -Force -Path $output | Out-Null

$testOutput = & $python -m pytest (Join-Path $repository "tests") -q 2>&1 | Out-String
if ($LASTEXITCODE -ne 0) {
    throw "pytest 验收失败：`n$testOutput"
}

$scenarios = @(
    @{ Name = "normal"; Expected = "approval_required" },
    @{ Name = "verification_failure"; Expected = "blocked" },
    @{ Name = "missing_input"; Expected = "blocked" },
    @{ Name = "permission_denied"; Expected = "blocked" },
    @{ Name = "high_risk"; Expected = "approval_required" },
    @{ Name = "knowledge_unavailable"; Expected = "approval_required" }
)

$results = foreach ($scenario in $scenarios) {
    $name = $scenario.Name
    $jsonPath = Join-Path $output "$name.json"
    & $runner -Scenario $name -TraceId "trace-acceptance-$name" -OutputPath $jsonPath | Out-Null
    $payload = Get-Content -Raw -LiteralPath $jsonPath | ConvertFrom-Json
    $phase = $payload.result.state.phase
    if ($phase -ne $scenario.Expected) {
        throw "场景 $name 预期 $($scenario.Expected)，实际 $phase"
    }
    [ordered]@{
        scenario = $name
        phase = $phase
        expected_phase = $scenario.Expected
        trace_events = $payload.trace.Count
        artifacts = $payload.result.state.artifact_refs.Count
        failure_reason = $payload.result.state.failure_reason
        publish_executed = $payload.safety.publish_executed
    }
}

$summary = [ordered]@{
    schema_version = "1.0"
    generated_at = [DateTimeOffset]::UtcNow.ToString("o")
    environment = "workspace .venv / local no-side-effect adapters"
    pytest = $testOutput.Trim()
    scenario_count = $results.Count
    passed_contracts = $results.Count
    scenarios = $results
}

$summaryPath = Join-Path $output "acceptance-summary.json"
$summary | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath $summaryPath -Encoding utf8
Write-Output $summaryPath
