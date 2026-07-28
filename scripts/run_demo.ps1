param(
    [ValidateSet("normal", "verification_failure", "high_risk", "missing_input", "permission_denied", "knowledge_unavailable")]
    [string]$Scenario = "normal",
    [ValidateSet("pending", "approve", "reject")]
    [string]$Approval = "pending",
    [string]$TraceId = "",
    [string]$ApprovalReviewer = "",
    [string]$ApprovalRequester = "demo-requester",
    [string]$OutputPath = ""
)

$python = Join-Path $PSScriptRoot "..\..\.venv\Scripts\python.exe"
$source = Join-Path $PSScriptRoot "..\src"

if (-not (Test-Path -LiteralPath $python)) {
    throw "Workspace Python not found: $python. Create E:\Internship\infa\.venv first."
}

$env:PYTHONPATH = (Resolve-Path -LiteralPath $source).Path
$arguments = @("-m", "patchflow.cli", "--scenario", $Scenario, "--approval", $Approval)
$arguments += @("--approval-requester", $ApprovalRequester)
if ($TraceId) {
    $arguments += @("--trace-id", $TraceId)
}
if ($ApprovalReviewer) {
    $arguments += @("--approval-reviewer", $ApprovalReviewer)
}
if ($OutputPath) {
    $arguments += @("--output", $OutputPath)
}

& $python @arguments
exit $LASTEXITCODE
