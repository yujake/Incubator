#Requires -Version 7.0
<#
.SYNOPSIS
    B-2 全量 pytest 的一键收口：前置 → 指纹 → 分片 → 4 路并行 → 合并 → 收口报告 → 三态退出码。

.DESCRIPTION
    这一条命令回答一个问题：**当前这棵树上，全套 13111 条用例跑成没有**，且答案带两个前提——
    跑前跑后树没动（否则读数无效）、每路都真的跑成了（unknown 不是 pass）。

    退出码（判据本体在 `report.py` 的 `decide()`；本脚本只负责把 `verdict.json` 的 `exit` 传出去）：

        0 = 全绿（observed == expected == 13111、errors == 0、4 路都 ran、树没动）
        1 = 跑成了但有红（逐 nodeid 打在报告里）
        2 = 结论无效 / 没查成（树在动、条数对不上、有分片没跑成、报告渲染不出来）

    本脚本**不删除、不移动任何东西**（`-DryRun` 会自己扫一遍这两个文件里的删除/移动动词并报数）：
    前置发现仓库根 `agentflow/{out,library,work}` 里有人家的东西 ⇒ 打印现场并 **abort**，
    清理是别人的事，不是本路的事。

    脚本在 `agentflow/scripts/b2/`（代码，可入库）；运行产物只写 `agentflow/temp/b2/`
    （`agentflow/temp/` 在 `.gitignore:280`，所以产物不进指纹、也不会被判据当仓库产物）。
    分片清单与样本计划仍读 `agentflow/temp/shards/`（数据面，只读）。

    为什么 `run_shards.ps1` 要复制一份到产物目录：该脚本把 run dir 写死在**它自己**目录下的
    `runs/`，直接在 `scripts/b2/` 里起会把日志与 junitxml 落进仓库。复制到 `temp/b2/` 之后，
    脚本里 `$PSScriptRoot/../..` 仍解析成 `agentflow/`（scripts/b2 与 temp/b2 同深度），于是四路
    pytest 的 cwd 不变、隔离参数（`-p no:cacheprovider` / 每路独立 `--basetemp` /
    `-m "not network and not browser"`）逐字不变，只是产物落在 `temp/b2/runs/`。每次运行都
    重新复制并记 sha256（`pre.json.inputs`），跑后比对同一份 sha —— 跑器被别的路改了会以
    「输入在动」被抓住（退出码 2），不会悄悄串味。

.PARAMETER N
   并行份数，4、6、8（缺省）或 12。12 片配合 `make_shards.py` 的加权 LPT 分片
   （权重来自上一趟全量 junit，见 scripts/b2/build_shard_weights.py）；分片清单由
   `make_shards.py` 现场生成，`plan_sha256` 记进 `pre.json`。

.PARAMETER RunId
    `temp/b2/runs/<RunId>/` 的名字；缺省 `b2-<时间戳>`。

.PARAMETER TimeoutSec
    4 路 pytest 的墙钟上限（0 = 不限）。到点的分片被 kill 并记 `timeout` ⇒ 退出码 2（不是 pass）。

.PARAMETER ExpectedTests
    基线条数，缺省 13111。收集口径变了（真加了/删了用例）就用它显式改，别悄悄放过。

.PARAMETER FAll
    205 那一趟**单跑**的失败集合产物路径（pytest 日志 / junitxml / JSON / 目录都认）。
    给了它就做「F_all == F_shard」逐 nodeid 对拍，且**分叉升格为退出码 2**（结论无效）。

.PARAMETER Post2DelaySec
    跑后指纹取完之后再等几秒取 `post2`：用来区分「本趟跑的时候树在动」与「跑完之后别的路才开始动」。
    后者不影响本趟读数，只是被告知。

.PARAMETER DryRun
    只演练：前置 + 跑前指纹 + 现场 collect + 分片生成 + 四路命令拼装（`run_shards.ps1 -DryRun`）
    + 判据自测（`report.py --dry-run-check`），**不起 pytest、不建 run 目录、不跑全量**。
    把读数写进 `temp/b2/dryrun.json`，最后做一遍「删除/移动动词」扫码。

.PARAMETER StrictPreflight
    把「同机有别的 pytest 在跑」「8700/8740–8759/8788 被占用」从警告升格为 abort（退出码 2）。
    缺省只警告并记进 `pre.json` —— 4 路在飞是常态，而这条判据要能区分「本趟的红」与「别人的红」。

.PARAMETER SelfTest
    用上游已验证的 `temp/shards/plan-smoke.json`（54 条、横跨 4 个分片）走**完整条流水线**，
    约 1 分钟，用来证明真跑路径（driver → 合并 → 跑后指纹 → 报告 → 三态退出码）是通的。
    它不是全量读数：run id 前缀 `selftest-`、机器读数写 `SELFTEST.json`（不覆盖 `LAST.json`）、
    报告头会顶一条「这是 SELFTEST」的横幅，基线自动取该计划自己的条数。

.PARAMETER SelfTestPlan
    只在 `-SelfTest` 时生效：换一份样本计划（相对 `temp/shards/` 解析）。
    缺省 `plan-smoke.json`（全绿样本）；`plan-smoke-red.json` 是「真红」样本（4 条红），
    用来把退出码 **1** 也走一遍。真跑（不给 `-SelfTest`）时本参数被忽略。

.EXAMPLE
    pwsh -File agentflow/scripts/b2/b2.ps1

.EXAMPLE
    pwsh -File agentflow/scripts/b2/b2.ps1 -DryRun

.EXAMPLE
    pwsh -File agentflow/scripts/b2/b2.ps1 -SelfTest

.EXAMPLE
    pwsh -File agentflow/scripts/b2/b2.ps1 -FAll agentflow/temp/_fullsuite_205
