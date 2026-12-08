# One scheduled pass of the Wikipedia lookup (Windows Task Scheduler runs this every few minutes).
# Pulls the branch, looks up songs not yet recorded for a few minutes, commits and pushes what it found.
# When every song is recorded it removes its own scheduled task.
param([int]$Minutes = 8, [string]$Branch = 'wikipedia-links', [string]$TaskName = 'ChordMusic Wikipedia lookup')
$ErrorActionPreference = 'Continue'
Set-Location $PSScriptRoot
$log = Join-Path $PSScriptRoot '.wikipedia-pass.log'
function Say($text) { "$(Get-Date -Format s) $text" | Add-Content $log }
if (Test-Path .wikipedia.lock) {
  if (((Get-Date) - (Get-Item .wikipedia.lock).LastWriteTime).TotalHours -lt 3) { Say 'previous pass still running; skipped'; exit 0 }
}
git pull --ff-only origin $Branch 2>&1 | Out-Null
$out = python wikipedia.py find --minutes $Minutes 2>&1
$code = $LASTEXITCODE
$out | Select-Object -Last 3 | ForEach-Object { Say $_ }
git add wikipedia.json wikipedia-review.json
git diff --cached --quiet
if ($LASTEXITCODE -ne 0) {
  git commit -q -m 'Wikipedia lookup: scheduled pass' -m "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`nClaude-Session: https://claude.ai/code/session_019vRsTBtXFSas75fzYYDh46"
  git push -q origin $Branch 2>&1 | Out-Null
  Say "pushed (exit $code)"
}
if ($code -eq 0) {
  Say 'all songs recorded; removing the scheduled task'
  schtasks /Delete /TN $TaskName /F | Out-Null
}
