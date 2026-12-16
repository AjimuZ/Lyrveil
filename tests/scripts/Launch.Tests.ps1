# Tests of scripts/lib/Launch.psm1 (launch.cmd): the order of its steps, that Lyrveil is always stopped at the end,
# that Docker Desktop is stopped only when launch started it, and what the guard does when the console closes first.
# Every command that would touch Docker, a browser or the real project is mocked.

BeforeAll {
    Set-StrictMode -Version Latest
    Import-Module (Resolve-Path (Join-Path $PSScriptRoot '..\..\scripts\lib\Launch.psm1')).Path -Force
    $script:StatePath = Join-Path ([System.IO.Path]::GetTempPath()) "lyrveil-launch-$PID.json"
}

Describe 'Invoke-LyrveilLaunch' {
    BeforeEach {
        Mock -ModuleName Launch Start-LaunchGuard {}
        Mock -ModuleName Launch Connect-DockerEngine { $false }
        Mock -ModuleName Launch Stop-DockerEngine {}
        Mock -ModuleName Launch Invoke-LyrveilSetup { 0 }
        Mock -ModuleName Launch Invoke-LyrveilStart { 0 }
        Mock -ModuleName Launch Invoke-LyrveilStop { 0 }
        Mock -ModuleName Launch Resolve-LifecycleContext { @{} }
        Mock -ModuleName Launch Get-ComposeProject { [pscustomobject]@{} }
        Mock -ModuleName Launch Get-AppUrl { @{ Url = 'http://localhost:4200'; ProbeUrl = 'http://127.0.0.1:4200/' } }
        Mock -ModuleName Launch Wait-AppWindow {}
        Mock -ModuleName Launch Test-ConsoleInput { $false }
    }

    AfterEach {
        Remove-Item -LiteralPath $script:StatePath -Force -ErrorAction SilentlyContinue
    }

    It 'refuses an argument and starts nothing' {
        Invoke-LyrveilLaunch -Root 'C:\nowhere' -Argument @('-Fast') | Should -Be 1
        Should -Invoke -ModuleName Launch Start-LaunchGuard -Times 0 -Exactly
        Should -Invoke -ModuleName Launch Invoke-LyrveilSetup -Times 0 -Exactly
    }

    It 'rebuilds, starts, opens the window and stops Lyrveil once the window closes' {
        Invoke-LyrveilLaunch -Root 'C:\nowhere' | Should -Be 0
        Should -Invoke -ModuleName Launch Start-LaunchGuard -Times 1 -Exactly
        Should -Invoke -ModuleName Launch Invoke-LyrveilSetup -Times 1 -Exactly -ParameterFilter { $Argument -contains '-Rebuild' }
        Should -Invoke -ModuleName Launch Invoke-LyrveilStart -Times 1 -Exactly
        Should -Invoke -ModuleName Launch Wait-AppWindow -Times 1 -Exactly -ParameterFilter { $Url -eq 'http://localhost:4200' }
        Should -Invoke -ModuleName Launch Invoke-LyrveilStop -Times 1 -Exactly
        Should -Invoke -ModuleName Launch Stop-DockerEngine -Times 0 -Exactly
        (Get-Content -LiteralPath $script:StatePath -Raw | ConvertFrom-Json).Stopped | Should -BeTrue
    }

    It 'returns the status of stop after the window closes' {
        Mock -ModuleName Launch Invoke-LyrveilStop { 1 }
        Invoke-LyrveilLaunch -Root 'C:\nowhere' | Should -Be 1
    }

    It 'stops Docker Desktop at the end only when it started it' {
        Mock -ModuleName Launch Connect-DockerEngine { $true }
        Invoke-LyrveilLaunch -Root 'C:\nowhere' | Should -Be 0
        Should -Invoke -ModuleName Launch Stop-DockerEngine -Times 1 -Exactly
    }

    It 'returns the status of a failed setup, without starting, and still stops' {
        Mock -ModuleName Launch Invoke-LyrveilSetup { 2 }
        Invoke-LyrveilLaunch -Root 'C:\nowhere' | Should -Be 2
        Should -Invoke -ModuleName Launch Invoke-LyrveilStart -Times 0 -Exactly
        Should -Invoke -ModuleName Launch Wait-AppWindow -Times 0 -Exactly
        Should -Invoke -ModuleName Launch Invoke-LyrveilStop -Times 1 -Exactly
    }

    It 'returns the status of a failed start without opening the window, and still stops' {
        Mock -ModuleName Launch Invoke-LyrveilStart { 3 }
        Invoke-LyrveilLaunch -Root 'C:\nowhere' | Should -Be 3
        Should -Invoke -ModuleName Launch Wait-AppWindow -Times 0 -Exactly
        Should -Invoke -ModuleName Launch Invoke-LyrveilStop -Times 1 -Exactly
    }

    It 'exits 1 and still stops when Docker Desktop does not answer' {
        Mock -ModuleName Launch Connect-DockerEngine { throw 'Docker Desktop did not answer within 240 s.' }
        Invoke-LyrveilLaunch -Root 'C:\nowhere' | Should -Be 1
        Should -Invoke -ModuleName Launch Invoke-LyrveilSetup -Times 0 -Exactly
        Should -Invoke -ModuleName Launch Invoke-LyrveilStop -Times 1 -Exactly
    }
}

