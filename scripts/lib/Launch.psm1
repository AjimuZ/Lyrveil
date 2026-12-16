# Runs launch.cmd (docs/operations.md, launch.cmd): one double-click that rebuilds the images, starts Lyrveil, opens
# it in a window of its own, and stops everything when that window or the console is closed.

Set-StrictMode -Version Latest

Import-Module (Join-Path $PSScriptRoot 'Setup.psm1') -Force
Import-Module (Join-Path $PSScriptRoot 'Lifecycle.psm1') -Force
Import-Module (Join-Path $PSScriptRoot 'ConsolePrompt.psm1') -Force

# How long launch waits for Docker Desktop to answer after starting it, and for the app window to appear.
$script:DockerWaitSeconds = 240
$script:WindowWaitSeconds = 20
# Edge first, then Chrome: both open an --app window that is a browser process of its own with a private profile.
$script:Browsers = @(
    '%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe',
    '%ProgramFiles%\Microsoft\Edge\Application\msedge.exe',
    '%ProgramFiles%\Google\Chrome\Application\chrome.exe',
    '%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe',
    '%LocalAppData%\Google\Chrome\Application\chrome.exe'
)
$script:DockerDesktop = '%ProgramFiles%\Docker\Docker\Docker Desktop.exe'

function Find-AppBrowser {
    # Returns the path of the first installed browser of $script:Browsers, or $null.
    [CmdletBinding()]
    [OutputType([string])]
    param()

    foreach ($candidate in $script:Browsers) {
        $path = [Environment]::ExpandEnvironmentVariables($candidate)
        if (Test-Path -LiteralPath $path -PathType Leaf) { return $path }
    }
    return $null
}

function Get-WindowProfileFolder {
    # Returns the private browser profile of the app window, outside the repository so that it is never committed.
    [CmdletBinding()]
    [OutputType([string])]
    param()

    return (Join-Path $env:LOCALAPPDATA 'Lyrveil\launch-window')
}

function Get-AppWindowProcess {
    <#
    Returns the main browser processes that run the profile folder ProfileFolder: the app window. Helper processes carry
    "--type=" and are left out; they end with their main process.
    #>
    [CmdletBinding()]
    [OutputType([object[]])]
    param([Parameter(Mandatory = $true)] [string]$ProfileFolder)

    $marker = "--user-data-dir=$ProfileFolder"
    $processes = @(Get-CimInstance -ClassName Win32_Process -Filter "Name = 'msedge.exe' OR Name = 'chrome.exe'" -ErrorAction SilentlyContinue)
    return @($processes | Where-Object {
            $_.CommandLine -and $_.CommandLine.Contains($marker) -and -not $_.CommandLine.Contains('--type=')
        })
}

function Close-AppWindow {
    # Ends the app window of ProfileFolder, when it is open.
    [CmdletBinding(SupportsShouldProcess = $true)]
    param([Parameter(Mandatory = $true)] [string]$ProfileFolder)

    foreach ($process in @(Get-AppWindowProcess -ProfileFolder $ProfileFolder)) {
        if ($PSCmdlet.ShouldProcess("process $($process.ProcessId)", 'Stop the Lyrveil window')) {
            Stop-Process -Id $process.ProcessId -Force -ErrorAction SilentlyContinue
        }
    }
}

function Connect-DockerEngine {
    <#
    Starts Docker Desktop when Docker does not answer, and waits up to DockerWaitSeconds for it. Returns $true when
    launch started it, so that launch also stops it at the end, and $false when it was running already. Throws when
    Docker Desktop is not installed or does not answer in time.
    #>
    [CmdletBinding()]
    [OutputType([bool])]
    param()

    if (Test-DockerReachable) {
        Write-Host '  Docker Desktop: running'
        return $false
    }
    $desktop = [Environment]::ExpandEnvironmentVariables($script:DockerDesktop)
    if (-not (Test-Path -LiteralPath $desktop -PathType Leaf)) { throw "Docker does not answer and Docker Desktop is not installed at $desktop." }
    Write-Host "  Docker Desktop: starting, up to $script:DockerWaitSeconds s"
    Start-Process -FilePath $desktop
    $deadline = (Get-Date).AddSeconds($script:DockerWaitSeconds)
    while ((Get-Date) -lt $deadline) {
        Start-Sleep -Seconds 3
        if (Test-DockerReachable) {
            Write-Host '  Docker Desktop: started'
            return $true
        }
    }
    throw "Docker Desktop did not answer within $script:DockerWaitSeconds s."
}