#>
[CmdletBinding()]
param(
    # 分片数缺省 8（2026-11-23 实测：16 逻辑核 / 31.3 GB，每片 WS 0.4–1.1 GB；
    # 4 片时最慢一片 ~44 分钟，8 片约 4–8 GB、wall 约 20–24 分钟）。
    # 机器忙或内存紧就显式传小的（-N 4），别改这里去猜。
    [ValidateSet(4, 6, 8, 12)]
    [int]$N = 8,
    [string]$RunId = '',
    [int]$TimeoutSec = 0,
    [int]$ExpectedTests = 13111,
    [string]$FAll = '',
    [int]$Post2DelaySec = 5,
    [switch]$DryRun,
    [switch]$StrictPreflight,
    [switch]$SelfTest,
    [string]$SelfTestPlan = 'plan-smoke.json'
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
try { [Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false) } catch { }

# --------------------------------------------------------------------------------------
# 路径与常量
# --------------------------------------------------------------------------------------
$here = $PSScriptRoot                                   # scripts/b2：代码（可入库）
$agentflow = (Resolve-Path -LiteralPath (Join-Path $here '..\..')).Path
$shardsDir = Join-Path $agentflow 'temp\shards'         # 数据面：shards.json / 样本计划
$out = Join-Path $agentflow 'temp\b2'                   # 运行产物（gitignore）
New-Item -ItemType Directory -Force -Path $out | Out-Null
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
$when = { (Get-Date).ToString('o') }
$utf8 = [System.Text.UTF8Encoding]::new($false)

$python = (Get-Command python -ErrorAction Stop).Source
$pwshExe = (Get-Command pwsh -ErrorAction Stop).Source
$gitExe = (Get-Command git -ErrorAction Stop).Source

$planFile = Join-Path $out 'shards.json'
$selftestPlanSource = if ([System.IO.Path]::IsPathRooted($SelfTestPlan)) { $SelfTestPlan }
    else { Join-Path $shardsDir $SelfTestPlan }
$collectFile = Join-Path $out 'collect-b2.txt'
$candidateFile = Join-Path $out 'shards-candidate.json'
$preFile = Join-Path $out 'pre.json'
$postFile = Join-Path $out 'post.json'
$post2File = Join-Path $out 'post2.json'
$verdictFile = Join-Path $out 'verdict.json'
$lastFile = Join-Path $out 'LAST.json'

$script:Py = $python
$script:Utf8 = $utf8

# --------------------------------------------------------------------------------------
# 基础工具
# --------------------------------------------------------------------------------------
function Write-Step {
    param([string]$Text)
    Write-Host ''
    Write-Host "== $Text ==" -ForegroundColor Cyan
}

function Write-Say {
    param([string]$Text, [string]$Color = 'Gray')
    Write-Host "  $Text" -ForegroundColor $Color
}

function Save-Json {
    param([Parameter(Mandatory)]$Value, [Parameter(Mandatory)][string]$Path)
    $json = ($Value | ConvertTo-Json -Depth 12) + "`n"
    [System.IO.File]::WriteAllText($Path, $json, $script:Utf8)
}

function Get-FileSha256 {
    param([Parameter(Mandatory)][string]$Path)
    (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash.ToLowerInvariant()
}

# 起一个子进程，把 stdout/stderr **按原始字节**写进文件（不解码：pytest 日志可能是 GBK）。
# 两个流异步抽干 —— 顺序等待任一个都会在另一条管道写满时死锁。
function Invoke-Raw {
    param(
        [Parameter(Mandatory)][string]$FilePath,
        [string[]]$Arguments = @(),
        [Parameter(Mandatory)][string]$WorkDir,
        [Parameter(Mandatory)][string]$StdOutFile,
        [string]$StdErrFile = '',
        [hashtable]$Environment = @{},
        [int]$TimeoutMilliseconds = 0
    )
    $errPath = if ($StdErrFile) { $StdErrFile } else { "$StdOutFile.err" }
    $parent = Split-Path -Parent $StdOutFile
    if ($parent -and -not (Test-Path -LiteralPath $parent)) {
        New-Item -ItemType Directory -Force -Path $parent | Out-Null
    }
    $psi = [System.Diagnostics.ProcessStartInfo]::new()
    $psi.FileName = $FilePath
    $psi.WorkingDirectory = $WorkDir
    $psi.UseShellExecute = $false
    $psi.CreateNoWindow = $true
    $psi.RedirectStandardOutput = $true
    $psi.RedirectStandardError = $true
    foreach ($a in $Arguments) { $psi.ArgumentList.Add([string]$a) }
    foreach ($key in $Environment.Keys) { $psi.Environment[[string]$key] = [string]$Environment[$key] }

    $outFs = [System.IO.File]::Create($StdOutFile)
    $errFs = [System.IO.File]::Create($errPath)
    $proc = [System.Diagnostics.Process]::new()
    $proc.StartInfo = $psi
    $watch = [System.Diagnostics.Stopwatch]::StartNew()
    $killed = $false
    try {
        [void]$proc.Start()
        $t1 = $proc.StandardOutput.BaseStream.CopyToAsync($outFs)
        $t2 = $proc.StandardError.BaseStream.CopyToAsync($errFs)
        if ($TimeoutMilliseconds -gt 0) {
            if (-not $proc.WaitForExit($TimeoutMilliseconds)) {
                try { $proc.Kill($true) } catch { }
                $proc.WaitForExit()
                $killed = $true
            }
        }
        else {
            $proc.WaitForExit()
        }
        [void]$t1.GetAwaiter().GetResult()
        [void]$t2.GetAwaiter().GetResult()
        $rc = if ($killed) { -1 } else { [int]$proc.ExitCode }
    }
    finally {
        $watch.Stop()
        $outFs.Dispose()
        $errFs.Dispose()
        $proc.Dispose()
    }
    [pscustomobject]@{
        rc      = $rc
        seconds = [Math]::Round($watch.Elapsed.TotalSeconds, 3)
        stdout  = $StdOutFile
        stderr  = $errPath
        killed  = $killed
    }
}

function Invoke-GitRaw {
    param([string[]]$GitArgs, [Parameter(Mandatory)][string]$OutFile)
    $gitArgList = @('--no-pager', '-C', $repo) + $GitArgs
    $r = Invoke-Raw -FilePath $gitExe -Arguments $gitArgList -WorkDir $repo -StdOutFile $OutFile
    if ($r.rc -ne 0) { throw "git $($GitArgs -join ' ') 退出码 $($r.rc)（见 $OutFile）" }
    $r
}

function Read-TextFile {
    param([Parameter(Mandatory)][string]$Path)
    if (-not (Test-Path -LiteralPath $Path)) { return '' }
    $raw = [System.IO.File]::ReadAllBytes($Path)
    foreach ($enc in @($script:Utf8, [System.Text.Encoding]::GetEncoding(936), [System.Text.Encoding]::Unicode)) {
        try { return $enc.GetString($raw) } catch { continue }
    }
    return [System.Text.Encoding]::UTF8.GetString($raw)
}

function Get-Json {
    param([Parameter(Mandatory)][string]$Path)
    if (-not (Test-Path -LiteralPath $Path)) { return $null }
    Get-Content -LiteralPath $Path -Raw -Encoding utf8 | ConvertFrom-Json
}

# 按 n 选分片组（唯一规则在 plan_group.py；run_shards.ps1:81 / merge_shards.py:31 /
# report.py:900 三家也都是按 n 选）。组名（primary / reference）只是标签，不是键。
# 2026-12-09 13:04 那一趟 N=8：改前这里按名字取 reference（n=6），而跑器按 n 取
# primary（n=8）⇒ pre.json 记的是 n=6 的计划、merged.json 记的是 n=8 的；两边条数都是
# 15073，所以"记的不是同一份计划"在条数上看不出来。
function Select-PlanGroup {
    param(
        [Parameter(Mandatory)][string]$PlanPath,
        [Parameter(Mandatory)][int]$Shards,
        [string]$Tag = 'plan'
    )
    $log = Join-Path $out "plan-group-$Tag.json"
    $run = Invoke-Raw -FilePath $python `
        -Arguments @('-B', (Join-Path $here 'plan_group.py'), '--plan', $PlanPath, '--n', "$Shards") `
        -WorkDir $agentflow -StdOutFile $log -Environment @{ PYTHONIOENCODING = 'utf-8' }
    [pscustomobject]@{ rc = $run.rc; doc = (Get-Json -Path $log); log = $log }
}

# --------------------------------------------------------------------------------------
# 前置检查
# --------------------------------------------------------------------------------------
function Get-ThreeCells {
    $specs = @(
        @{ key = 'out'; path = (Join-Path $agentflow 'out') },
        @{ key = 'library'; path = (Join-Path $agentflow 'library') },
        @{ key = 'work'; path = (Join-Path $agentflow 'work') }
    )
    $rows = @()
    foreach ($spec in $specs) {
        $exists = Test-Path -LiteralPath $spec.path
        $items = @()
        if ($exists) {
            $items = @(Get-ChildItem -LiteralPath $spec.path -Force -ErrorAction SilentlyContinue |
                    Select-Object -First 20 |
                    ForEach-Object {
                        $len = if ($_.PSIsContainer) { 'dir' } else { $_.Length }
                        "{0}  bytes={1}  {2}" -f $_.Name, $len, $_.LastWriteTime.ToString('o')
                    })
        }
        $rows += [pscustomobject]@{
            key     = $spec.key
            path    = $spec.path
            relpath = "agentflow/$($spec.key)"
            exists  = $exists
            items   = $items
        }
    }
    , $rows
}

function Get-ForeignPytest {
    try {
        $procs = Get-CimInstance Win32_Process -ErrorAction Stop |
            Where-Object { $_.Name -like 'python*' -or $_.Name -eq 'pwsh.exe' -or $_.Name -eq 'powershell.exe' }
        $rows = @()
        foreach ($proc in $procs) {
            if ([int]$proc.ProcessId -eq $PID) { continue }
            $cmd = [string]$proc.CommandLine
            if ([string]::IsNullOrWhiteSpace($cmd)) { continue }
            if ($cmd -notmatch 'pytest|run_shards') { continue }
            if ($cmd -match 'temp[\\/]b2') { continue }   # 本路自己的子进程
            $rows += [pscustomobject]@{
                pid  = [int]$proc.ProcessId
                name = [string]$proc.Name
                cmd  = $cmd.Substring(0, [Math]::Min(200, $cmd.Length))
            }
        }
        return @{ ok = $true; rows = @($rows) }
    }
    catch {
        return @{ ok = $false; rows = @(); error = $_.Exception.Message }
    }
}

function Get-BusyPorts {
    # 固定端口清单（见 temp/shards/REPORT.md §5 风险 #3）：8700、8740–8759、8788。
    $wanted = @(8700) + @(8740..8759) + @(8788)
    try {
        $listeners = [System.Net.NetworkInformation.IPGlobalProperties]::GetIPGlobalProperties().GetActiveTcpListeners()
        $rows = @()
        foreach ($endpoint in $listeners) {
            if ($wanted -contains [int]$endpoint.Port) {
                $rows += [pscustomobject]@{ port = [int]$endpoint.Port; address = [string]$endpoint.Address }
            }
        }
        return @{ ok = $true; rows = @($rows | Sort-Object port -Unique) }
    }
    catch {
        return @{ ok = $false; rows = @(); error = $_.Exception.Message }
    }
}

# --------------------------------------------------------------------------------------
# 工作树指纹
# --------------------------------------------------------------------------------------
function Get-TreeFingerprint {
    param([Parameter(Mandatory)][string]$Stage)

    $statusFile = Join-Path $out "$Stage-status.txt"
    $diffFile = Join-Path $out "$Stage-diff.txt"
    $cachedFile = Join-Path $out "$Stage-diff-cached.txt"
    $untrackedFile = Join-Path $out "$Stage-untracked.txt"
    $headFile = Join-Path $out "$Stage-head.txt"

    $null = Invoke-GitRaw -GitArgs @('rev-parse', 'HEAD') -OutFile $headFile
    $null = Invoke-GitRaw -GitArgs @('status', '--porcelain', '-uall') -OutFile $statusFile
    $null = Invoke-GitRaw -GitArgs @('diff', '--no-color', '--no-ext-diff') -OutFile $diffFile
    $null = Invoke-GitRaw -GitArgs @('diff', '--cached', '--no-color', '--no-ext-diff') -OutFile $cachedFile
    $null = Invoke-GitRaw -GitArgs @('ls-files', '--others', '--exclude-standard') -OutFile $untrackedFile

    $head = (Read-TextFile -Path $headFile).Trim()
    $statusText = Read-TextFile -Path $statusFile
    $statusLines = @($statusText -split "`n" | Where-Object { $_.Trim() }).Count
    $untrackedText = Read-TextFile -Path $untrackedFile
    $untrackedLines = @($untrackedText -split "`n" | Where-Object { $_.Trim() })

    # 本路依赖的输入：跑器四件（scripts/b2）+ 计划与 b2 脚本。它们变了 ⇒ 「输入在动」。
    $inputPaths = [ordered]@{
        code_make_shards       = (Join-Path $here 'make_shards.py')
        code_run_shards        = (Join-Path $here 'run_shards.ps1')
        code_merge_shards      = (Join-Path $here 'merge_shards.py')
        code_shardlib          = (Join-Path $here 'shardlib.py')
        data_shards_json       = (Join-Path $shardsDir 'shards.json')
        local_run_shards       = (Join-Path $out 'run_shards.ps1')
        local_shards_json      = $planFile
        local_report_py        = (Join-Path $here 'report.py')
        local_b2_ps1           = $PSCommandPath
    }
    $inputs = [ordered]@{}
    foreach ($key in $inputPaths.Keys) {
        $path = $inputPaths[$key]
        $inputs[$key] = if (Test-Path -LiteralPath $path) { Get-FileSha256 -Path $path } else { 'MISSING' }
    }

    [pscustomobject]@{
        stage          = $Stage
        when           = (& $when)
        head           = $head
        status_sha256  = (Get-FileSha256 -Path $statusFile)
        diff_sha256    = (Get-FileSha256 -Path $diffFile)
        status_lines   = [int]$statusLines
        diff_bytes     = [int](Get-Item -LiteralPath $diffFile).Length
        cached_sha256  = (Get-FileSha256 -Path $cachedFile)
        untracked      = [pscustomobject]@{
            count       = [int]$untrackedLines.Count
            list_sha256 = (Get-FileSha256 -Path $untrackedFile)
        }
        inputs         = $inputs
        files          = [pscustomobject]@{
            status    = $statusFile
            diff      = $diffFile
            cached    = $cachedFile
            untracked = $untrackedFile
        }
    }
}

function Compare-Trio {
    param($A, $B)
    if ($null -eq $A -or $null -eq $B) { return $false }
    return ($A.head -eq $B.head) -and ($A.status_sha256 -eq $B.status_sha256) -and ($A.diff_sha256 -eq $B.diff_sha256)
}

# 把 `<stage>-status.txt` 的进出逐行点名（「谁在动」）。
function Get-StatusDelta {
    param([string]$Before, [string]$After)
    $a = @((Read-TextFile -Path $Before) -split "`n" | Where-Object { $_.Trim() })
    $b = @((Read-TextFile -Path $After) -split "`n" | Where-Object { $_.Trim() })
    [pscustomobject]@{
        added   = @($b | Where-Object { $a -notcontains $_ })
        removed = @($a | Where-Object { $b -notcontains $_ })
    }
}

# --------------------------------------------------------------------------------------
# 「删除/移动」动词扫码：证明本脚本不会误清理别人的目录
# --------------------------------------------------------------------------------------
function Get-DestructiveHits {
    param([string[]]$Paths)
    $pattern = 'Remove-' + 'Item|Move-' + 'Item|Rename-' + 'Item|Clear-' + 'Content' +
        '|\[System\.IO\.(Directory|File)\]::(Delete|Move)|\.Delete\(|rm' + 'dir'   # scan-allow
    $hits = @()
    foreach ($path in $Paths) {
        if (-not (Test-Path -LiteralPath $path)) { continue }
        $no = 0
        foreach ($line in (Get-Content -LiteralPath $path -Encoding utf8)) {
            $no++
            if ($line -match 'scan-allow') { continue }
            if ($line -match $pattern) {
                $hits += ("{0}:L{1}  {2}" -f (Split-Path -Leaf $path), $no, $line.Trim())
            }
        }
    }
    , $hits
}

# --------------------------------------------------------------------------------------
# 0. 前置
# --------------------------------------------------------------------------------------
Write-Host ''
Write-Host 'B-2 EXEC —— 全量 pytest 一键收口' -ForegroundColor White
Write-Host ("  仓库: {0}" -f (Split-Path -Parent $agentflow))
Write-Host ("  产品: {0}" -f $agentflow)
Write-Host ("  本路: {0}" -f $out)
Write-Host ("  模式: {0}" -f $(if ($DryRun) { 'DryRun（不跑全量）' }
        elseif ($SelfTest) { "SelfTest（54 条样本走完整流水线；N=$N）" }
        else { "真跑 N=$N" }))

Write-Step '0/7 前置：根三格 / 别人的 pytest / 固定端口'

try {
    $repo = (& $gitExe -C $agentflow rev-parse --show-toplevel 2>$null | Out-String).Trim()
}
catch {
    $repo = ''
}
if (-not $repo -or -not (Test-Path -LiteralPath $repo)) {
    Write-Host '  [abort] 取不到 git 根（不在仓库里？）—— 没查成，退出 2' -ForegroundColor Red
    exit 2
}
Write-Say "git 根: $repo"
Write-Say ("HEAD : {0}" -f ((& $gitExe -C $repo rev-parse HEAD | Out-String).Trim()))

# -FAll 可能是相对仓库根的路径（如 agentflow/temp/xxx）；子进程的 cwd 是 agentflow，先转绝对。
if ($FAll -and -not [System.IO.Path]::IsPathRooted($FAll)) {
    $FAll = Join-Path $repo $FAll
}

$cells = Get-ThreeCells
$dirtyCells = @($cells | Where-Object { $_.exists })
if ($dirtyCells.Count -gt 0) {
    Write-Host ''
    Write-Host '  [ABORT] 仓库根出现了不该有的运行期目录 —— B-2 不能在这棵树上开跑。' -ForegroundColor Red
    Write-Host '          本脚本**不清理**它们（那是产生它们的那一路的事）：下面是现场。' -ForegroundColor Yellow
    foreach ($cell in $dirtyCells) {
        Write-Host ("          {0}  (存在，前 20 项):" -f $cell.path) -ForegroundColor Yellow
        if ($cell.items.Count -eq 0) { Write-Host '            (空目录)' -ForegroundColor DarkYellow }
        foreach ($item in $cell.items) { Write-Host ("            {0}" -f $item) -ForegroundColor DarkYellow }
    }
    $abort = [pscustomobject]@{
        stage    = 'preflight-abort'
        when     = (& $when)
        reason   = 'agentflow/{out,library,work} 存在'
        head     = (& $gitExe -C $repo rev-parse HEAD | Out-String).Trim()
        cells    = $cells
        cleaned  = $false
        dry_run  = [bool]$DryRun
    }
    Save-Json -Value $abort -Path (Join-Path $out 'preflight-abort.json')
    Write-Host ''
    Write-Host 'B2_EXIT=2' -ForegroundColor Red
    exit 2
}
foreach ($cell in $cells) { Write-Say ("{0,-8} 不存在 ✅" -f $cell.relpath) }

$foreign = Get-ForeignPytest
if (-not $foreign.ok) {
    Write-Say "其它 pytest 探测: unknown（$($foreign.error)）" 'Yellow'
}
elseif ($foreign.rows.Count -gt 0) {
    Write-Say ("同机有 {0} 个 pytest/run_shards 进程在跑（警告；4 路在飞是常态）:" -f $foreign.rows.Count) 'Yellow'
    foreach ($row in $foreign.rows) { Write-Say ("  pid={0} {1}  {2}" -f $row.pid, $row.name, $row.cmd) 'DarkYellow' }
}
else { Write-Say '同机没有其它 pytest 在跑 ✅' }

$busy = Get-BusyPorts
if (-not $busy.ok) {
    Write-Say "固定端口探测: unknown（$($busy.error)）" 'Yellow'
}
elseif ($busy.rows.Count -gt 0) {
    Write-Say ("固定端口被占用: {0}（警告；撞了会让两条端口用例假红）" -f (($busy.rows | ForEach-Object { $_.port }) -join ',')) 'Yellow'
}
else { Write-Say '固定端口 8700/8740-8759/8788 全空 ✅' }

if ($StrictPreflight -and (($foreign.ok -and $foreign.rows.Count -gt 0) -or ($busy.ok -and $busy.rows.Count -gt 0))) {
    Write-Host '  [abort] -StrictPreflight：同机有 pytest 或端口被占 —— 退出 2（没查成）' -ForegroundColor Red
    Write-Host 'B2_EXIT=2' -ForegroundColor Red
    exit 2
}

# --------------------------------------------------------------------------------------
# 1. 复制跑器（scripts/b2 → temp/b2）+ 收集阶段前的指纹
# --------------------------------------------------------------------------------------
Write-Step '1/7 跑器复制（scripts/b2 → temp/b2，逐字节）+ 收集前指纹'

$upstreamRunShards = Join-Path $here 'run_shards.ps1'
$localRunShards = Join-Path $out 'run_shards.ps1'
$required = @('make_shards.py', 'run_shards.ps1', 'merge_shards.py', 'shardlib.py')
$missing = @($required | Where-Object { -not (Test-Path -LiteralPath (Join-Path $here $_)) })
if ($missing.Count -gt 0) {
    Write-Host ("  [abort] 跑器组件缺失：{0}（{1}）—— 退出 2" -f ($missing -join ', '), $here) -ForegroundColor Red
    Write-Host 'B2_EXIT=2' -ForegroundColor Red
    exit 2
}
Copy-Item -LiteralPath $upstreamRunShards -Destination $localRunShards -Force
$upSha = Get-FileSha256 -Path $upstreamRunShards
$localSha = Get-FileSha256 -Path $localRunShards
if ($upSha -ne $localSha) {
    Write-Host '  [abort] 跑器复制后 sha256 不等 —— 磁盘在闹鬼，退出 2' -ForegroundColor Red
    Write-Host 'B2_EXIT=2' -ForegroundColor Red
    exit 2
}
Write-Say ("run_shards.ps1 sha256 {0}…（与 scripts/b2 源相同 ✅）" -f $upSha.Substring(0, 16))

$fpCollect = Get-TreeFingerprint -Stage 'pre-collect'
Write-Say ("收集前：HEAD {0}  status {1} 行 / {2}  diff sha {3}…" -f `
        $fpCollect.head.Substring(0, 12), $fpCollect.status_lines, $fpCollect.diff_bytes, $fpCollect.diff_sha256.Substring(0, 12))

# --------------------------------------------------------------------------------------
# 2. 现场收集 + 分片生成（与 shards.json 的 plan_sha256 对不上就重新生成）
# --------------------------------------------------------------------------------------
Write-Step '2/7 现场收集（collect-only）+ 分片清单核对'

$makeShards = Join-Path $here 'make_shards.py'
$collect = [pscustomobject]@{ rc = 0; seconds = 0.0 }
$collectText = ''
$collectedCount = 0
$collectSummary = ''
$planDeltas = @()
$candFiles = 0
# 分片清单里有几组由 make_shards.py 的 --shards（主组）/ --extra-shards（副组）决定；
# 必须按 -N 选同一组，否则 pre.json 记的是 A 组的 plan_sha256、而跑器跑的是 B 组
# （条数总和一样，但分片构成不是同一份）。选组只认一条规则：按 n 选。
$planGroup = ''
$planGroups = [ordered]@{}

if ($SelfTest) {
    # ---- SELFTEST：不现场 collect。分片清单 = 上游已验证的 plan-smoke.json（54 条 / 4 片） ----
    if (-not (Test-Path -LiteralPath $selftestPlanSource)) {
        Write-Host ("  [abort] 找不到 selftest 计划：{0} —— 退出 2" -f $selftestPlanSource) -ForegroundColor Red
        Write-Host 'B2_EXIT=2' -ForegroundColor Red
        exit 2
    }
    $planFile = Join-Path $out 'shards-selftest.json'
    Copy-Item -LiteralPath $selftestPlanSource -Destination $planFile -Force
    $candidate = Get-Json -Path $planFile
    $candPrimary = $candidate.primary
    if ($null -eq $candPrimary -or [int]$candPrimary.n -ne $N) {
        Write-Host ("  [abort] selftest 样本只有 N=4 的分组，-N {0} 用不了 —— 退出 2" -f $N) -ForegroundColor Red
        Write-Host 'B2_EXIT=2' -ForegroundColor Red
        exit 2
    }
    $planGroup = 'primary'
    $selPick = Select-PlanGroup -PlanPath $planFile -Shards $N -Tag 'selftest'
    $planGroups = if ($null -ne $selPick.doc) { $selPick.doc.groups } else { [ordered]@{} }
    $candSha = [string]$candPrimary.plan_sha256
    $candNodeSha = 'selftest(no-collect)'
    $candExpected = [int](($candPrimary.shards | Measure-Object -Property test_count -Sum).Sum)
    $candFiles = [int](($candPrimary.shards | Measure-Object -Property file_count -Sum).Sum)
    $planSource = 'selftest'
    $ExpectedTests = $candExpected    # selftest 的基线就是这份样本自己的条数（54），不是 13111
    Write-Say ("SELFTEST：计划 = {0}  条数 {1}  文件 {2}  sha {3}…" -f `
            (Split-Path -Leaf $selftestPlanSource), $candExpected, $candFiles, $candSha.Substring(0, 16)) 'Yellow'
    Write-Say '    不现场 collect（清单钉死）；跑完只证明流水线通，不是全量读数，不给 B-2 判卷。' 'Yellow'
}
else {
    $collect = Invoke-Raw -FilePath $python `
        -Arguments @('-B', '-m', 'pytest', '--collect-only', '-q', '-p', 'no:cacheprovider') `
        -WorkDir $agentflow -StdOutFile $collectFile -StdErrFile (Join-Path $out 'collect-b2.err') `
        -Environment @{ PYTHONIOENCODING = 'utf-8' }
    if ($collect.rc -ne 0) {
        Write-Host ("  [abort] collect-only 退出码 {0}（stderr 见 collect-b2.err）—— 退出 2" -f $collect.rc) -ForegroundColor Red
        Write-Host 'B2_EXIT=2' -ForegroundColor Red
        exit 2
    }
    $collectText = Read-TextFile -Path $collectFile
    $collectedCount = @($collectText -split "`n" | Where-Object { $_ -match '::' -and -not $_.StartsWith(' ') }).Count
    $collectSummary = @($collectText -split "`n" | Where-Object { $_ -match 'tests collected' }) | Select-Object -Last 1
    Write-Say ("collect-only rc=0  {0:N1}s  nodeid={1}  «{2}»" -f $collect.seconds, $collectedCount, ([string]$collectSummary).Trim())

    $make = Invoke-Raw -FilePath $python -Arguments @('-B', $makeShards, '--collect', $collectFile, '--out', $candidateFile, '--shards', "$N") `
        -WorkDir $agentflow -StdOutFile (Join-Path $out 'make_shards.log') -Environment @{ PYTHONIOENCODING = 'utf-8' }
    if ($make.rc -ne 0) {
        Write-Host ("  [abort] make_shards.py 退出码 {0} —— 退出 2" -f $make.rc) -ForegroundColor Red
        Write-Host 'B2_EXIT=2' -ForegroundColor Red
        exit 2
    }

    $candidate = Get-Json -Path $candidateFile
    $candPick = Select-PlanGroup -PlanPath $candidateFile -Shards $N -Tag 'candidate'
    if ($candPick.rc -ne 0 -or $null -eq $candPick.doc -or -not $candPick.doc.group) {
        Write-Host ("  [abort] 现场生成的分片清单里没有 N={0} 的分组（{1}）—— 退出 2" -f $N, $candPick.log) -ForegroundColor Red
        Write-Host 'B2_EXIT=2' -ForegroundColor Red
        exit 2
    }
    $planGroup = [string]$candPick.doc.group
    $planGroups = $candPick.doc.groups
    $candPrimary = $candidate.$planGroup
    $candSha = [string]$candPick.doc.plan_sha256
    $candNodeSha = [string]$candidate.collect.nodeids_sha256
    $candExpected = [int](($candPrimary.shards | Measure-Object -Property test_count -Sum).Sum)
    $candFiles = [int](($candPrimary.shards | Measure-Object -Property file_count -Sum).Sum)

    $oldPlan = Get-Json -Path $planFile
    $planSource = 'initialized'
    if ($null -ne $oldPlan) {
        $oldPick = Select-PlanGroup -PlanPath $planFile -Shards $N -Tag 'current'
        $oldGroup = $null
        if ($oldPick.rc -eq 0 -and $null -ne $oldPick.doc -and $oldPick.doc.group) {
            $oldGroup = $oldPlan.($oldPick.doc.group)
        }
        $oldSha = if ($null -ne $oldGroup) { [string]$oldGroup.plan_sha256 } else { '' }
        $oldNodeSha = [string]$oldPlan.collect.nodeids_sha256
        if (($oldSha -eq $candSha) -and ($oldNodeSha -eq $candNodeSha)) {
            $planSource = 'reused'
        }
        else {
            $planSource = 'regenerated'
            $oldExpected = if ($null -ne $oldGroup) {
                [int](($oldGroup.shards | Measure-Object -Property test_count -Sum).Sum)
            }
            else { 0 }
            $planDeltas += ("条数 {0} → {1}；文件 {2} → {3}" -f $oldExpected, $candExpected,
                $(if ($null -ne $oldGroup) { [int](($oldGroup.shards | Measure-Object -Property file_count -Sum).Sum) } else { 0 }),
                $candFiles)
            # 旧计划里可能没有这一档 N 的分组（例如上一趟跑 8、这一趟跑 4）：那就只报
            # 总数差，不逐分片比（$oldGroup 为 $null 时碰它的 .shards 会当场抛）。
            if ($null -ne $oldGroup) {
                for ($i = 0; $i -lt [int]$candPrimary.n; $i++) {
                    $oldShard = @($oldGroup.shards | Where-Object { [int]$_.index -eq $i })
                    $newShard = @($candPrimary.shards | Where-Object { [int]$_.index -eq $i })
                    if ($oldShard.Count -eq 1 -and $newShard.Count -eq 1) {
                        $planDeltas += ("shard {0}: {1} → {2} 条" -f $i, [int]$oldShard[0].test_count, [int]$newShard[0].test_count)
                    }
                }
                $oldFiles = @($oldGroup.shards | ForEach-Object { $_.files } | ForEach-Object { $_ })
                $newFiles = @($candPrimary.shards | ForEach-Object { $_.files } | ForEach-Object { $_ })
                $added = @($newFiles | Where-Object { $oldFiles -notcontains $_ })
                $gone = @($oldFiles | Where-Object { $newFiles -notcontains $_ })
                foreach ($file in $added) { $planDeltas += "  + $file" }
                foreach ($file in $gone) { $planDeltas += "  - $file" }
            }
            else {
                $planDeltas += "（上一份计划里没有 n=$N 的分组 —— 逐分片对比跳过）"
            }
        }
    }
    if ($planSource -ne 'reused') {
        Copy-Item -LiteralPath $candidateFile -Destination $planFile -Force
    }
}

Write-Say ("计划: {0}  plan_sha256 {1}…  条数 {2}  文件 {3}  来源={4}" -f `
        (Split-Path -Leaf $planFile), $candSha.Substring(0, 16), $candExpected, $candFiles, $planSource)
if ($planDeltas.Count -gt 0) {
    Write-Say '与上一份计划相比（重新生成的原因就在这里面）:' 'Yellow'
    foreach ($line in $planDeltas) { Write-Say "  $line" 'DarkYellow' }
}
if ($candExpected -ne $ExpectedTests) {
    Write-Say ("[WARN] 计划条数 {0} != 基线 {1} —— 这一趟的读数不能贴「{1} 条」这个标签（判据会给退出码 2）" -f $candExpected, $ExpectedTests) 'Yellow'
}
if ($planSource -eq 'initialized') {
    $upPlanPath = Join-Path $shardsDir 'shards.json'
    $upPlan = Get-Json -Path $upPlanPath
    $upGroup = $null
    if ($null -ne $upPlan) {
        $upPick = Select-PlanGroup -PlanPath $upPlanPath -Shards $N -Tag 'upstream'
        if ($upPick.rc -eq 0 -and $null -ne $upPick.doc -and $upPick.doc.group) {
            $upGroup = $upPlan.($upPick.doc.group)
        }
    }
    if ($null -ne $upGroup -and [string]$upGroup.plan_sha256 -eq $candSha) {
        Write-Say '与上游 SUITE-SHARD-PREP 的 plan_sha256 逐字节相同 ✅（同一份分片，不是重切的）'
    }
}

# --------------------------------------------------------------------------------------
# 3. 跑前指纹（真正「起 pytest 之前」这一拍）
# --------------------------------------------------------------------------------------
Write-Step '3/7 跑前指纹'

$fpPre = Get-TreeFingerprint -Stage 'pre'
$prepMoved = -not (Compare-Trio -A $fpCollect -B $fpPre)
Write-Say ("HEAD {0}" -f $fpPre.head)
Write-Say ("status_sha256 {0}…（{1} 行）" -f $fpPre.status_sha256.Substring(0, 16), $fpPre.status_lines)
Write-Say ("diff_sha256   {0}…（{1} 字节）" -f $fpPre.diff_sha256.Substring(0, 16), $fpPre.diff_bytes)
if ($prepMoved) {
    Write-Say '披露：收集那 20 来秒里树动过（pre_collect != pre）—— 软信号，不判无效；' 'Yellow'
    Write-Say '      若收集窗口里 tests/ 长出新用例，观测条数会超出计划，consistency 会拦成 2。' 'Yellow'
}
else {
    Write-Say '收集窗口内树没动 ✅'
}

$perShard = @($candPrimary.shards | ForEach-Object {
        [pscustomobject]@{ index = [int]$_.index; files = [int]$_.file_count; tests = [int]$_.test_count }
    })

$preDoc = [pscustomobject]@{
    stage              = 'pre'
    when               = (& $when)
    dry_run            = [bool]$DryRun
    head               = $fpPre.head
    status_sha256      = $fpPre.status_sha256
    diff_sha256        = $fpPre.diff_sha256
    status_lines       = $fpPre.status_lines
    diff_bytes         = $fpPre.diff_bytes
    cached_sha256      = $fpPre.cached_sha256
    untracked          = $fpPre.untracked
    inputs             = $fpPre.inputs
    pre_collect        = [pscustomobject]@{
        when          = $fpCollect.when
        head          = $fpCollect.head
        status_sha256 = $fpCollect.status_sha256
        diff_sha256   = $fpCollect.diff_sha256
        status_lines  = $fpCollect.status_lines
    }
    collect_moved_tree = [bool]$prepMoved
    selftest           = [bool]$SelfTest
    plan               = [pscustomobject]@{
        path            = $planFile
        source          = $planSource
        # 记的组必须就是跑的组：group 是组名（标签），n 是这一趟真正跑的份数；
        # groups 把清单里每个组的 n 与 sha 都列出来，于是"记的是哪一份"可复算。
        group           = [string]$planGroup
        n               = [int]$N
        groups          = $planGroups
        plan_sha256     = $candSha
        nodeids_sha256  = $candNodeSha
        expected_tests  = $candExpected
        files           = $candFiles
        baseline        = [int]$ExpectedTests
        per_shard       = $perShard
        deltas          = $planDeltas
    }
    preflight          = [pscustomobject]@{
        three_cells   = $cells
        foreign       = $foreign
        busy_ports    = $busy
        strict        = [bool]$StrictPreflight
    }
    commands           = [pscustomobject]@{
        collect    = "python -B -m pytest --collect-only -q -p no:cacheprovider   (cwd=$agentflow)"
        make_shards = "python -B $makeShards --collect $collectFile --out $candidateFile"
        run_shards = "pwsh -File $localRunShards -N $N -Plan $planFile -RunId <id> -TimeoutSec $TimeoutSec -NoMerge"
        merge      = "python -B $(Join-Path $here 'merge_shards.py') --run-dir <run> --plan $planFile --n $N"
        report     = "python -B $(Join-Path $here 'report.py') --merged <run>/merged.json --pre $preFile --post $postFile --plan $planFile"
    }
}
Save-Json -Value $preDoc -Path $preFile
Write-Say "pre.json → $preFile"

# --------------------------------------------------------------------------------------
# 4. DryRun：只拼命令，不起进程
# --------------------------------------------------------------------------------------
if ($DryRun) {
    Write-Step '4/7 DryRun：跑器参数拼装（run_shards.ps1 -DryRun）'

    $driverDry = Invoke-Raw -FilePath $pwshExe `
        -Arguments @('-NoProfile', '-File', $localRunShards, '-N', "$N", '-Plan', $planFile, '-DryRun') `
        -WorkDir $agentflow -StdOutFile (Join-Path $out 'dryrun-shards.log') `
        -StdErrFile (Join-Path $out 'dryrun-shards.err')
    $dryText = Read-TextFile -Path (Join-Path $out 'dryrun-shards.log')
    foreach ($line in ($dryText -split "`n")) { if ($line.Trim()) { Write-Say $line.Trim() } }
    if ($driverDry.rc -ne 0) {
        Write-Host ("  [abort] run_shards -DryRun 退出码 {0}" -f $driverDry.rc) -ForegroundColor Red
        Write-Host 'B2_EXIT=2' -ForegroundColor Red
        exit 2
    }

    # 计划自洽 + 空分片拦截（空分片会让 pytest 退回 testpaths，把整个套件再跑一遍）
    $planProblems = @()
    foreach ($shard in $candPrimary.shards) {
        $files = @($shard.files)
        if ($files.Count -eq 0) { $planProblems += "shard $($shard.index) 文件清单为空 —— 跑器会拒绝起进程" }
        if ([int]$shard.test_count -le 0) { $planProblems += "shard $($shard.index) test_count=$($shard.test_count)" }
    }
    $sumTests = [int](($candPrimary.shards | Measure-Object -Property test_count -Sum).Sum)
    if ($sumTests -ne $candExpected) { $planProblems += "分片条数之和 $sumTests != 计划 $candExpected" }
    if ($candExpected -ne $ExpectedTests) { $planProblems += "计划 $candExpected 条 != 基线 $ExpectedTests —— 真跑会以退出码 2 收场" }

    Write-Step '5/7 DryRun：判据自测（report.py --dry-run-check）'
    $checkFile = Join-Path $out 'dryrun-report-check.json'
    $check = Invoke-Raw -FilePath $python -Arguments @('-B', (Join-Path $here 'report.py'), '--dry-run-check') `
        -WorkDir $agentflow -StdOutFile $checkFile -Environment @{ PYTHONIOENCODING = 'utf-8' }
    $checkDoc = Get-Json -Path $checkFile
    $checkOk = ($check.rc -eq 0) -and ($null -ne $checkDoc) -and [bool]$checkDoc.all_ok
    if ($null -ne $checkDoc) {
        foreach ($case in $checkDoc.cases) {
            Write-Say ("{0,-12} want={1} got={2} {3}" -f $case.case, $case.want, $case.got, $(if ($case.ok) { '✅' } else { '❌' }))
        }
        foreach ($case in $checkDoc.equivalence_cases) {
            Write-Say ("F_all 对拍 {0,-16} want={1} got={2} {3}" -f $case.case, $case.want, $case.got, $(if ($case.ok) { '✅' } else { '❌' }))
        }
    }
    Write-Say ("判据自测: {0}" -f $(if ($checkOk) { 'all_ok ✅' } else { 'NOT ok ❌' })) $(if ($checkOk) { 'Gray' } else { 'Red' })

    Write-Step '6/7 DryRun：删除/移动动词扫码（证明不会误清理）'
    $hits = Get-DestructiveHits -Paths @($PSCommandPath, (Join-Path $here 'report.py'))
    if ($hits.Count -eq 0) {
        Write-Say 'b2.ps1 / report.py 里没有任何删除/移动动作 ✅（0 处）'
    }
    else {
        Write-Say ("发现 {0} 处删除/移动动作（需要人看一眼）:" -f $hits.Count) 'Red'
        foreach ($hit in $hits) { Write-Say "  $hit" 'Red' }
    }

    Write-Step '7/7 DryRun 读数'
    $runDirPlanned = Join-Path $out "runs\<id>（DryRun 未创建）"
    Write-Say "将写的 run 目录: $runDirPlanned"
    Write-Say "将起的四路参数（逐字，来自 run_shards.ps1 -DryRun）："
    $dryLines = @($dryText -split "`n" | Where-Object { $_ -match '^\[dry-run\]|^\s+python' } | ForEach-Object { $_.Trim() })
    foreach ($line in $dryLines) { Write-Say $line.Trim() }

    $mechanicsOk = ($planProblems.Count -eq 0) -and $checkOk -and ($hits.Count -eq 0)
    $treeMovingNow = [bool]$prepMoved
    $dryDoc = [pscustomobject]@{
        stage            = 'dry-run'
        when             = (& $when)
        head             = $fpPre.head
        dry_run_seconds  = [Math]::Round($collect.seconds + $driverDry.seconds + $check.seconds, 3)
        mechanics_ok     = [bool]$mechanicsOk
        tree_moving_during_collect = $treeMovingNow
        preflight        = [pscustomobject]@{
            three_cells_clean = ($dirtyCells.Count -eq 0)
            cells             = $cells
            foreign           = $foreign
            busy_ports        = $busy
        }
        fingerprints     = [pscustomobject]@{
            head          = $fpPre.head
            status_sha256 = $fpPre.status_sha256
            diff_sha256   = $fpPre.diff_sha256
            status_lines  = $fpPre.status_lines
            collect_moved_tree = [bool]$prepMoved
        }
        collect          = [pscustomobject]@{
            rc = $collect.rc; seconds = $collect.seconds
            nodeids = [int]$collectedCount; summary = ([string]$collectSummary).Trim()
            file = $collectFile
        }
        plan             = [pscustomobject]@{
            source = $planSource; group = [string]$planGroup; n = [int]$N
            plan_sha256 = $candSha; nodeids_sha256 = $candNodeSha
            expected_tests = $candExpected; files = $candFiles
            per_shard = $perShard; problems = $planProblems
        }
        command_assembly = [pscustomobject]@{
            rc = $driverDry.rc
            log = (Join-Path $out 'dryrun-shards.log')
            lines = $dryLines
        }
        report_check     = [pscustomobject]@{ rc = $check.rc; all_ok = [bool]$checkOk; file = $checkFile }
        destructive_scan = [pscustomobject]@{ hits = $hits; files = @('b2.ps1', 'report.py') }
        problem_list     = $planProblems
        wrote            = @($preFile, $collectFile, $candidateFile, $planFile, $localRunShards,
            (Join-Path $out 'dryrun-shards.log'), $checkFile, (Join-Path $out 'dryrun.json'))
        not_run          = @('pytest 全量（4 路）', 'merged.json', 'post.json', 'runs/<id>/ 建目录')
        shared_temp_root = (Join-Path ([System.IO.Path]::GetTempPath()) 'agentflow-pytest')
    }
    Save-Json -Value $dryDoc -Path (Join-Path $out 'dryrun.json')

    Write-Host ''
    Write-Host '================ B2 DRYRUN ================' -ForegroundColor White
    Write-Host ("collect      : {0} nodeid / {1:N1}s" -f $collectedCount, $collect.seconds)
    Write-Host ("plan         : {0} 条 / {1} 文件 / sha {2}…  来源={3}" -f $candExpected, $candFiles, $candSha.Substring(0, 16), $planSource)
    Write-Host ("tree (pre)   : HEAD {0}  status {1} 行" -f $fpPre.head.Substring(0, 12), $fpPre.status_lines)
    Write-Host ("command plan : rc={0}" -f $driverDry.rc)
    Write-Host ("判据自测     : {0}" -f $(if ($checkOk) { 'all_ok' } else { 'NOT ok' }))
    Write-Host ("删除/移动扫码: {0} 处" -f $hits.Count)
    Write-Host ("机制         : {0}" -f $(if ($mechanicsOk) { '前置/指纹/分片/命令拼装都成立 ✅' } else { '有问题（见上），真跑会被挡 ❌' })) `
        -ForegroundColor $(if ($mechanicsOk) { 'Green' } else { 'Red' })
    Write-Host ("树           : {0}" -f $(if ($treeMovingNow) { '现在在动（别的路在写）—— 真跑现在会以退出码 2 收场，等落定再跑' } else { '稳定，可以真跑' })) `
        -ForegroundColor $(if ($treeMovingNow) { 'Yellow' } else { 'Gray' })
    Write-Host ("没做         : pytest 全量 / merged.json / runs 目录（DryRun 不建）")
    Write-Host ("dryrun.json  : {0}" -f (Join-Path $out 'dryrun.json'))
    Write-Host ('B2_EXIT=' + $(if ($mechanicsOk) { 0 } else { 2 })) -ForegroundColor $(if ($mechanicsOk) { 'Green' } else { 'Red' })
    exit $(if ($mechanicsOk) { 0 } else { 2 })
}

# --------------------------------------------------------------------------------------
# 4. 4 路并行
# --------------------------------------------------------------------------------------
Write-Step "4/7 4 路并行（run_shards.ps1 -N $N）"

if (-not $RunId) { $RunId = if ($SelfTest) { "selftest-$stamp" } else { "b2-$stamp" } }
$runDir = Join-Path $out "runs\$RunId"
New-Item -ItemType Directory -Force -Path $runDir | Out-Null
$driverLog = Join-Path $runDir 'driver.log'
$driverTimeout = if ($TimeoutSec -gt 0) { ($TimeoutSec + 900) * 1000 } else { 0 }

Write-Say "run dir: $runDir"
$driver = Invoke-Raw -FilePath $pwshExe `
    -Arguments @('-NoProfile', '-File', $localRunShards, '-N', "$N", '-Plan', $planFile,
        '-RunId', $RunId, '-TimeoutSec', "$TimeoutSec", '-NoMerge') `
    -WorkDir $agentflow -StdOutFile $driverLog -StdErrFile (Join-Path $runDir 'driver.err') `
    -TimeoutMilliseconds $driverTimeout

foreach ($line in ((Read-TextFile -Path $driverLog) -split "`n")) {
    if ($line.Trim()) { Write-Say $line.Trim() }
}
$statusDoc = Get-Json -Path (Join-Path $runDir 'shard-status.json')
if ($null -ne $statusDoc) {
    Write-Say ("四路状态: " + (($statusDoc.shards | ForEach-Object { "shard$($_.index)=rc$($_.rc)/$($_.status)/$($_.seconds)s" }) -join '  ')) `
        $(if ($driver.rc -in @(0, 1)) { 'Gray' } else { 'Red' })
}
if ($driver.rc -notin @(0, 1)) {
    Write-Say ("driver rc={0}（不是 0/1）—— 仍继续合并与收口，最终判据会给 2" -f $driver.rc) 'Yellow'
}

# --------------------------------------------------------------------------------------
# 5. 合并
# --------------------------------------------------------------------------------------
Write-Step '5/7 合并（merge_shards.py）'

# 只在这里把 Python 的输出编码钉成 UTF-8：四路 pytest 已经跑完，不会影响它们的行为。
$env:PYTHONIOENCODING = 'utf-8'
$mergeLog = Join-Path $runDir 'merge.log'
$merge = Invoke-Raw -FilePath $python `
    -Arguments @('-B', (Join-Path $here 'merge_shards.py'), '--run-dir', $runDir, '--plan', $planFile, '--n', "$N") `
    -WorkDir $agentflow -StdOutFile $mergeLog -StdErrFile (Join-Path $runDir 'merge.err')
foreach ($line in ((Read-TextFile -Path $mergeLog) -split "`n")) {
    if ($line.Trim()) { Write-Say $line.Trim() }
}
$mergedPath = Join-Path $runDir 'merged.json'
$merged = Get-Json -Path $mergedPath
if ($null -eq $merged) {
    Write-Say ("merged.json 没生成（merge rc={0}，见 $mergeLog）" -f $merge.rc) 'Red'
}
else {
    Write-Say ("merged.json: observed={0} expected={1} ok={2} unknown={3} failed={4} errors={5}" -f `
            $merged.consistency.observed_tests, $merged.consistency.expected_tests, $merged.ok,
        $merged.unknown, @($merged.failed_nodeids).Count, $merged.totals.errors)
}

# --------------------------------------------------------------------------------------
# 5b. 记的组必须就是跑的组（2026-12-09 13:04：pre.json 记 reference/n=6、merged.json 记 primary/n=8）
# --------------------------------------------------------------------------------------
# 为什么要在报告之前拦一道：两边条数可以巧合地相等（15073 = 15073），于是"记录的不是
# 同一份计划"在 observed/expected 上完全看不出来。判据本体在 plan_group.py（与选组同一处）。
$planIdentity = $null
$identityOk = $true
$identityVerdict = 'skipped'
if ($null -ne $merged) {
    $identityFile = Join-Path $runDir 'plan-identity.json'
    $identityRun = Invoke-Raw -FilePath $python `
        -Arguments @('-B', (Join-Path $here 'plan_group.py'), '--check-identity',
            '--pre', $preFile, '--merged', $mergedPath, '--n', "$N", '--plan', $planFile) `
        -WorkDir $agentflow -StdOutFile $identityFile -Environment @{ PYTHONIOENCODING = 'utf-8' }
    $planIdentity = Get-Json -Path $identityFile
    $identityVerdict = if ($null -ne $planIdentity) { [string]$planIdentity.verdict } else { 'unreadable' }
    $identityOk = ($identityRun.rc -eq 0)
    $preGroupLabel = if ($null -ne $planIdentity -and [string]$planIdentity.pre_group) {
        [string]$planIdentity.pre_group
    }
    else { '未记' }
    $preNLabel = if ($null -ne $planIdentity -and $null -ne $planIdentity.pre_n) { $planIdentity.pre_n } else { '?' }
    $mergedSha = if ($null -ne $planIdentity) { [string]$planIdentity.merged_sha256 } else { '' }
    Write-Say ("计划同一性: {0}（记 {1}/n{2} sha {3}… / 跑 {4}…）" -f $identityVerdict,
        $preGroupLabel, $preNLabel, $candSha.Substring(0, 16),
        $mergedSha.Substring(0, [Math]::Min(16, $mergedSha.Length))) `
        $(if ($identityOk) { 'Gray' } else { 'Red' })
    if (-not $identityOk) {
        Write-Say '  pre.json 与 merged.json 记的不是同一份计划（或没查成）⇒ 本趟读数无效，最终退出码 2' 'Red'
        foreach ($item in @($planIdentity.problems)) { Write-Say "  · $item" 'Red' }
    }
}

# --------------------------------------------------------------------------------------
# 6. 跑后指纹（+ 若干秒后的 post2，用来区分「跑的时候在动」与「跑完之后才动」）
# --------------------------------------------------------------------------------------
Write-Step '6/7 跑后指纹'

$fpPost = Get-TreeFingerprint -Stage 'post'
$trioSame = Compare-Trio -A $fpPre -B $fpPost
$postDoc = [pscustomobject]@{
    stage         = 'post'
    when          = (& $when)
    head          = $fpPost.head
    status_sha256 = $fpPost.status_sha256
    diff_sha256   = $fpPost.diff_sha256
    status_lines  = $fpPost.status_lines
    diff_bytes    = $fpPost.diff_bytes
    cached_sha256 = $fpPost.cached_sha256
    untracked     = $fpPost.untracked
    inputs        = $fpPost.inputs
}
Save-Json -Value $postDoc -Path $postFile
Write-Say ("HEAD {0}  status {1} 行  diff {2} 字节" -f $fpPost.head.Substring(0, 12), $fpPost.status_lines, $fpPost.diff_bytes)

if ($trioSame) {
    Write-Say 'pre == post（三项全等）⇒ 树没动 ✅'
}
else {
    Write-Host '  [tree-moved] pre != post —— 树在动，本趟读数无效：' -ForegroundColor Red
    if ($fpPre.head -ne $fpPost.head) { Write-Host ("    HEAD: {0} → {1}" -f $fpPre.head, $fpPost.head) -ForegroundColor Red }
    if ($fpPre.status_sha256 -ne $fpPost.status_sha256) { Write-Host '    git status 变了' -ForegroundColor Red }
    if ($fpPre.diff_sha256 -ne $fpPost.diff_sha256) { Write-Host '    git diff 变了' -ForegroundColor Red }
    $delta = Get-StatusDelta -Before (Join-Path $out 'pre-status.txt') -After (Join-Path $out 'post-status.txt')
    foreach ($line in ($delta.added | Select-Object -First 20)) { Write-Host "    + $line" -ForegroundColor DarkRed }
    foreach ($line in ($delta.removed | Select-Object -First 20)) { Write-Host "    - $line" -ForegroundColor DarkRed }
}
if (($fpPre.inputs.data_shards_json -ne $fpPost.inputs.data_shards_json) -or
    ($fpPre.inputs.code_run_shards -ne $fpPost.inputs.code_run_shards)) {
    Write-Host '  [tree-moved] 分片器/上游计划在跑中变了（输入在动）' -ForegroundColor Red
}

if ($Post2DelaySec -gt 0) {
    Start-Sleep -Seconds $Post2DelaySec
    $fpPost2 = Get-TreeFingerprint -Stage 'post2'
    $post2Doc = [pscustomobject]@{
        stage         = 'post2'
        when          = (& $when)
        head          = $fpPost2.head
        status_sha256 = $fpPost2.status_sha256
        diff_sha256   = $fpPost2.diff_sha256
        status_lines  = $fpPost2.status_lines
        diff_bytes    = $fpPost2.diff_bytes
        inputs        = $fpPost2.inputs
    }
    Save-Json -Value $post2Doc -Path $post2File
    $stillMoving = -not (Compare-Trio -A $fpPost -B $fpPost2)
    Write-Say ("post2（+{0}s）: {1}" -f $Post2DelaySec, $(if ($stillMoving) { '仍在动（本趟跑完之后别的路在改；不影响本趟读数，但结论迟早会过期）' } else { '与 post 相同' })) `
        $(if ($stillMoving) { 'Yellow' } else { 'Gray' })
}

# --------------------------------------------------------------------------------------
# 7. 收口报告 + 三态退出码
# --------------------------------------------------------------------------------------
Write-Step '7/7 收口报告（report.py）'

# 把本趟的 pre/post 抄进 run dir：这样每份 run 目录是**自洽**的（以后再重渲染这份报告
# 不需要依赖 temp/b2/pre.json 这个"最新一次"的全局文件）。
$runPre = Join-Path $runDir 'pre.json'
$runPost = Join-Path $runDir 'post.json'
$runPost2 = Join-Path $runDir 'post2.json'
Copy-Item -LiteralPath $preFile -Destination $runPre -Force
Copy-Item -LiteralPath $postFile -Destination $runPost -Force
if (Test-Path -LiteralPath $post2File) { Copy-Item -LiteralPath $post2File -Destination $runPost2 -Force }
Write-Say "run dir 内自带指纹副本: pre.json / post.json$(if (Test-Path -LiteralPath $runPost2) { ' / post2.json' })"

$reportArgs = @(
    '-B', (Join-Path $here 'report.py'),
    '--merged', $mergedPath,
    '--pre', $runPre,
    '--post', $runPost,
    '--post2', $runPost2,
    '--plan', $planFile,
    '--shards-dir', $shardsDir,
    '--run-dir', $runDir,
    '--b2-dir', $out,
    '--out', (Join-Path $runDir 'report.md'),
    '--verdict-json', (Join-Path $runDir 'verdict.json'),
    '--attribution-json', (Join-Path $runDir 'attribution.json'),
    '--expected-tests', "$ExpectedTests",
    '--merge-rc', "$($merge.rc)"
)
if ($FAll) {
    if (-not (Test-Path -LiteralPath $FAll)) {
        Write-Say ("[WARN] -FAll 给的路径不存在：{0}（对拍会记 unknown，不是通过）" -f $FAll) 'Yellow'
    }
    $reportArgs += @('--f-all', $FAll, '--fail-on-divergence')
}
$report = Invoke-Raw -FilePath $python -Arguments $reportArgs -WorkDir $agentflow `
    -StdOutFile (Join-Path $runDir 'report.log') -StdErrFile (Join-Path $runDir 'report.err') `
    -Environment @{ PYTHONIOENCODING = 'utf-8' }
foreach ($line in ((Read-TextFile -Path (Join-Path $runDir 'report.log')) -split "`n")) {
    if ($line.Trim()) { Write-Say $line.Trim() }
}
if ($report.rc -ne 0) {
    Write-Say ("report.py 退出码 {0}（stderr 见 report.err）" -f $report.rc) 'Red'
}

$verdict = Get-Json -Path (Join-Path $runDir 'verdict.json')
if ($null -eq $verdict) {
    Write-Host ''
    Write-Host '  [abort] verdict.json 没生成 —— 没查成，退出 2（绝不把「报告没出来」当通过）' -ForegroundColor Red
    Write-Host 'B2_EXIT=2' -ForegroundColor Red
    exit 2
}
$exitCode = [int]$verdict.exit
if (-not $identityOk) {
    # 记录的计划与跑的计划不是同一份 ⇒ 整份读数的前提塌了，不许当"跑成了但有红"（1）。
    Write-Host '  [plan-identity] pre.json 与 merged.json 记的不是同一份计划 ⇒ 本趟读数无效，退出码 2' -ForegroundColor Red
    $exitCode = 2
}

$last = [pscustomobject]@{
    stage        = 'done'
    when         = (& $when)
    exit         = $exitCode
    run_id       = $RunId
    run_dir      = $runDir
    report       = (Join-Path $runDir 'report.md')
    verdict      = (Join-Path $runDir 'verdict.json')
    merged       = $mergedPath
    pre          = $runPre
    post         = $runPost
    post2        = $(if (Test-Path -LiteralPath $runPost2) { $runPost2 } else { '' })
    head         = $fpPre.head
    tree_stable  = [bool]$trioSame
    plan_sha256  = $candSha
    plan_group   = [string]$planGroup
    plan_identity = $planIdentity
    plan_source  = $planSource
    observed     = $(if ($null -ne $merged) { $merged.consistency.observed_tests } else { $null })
    expected     = $candExpected
    failed       = $(if ($null -ne $merged) { @($merged.failed_nodeids).Count } else { $null })
    errors       = $(if ($null -ne $merged) { $merged.totals.errors } else { $null })
    merge_rc     = $merge.rc
    driver_rc    = $driver.rc
    f_all        = $FAll
    blockers     = @($verdict.blockers)
    fails        = @($verdict.fails)
    equivalence  = $verdict.equivalence
    dry_run      = $false
    selftest     = [bool]$SelfTest
}
$resultFile = if ($SelfTest) { Join-Path $out 'SELFTEST.json' } else { $lastFile }
Save-Json -Value $last -Path $resultFile

Write-Host ''
Write-Host '================ B2 VERDICT ================' -ForegroundColor White
if ($SelfTest) {
    Write-Host ("模式         : SELFTEST（{0} 条样本在跑通流水线，**不是**全量 13111 的读数）" -f $candExpected) -ForegroundColor Yellow
}
Write-Host ("exit         : {0}   {1}" -f $exitCode, $(switch ($exitCode) {
            0 { '全绿' }
            1 { '跑成了，但有红' }
            default { '结论无效 / 没查成' }
        })) -ForegroundColor $(switch ($exitCode) { 0 { 'Green' } 1 { 'Yellow' } default { 'Red' } })
Write-Host ("HEAD         : {0}" -f $fpPre.head)
Write-Host ("树           : {0}" -f $(if ($trioSame) { 'pre == post（没动）' } else { 'pre != post（在动，读数无效）' }))
Write-Host ("计划         : {0} 条 / {1} 文件 / sha {2}…  来源={3}" -f $candExpected, $candFiles, $candSha.Substring(0, 16), $planSource)
Write-Host ("读数         : observed={0}  expected={1}  基线={2}  errors={3}" -f `
        $(if ($null -ne $merged) { $merged.consistency.observed_tests } else { '?' }), $candExpected, $ExpectedTests,
    $(if ($null -ne $merged) { $merged.totals.errors } else { '?' }))
Write-Host ("失败 nodeid  : {0}" -f $(if ($null -ne $merged) { @($merged.failed_nodeids).Count } else { '?' }))
foreach ($item in @($verdict.blockers)) { Write-Host ("  [blocked] {0}" -f $item) -ForegroundColor Red }
foreach ($item in @($verdict.fails)) { Write-Host ("  [red] {0}" -f $item) -ForegroundColor Yellow }
if ($null -ne $merged -and @($merged.failed_nodeids).Count -gt 0) {
    foreach ($item in @($merged.failed_nodeids)) {
        Write-Host ("  [nodeid] shard{0} {1} {2}" -f $item.shard, $item.kind, $item.nodeid) -ForegroundColor Yellow
    }
}
if ($null -ne $verdict.equivalence) {
    Write-Host ("F_all 对拍   : {0}（{1}）" -f $verdict.equivalence.verdict, $verdict.equivalence.source)
}
Write-Host ("报告         : {0}" -f (Join-Path $runDir 'report.md'))
Write-Host ("机器读数     : {0}" -f $resultFile)
Write-Host ('B2_EXIT=' + $exitCode) -ForegroundColor $(switch ($exitCode) { 0 { 'Green' } 1 { 'Yellow' } default { 'Red' } })
exit $exitCode
