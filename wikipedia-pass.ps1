# One scheduled pass of the Wikipedia lookup, run by Windows Task Scheduler from its own worktree.
#   Frequent passes (until every song is recorded): pull wikipedia-links, look up for a few minutes,
#   commit and push. When every song is recorded, the task replaces itself with a weekly one.
#   Weekly (-Weekly): start from main, look up only songs without an entry (new batches), and if
#   anything was found push it to the wikipedia-updates branch for a pull request.
param([int]$Minutes = 8, [switch]$Weekly, [string]$TaskName = 'ChordMusic Wikipedia lookup')
$ErrorActionPreference = 'Continue'
Set-Location $PSScriptRoot
$log = Join-Path $PSScriptRoot '.wikipedia-pass.log'
function Say($text) { "$(Get-Date -Format s) $text" | Add-Content $log }
if ((Test-Path .wikipedia.lock) -and ((Get-Date) - (Get-Item .wikipedia.lock).LastWriteTime).TotalHours -lt 3) {
  Say 'previous pass still running; skipped'; exit 0
}
$trailer = "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`nClaude-Session: https://claude.ai/code/session_019vRsTBtXFSas75fzYYDh46"
if ($Weekly) {
  $branch = 'wikipedia-updates'
  git fetch -q origin main
  git checkout -q -B $branch origin/main
  $Minutes = 30
} else {
  $branch = 'wikipedia-links'
  git checkout -q $branch
  git pull -q --rebase origin $branch
}
$out = python tools\wikipedia.py find --minutes $Minutes 2>&1
$code = $LASTEXITCODE
# The opening lines of each matched article, shown on the song page (only songs without one)
python tools\wikipedia.py extracts --minutes 3 2>&1 | Select-Object -Last 1 | ForEach-Object { Say "$_" }
$out | Select-Object -Last 3 | ForEach-Object { Say "$_" }
git add data/wikipedia.json data/wikipedia-review.json
git diff --cached --quiet
if ($LASTEXITCODE -ne 0) {
  git commit -q -m 'Wikipedia lookup: scheduled pass' -m $trailer
  if ($Weekly) { git push -q -f origin $branch } else { git pull -q --rebase origin $branch; git push -q origin $branch }
  Say "pushed to $branch (exit $code)"
}
if ($code -eq 0 -and -not $Weekly) {
  Say 'all songs recorded; switching to a weekly pass'
  $run = "powershell -NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$PSCommandPath`" -Weekly"
  schtasks /Create /F /TN $TaskName /SC WEEKLY /D SUN /ST 20:40 /TR $run | Out-Null
}
