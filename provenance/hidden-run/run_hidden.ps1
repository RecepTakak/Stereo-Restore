# Single hidden evaluation (approved by the user 15 Dec 2026, after the field15b freeze).
# Scores raw, Dec 13, field14 and field15b once on Middlebury 2021 and Princeton scenes 3-4.
# Run from the project root. Each output is written once; an existing output stops the queue.
$root = "D:\Documents\Masters\Img Processing\Project"
Set-Location $root
$py = "$root\.venv\Scripts\python.exe"
$H = "results/work/hidden"
$log = "$H/logs"
New-Item -ItemType Directory -Force $log, "$H/results" | Out-Null
$env:PYTHONPATH = ".;data/vendor/spring_io"
$plugins = [ordered]@{ dec13 = "results/work/field/dec13"; field14 = "results/work/field14"; field15b = "results/work/field15b" }

& $py -X utf8 -W error "$H/register.py" *> "$log/register.log"
if ($LASTEXITCODE -ne 0) { "register failed $(Get-Date)" | Out-File -Append "$log/hidden.txt"; exit 1 }
"registered $(Get-Date)" | Out-File -Append -Encoding utf8 "$log/hidden.txt"

$mid = {
    param($root, $py, $H, $log, $plugins)
    Set-Location $root
    $env:PYTHONPATH = ".;data/vendor/spring_io"; $env:REAL_HELDOUT = "open"
    foreach ($suite in "m2021", "cross") {
        foreach ($v in $plugins.Keys) {
            $out = "$H/results/${suite}_$v.csv"
            if (Test-Path $out) { "exists $out" | Out-File -Append -Encoding utf8 "$log/hidden.txt"; return }
            "start $suite $v $(Get-Date)" | Out-File -Append -Encoding utf8 "$log/hidden.txt"
            & $py -X utf8 -u -W error results/work/field/capture_eval.py $plugins[$v] $suite $out 4 *> "$log/${suite}_$v.log"
            "exit $LASTEXITCODE $suite $v $(Get-Date)" | Out-File -Append -Encoding utf8 "$log/hidden.txt"
        }
    }
}
$pri = {
    param($root, $py, $H, $log, $plugins)
    Set-Location $root
    $env:PYTHONPATH = ".;data/vendor/spring_io"; $env:PRINCETON_HIDDEN = "open"
    "start extract $(Get-Date)" | Out-File -Append -Encoding utf8 "$log/hidden.txt"
    & $py -I -X utf8 results/work/princeton/extract.py hidden *> "$log/extract.log"
    "exit $LASTEXITCODE extract $(Get-Date)" | Out-File -Append -Encoding utf8 "$log/hidden.txt"
    if ($LASTEXITCODE -ne 0) { return }
    foreach ($v in $plugins.Keys) {
        $out = "$H/results/princeton_$v.csv"
        if (Test-Path $out) { "exists $out" | Out-File -Append -Encoding utf8 "$log/hidden.txt"; return }
        "start princeton $v $(Get-Date)" | Out-File -Append -Encoding utf8 "$log/hidden.txt"
        & $py -X utf8 -u -W error results/work/princeton/princeton_eval.py $plugins[$v] $out --hidden --jobs 8 *> "$log/princeton_$v.log"
        "exit $LASTEXITCODE princeton $v $(Get-Date)" | Out-File -Append -Encoding utf8 "$log/hidden.txt"
    }
}
$a = Start-Job -ScriptBlock $mid -ArgumentList $root, $py, $H, $log, $plugins
$b = Start-Job -ScriptBlock $pri -ArgumentList $root, $py, $H, $log, $plugins
Wait-Job $a, $b | Out-Null
Receive-Job $a, $b
"done $(Get-Date)" | Out-File -Append -Encoding utf8 "$log/hidden.txt"
