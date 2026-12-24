# Tests of scripts/lib/Lifecycle.psm1 and scripts/lib/Setup.psm1 that need no Docker: start starts the orchestrator
# with the backend and the frontend and waits for the three, stop stops every service of the project, status counts the
# orchestrator as a core service and the runtimes as started by it, the HTTPS service of the phones counts only while it
# is on (ADR 0093), and no warning blames a phase that is delivered. Every Docker call is a mock, so nothing reaches an
# installation.

BeforeAll {
    Set-StrictMode -Version Latest
    Import-Module (Resolve-Path (Join-Path $PSScriptRoot '..\..\scripts\lib\Lifecycle.psm1')).Path -Force
    # Lifecycle.psm1 has loaded Setup.psm1; without -Force its instance is reused and only made visible here.
    Import-Module (Join-Path $PSScriptRoot '..\..\scripts\lib\Setup.psm1')

    function Invoke-Captured {
        # Runs the command Name with Parameters and returns its Status and the Text it printed with Write-Host.
        param([string]$Name, [hashtable]$Parameters)
        $items = @(& $Name @Parameters 6>&1)
        $status = @($items | Where-Object { $_ -is [int] })
        $lines = @($items | Where-Object { $_ -isnot [int] } | ForEach-Object { [string]$_ })
        return [pscustomobject]@{ Status = $status[-1]; Text = ($lines -join "`n") }
    }

    # The resolved Compose project of an installation: the five lasting services and the one-shot download tool.
    $script:Project = [pscustomobject]@{
        services = [pscustomobject][ordered]@{
            'lyrveil-frontend'     = [pscustomobject]@{ ports = @([pscustomobject]@{ target = 8080; published = '4200' }) }
            'lyrveil-backend'      = [pscustomobject]@{}
            'lyrveil-orchestrator' = [pscustomobject]@{}
            'lyrveil-llm'          = [pscustomobject]@{ profiles = @('ai') }
            'lyrveil-image'        = [pscustomobject]@{ profiles = @('ai') }
            'lyrveil-models'       = [pscustomobject]@{ profiles = @('tools') }
        }
    }
    # A machine on which every preflight row passes, as in tests/docker/Lifecycle.Tests.ps1.
    $script:PassingFact = @{
        GitVersion = 'git version 2.47.0.windows.1'; DockerCli = $true; DockerReachable = $true
        ComposeVersion = [version]'5.6.1'; ApiVersion = [version]'1.52'; MemoryBytes = [long]24GB
        WindowsMemoryBytes = [long]32GB; DiskDrive = 'C:'; FreeDiskBytes = [long]100GB; AllowLowMemory = $false
    }
    $script:Core = 'lyrveil-backend lyrveil-orchestrator lyrveil-frontend'

    function Get-ProjectWithHttps {
        # Returns $script:Project with the HTTPS port that the .env gives the backend.
        $services = [ordered]@{}
        foreach ($service in $script:Project.services.PSObject.Properties) { $services[$service.Name] = $service.Value }
        $services['lyrveil-backend'] = [pscustomobject]@{ environment = [pscustomobject]@{ LYRVEIL_HTTPS_PORT = '4243' } }
        return [pscustomobject]@{ services = [pscustomobject]$services }
    }
}