Describe 'Watch-LyrveilLaunch (the guard)' {
    BeforeEach {
        Mock -ModuleName Launch Wait-Process {}
        Mock -ModuleName Launch Start-Transcript {}
        Mock -ModuleName Launch Stop-Transcript {}
        Mock -ModuleName Launch Close-AppWindow {}
        Mock -ModuleName Launch Invoke-LyrveilStop { 0 }
        Mock -ModuleName Launch Stop-DockerEngine {}
        $script:GuardState = Join-Path $TestDrive 'state.json'
    }

    It 'does nothing but delete the state when the launch stopped Lyrveil itself' {
        '{"DockerStarted":true,"Stopped":true}' | Set-Content -LiteralPath $script:GuardState
        Watch-LyrveilLaunch -Root 'C:\nowhere' -LauncherId 1 -StatePath $script:GuardState
        Should -Invoke -ModuleName Launch Invoke-LyrveilStop -Times 0 -Exactly
        Should -Invoke -ModuleName Launch Close-AppWindow -Times 0 -Exactly
        Test-Path -LiteralPath $script:GuardState | Should -BeFalse
    }

    It 'closes the window and stops Lyrveil when the console closed first' {
        '{"DockerStarted":false,"Stopped":false}' | Set-Content -LiteralPath $script:GuardState
        Watch-LyrveilLaunch -Root 'C:\nowhere' -LauncherId 1 -StatePath $script:GuardState
        Should -Invoke -ModuleName Launch Close-AppWindow -Times 1 -Exactly
        Should -Invoke -ModuleName Launch Invoke-LyrveilStop -Times 1 -Exactly
        Should -Invoke -ModuleName Launch Stop-DockerEngine -Times 0 -Exactly
        Test-Path -LiteralPath $script:GuardState | Should -BeFalse
    }

    It 'also stops Docker Desktop when the launch had started it' {
        '{"DockerStarted":true,"Stopped":false}' | Set-Content -LiteralPath $script:GuardState
        Watch-LyrveilLaunch -Root 'C:\nowhere' -LauncherId 1 -StatePath $script:GuardState
        Should -Invoke -ModuleName Launch Stop-DockerEngine -Times 1 -Exactly
    }

    It 'stops Lyrveil when the state file is missing' {
        Watch-LyrveilLaunch -Root 'C:\nowhere' -LauncherId 1 -StatePath (Join-Path $TestDrive 'missing.json')
        Should -Invoke -ModuleName Launch Invoke-LyrveilStop -Times 1 -Exactly
    }
}
