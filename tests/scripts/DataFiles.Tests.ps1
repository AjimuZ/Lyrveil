# Tests of scripts/lib/DataFiles.psm1 and scripts/lib/ToolContainer.psm1 that need no Docker: the one-off containers
# have no network and mount the Windows folder read-only, the backup folder comes from LYRVEIL_BACKUP_DIR and the number
# of its copies from LYRVEIL_BACKUP_KEEP, or both from the defaults, the backup copy of start and stop passes that
# number on and turns an invalid value into a warning, import-model and restore refuse a wrong argument, extension or
# name before any Docker call, and the stop of a restore keeps every copy.

BeforeAll {
    Set-StrictMode -Version Latest
    $script:Module = (Resolve-Path (Join-Path $PSScriptRoot '..\..\scripts\lib\DataFiles.psm1')).Path
    Import-Module $script:Module -Force
    # DataFiles.psm1 has loaded ToolContainer.psm1; without -Force its instance is reused and only made visible here.
    Import-Module (Join-Path $PSScriptRoot '..\..\scripts\lib\ToolContainer.psm1')
    $script:Root = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path

    function Invoke-Captured {
        # Runs the command Name with Parameters and returns its Status and the Text it printed with Write-Host.
        param([string]$Name, [hashtable]$Parameters)
        $items = @(& $Name @Parameters 6>&1)
        $status = @($items | Where-Object { $_ -is [int] })
        $lines = @($items | Where-Object { $_ -isnot [int] } | ForEach-Object { [string]$_ })
        return [pscustomobject]@{ Status = $status[-1]; Text = ($lines -join "`n") }
    }
}

Describe 'Get-ToolContainerArgument' {
    It 'runs the tool with no network, a read-only root, no capability and a read-only Windows folder' {
        $mounts = @(
            @{ Type = 'bind'; Source = 'C:\Users\someone\My models'; Target = '/import'; ReadOnly = $true },
            @{ Type = 'volume'; Source = 'lyrveil-test-models'; Target = '/models'; ReadOnly = $false }
        )
        $arguments = Get-ToolContainerArgument -Image 'lyrveil/backend:test' -Mount $mounts -Module 'lyrveil.tools.import_model' -ToolArgument @('/import/a.gguf')
        $line = $arguments -join ' '
        $line | Should -Match '^run --rm --pull never --network none --read-only --tmpfs /tmp --cap-drop ALL --security-opt no-new-privileges:true --user 10001:10001 '
        $arguments | Should -Contain 'type=bind,source=C:\Users\someone\My models,target=/import,readonly'
        $arguments | Should -Contain 'type=volume,source=lyrveil-test-models,target=/models'
        $line | Should -Match '--entrypoint python lyrveil/backend:test -m lyrveil\.tools\.import_model /import/a\.gguf$'
        @($arguments | Where-Object { $_ -eq '--network' }).Length | Should -Be 1
    }
}