Describe 'Invoke-LyrveilStart' {
    BeforeEach {
        Mock -ModuleName Lifecycle Get-ComposeProject { $script:Project }
        Mock -ModuleName Lifecycle Get-InstallationState { @{ Missing = [string[]]@(); Unlabelled = [object[]]@(); Volume = @() } }
        Mock -ModuleName Lifecycle Test-AppAnswer { $true }
        Mock -ModuleName Lifecycle Copy-BackupToWindows { $null }
        $script:Start = @{ Root = $TestDrive; PreflightFact = $script:PassingFact; SkipGpuPreflight = $true }
    }

    It 'starts the orchestrator with the backend and the frontend, and waits for the three' {
        Mock -ModuleName Lifecycle Invoke-NativeShown { 0 }
        $run = Invoke-Captured -Name 'Invoke-LyrveilStart' -Parameters $script:Start
        $run.Status | Should -Be 0 -Because $run.Text
        Should -Invoke -ModuleName Lifecycle Invoke-NativeShown -Times 1 -Exactly -ParameterFilter {
            ($Argument -join ' ') -match "up --detach --no-build --wait --wait-timeout 120 $script:Core$"
        }
        $run.Text | Should -Match 'PASS     Health checks: lyrveil-backend, lyrveil-orchestrator and lyrveil-frontend are healthy'
        $run.Text | Should -Match "Lyrveil $([char]0x00E8) pronto: http://localhost:4200$"
    }

    It 'warns only about the GPU rows it skipped, the model file check and the text model wait' {
        Mock -ModuleName Lifecycle Invoke-NativeShown { 0 }
        $run = Invoke-Captured -Name 'Invoke-LyrveilStart' -Parameters $script:Start
        $run.Text | Should -Match 'Started with 3 warnings:'
        $run.Text | Should -Match 'WARNING  Model files: not checked, because start\.cmd has no model file check yet'
        $run.Text | Should -Match 'WARNING  Text model: not waited for: the orchestrator loads it in the background'
        $run.Text | Should -Not -Match 'WARNING  lyrveil-orchestrator'
        $run.Text | Should -Not -Match 'P02|P05|catalog is not available'
    }

    It 'starts the HTTPS service of the phones after the core services, and only warns when it cannot' {
        Mock -ModuleName Lifecycle Get-ComposeProject { Get-ProjectWithHttps }
        Mock -ModuleName Lifecycle Invoke-NativeShown { 0 }
        Mock -ModuleName Lifecycle Invoke-HttpsStart { 'not started: there is no certificate yet' }
        $run = Invoke-Captured -Name 'Invoke-LyrveilStart' -Parameters $script:Start
        $run.Status | Should -Be 0 -Because $run.Text
        $run.Text | Should -Match 'WARNING  HTTPS for phones: not started: there is no certificate yet'
        $run.Text | Should -Match 'Started with 4 warnings:'
        $run.Text | Should -Match "pronto: http://localhost:4200$"
        Should -Invoke -ModuleName Lifecycle Invoke-HttpsStart -Times 1 -Exactly -ParameterFilter { $WaitSeconds -eq 120 }

        Mock -ModuleName Lifecycle Invoke-NativeShown { 1 }
        (Invoke-Captured -Name 'Invoke-LyrveilStart' -Parameters $script:Start).Status | Should -Be 3
        Should -Invoke -ModuleName Lifecycle Invoke-HttpsStart -Times 1 -Exactly
    }

    It 'fails with exit status 3 and the logs of the three core services when one is not healthy' {
        Mock -ModuleName Lifecycle Invoke-NativeShown { 1 }
        $run = Invoke-Captured -Name 'Invoke-LyrveilStart' -Parameters $script:Start
        $run.Status | Should -Be 3 -Because $run.Text
        $run.Text | Should -Match 'FAILURE  Health checks: lyrveil-backend, lyrveil-orchestrator and lyrveil-frontend did not become healthy within 120 s'
        Should -Invoke -ModuleName Lifecycle Invoke-NativeShown -Times 1 -Exactly -ParameterFilter {
            ($Argument -join ' ') -match "logs --no-color --tail 50 $script:Core$"
        }
        $run.Text | Should -Not -Match 'pronto'
    }
}

Describe 'Invoke-LyrveilStop' {
    It 'drains through the backend, then stops every service of the project, the orchestrator included' {
        Mock -ModuleName Lifecycle Test-DockerReachable { $true }
        Mock -ModuleName Lifecycle Get-ServiceContainer { @{ 'lyrveil-backend' = [pscustomobject]@{ State = 'running'; Health = 'healthy' } } }
        Mock -ModuleName Lifecycle Copy-BackupToWindows { $null }
        Mock -ModuleName Lifecycle Invoke-NativeShown { 0 }
        $run = Invoke-Captured -Name 'Invoke-LyrveilStop' -Parameters @{ Root = $TestDrive }
        $run.Status | Should -Be 0 -Because $run.Text
        Should -Invoke -ModuleName Lifecycle Invoke-NativeShown -Times 1 -Exactly -ParameterFilter {
            ($Argument -join ' ') -match 'exec -T lyrveil-backend python -m lyrveil\.cli drain-gpu --timeout 90$'
        }
        # No service is named, so Compose stops all of them, those of the ai and https profiles too.
        Should -Invoke -ModuleName Lifecycle Invoke-NativeShown -Times 1 -Exactly -ParameterFilter {
            ($Argument -join ' ') -match '--profile ai --profile https stop --timeout 40$'
        }
        $run.Text | Should -Not -Match 'WARNING'
    }
}

