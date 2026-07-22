param(
    [ValidateSet("normal", "verification_failure", "high_risk", "missing_input", "permission_denied")]
    [string]$Scenario = "normal",
    [ValidateSet("pending", "approve", "reject")]
    [string]$Approval = "pending",
    [string]$TraceId = ""
)

$python = Join-Path $PSScriptRoot "..\..\.venv\Scripts\python.exe"
$source = Join-Path $PSScriptRoot "..\src"

if (-not (Test-Path -LiteralPath $python)) {
    throw "未找到工作区隔离 Python: $python。请先按 README 创建 E:\Internship\infa\.venv。"
}

$env:PYTHONPATH = (Resolve-Path -LiteralPath $source).Path
$arguments = @("-m", "patchflow.cli", "--scenario", $Scenario, "--approval", $Approval)
if ($TraceId) {
    $arguments += @("--trace-id", $TraceId)
}

& $python @arguments
exit $LASTEXITCODE