Describe 'Get-BackupFolder' {
    It 'uses %USERPROFILE%\Documents\Lyrveil\backups without a .env or with an empty value' {
        $expected = Join-Path $env:USERPROFILE 'Documents\Lyrveil\backups'
        Get-BackupFolder -EnvPath (Join-Path $TestDrive 'absent.env') | Should -Be $expected
        $empty = Join-Path $TestDrive 'empty.env'
        Set-Content -LiteralPath $empty -Value 'LYRVEIL_BACKUP_DIR=' -Encoding Ascii
        Get-BackupFolder -EnvPath $empty | Should -Be $expected
    }

    It 'uses LYRVEIL_BACKUP_DIR with its variables expanded' {
        $file = Join-Path $TestDrive 'set.env'
        Set-Content -LiteralPath $file -Value @('LYRVEIL_HTTP_PORT=4200', 'LYRVEIL_BACKUP_DIR=%TEMP%\lyrveil-backups\') -Encoding Ascii
        Get-BackupFolder -EnvPath $file | Should -Be ([System.IO.Path]::GetFullPath((Join-Path $env:TEMP 'lyrveil-backups')))
    }

    It 'refuses a relative folder and one that a mount cannot carry' {
        $file = Join-Path $TestDrive 'relative.env'
        Set-Content -LiteralPath $file -Value 'LYRVEIL_BACKUP_DIR=backups' -Encoding Ascii
        { Get-BackupFolder -EnvPath $file } | Should -Throw '*absolute folder on a drive*'
        Set-Content -LiteralPath $file -Value 'LYRVEIL_BACKUP_DIR=D:\a,b' -Encoding Ascii
        { Get-BackupFolder -EnvPath $file } | Should -Throw '*without a comma*'
    }
}

Describe 'Get-BackupKeep' {
    It 'keeps 14 copies without a .env or with an empty value' {
        Get-BackupKeep -EnvPath (Join-Path $TestDrive 'absent.env') | Should -Be 14
        $empty = Join-Path $TestDrive 'empty-keep.env'
        Set-Content -LiteralPath $empty -Value 'LYRVEIL_BACKUP_KEEP=' -Encoding Ascii
        Get-BackupKeep -EnvPath $empty | Should -Be 14
    }

    It 'reads a whole number, where 0 keeps every copy, and refuses anything else' {
        $file = Join-Path $TestDrive 'keep.env'
        foreach ($case in @(@{ Text = '30'; Keep = 30 }, @{ Text = '"7"'; Keep = 7 }, @{ Text = '0'; Keep = 0 })) {
            Set-Content -LiteralPath $file -Value "LYRVEIL_BACKUP_KEEP=$($case.Text)" -Encoding Ascii
            Get-BackupKeep -EnvPath $file | Should -BeExactly $case.Keep
        }
        foreach ($text in @('-1', 'all', '2.5', '12345')) {
            Set-Content -LiteralPath $file -Value "LYRVEIL_BACKUP_KEEP=$text" -Encoding Ascii
            { Get-BackupKeep -EnvPath $file } | Should -Throw '*whole number from 0 to 9999*' -Because $text
        }
    }
}

Describe 'Export-LyrveilBackup' {
    It 'tells the container how many copies stay in the Windows folder' {
        Mock -ModuleName ToolContainer Invoke-ToolContainer { 0 }
        Export-LyrveilBackup -Image 'lyrveil/backend:test' -DataVolume 'lyrveil-test-data' -Folder "$TestDrive" -Keep 14 | Should -Be 0
        Should -Invoke -ModuleName ToolContainer Invoke-ToolContainer -Times 1 -Exactly -ParameterFilter {
            ($Argument -join ' ') -match '-m lyrveil\.cli export-backups /export --keep 14$'
        }
    }

    It 'tells the container to delete nothing with CopyOnly' {
        Mock -ModuleName ToolContainer Invoke-ToolContainer { 0 }
        Export-LyrveilBackup -Image 'lyrveil/backend:test' -DataVolume 'lyrveil-test-data' -Folder "$TestDrive" -Keep 14 -CopyOnly | Should -Be 0
        Should -Invoke -ModuleName ToolContainer Invoke-ToolContainer -Times 1 -Exactly -ParameterFilter {
            ($Argument -join ' ') -match '-m lyrveil\.cli export-backups /export --keep 14 --copy-only$'
        }
    }
}

Describe 'Copy-BackupToWindows' {
    It 'returns an invalid LYRVEIL_BACKUP_DIR as a warning reason, without throwing' {
        # The folder is resolved first, so this case ends before any Docker call.
        $file = Join-Path $TestDrive 'invalid.env'
        Set-Content -LiteralPath $file -Value 'LYRVEIL_BACKUP_DIR=backups' -Encoding Ascii
        $context = @{ InstallationEnvPath = $file }
        $reason = Copy-BackupToWindows -Context $context 6>$null
        $reason | Should -Match '^not copied: LYRVEIL_BACKUP_DIR .* must be an absolute folder on a drive'
    }

    It 'returns an invalid LYRVEIL_BACKUP_KEEP as a warning reason, and copies and deletes nothing' {
        Mock -ModuleName ToolContainer Export-LyrveilBackup { throw 'No copy was expected.' }
        $file = Join-Path $TestDrive 'invalid-keep.env'
        Set-Content -LiteralPath $file -Value 'LYRVEIL_BACKUP_KEEP=few' -Encoding Ascii
        $reason = Copy-BackupToWindows -Context @{ InstallationEnvPath = $file } -Folder "$TestDrive" 6>$null
        $reason | Should -Match '^not copied: LYRVEIL_BACKUP_KEEP .* must be a whole number from 0 to 9999'
    }
}

Describe 'Get-ModelImportFolder' {
    It 'sends a .gguf to llm and a .safetensors to image/checkpoints' {
        Get-ModelImportFolder -Name 'custom-12b.Q4_K_M.gguf' 6>$null | Should -Be 'llm'
        Get-ModelImportFolder -Name 'my_checkpoint.safetensors' 6>$null | Should -Be 'image/checkpoints'
    }

    It 'refuses other extensions and names outside the pattern' {
        foreach ($name in @('model.bin', 'model.GGUF', 'with space.gguf', '.gguf', ('a' * 129) + '.gguf')) {
            Get-ModelImportFolder -Name $name 6>$null | Should -BeNullOrEmpty -Because $name
        }
    }
}

Describe 'Invoke-LyrveilRestore' {
    It 'keeps every copy in the Windows folder until the backup is restored (T-DCK-15)' {
        # The stop can bring a new backup into the folder, and the file to restore can then be the oldest one there.
        Mock -ModuleName DataFiles Test-DockerReachable { $true }
        Mock -ModuleName DataFiles Get-ComposeProject { [pscustomobject]@{} }
        Mock -ModuleName DataFiles Get-ToolTarget { @{ Volume = 'lyrveil-test-data'; Image = 'lyrveil/backend:test' } }
        Mock -ModuleName DataFiles Read-Confirmation { $true }
        Mock -ModuleName DataFiles Invoke-ToolContainer { 0 }
        Mock -ModuleName DataFiles Invoke-LyrveilStop { 0 }
        Mock -ModuleName DataFiles Invoke-LyrveilStart { 0 }
        $file = Join-Path $TestDrive 'lyrveil-20261107T120000Z.tar'
        Set-Content -LiteralPath $file -Value 'x' -Encoding Ascii
        $run = Invoke-Captured -Name 'Invoke-LyrveilRestore' -Parameters @{ Root = $script:Root; Argument = @($file) }
        $run.Status | Should -Be 0 -Because $run.Text
        Should -Invoke -ModuleName DataFiles Invoke-LyrveilStop -Times 1 -Exactly -ParameterFilter { $KeepBackups }
        Should -Invoke -ModuleName DataFiles Invoke-LyrveilStart -Times 1 -Exactly
    }
}

Describe 'Refusals before any Docker call' {
    BeforeAll {
        Mock -ModuleName DataFiles Test-DockerReachable { throw 'No Docker call was expected.' }
        Mock -ModuleName DataFiles Invoke-ToolContainer { throw 'No container was expected.' }
        $script:Folder = Join-Path $TestDrive 'files'
        $null = New-Item -ItemType Directory -Force -Path $script:Folder
        foreach ($name in @('model.bin', 'with space.gguf', 'lyrveil-20261107T120000Z.tar')) {
            Set-Content -LiteralPath (Join-Path $script:Folder $name) -Value 'x' -Encoding Ascii
        }
    }

    It 'import-model refuses another extension, a name outside the pattern, a missing file and a wrong argument count' {
        foreach ($case in @(
                @{ Argument = @((Join-Path $script:Folder 'model.bin')); Text = 'only \.gguf and \.safetensors' },
                @{ Argument = @((Join-Path $script:Folder 'with space.gguf')); Text = 'the name must match' },
                @{ Argument = @((Join-Path $script:Folder 'absent.gguf')); Text = 'is not a file' },
                @{ Argument = @(); Text = 'Usage: scripts\\lyrveil\.cmd import-model <file>' },
                @{ Argument = @('-Force'); Text = "unknown argument '-Force'" }
            )) {
            $run = Invoke-Captured -Name 'Invoke-LyrveilImportModel' -Parameters @{ Root = $script:Root; Argument = $case.Argument }
            $run.Status | Should -Be 1 -Because $run.Text
            $run.Text | Should -Match $case.Text
        }
    }

    It 'restore refuses a missing file and a wrong argument count' {
        $two = @((Join-Path $script:Folder 'lyrveil-20261107T120000Z.tar'), (Join-Path $script:Folder 'model.bin'))
        foreach ($case in @(
                @{ Argument = @((Join-Path $script:Folder 'absent.tar')); Text = 'is not a file' },
                @{ Argument = $two; Text = 'Usage: scripts\\lyrveil\.cmd restore <file>' }
            )) {
            $run = Invoke-Captured -Name 'Invoke-LyrveilRestore' -Parameters @{ Root = $script:Root; Argument = $case.Argument }
            $run.Status | Should -Be 1 -Because $run.Text
            $run.Text | Should -Match $case.Text
        }
    }

    It 'backup takes no argument' {
        $run = Invoke-Captured -Name 'Invoke-LyrveilBackup' -Parameters @{ Root = $script:Root; Argument = @('-Now') }
        $run.Status | Should -Be 1
        $run.Text | Should -Match "unknown argument '-Now'"
    }
}
