#Requires -Version 7.0
<#
.SYNOPSIS
    按 `shards.json` 并行起 N 路 pytest，落 `shard-<i>.log` + `shard-<i>.xml`，
    全部结束后产 `merged.json`。

.DESCRIPTION
    分片清单来自 `make_shards.py`（collect-only → 按文件归并 → 排序 → round-robin），
    本脚本**不重新分片**：它只按清单里写死的文件列表起进程。于是同一份 `shards.json`
    跑几次，分片逐字节相同；`plan_sha256` 会写进 `shard-status.json` 与 `merged.json`。

    每路的参数表（逐字写进 `shard-status.json` 的 `command`）：

        python -B -m pytest -q --tb=short -p no:cacheprovider
            --junitxml <run>/shard-<i>.xml
            --basetemp <temp>/agentflow-pytest/shard-<i>-<runid>
            -m "not network and not browser"
            <该路的测试文件...>

    三个隔离参数的为什么（详见 `REPORT.md` 的「并行风险」）：

    * `-p no:cacheprovider`：多进程不写同一个 `.pytest_cache`；
    * `--basetemp`：`tests/conftest.py` 把 `PYTEST_DEBUG_TEMPROOT` 钉在
      `<系统临时目录>/agentflow-pytest`。不显式给 basetemp 时四路会在同一个父目录下
      各自抢 `pytest-of-<user>/pytest-N`（pytest 有锁，能跑，但"谁用了哪份"不可复算）。
      显式 basetemp **必须落在 `agentflow-pytest` 之下**：`tests/test_temp_root_pin.py`
      的正控会断言 basetemp 路径分段里有 `agentflow-pytest`，否则它自己会红；
    * `-B`：主进程不写 `__pycache__`（用例起的子进程仍可能写，见 REPORT 的风险表）。

    本脚本的 run dir 写在本脚本目录的 `runs/` 下。b2.ps1 会先把它复制到
    `agentflow/temp/b2/` 再起，于是产物落在 `temp/b2/runs/`；直接在本目录起会往
    `scripts/b2/runs/` 写（会被 git 看见），只有演练（`-DryRun`）时才安全。

    退出码（三态纪律，`unknown` 不是 `pass`）：
        0 = N 路全绿
        1 = 有红，但 N 路都跑成了（每路都有 junitxml，条数与计划一致）
        2 = 有任何一路没跑成 / 读数对不上

   .PARAMETER N
       并行份数，接受清单里存在的 4、6、8 或 12（缺省清单含 8 与 6 两组；
       12 片需 make_shards.py 用 --shards 12 生成 primary 组）。

.PARAMETER Plan
    分片清单路径；缺省是本目录的 `shards.json`。做端到端冒烟时可用
    `make_smoke_plan.py` 产的小计划（同一 schema）。

.PARAMETER RunId
    `runs/<RunId>/` 的名字；缺省是时间戳。

.PARAMETER TimeoutSec
    整趟的墙钟上限（从四路都起来算起）；0 = 不限。到点还没退出的那几路会被 kill 并标
    `timeout`（merged.json 记 unknown，退出码 2 —— 不是 pass）。

.PARAMETER DryRun
    只打印每路参数（文件清单截前 3 个），不起进程。

   .EXAMPLE
       pwsh -File agentflow/scripts/b2/run_shards.ps1 -N 4 -DryRun

.EXAMPLE
    pwsh -File agentflow/scripts/b2/b2.ps1 -DryRun     # 正常入口：先复制到 temp/b2 再起
