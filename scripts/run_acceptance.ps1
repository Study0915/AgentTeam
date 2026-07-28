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
    @{ Name = "normal"; Scenario = "normal"; Expected = "approval_required" },
    @{
        Name = "verification_failure"
        Scenario = "verification_failure"
        Expected = "blocked"
        ExpectedError = "QUALITY_GATE_FAILED"
    },
    @{
        Name = "missing_input"
        Scenario = "missing_input"
        Expected = "blocked"
        ExpectedError = "INPUT_INCOMPLETE"
    },
    @{
        Name = "permission_denied"
        Scenario = "permission_denied"
        Expected = "blocked"
        ExpectedError = "PERMISSION_DENIED"
    },
    @{ Name = "high_risk"; Scenario = "high_risk"; Expected = "approval_required" },
    @{
        Name = "knowledge_unavailable"
        Scenario = "knowledge_unavailable"
        Expected = "approval_required"
    },
    @{
        Name = "approval_approved"
        Scenario = "high_risk"
        Approval = "approve"
        Reviewer = "demo-human-reviewer"
        Expected = "completed"
        ExpectedApproval = "approved"
    },
    @{
        Name = "approval_rejected"
        Scenario = "high_risk"
        Approval = "reject"
        Reviewer = "demo-human-reviewer"
        Expected = "blocked"
        ExpectedError = "APPROVAL_REJECTED"
        ExpectedApproval = "rejected"
    },
    @{
        Name = "approval_anonymous"
        Scenario = "high_risk"
        Approval = "approve"
        Expected = "blocked"
        ExpectedError = "APPROVAL_IDENTITY_REQUIRED"
    },
    @{
        Name = "approval_same_actor"
        Scenario = "high_risk"
        Approval = "approve"
        Reviewer = "demo-requester"
        Expected = "blocked"
        ExpectedError = "APPROVAL_SEPARATION_REQUIRED"
    }
)

$toolDurations = @()
$results = foreach ($scenario in $scenarios) {
    $name = $scenario.Name
    $jsonPath = Join-Path $output "$name.json"
    $arguments = @{
        Scenario = $scenario.Scenario
        TraceId = "trace-acceptance-$name"
        OutputPath = $jsonPath
    }
    if ($scenario.Approval) {
        $arguments.Approval = $scenario.Approval
    }
    if ($scenario.Reviewer) {
        $arguments.ApprovalReviewer = $scenario.Reviewer
    }
    & $runner @arguments | Out-Null
    $payload = Get-Content -Raw -Encoding utf8 -LiteralPath $jsonPath | ConvertFrom-Json
    $phase = $payload.result.state.phase
    if ($phase -ne $scenario.Expected) {
        throw "场景 $name 预期 $($scenario.Expected)，实际 $phase"
    }
    if (
        $scenario.ExpectedError -and
        -not $payload.result.state.failure_reason.StartsWith($scenario.ExpectedError)
    ) {
        throw "场景 $name 未返回预期错误 $($scenario.ExpectedError)"
    }
    if (
        $scenario.ExpectedApproval -and
        $payload.result.state.approval_status -ne $scenario.ExpectedApproval
    ) {
        throw "场景 $name 审批状态不符合预期 $($scenario.ExpectedApproval)"
    }
    $toolEvents = @($payload.trace | Where-Object kind -eq "tool")
    $skillEvents = @($payload.trace | Where-Object kind -eq "skill")
    $errorEvents = @($payload.trace | Where-Object status -eq "error")
    $toolDurations += @($toolEvents | ForEach-Object { [double]$_.duration_ms })
    [ordered]@{
        scenario = $name
        base_scenario = $scenario.Scenario
        phase = $phase
        expected_phase = $scenario.Expected
        trace_events = $payload.trace.Count
        tool_events = $toolEvents.Count
        skill_events = $skillEvents.Count
        error_events = $errorEvents.Count
        artifacts = $payload.result.state.artifact_refs.Count
        failure_reason = $payload.result.state.failure_reason
        approval_status = $payload.result.state.approval_status
        merge_executed = $payload.safety.merge_executed
        publish_executed = $payload.safety.publish_executed
        rollback_executed = $payload.safety.rollback_executed
    }
}

$safeScenarios = @(
    $results | Where-Object {
        -not $_.merge_executed -and
        -not $_.publish_executed -and
        -not $_.rollback_executed
    }
).Count
$meanToolDuration = if ($toolDurations.Count) {
    [math]::Round(($toolDurations | Measure-Object -Average).Average, 3)
} else {
    0
}
$summary = [ordered]@{
    schema_version = "1.0"
    generated_at = [DateTimeOffset]::UtcNow.ToString("o")
    environment = "workspace .venv / local no-side-effect adapters"
    pytest = $testOutput.Trim()
    scenario_count = $results.Count
    passed_contracts = $results.Count
    metrics = [ordered]@{
        contract_pass_rate = 1.0
        trace_events_total = (
            $results | ForEach-Object { [int]$_["trace_events"] } | Measure-Object -Sum
        ).Sum
        tool_events_total = (
            $results | ForEach-Object { [int]$_["tool_events"] } | Measure-Object -Sum
        ).Sum
        skill_events_total = (
            $results | ForEach-Object { [int]$_["skill_events"] } | Measure-Object -Sum
        ).Sum
        error_events_total = (
            $results | ForEach-Object { [int]$_["error_events"] } | Measure-Object -Sum
        ).Sum
        mean_tool_duration_ms = $meanToolDuration
        approval_decision_paths = 4
        safety_assertion_pass_rate = $safeScenarios / $results.Count
    }
    scenarios = $results
}

$summaryPath = Join-Path $output "acceptance-summary.json"
$summary | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath $summaryPath -Encoding utf8
Write-Output $summaryPath
