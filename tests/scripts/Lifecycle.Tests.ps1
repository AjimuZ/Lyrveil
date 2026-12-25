# Tests of scripts/lib/Lifecycle.psm1 and scripts/lib/Setup.psm1 that need no Docker: start starts the orchestrator
# with the backend and the frontend and waits for the three, longer while the backend backs up the data for a migration,
# then the optional speech service without waiting, stop stops every service of the project, status counts the
# orchestrator as a core service and the runtimes and the downloader as started by it, a missing downloader makes start
# run setup (T-MOD-09), the HTTPS service of the phones counts only while it is on (ADR 0093), setup builds the optional
# image apart (T-VOC-03), and no warning blames a phase that is delivered. Every Docker call is a mock, so nothing
# reaches an installation.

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

    # The resolved Compose project of an installation: the seven lasting services and the one-shot download tool.
    $script:Project = [pscustomobject]@{
        services = [pscustomobject][ordered]@{
            'lyrveil-frontend'     = [pscustomobject]@{ ports = @([pscustomobject]@{ target = 8080; published = '4200' }) }
            'lyrveil-backend'      = [pscustomobject]@{}
            'lyrveil-orchestrator' = [pscustomobject]@{}
            'lyrveil-speech'       = [pscustomobject]@{ image = 'lyrveil/speech:local'; build = [pscustomobject]@{ context = '.' } }
            'lyrveil-llm'          = [pscustomobject]@{ profiles = @('ai') }
            'lyrveil-image'        = [pscustomobject]@{ profiles = @('ai') }
            'lyrveil-downloader'   = [pscustomobject]@{ profiles = @('ai') }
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

    function Get-SecureProject {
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
        Mock -ModuleName Lifecycle Test-LocalImage { $true }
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

    It 'starts the speech service after the core services, without waiting for its health (T-VOC-03)' {
        $script:Started = New-Object System.Collections.Generic.List[string]
        Mock -ModuleName Lifecycle Invoke-NativeShown { $script:Started.Add($Argument -join ' '); 0 }
        $run = Invoke-Captured -Name 'Invoke-LyrveilStart' -Parameters $script:Start
        $run.Status | Should -Be 0 -Because $run.Text
        $script:Started.Count | Should -Be 2
        $script:Started[0] | Should -Match "--wait --wait-timeout 120 $script:Core$"
        $script:Started[1] | Should -Match 'up --detach --no-build lyrveil-speech$'
        $run.Text | Should -Match 'PASS     lyrveil-speech: started, and its health is not waited for'
    }

    It 'goes on with a warning when the speech image is missing, as after an update (T-VOC-03)' {
        Mock -ModuleName Lifecycle Invoke-NativeShown { 0 }
        Mock -ModuleName Lifecycle Test-LocalImage { $false }
        $run = Invoke-Captured -Name 'Invoke-LyrveilStart' -Parameters $script:Start
        $run.Status | Should -Be 0 -Because $run.Text
        $run.Text | Should -Match 'WARNING  lyrveil-speech: not started, because the image lyrveil/speech:local is missing\. Lyrveil works without it\. Run setup\.cmd to build it'
        $run.Text | Should -Match 'Started with 4 warnings:'
        $run.Text | Should -Match "Lyrveil $([char]0x00E8) pronto: http://localhost:4200$"
        Should -Invoke -ModuleName Lifecycle Invoke-NativeShown -Times 0 -Exactly -ParameterFilter { $Argument -contains 'lyrveil-speech' }
    }

    It 'goes on with a warning when the speech service does not start (T-VOC-03)' {
        Mock -ModuleName Lifecycle Invoke-NativeShown { 0 }
        Mock -ModuleName Lifecycle Invoke-NativeShown { 1 } -ParameterFilter { $Argument -contains 'lyrveil-speech' }
        $run = Invoke-Captured -Name 'Invoke-LyrveilStart' -Parameters $script:Start
        $run.Status | Should -Be 0 -Because $run.Text
        $run.Text | Should -Match 'WARNING  lyrveil-speech: not started \(docker compose up exited with 1, see the output above\)\. Lyrveil works without it'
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
        Mock -ModuleName Lifecycle Get-ComposeProject { Get-SecureProject }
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
        # The data was backed up and the migration failed: there is nothing left to wait for.
        $script:Log = [string[]]@('backend_starting', 'migration_backup_started', 'backup_written', 'database_unavailable' | ForEach-Object { "lyrveil-backend  | {`"event`": `"$_`"}" })
        Mock -ModuleName Lifecycle Invoke-NativeCapture { @{ Status = 0; Output = $script:Log } }
        $run = Invoke-Captured -Name 'Invoke-LyrveilStart' -Parameters $script:Start
        $run.Status | Should -Be 3 -Because $run.Text
        $run.Text | Should -Match 'FAILURE  Health checks: lyrveil-backend, lyrveil-orchestrator and lyrveil-frontend did not become healthy within 120 s'
        Should -Invoke -ModuleName Lifecycle Invoke-NativeShown -Times 1 -Exactly -ParameterFilter {
            ($Argument -join ' ') -match "logs --no-color --tail 50 $script:Core$"
        }
        $run.Text | Should -Not -Match 'pronto'
    }

    It 'waits again while the backend backs up the data for a migration, and says so (T-DCK-15)' {
        # An earlier run gave up; the last one has written the backup and is migrating.
        $script:Log = [string[]]@('backend_starting', 'migration_refused', 'backend_starting', 'migration_backup_started', 'backup_written' | ForEach-Object { "lyrveil-backend  | {`"event`": `"$_`"}" })
        Mock -ModuleName Lifecycle Invoke-NativeCapture { @{ Status = 0; Output = $script:Log } }
        Mock -ModuleName Lifecycle Get-ServiceContainer { @{ 'lyrveil-backend' = [pscustomobject]@{ State = 'running'; Health = 'starting' } } }
        $script:Ups = 0
        # The optional speech service starts without a wait, and does not count.
        Mock -ModuleName Lifecycle Invoke-NativeShown {
            if ($Argument -notcontains '--wait') { return 0 }
            $script:Ups++
            if ($script:Ups -lt 3) { 1 } else { 0 }
        }
        $run = Invoke-Captured -Name 'Invoke-LyrveilStart' -Parameters $script:Start
        $run.Status | Should -Be 0 -Because $run.Text
        $script:Ups | Should -Be 3
        $run.Text | Should -Match 'The backend is backing up the data before it updates the database'
        $run.Text | Should -Not -Match 'once more'
    }

    It 'gives the other services one more wait after the migration, and then fails (T-DCK-15)' {
        # The backend answers, so whatever keeps another service unhealthy is not the backup.
        Mock -ModuleName Lifecycle Invoke-NativeCapture { @{ Status = 0; Output = [string[]]@('lyrveil-backend  | {"event": "migration_backup_started"}') } }
        Mock -ModuleName Lifecycle Get-ServiceContainer { @{ 'lyrveil-backend' = [pscustomobject]@{ State = 'running'; Health = 'healthy' } } }
        Mock -ModuleName Lifecycle Invoke-NativeShown { 1 }
        $run = Invoke-Captured -Name 'Invoke-LyrveilStart' -Parameters $script:Start
        $run.Status | Should -Be 3 -Because $run.Text
        $run.Text | Should -Match 'so start waits once more for the other services'
        $run.Text | Should -Not -Match 'is backing up'
        $run.Text | Should -Match 'did not become healthy within 240 s'
        Should -Invoke -ModuleName Lifecycle Invoke-NativeShown -Times 2 -Exactly -ParameterFilter { $Argument -contains 'up' }
    }

    It 'does not wait for a backup before a migration for ever (T-DCK-15)' {
        Mock -ModuleName Lifecycle Invoke-NativeCapture { @{ Status = 0; Output = [string[]]@('lyrveil-backend  | {"event": "migration_backup_started"}') } }
        # Compose that cannot list the containers counts as a backend that is not healthy yet.
        Mock -ModuleName Lifecycle Get-ServiceContainer { throw 'docker compose ps failed with exit status 1.' }
        Mock -ModuleName Lifecycle Invoke-NativeShown { 1 }
        $run = Invoke-Captured -Name 'Invoke-LyrveilStart' -Parameters $script:Start
        $run.Status | Should -Be 3 -Because $run.Text
        $run.Text | Should -Match 'did not become healthy within 720 s'
        Should -Invoke -ModuleName Lifecycle Invoke-NativeShown -Times 6 -Exactly -ParameterFilter { $Argument -contains 'up' }
    }
}

Describe 'The optional image in setup and start (T-VOC-03)' {
    BeforeAll {
        # As in compose.yaml, the download tool runs the backend's image and has no build section of its own.
        $build = [pscustomobject]@{ context = '.' }
        $script:BuildProject = [pscustomobject]@{
            services = [pscustomobject][ordered]@{
                'lyrveil-backend'  = [pscustomobject]@{ image = 'lyrveil/backend:local'; build = $build }
                'lyrveil-frontend' = [pscustomobject]@{ image = 'lyrveil/frontend:local'; build = $build }
                'lyrveil-speech'   = [pscustomobject]@{ image = 'lyrveil/speech:local'; build = $build }
                'lyrveil-models'   = [pscustomobject]@{ image = 'lyrveil/backend:local'; profiles = @('tools') }
            }
        }
        $script:BuildContext = @{ ProjectName = 'lyrveil'; EnvPath = '.env'; ComposeFile = [string[]]@('compose.yaml') }

        function Invoke-CapturedBuild {
            # Runs Setup's Invoke-ProjectBuild on BuildProject and returns what it returned and the Text it printed.
            param([switch]$Rebuild)
            $items = @(InModuleScope Setup -Parameters @{ Context = $script:BuildContext; Project = $script:BuildProject; Rebuild = [bool]$Rebuild } {
                    param($Context, $Project, $Rebuild)
                    Invoke-ProjectBuild -Context $Context -Project $Project -Rebuild:$Rebuild 6>&1
                })
            $lines = @($items | Where-Object { $_ -isnot [bool] } | ForEach-Object { [string]$_ })
            return [pscustomobject]@{ Result = @($items | Where-Object { $_ -is [bool] })[-1]; Text = ($lines -join "`n") }
        }
    }

    BeforeEach {
        $script:Builds = New-Object System.Collections.Generic.List[string]
        $script:FailingBuild = ''
        Mock -ModuleName Setup Test-LocalImage { $false }
        Mock -ModuleName Setup Invoke-NativeShown {
            $line = $Argument -join ' '
            $script:Builds.Add($line)
            if ($script:FailingBuild -and $line -match $script:FailingBuild) { 1 } else { 0 }
        }
    }

    It 'builds the images that Lyrveil needs together, then the speech image alone' {
        $run = Invoke-CapturedBuild
        $run.Result | Should -BeTrue -Because $run.Text
        $script:Builds.Count | Should -Be 2
        $script:Builds[0] | Should -Match '--profile ai --profile tools --profile https build lyrveil-backend lyrveil-frontend lyrveil-https$'
        $script:Builds[1] | Should -Match '--profile ai --profile tools --profile https build lyrveil-speech$'
        $run.Text | Should -Match 'Images missing: lyrveil/backend:local, lyrveil/frontend:local'
        $run.Text | Should -Match 'Optional image: lyrveil/speech:local built'
    }

    It 'succeeds with a warning when the speech image cannot be built' {
        $script:FailingBuild = 'lyrveil-speech$'
        $run = Invoke-CapturedBuild -Rebuild
        $run.Result | Should -BeTrue
        $run.Text | Should -Match 'Images: built'
        $run.Text | Should -Match 'WARNING  lyrveil-speech: its image was not built \(docker compose build exited with 1, see the output above\)'
        $run.Text | Should -Not -Match 'FAILURE'
    }

    It 'fails when a needed image cannot be built, and does not go on to the speech image' {
        $script:FailingBuild = 'lyrveil-frontend lyrveil-https$'
        $run = Invoke-CapturedBuild
        $run.Result | Should -BeFalse
        $run.Text | Should -Match 'FAILURE  Image build: docker compose build exited with 1'
        $script:Builds.Count | Should -Be 1
    }

    It 'builds only the speech image when only that one is missing, as after an update' {
        Mock -ModuleName Setup Test-LocalImage { $Name -ne 'lyrveil/speech:local' }
        $run = Invoke-CapturedBuild
        $run.Result | Should -BeTrue
        $script:Builds.Count | Should -Be 1
        $script:Builds[0] | Should -Match 'build lyrveil-speech$'
    }

    It 'builds nothing when every image is there' {
        Mock -ModuleName Setup Test-LocalImage { $true }
        $run = Invoke-CapturedBuild
        $run.Result | Should -BeTrue
        $run.Text | Should -Match 'Images: all present'
        $script:Builds.Count | Should -Be 0
    }

    It 'leaves the missing speech image out of what start runs setup for' {
        Get-ServiceImage -Project $script:BuildProject | Should -Be @('lyrveil/backend:local', 'lyrveil/frontend:local')
        @(Get-BuiltService -Project $script:BuildProject -Optional | ForEach-Object { "$($_.Name) $($_.Image)" }) | Should -Be @('lyrveil-speech lyrveil/speech:local')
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
        Should -Invoke -ModuleName Lifecycle Copy-BackupToWindows -Times 1 -Exactly -ParameterFilter { -not $CopyOnly }
        $run.Text | Should -Not -Match 'WARNING'
    }

    It 'deletes no copy from the Windows folder with KeepBackups, as in a restore (T-DCK-15)' {
        Mock -ModuleName Lifecycle Test-DockerReachable { $true }
        Mock -ModuleName Lifecycle Get-ServiceContainer { @{} }
        Mock -ModuleName Lifecycle Copy-BackupToWindows { $null }
        Mock -ModuleName Lifecycle Invoke-NativeShown { 0 }
        $run = Invoke-Captured -Name 'Invoke-LyrveilStop' -Parameters @{ Root = $TestDrive; KeepBackups = $true }
        $run.Status | Should -Be 0 -Because $run.Text
        Should -Invoke -ModuleName Lifecycle Copy-BackupToWindows -Times 1 -Exactly -ParameterFilter { $CopyOnly }
    }
}

Describe 'Get-InstallationState' {
    It 'misses the downloader of an installation from before ADR 0107, so that start.cmd runs setup (T-MOD-09)' {
        $null = New-Item -ItemType File -Force -Path (Join-Path $TestDrive '.env')
        Mock -ModuleName Lifecycle Get-ProjectVolume { @() }
        Mock -ModuleName Lifecycle Get-ServiceImage { @() }
        Mock -ModuleName Lifecycle Invoke-NativeCapture { @{ Status = 0; Output = [string[]]@('0123456789ab') } }
        Mock -ModuleName Lifecycle Invoke-NativeCapture { @{ Status = 0; Output = [string[]]@() } } -ParameterFilter { $Argument -contains 'lyrveil-downloader' }
        $context = Resolve-LifecycleContext -Root $TestDrive -ProjectName 'lyrveil' -ComposeFile @('compose.yaml')
        $state = InModuleScope Lifecycle -Parameters @{ Context = $context; Project = $script:Project } {
            param($Context, $Project)
            Get-InstallationState -Context $Context -Project $Project
        }
        $state.Missing | Should -Be @('container lyrveil-downloader')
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
            'lyrveil-speech'       = [pscustomobject]@{ State = 'running'; Health = 'healthy' }
            'lyrveil-llm'          = [pscustomobject]@{ State = 'running'; Health = 'healthy' }
            'lyrveil-image'        = [pscustomobject]@{ State = 'exited'; Health = '' }
            'lyrveil-downloader'   = [pscustomobject]@{ State = 'created'; Health = '' }
        }
    }

    It 'reports the orchestrator as started by start.cmd, and the runtimes and the downloader as started by it' {
        Mock -ModuleName Lifecycle Get-ServiceContainer { $script:Healthy }
        $report = Get-LyrveilStatus -Context $script:Context
        $report.ready | Should -BeTrue
        $started = @{}
        foreach ($service in $report.services) { $started[$service.name] = $service.started_by_start }
        $started.Keys | Sort-Object | Should -Be @('lyrveil-backend', 'lyrveil-downloader', 'lyrveil-frontend', 'lyrveil-image', 'lyrveil-llm', 'lyrveil-orchestrator', 'lyrveil-speech')
        @('lyrveil-backend', 'lyrveil-orchestrator', 'lyrveil-frontend', 'lyrveil-speech' | ForEach-Object { $started[$_] }) | Should -Be @($true, $true, $true, $true)
        @('lyrveil-llm', 'lyrveil-image', 'lyrveil-downloader' | ForEach-Object { $started[$_] }) | Should -Be @($false, $false, $false)
        @($report.warnings).Count | Should -Be 4
        $report.warnings | Should -Not -Match 'P02|comes with'
    }

    It 'lists the HTTPS service only while it is on, as started by start.cmd, and is ready without it' {
        Mock -ModuleName Lifecycle Get-ServiceContainer { $script:Healthy }
        Mock -ModuleName Lifecycle Get-ComposeProject { Get-SecureProject }
        $report = Get-LyrveilStatus -Context $script:Context
        $report.ready | Should -BeTrue
        $https = @($report.services | Where-Object { $_.name -eq 'lyrveil-https' })
        $https.Count | Should -Be 1
        $https[0].state | Should -Be 'missing'
        $https[0].started_by_start | Should -BeTrue
        $https[0].optional | Should -BeTrue
    }

    It 'is not ready while the orchestrator is not healthy, even when the app answers' {
        $script:Healthy['lyrveil-orchestrator'] = [pscustomobject]@{ State = 'exited'; Health = 'unhealthy' }
        Mock -ModuleName Lifecycle Get-ServiceContainer { $script:Healthy }
        $report = Get-LyrveilStatus -Context $script:Context
        $report.app_answers | Should -BeTrue
        $report.ready | Should -BeFalse
    }

    It 'is ready without the speech service, which it reports as optional (T-VOC-03)' {
        $script:Healthy.Remove('lyrveil-speech')
        Mock -ModuleName Lifecycle Get-ServiceContainer { $script:Healthy }
        $report = Get-LyrveilStatus -Context $script:Context
        $report.ready | Should -BeTrue
        @($report.services | Where-Object { $_.optional } | ForEach-Object { "$($_.name) $($_.state)" }) | Should -Be @('lyrveil-speech missing')
    }

    It 'prints the runtimes as started by the orchestrator, and no stale phase' {
        Mock -ModuleName Lifecycle Test-DockerReachable { $true }
        Mock -ModuleName Lifecycle Get-ServiceContainer { $script:Healthy }
        $run = Invoke-Captured -Name 'Invoke-LyrveilStatus' -Parameters @{ Root = $TestDrive }
        $run.Status | Should -Be 0 -Because $run.Text
        $run.Text | Should -Match '(?m)^  lyrveil-orchestrator\s+running, healthy$'
        $run.Text | Should -Match '(?m)^  lyrveil-image\s+exited \(started by the orchestrator when it needs it\)$'
        $run.Text | Should -Match '(?m)^  lyrveil-downloader\s+created \(started by the orchestrator when it needs it\)$'
        $run.Text | Should -Match '(?m)^  lyrveil-speech\s+running, healthy \(optional\)$'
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
            ($Argument -join ' ') -match '--profile ai --profile tools --profile https build lyrveil-https$'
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