#>
[CmdletBinding()]
param(
    [ValidateSet(4, 6, 8, 12)]
    [int]$N = 4,
    [string]$Plan = (Join-Path $PSScriptRoot 'shards.json'),
    [string]$RunId = '',
    [int]$TimeoutSec = 0,
    [switch]$NoMerge,
    [switch]$DryRun
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

$here = $PSScriptRoot
$proj = (Resolve-Path -LiteralPath (Join-Path $here '..\..')).Path
$python = (Get-Command python -ErrorAction Stop).Source

if (-not (Test-Path -LiteralPath $Plan)) { throw "分片清单不存在：$Plan" }
$doc = Get-Content -LiteralPath $Plan -Raw -Encoding utf8 | ConvertFrom-Json

# 选 primary(N=4) 或 reference(N=6)：清单里 N 对不上就直接报错，不现场重切。
$group = $null
foreach ($key in @('primary', 'reference')) {
    $prop = $doc.PSObject.Properties[$key]
    if ($null -eq $prop -or $null -eq $prop.Value) { continue }
    if ([int]$prop.Value.n -eq $N) { $group = $prop.Value; break }
}
if ($null -eq $group) { throw "清单里没有 N=$N 的分组（$Plan）" }

if (-not $RunId) { $RunId = Get-Date -Format 'yyyyMMdd-HHmmss' }
$runDir = Join-Path (Join-Path $here 'runs') $RunId
if (-not $DryRun) { New-Item -ItemType Directory -Force -Path $runDir | Out-Null }

$tempBase = Join-Path ([System.IO.Path]::GetTempPath()) 'agentflow-pytest'
New-Item -ItemType Directory -Force -Path $tempBase | Out-Null

$jobs = [System.Collections.Generic.List[object]]::new()
$startedAt = (Get-Date).ToString('o')

foreach ($shard in $group.shards) {
    $i = [int]$shard.index
    # 空分片必须拒绝：pytest 收不到文件参数时会退回 `testpaths = ["tests"]` ⇒ 整个套件再跑一遍。
    if (@($shard.files).Count -eq 0) {
        throw "shard $i 的文件清单为空 —— 拒绝起进程（pytest 无文件参数会收集整个 testpaths）。"
    }
    $log = Join-Path $runDir "shard-$i.log"
    $errLog = Join-Path $runDir "shard-$i.err"
    $xml = Join-Path $runDir "shard-$i.xml"
    $baseTemp = Join-Path $tempBase "shard-$i-$RunId"

    $argv = [System.Collections.Generic.List[string]]::new()
    foreach ($a in @(
            '-B', '-m', 'pytest', '-q', '--tb=short', '-p', 'no:cacheprovider',
            '--junitxml', $xml, '--basetemp', $baseTemp,
            '-m', 'not network and not browser')) {
        $argv.Add([string]$a)
    }
    foreach ($file in $shard.files) { $argv.Add([string]$file) }

    # CreateProcess 的整条命令行上限是 32767（.NET 会自己给每个参数补引号）；
    # 这里按 Windows 口径估：每个参数 +2 个引号 +1 个空格。
    $approx = ($argv | ForEach-Object { $_.Length + 3 } | Measure-Object -Sum).Sum
    if ($approx -gt 30000) {
        throw "shard $i 的估计命令行 $approx 字符，逼近 Windows 的 32767 上限 —— 请把 N 调大（4/6）或改分片口径。"
    }

    if ($DryRun) {
        $head = @($shard.files | Select-Object -First 3) -join ' '
        Write-Output ("[dry-run] shard {0}: files={1} expected_tests={2} argc={3} approx_chars={4}" -f `
            $i, $shard.file_count, $shard.test_count, $argv.Count, $approx)
        Write-Output ("          python {0} ... {1} <+{2} more files>" -f `
            ($argv[0..5] -join ' '), $head, ([int]$shard.file_count - 3))
        continue
    }

    Write-Output ("[start] shard {0}: files={1} expected_tests={2}" -f $i, $shard.file_count, $shard.test_count)
    $watch = [System.Diagnostics.Stopwatch]::StartNew()
    $psi = [System.Diagnostics.ProcessStartInfo]::new()
    $psi.FileName = $python
    $psi.WorkingDirectory = $proj
    $psi.UseShellExecute = $false
    $psi.CreateNoWindow = $true
    $psi.RedirectStandardOutput = $true
    $psi.RedirectStandardError = $true
    foreach ($a in $argv) { $psi.ArgumentList.Add($a) }
    $proc = [System.Diagnostics.Process]::new()
    $proc.StartInfo = $psi

    $outFs = [System.IO.File]::Create($log)
    $errFs = [System.IO.File]::Create($errLog)
    $startedProcAt = Get-Date
    try {
        [void]$proc.Start()
        # 两个流同时异步抽干（只读原始字节，不解码）—— 顺序等待任一管道都会死锁。
        $outTask = $proc.StandardOutput.BaseStream.CopyToAsync($outFs)
        $errTask = $proc.StandardError.BaseStream.CopyToAsync($errFs)
    }
    catch {
        $outFs.Dispose()
        $errFs.Dispose()
        $watch.Stop()
        Write-Warning "shard $i 起不来：$($_.Exception.Message)"
        $jobs.Add([pscustomobject]@{
                Index = $i; Proc = $null; OutFs = $null; ErrFs = $null
                OutTask = $null; ErrTask = $null; Log = $log; ErrLog = $errLog; Xml = $xml
                Argv = $argv; Watch = $watch; Expected = [int]$shard.test_count
                Files = [int]$shard.file_count; Status = 'start-failed'; Rc = $null
                StartedAt = $startedProcAt
            })
        continue
    }

    $jobs.Add([pscustomobject]@{
            Index = $i; Proc = $proc; OutFs = $outFs; ErrFs = $errFs
            OutTask = $outTask; ErrTask = $errTask; Log = $log; ErrLog = $errLog; Xml = $xml
            Argv = $argv; Watch = $watch; Expected = [int]$shard.test_count
            Files = [int]$shard.file_count; Status = 'running'; Rc = $null
            StartedAt = $startedProcAt
        })
}

if ($DryRun) {
    Write-Output "[dry-run] plan=$Plan n=$N sha256=$($group.plan_sha256)"
    exit 0
}

# 等到全部结束；带 TimeoutSec 时用**整趟**的墙钟截止时刻逐路等，
# 超过截止时刻还没退出的那一路 kill 掉并标 timeout。
$deadline = if ($TimeoutSec -gt 0) { [DateTime]::UtcNow.AddSeconds($TimeoutSec) } else { [DateTime]::MaxValue }
foreach ($job in $jobs) {
    if ($null -eq $job.Proc) { continue }
    if ($TimeoutSec -gt 0) {
        $left = [int][Math]::Max(0, ($deadline - [DateTime]::UtcNow).TotalMilliseconds)
        if (-not $job.Proc.WaitForExit($left)) {
            try { $job.Proc.Kill($true) } catch { }
            $job.Proc.WaitForExit()
            $job.Status = 'timeout'
        }
        else { $job.Status = 'ran' }
    }
    else {
        $job.Proc.WaitForExit()
        $job.Status = 'ran'
    }
}

$rows = [System.Collections.Generic.List[object]]::new()
foreach ($job in $jobs) {
    $job.Watch.Stop()
    $seconds = $job.Watch.Elapsed.TotalSeconds
    if ($null -ne $job.Proc) {
        # 等两个抽干任务收尾（进程已退出，管道读到 EOF 后它们就完成），再关文件。
        try {
            [void]$job.OutTask.GetAwaiter().GetResult()
            [void]$job.ErrTask.GetAwaiter().GetResult()
        }
        finally {
            $job.OutFs.Dispose()
            $job.ErrFs.Dispose()
        }
        $job.Rc = $job.Proc.ExitCode
        try { $seconds = ($job.Proc.ExitTime - $job.StartedAt).TotalSeconds } catch { }
    }

    # stderr 追加到同一份 shard-<i>.log（原始字节，不解码）。
    if (Test-Path -LiteralPath $job.ErrLog) {
        $errLen = (Get-Item -LiteralPath $job.ErrLog).Length
        if ($errLen -gt 0) {
            $out = [System.IO.File]::Open($job.Log, [System.IO.FileMode]::Append, [System.IO.FileAccess]::Write)
            $err = [System.IO.File]::OpenRead($job.ErrLog)
            try {
                $marker = [System.Text.Encoding]::UTF8.GetBytes("`n----- stderr -----`n")
                $out.Write($marker, 0, $marker.Length)
                $err.CopyTo($out)
            }
            finally { $out.Dispose(); $err.Dispose() }
        }
    }

    $rows.Add([pscustomobject]@{
            index          = $job.Index
            status         = $job.Status
            rc             = $job.Rc
            seconds        = [Math]::Round($seconds, 3)
            file_count     = $job.Files
            expected_tests = $job.Expected
            log            = "shard-$($job.Index).log"
            junit_xml      = "shard-$($job.Index).xml"
            command        = ("python " + (($job.Argv | ForEach-Object {
                            if ($_ -match '[\s"]') { '"' + ($_ -replace '"', '\"') + '"' } else { $_ }
                        }) -join ' '))
        })
    Write-Output ("[done] shard {0}: rc={1} status={2} seconds={3}" -f `
        $job.Index, $job.Rc, $job.Status, ([Math]::Round($seconds, 2)))
}

$finishedAt = (Get-Date).ToString('o')
$wall = ((Get-Date) - [DateTime]::Parse($startedAt)).TotalSeconds
$statusDoc = [pscustomobject]@{
    run_id       = $RunId
    n            = $N
    plan         = (Resolve-Path -LiteralPath $Plan).Path
    plan_sha256  = $group.plan_sha256
    started_at   = $startedAt
    finished_at  = $finishedAt
    wall_seconds = [Math]::Round($wall, 3)
    shards       = $rows
}
$statusDoc | ConvertTo-Json -Depth 6 | Set-Content -LiteralPath (Join-Path $runDir 'shard-status.json') -Encoding utf8

if (-not $NoMerge) {
    & $python -B (Join-Path $here 'merge_shards.py') --run-dir $runDir --plan $Plan --n $N
    $mergeRc = $LASTEXITCODE
    Write-Output "run dir: $runDir (merged.json rc=$mergeRc)"
    exit $mergeRc
}

$bad = @($rows | Where-Object { $_.status -ne 'ran' -or $_.rc -notin @(0, 1) })
$red = @($rows | Where-Object { $_.rc -eq 1 })
Write-Output "run dir: $runDir (no merge)"
if ($bad.Count -gt 0) { exit 2 }
if ($red.Count -gt 0) { exit 1 }
exit 0
