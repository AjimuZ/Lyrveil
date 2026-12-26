# Tests of scripts/lib/Models.psm1 that need no Docker (T-MOD-11): each choice of profiles reaches the download tool as
# an option of its own, for the plan and for the download, nothing is downloaded before a yes, and two choices at once
# are refused before any Docker call. Every Docker call is a mock, so nothing reaches an installation. The real tool and
# its container have tests/docker/Models.Tests.ps1.

BeforeAll {
    Set-StrictMode -Version Latest
    Import-Module (Resolve-Path (Join-Path $PSScriptRoot '..\..\scripts\lib\Models.psm1')).Path -Force

    function Invoke-ModelsCommand {
        # Runs the models command with Arguments on the reduced tier, and returns its Status and the Text it printed.
        param([string[]]$Arguments = @())
        $items = @(Invoke-LyrveilModel -Root $TestDrive -Argument $Arguments -Tier 'reduced' 6>&1)
        $status = @($items | Where-Object { $_ -is [int] })
        $lines = @($items | Where-Object { $_ -isnot [int] } | ForEach-Object { [string]$_ })
        return [pscustomobject]@{ Status = $status[-1]; Text = ($lines -join "`n") }
    }

    # What the tool prints for "plan", with one profile that is not there.
    $script:PlanText = @{
        tier     = 'reduced'
        defaults = @('text-model', 'image-model')
        profiles = @(@{
                id = 'look-model'; kind = 'vision'; display_name = 'Test look-model'; file = 'vision/look-model/model.onnx'
                bytes = 467460978; license = 'Apache-2.0'; license_url = 'https://example.org/license'
                min_tier = 'reduced'; above_tier = $false; state = 'missing'; partial_bytes = 0
            })
    } | ConvertTo-Json -Depth 4 -Compress
}

Describe 'Invoke-LyrveilModel' {
    BeforeEach {
        $script:ToolCalls = New-Object System.Collections.Generic.List[string]
        Mock -ModuleName Models Test-DockerReachable { $true }
        Mock -ModuleName Models Get-ComposeProject { [pscustomobject]@{} }
        Mock -ModuleName Models Test-ModelPrerequisite { $true }
        Mock -ModuleName Models Read-Confirmation { $true }
        Mock -ModuleName Models Invoke-ModelTool {
            $script:ToolCalls.Add($ToolArgument -join ' ')
            return @{ Status = 0; Output = [string[]]@($script:PlanText) }
        }
    }

    It 'asks the tool for <Expected>' -ForEach @(
        @{ Options = @('-Vision'); Expected = '--vision' }
        @{ Options = @('-Speech'); Expected = '--speech' }
        @{ Options = @('-All'); Expected = '--all' }
        @{ Options = @('-Model', 'look-model'); Expected = '--model look-model' }
    ) {
        $run = Invoke-ModelsCommand -Arguments $Options
        $run.Status | Should -Be 0 -Because $run.Text
        $script:ToolCalls -join ';' | Should -BeExactly "plan --tier reduced $Expected;download --tier reduced --accept-licenses $Expected"
    }

    It 'shows the size and the license of the vision profile, and downloads nothing without a yes' {
        Mock -ModuleName Models Read-Confirmation { $false }
        $run = Invoke-ModelsCommand -Arguments @('-Vision')
        $run.Status | Should -Be 5 -Because $run.Text
        $run.Text | Should -Match 'look-model: Test look-model, 0\.47 GB, to vision/look-model/model\.onnx'
        $run.Text | Should -Match 'License: Apache-2\.0, https://example\.org/license'
        $script:ToolCalls -join ';' | Should -BeExactly 'plan --tier reduced --vision'
    }

    It 'refuses -Vision with <Other> before any Docker call' -ForEach @(
        @{ Other = '-Speech' }
        @{ Other = '-All' }
        @{ Other = '-List' }
        @{ Other = '-Verify' }
    ) {
        $run = Invoke-ModelsCommand -Arguments @('-Vision', $Other)
        $run.Status | Should -Be 1
        $run.Text | Should -Match '-Speech, -Vision and -All exclude each other'
        Should -Invoke -ModuleName Models Test-DockerReachable -Times 0 -Exactly
        $script:ToolCalls.Count | Should -Be 0
    }
}