function Stop-DockerEngine {
    # Stops Docker Desktop with "docker desktop stop", warning when that fails.
    [CmdletBinding(SupportsShouldProcess = $true)]
    param()

    if (-not $PSCmdlet.ShouldProcess('Docker Desktop', 'Stop')) { return }
    $result = Invoke-NativeCapture -Command 'docker' -Argument @('desktop', 'stop') -IncludeErrorStream
    if ($result.Status -eq 0) {
        Write-Host 'Docker Desktop is stopped, because launch started it.'
    }
    else {
        Write-Host "WARNING  Docker Desktop: docker desktop stop exited with $($result.Status); close it from its tray icon"
    }
}

function Write-LaunchState {
    # Writes State, a hashtable, to Path as JSON: what the guard needs to finish a launch whose console was closed.
    [CmdletBinding(SupportsShouldProcess = $true)]
    param([Parameter(Mandatory = $true)] [string]$Path, [Parameter(Mandatory = $true)] [hashtable]$State)

    if ($PSCmdlet.ShouldProcess($Path, 'Write the launch state')) {
        [System.IO.File]::WriteAllText($Path, ($State | ConvertTo-Json -Compress), (New-Object System.Text.UTF8Encoding($false)))
    }
}

function Read-LaunchState {
    # Returns the state written by Write-LaunchState at Path, or $null when the file is missing or unreadable.
    [CmdletBinding()]
    [OutputType([object])]
    param([Parameter(Mandatory = $true)] [string]$Path)

    try { return ([System.IO.File]::ReadAllText($Path) | ConvertFrom-Json) }
    catch { return $null }
}

function Start-LaunchGuard {
    <#
    Starts the guard: a Windows PowerShell without a console, so it outlives the launch console. It
    waits for the process LauncherId to end and, when the launch did not stop Lyrveil itself (the console was closed or
    the launch failed), closes the app window and runs stop. The command travels as -EncodedCommand, so no path needs
    quoting rules.
    #>
    [CmdletBinding(SupportsShouldProcess = $true)]
    param(
        [Parameter(Mandatory = $true)] [string]$Root,
        [Parameter(Mandatory = $true)] [int]$LauncherId,
        [Parameter(Mandatory = $true)] [string]$StatePath
    )

    $module = (Join-Path $PSScriptRoot 'Launch.psm1').Replace("'", "''")
    $command = "Import-Module '$module'; Watch-LyrveilLaunch -Root '$($Root.Replace("'", "''"))' -LauncherId $LauncherId -StatePath '$($StatePath.Replace("'", "''"))'"
    $encoded = [Convert]::ToBase64String([System.Text.Encoding]::Unicode.GetBytes($command))
    $powershell = Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe'
    if ($PSCmdlet.ShouldProcess('launch guard', 'Start')) {
        # CreateNoWindow gives the guard no console at all: it is not attached to the launch console, so closing that
        # console, in conhost or in Windows Terminal, does not end it, and no window or tab opens for it.
        $start = New-Object System.Diagnostics.ProcessStartInfo
        $start.FileName = $powershell
        $start.Arguments = "-NoProfile -ExecutionPolicy Bypass -NonInteractive -EncodedCommand $encoded"
        $start.UseShellExecute = $false
        $start.CreateNoWindow = $true
        $null = [System.Diagnostics.Process]::Start($start)
    }
}

function Watch-LyrveilLaunch {
    <#
    The guard's body (Start-LaunchGuard). Waits for the process LauncherId to end, then reads the launch state at
    StatePath: when the launch stopped Lyrveil itself it only deletes the file; otherwise it closes the app window, runs
    stop, and stops Docker Desktop when the launch started it. Its output goes to lyrveil-launch-guard.log in the
    temporary folder.
    #>
    [CmdletBinding()]
    param(
        [Parameter(Mandatory = $true)] [string]$Root,
        [Parameter(Mandatory = $true)] [int]$LauncherId,
        [Parameter(Mandatory = $true)] [string]$StatePath
    )

    try { Wait-Process -Id $LauncherId -ErrorAction Stop } catch { Write-Verbose "Process $LauncherId has already ended." }
    $state = Read-LaunchState -Path $StatePath
    if ($null -ne $state -and $state.Stopped) {
        Remove-Item -LiteralPath $StatePath -Force -ErrorAction SilentlyContinue
        return
    }
    $log = Join-Path ([System.IO.Path]::GetTempPath()) 'lyrveil-launch-guard.log'
    Start-Transcript -LiteralPath $log -Force | Out-Null
    try {
        Write-Host "The launch console ($LauncherId) closed before stopping Lyrveil: the guard stops it."
        Close-AppWindow -ProfileFolder (Get-WindowProfileFolder)
        $null = Invoke-LyrveilStop -Root $Root
        if ($null -ne $state -and $state.DockerStarted) { Stop-DockerEngine }
    }
    finally {
        Remove-Item -LiteralPath $StatePath -Force -ErrorAction SilentlyContinue
        Stop-Transcript | Out-Null
    }
}