Describe 'Get-LyrveilStatus and Invoke-LyrveilStatus' {
    BeforeEach {
        Mock -ModuleName Lifecycle Get-ComposeProject { $script:Project }
        Mock -ModuleName Lifecycle Test-AppAnswer { $true }
        $script:Context = Resolve-LifecycleContext -Root $TestDrive -ProjectName 'lyrveil' -ComposeFile @('compose.yaml')
        $script:Healthy = @{
            'lyrveil-backend'      = [pscustomobject]@{ State = 'running'; Health = 'healthy' }
            'lyrveil-orchestrator' = [pscustomobject]@{ State = 'running'; Health = 'healthy' }
            'lyrveil-frontend'     = [pscustomobject]@{ State = 'running'; Health = 'healthy' }
            'lyrveil-llm'          = [pscustomobject]@{ State = 'running'; Health = 'healthy' }
            'lyrveil-image'        = [pscustomobject]@{ State = 'exited'; Health = '' }
        }
    }

    It 'reports the orchestrator as started by start.cmd, and the runtimes as started by the orchestrator' {
        Mock -ModuleName Lifecycle Get-ServiceContainer { $script:Healthy }
        $report = Get-LyrveilStatus -Context $script:Context
        $report.ready | Should -BeTrue
        $started = @{}
        foreach ($service in $report.services) { $started[$service.name] = $service.started_by_start }
        $started.Keys | Sort-Object | Should -Be @('lyrveil-backend', 'lyrveil-frontend', 'lyrveil-image', 'lyrveil-llm', 'lyrveil-orchestrator')
        @('lyrveil-backend', 'lyrveil-orchestrator', 'lyrveil-frontend' | ForEach-Object { $started[$_] }) | Should -Be @($true, $true, $true)
        @('lyrveil-llm', 'lyrveil-image' | ForEach-Object { $started[$_] }) | Should -Be @($false, $false)
        @($report.warnings).Count | Should -Be 4
        $report.warnings | Should -Not -Match 'P02|comes with'
    }

    It 'lists the HTTPS service only while it is on, as started by start.cmd, and is ready without it' {
        Mock -ModuleName Lifecycle Get-ServiceContainer { $script:Healthy }
        Mock -ModuleName Lifecycle Get-ComposeProject { Get-ProjectWithHttps }
        $report = Get-LyrveilStatus -Context $script:Context
        $report.ready | Should -BeTrue
        $https = @($report.services | Where-Object { $_.name -eq 'lyrveil-https' })
        $https.Count | Should -Be 1
        $https[0].state | Should -Be 'missing'
        $https[0].started_by_start | Should -BeTrue
    }

    It 'is not ready while the orchestrator is not healthy, even when the app answers' {
        $script:Healthy['lyrveil-orchestrator'] = [pscustomobject]@{ State = 'exited'; Health = 'unhealthy' }
        Mock -ModuleName Lifecycle Get-ServiceContainer { $script:Healthy }
        $report = Get-LyrveilStatus -Context $script:Context
        $report.app_answers | Should -BeTrue
        $report.ready | Should -BeFalse
    }

    It 'prints the runtimes as started by the orchestrator, and no stale phase' {
        Mock -ModuleName Lifecycle Test-DockerReachable { $true }
        Mock -ModuleName Lifecycle Get-ServiceContainer { $script:Healthy }
        $run = Invoke-Captured -Name 'Invoke-LyrveilStatus' -Parameters @{ Root = $TestDrive }
        $run.Status | Should -Be 0 -Because $run.Text
        $run.Text | Should -Match '(?m)^  lyrveil-orchestrator\s+running, healthy$'
        $run.Text | Should -Match '(?m)^  lyrveil-image\s+exited \(started by the orchestrator when a job needs it\)$'
        $run.Text | Should -Match 'Lyrveil: ready'
        $run.Text | Should -Not -Match 'P02|until P0'
    }
}

Describe 'The https profile in setup' {
    BeforeEach {
        $script:Context = Resolve-LifecycleContext -Root $TestDrive -ProjectName 'lyrveil-unit' -ComposeFile @('compose.yaml')
        Mock -ModuleName Setup Invoke-NativeCapture { @{ Status = 0; Output = [string[]]@('{"services": {}}') } }
    }

    It 'leaves the HTTPS service out of what an installation needs, unless it is asked for' {
        $null = Get-ComposeProject -Context $script:Context
        Should -Invoke -ModuleName Setup Invoke-NativeCapture -Times 1 -Exactly -ParameterFilter {
            ($Argument -join ' ') -match '--profile ai --profile tools config --format json$'
        }
        $null = Get-ComposeProject -Context $script:Context -IncludeHttps
        Should -Invoke -ModuleName Setup Invoke-NativeCapture -Times 1 -Exactly -ParameterFilter {
            ($Argument -join ' ') -match '--profile ai --profile tools --profile https config --format json$'
        }
    }

    It 'builds its image with the others' {
        Mock -ModuleName Setup Invoke-NativeShown { 0 }
        InModuleScope Setup -Parameters @{ Context = $script:Context } {
            param($Context)
            Invoke-ProjectBuild -Context $Context -Project ([pscustomobject]@{ services = [pscustomobject]@{} }) -Rebuild 6>$null | Should -BeTrue
        }
        Should -Invoke -ModuleName Setup Invoke-NativeShown -Times 1 -Exactly -ParameterFilter {
            ($Argument -join ' ') -match '--profile ai --profile tools --profile https build$'
        }
    }
}

Describe 'Invoke-LyrveilSetup options that setup does not deliver' {
    It 'refuses <Option> with exit status 1 and points at the models command, without a stale phase' -ForEach @(
        @{ Option = '-AcceptModelLicenses'; Command = 'scripts\lyrveil.cmd models -AcceptModelLicenses' }
        @{ Option = '-VerifyModels'; Command = 'scripts\lyrveil.cmd models -Verify' }
    ) {
        Mock -ModuleName Setup Invoke-NativeCapture { throw 'No Docker call was expected.' }
        $run = Invoke-Captured -Name 'Invoke-LyrveilSetup' -Parameters @{ Root = $TestDrive; Argument = @($Option) }
        $run.Status | Should -Be 1
        $run.Text | Should -Match ([regex]::Escape("Run $Command after setup."))
        $run.Text | Should -Not -Match 'P02|catalog is in the image'
    }
}