function Wait-AppWindow {
    <#
    Opens Url in an app window with the private profile ProfileFolder, then waits until the user closes it. When Edge
    and Chrome are both missing it opens the default browser and waits for Enter in the console instead.
    #>
    [CmdletBinding()]
    param([Parameter(Mandatory = $true)] [string]$Url, [Parameter(Mandatory = $true)] [string]$ProfileFolder)

    $browser = Find-AppBrowser
    if ($null -eq $browser) {
        Start-Process -FilePath $Url
        Write-Host "Lyrveil is open in the default browser. Press Enter here, or close this window, to stop it."
        if (Test-ConsoleInput) { $null = Read-Host }
        return
    }
    $null = New-Item -ItemType Directory -Force -Path $ProfileFolder
    # A window already open on this profile takes the new page and the new process exits at once: the wait below then
    # follows the window that is open.
    Start-Process -FilePath $browser -ArgumentList @(
        "--app=$Url", "`"--user-data-dir=$ProfileFolder`"", '--window-size=1380,900', '--no-first-run',
        '--no-default-browser-check', '--disable-features=msEdgeStartupBoost'
    )
    $deadline = (Get-Date).AddSeconds($script:WindowWaitSeconds)
    while (@(Get-AppWindowProcess -ProfileFolder $ProfileFolder).Length -eq 0) {
        if ((Get-Date) -ge $deadline) { throw "The Lyrveil window did not open within $script:WindowWaitSeconds s." }
        Start-Sleep -Milliseconds 500
    }
    Write-Host 'Lyrveil is open in its own window. Closing that window, or this console, stops Lyrveil.'
    while (@(Get-AppWindowProcess -ProfileFolder $ProfileFolder).Length -gt 0) { Start-Sleep -Seconds 1 }
}

function Invoke-LyrveilLaunch {
    <#
    Runs launch.cmd for the repository at Root and returns its exit status: the status of setup or start when one of
    them fails, 1 on an unknown argument or an unexpected failure, and otherwise the status of stop once the window is
    closed. Steps:
      1. the guard (Start-LaunchGuard), which stops Lyrveil if this console is closed before step 6;
      2. Docker Desktop, started and waited for when Docker does not answer;
      3. setup -Rebuild: the images are built again, from the cache when nothing changed;
      4. start;
      5. the app in a window of its own (Wait-AppWindow), until the user closes it;
      6. stop, then "docker desktop stop" when step 2 started Docker Desktop.
    After a failure it waits for Enter, when the console can answer, so the message stays readable.
    #>
    [CmdletBinding()]
    [OutputType([int])]
    param([Parameter(Mandatory = $true)] [string]$Root, [string[]]$Argument = @())

    $options = Read-CommandOption -Command 'launch' -Argument $Argument
    if ($null -eq $options) { return 1 }

    $statePath = Join-Path ([System.IO.Path]::GetTempPath()) "lyrveil-launch-$PID.json"
    $state = @{ DockerStarted = $false; Stopped = $false }
    Write-LaunchState -Path $statePath -State $state
    Start-LaunchGuard -Root $Root -LauncherId $PID -StatePath $statePath

    $status = 1
    try {
        Write-Host 'Docker'
        $state.DockerStarted = Connect-DockerEngine
        Write-LaunchState -Path $statePath -State $state

        Write-Host 'Rebuild'
        $status = [int](Invoke-LyrveilSetup -Root $Root -Argument @('-Rebuild'))
        if ($status -eq 0) {
            Write-Host 'Start'
            $status = [int](Invoke-LyrveilStart -Root $Root)
        }
        if ($status -eq 0) {
            $context = Resolve-LifecycleContext -Root $Root -ProjectName 'lyrveil' -ComposeFile @('compose.yaml')
            $url = (Get-AppUrl -Project (Get-ComposeProject -Context $context)).Url
            Wait-AppWindow -Url $url -ProfileFolder (Get-WindowProfileFolder)
            Write-Host 'Window closed: stopping Lyrveil'
        }
    }
    catch {
        Write-Host "FAILURE  Launch: $($_.Exception.Message)"
        $status = 1
    }

    $stopStatus = [int](Invoke-LyrveilStop -Root $Root)
    if ($state.DockerStarted) { Stop-DockerEngine }
    $state.Stopped = $true
    Write-LaunchState -Path $statePath -State $state

    if ($status -ne 0) {
        Write-Host "Launch failed (exit status $status). Lyrveil was stopped."
        if (Test-ConsoleInput) {
            Write-Host 'Press Enter to close this window.'
            $null = Read-Host
        }
        return $status
    }
    return $stopStatus
}

Export-ModuleMember -Function Invoke-LyrveilLaunch, Watch-LyrveilLaunch
