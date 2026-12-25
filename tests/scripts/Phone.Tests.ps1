# Tests of scripts/lib/Phone.psm1 and scripts/lib/HomeNetwork.psm1, and of the edit of the .env in scripts/lib/Setup.psm1,
# that need no Docker (T-VOC-01): the command asks once, writes only what is missing, leaves everything as it was when a
# step fails, repairs a cut run, never prints the key, and start treats every problem of the HTTPS service as a warning.
# Every Docker call is a mock and the .env is a file of Pester's temporary drive, so nothing reaches an installation.

BeforeAll {
    Set-StrictMode -Version Latest
    Import-Module (Resolve-Path (Join-Path $PSScriptRoot '..\..\scripts\lib\Phone.psm1')).Path -Force
    # Phone.psm1 has loaded these; without -Force their instances are reused and only made visible here.
    Import-Module (Join-Path $PSScriptRoot '..\..\scripts\lib\Lifecycle.psm1')
    Import-Module (Join-Path $PSScriptRoot '..\..\scripts\lib\Setup.psm1')
    Import-Module (Join-Path $PSScriptRoot '..\..\scripts\lib\HomeNetwork.psm1')

    $script:Fingerprint = 'AB:CD:EF'
    $script:Key = '0123456789abcdef' * 4

    function Invoke-Captured {
        # Runs the command Name with Parameters and returns its Status and the Text it printed with Write-Host.
        param([string]$Name, [hashtable]$Parameters)
        $items = @(& $Name @Parameters 6>&1)
        $status = @($items | Where-Object { $_ -is [int] })
        $lines = @($items | Where-Object { $_ -isnot [int] } | ForEach-Object { [string]$_ })
        return [pscustomobject]@{ Status = $status[-1]; Text = ($lines -join "`n") }
    }

    function Get-FakeProject {
        # Returns the resolved Compose project whose backend gets the values of the .env at Path, as env_file gives them.
        param([string]$Path)
        $environment = [ordered]@{}
        foreach ($line in [System.IO.File]::ReadAllLines($Path)) {
            if ($line -match '^([A-Z_]+)=(.*)$') { $environment[$Matches[1]] = $Matches[2] }
        }
        return [pscustomobject]@{
            services = [pscustomobject][ordered]@{
                'lyrveil-frontend' = [pscustomobject]@{ ports = @([pscustomobject]@{ target = 8080; published = '4200' }) }
                'lyrveil-backend'  = [pscustomobject]@{ environment = [pscustomobject]$environment }
                'lyrveil-https'    = [pscustomobject]@{ image = 'lyrveil/https:local' }
            }
        }
    }

    function Get-Report {
        # Returns a report of Invoke-CertificateTool with State, or with Problem.
        param([string]$State, [string]$Problem = '')
        if ($Problem) { return @{ Problem = $Problem; State = ''; Fingerprint = ''; ExpiresOn = '' } }
        if ($State -eq 'missing') { return @{ Problem = ''; State = $State; Fingerprint = ''; ExpiresOn = '' } }
        return @{ Problem = ''; State = $State; Fingerprint = $script:Fingerprint; ExpiresOn = '2029-03-24' }
    }

    function Enable-FakeSecurePage {
        # Makes HTTPS work at the address of $script:World, as a start or a restart of the real services does.
        $address = $script:World.Address
        $script:World.Containers = @{ 'lyrveil-backend' = $script:Running; 'lyrveil-https' = $script:Running }
        $script:World.Answer = [pscustomobject]@{ https = 'ready'; http_url = "http://${address}:4200"; https_url = "https://${address}:4243" }
    }

    $script:Running = [pscustomobject]@{ State = 'running'; Health = 'healthy' }
}

Describe 'ConvertTo-LanAddress' {
    It 'makes <Expected> of the computer name <Name>' -ForEach @(
        @{ Name = 'HOME-PC'; Expected = 'home-pc.local' }
        @{ Name = 'desktop-1a2b3c4d5e6f'; Expected = 'desktop-1a2b3c4d5e6f.local' }
        @{ Name = 'my_pc'; Expected = '' }
        @{ Name = '-pc'; Expected = '' }
        @{ Name = "caff$([char]0x00E8)"; Expected = '' }
        @{ Name = 'a' * 64; Expected = '' }
    ) {
        ConvertTo-LanAddress -ComputerName $Name | Should -BeExactly $Expected
    }
}

Describe 'Edit-EnvironmentFile' {
    BeforeEach {
        $script:File = Join-Path $TestDrive 'edit.env'
        $script:Utf8 = New-Object System.Text.UTF8Encoding($false)
        # A comment with an accent, Windows line endings, a commented variable and no newline at the end.
        $script:Before = "# perch$([char]0x00E9)`r`nLYRVEIL_BIND_ADDRESS=127.0.0.1`r`n#LYRVEIL_HTTPS_PORT=1`r`nLYRVEIL_CONTROL_TOKEN=abc"
        [System.IO.File]::WriteAllText($script:File, $script:Before, $script:Utf8)
    }

    It 'changes the named lines, adds the missing ones at the end and keeps every other byte' {
        Edit-EnvironmentFile -Path $script:File -Value ([ordered]@{ LYRVEIL_BIND_ADDRESS = '0.0.0.0'; LYRVEIL_HTTPS_PORT = '4243' })
        $expected = $script:Before.Replace('127.0.0.1', '0.0.0.0') + "`r`nLYRVEIL_HTTPS_PORT=4243`r`n"
        $bytes = [System.IO.File]::ReadAllBytes($script:File)
        [System.BitConverter]::ToString($bytes) | Should -Be ([System.BitConverter]::ToString($script:Utf8.GetBytes($expected)))
        Test-Path -LiteralPath "$script:File.setup-tmp" | Should -BeFalse
    }

    It 'keeps the line endings of a file that uses only line feeds' {
        [System.IO.File]::WriteAllText($script:File, "A=1`nLYRVEIL_HTTPS_PORT=4243`n", $script:Utf8)
        Edit-EnvironmentFile -Path $script:File -Value ([ordered]@{ LYRVEIL_HTTPS_PORT = ''; LYRVEIL_LAN_ADDRESS = 'home-pc.local' })
        [System.IO.File]::ReadAllText($script:File) | Should -BeExactly "A=1`nLYRVEIL_HTTPS_PORT=`nLYRVEIL_LAN_ADDRESS=home-pc.local`n"
    }

    It 'keeps the access rights that setup gave to the file' {
        $file = Join-Path $TestDrive 'private.env'
        $null = Initialize-EnvironmentFile -Path $file -Example $script:File
        $before = (Get-Acl -LiteralPath $file).Sddl
        Edit-EnvironmentFile -Path $file -Value @{ LYRVEIL_HTTPS_PORT = '4243' }
        $acl = Get-Acl -LiteralPath $file
        $acl.Sddl | Should -Be $before
        $acl.AreAccessRulesProtected | Should -BeTrue
        @($acl.Access).Count | Should -Be 1
    }

    It 'gives the file to the current user only, also in a folder that passes no access on' {
        $folder = Join-Path $TestDrive 'closed'
        $null = New-Item -ItemType Directory -Path $folder
        $sid = [System.Security.Principal.WindowsIdentity]::GetCurrent().User.Value
        $null = icacls $folder '/inheritance:r' '/grant:r' "*${sid}:(F)" '*S-1-5-18:(F)'
        $file = Join-Path $folder 'private.env'
        $null = Initialize-EnvironmentFile -Path $file -Example $script:File
        $rules = @((Get-Acl -LiteralPath $file).Access)
        $rules.Count | Should -Be 1
        $rules[0].IdentityReference.Translate([System.Security.Principal.SecurityIdentifier]).Value | Should -Be $sid
    }

    It 'leaves the file as it was, and no copy of it, when a program holds it open' {
        $stream = [System.IO.File]::Open($script:File, 'Open', 'Read', 'Read')
        try {
            { Edit-EnvironmentFile -Path $script:File -Value @{ LYRVEIL_HTTPS_PORT = '4243' } } | Should -Throw
        }
        finally {
            $stream.Dispose()
        }
        [System.IO.File]::ReadAllText($script:File) | Should -BeExactly $script:Before
        Test-Path -LiteralPath "$script:File.setup-tmp" | Should -BeFalse
    }
}

Describe 'Invoke-CertificateTool' {
    BeforeAll { $script:Target = @{ Volume = 'test-data'; Image = 'lyrveil/backend:test' } }

    It 'reads the state with the data volume read-only' {
        Mock -ModuleName HomeNetwork Invoke-NativeCapture {
            @{ Status = 0; Output = [string[]]@('{"state": "expiring", "address": "home-pc.local", "fingerprint": "AB:CD:EF", "expires_at": "2029-03-24T10:00:00+00:00"}') }
        }
        $report = Invoke-CertificateTool -Target $script:Target -Command 'show' -Address 'home-pc.local'
        $report.Problem | Should -BeExactly ''
        $report.State | Should -Be 'expiring'
        $report.Fingerprint | Should -Be 'AB:CD:EF'
        $report.ExpiresOn | Should -Be '2029-03-24'
        Should -Invoke -ModuleName HomeNetwork Invoke-NativeCapture -Times 1 -Exactly -ParameterFilter {
            $line = $Argument -join ' '
            $line -match '--network none ' -and $line -match 'type=volume,source=test-data,target=/data,readonly ' -and
            $line -match '-m lyrveil\.tools\.lan_certificate show home-pc\.local$'
        }
    }

    It 'makes a certificate with the data volume writable, and reads a missing one as empty' {
        Mock -ModuleName HomeNetwork Invoke-NativeCapture {
            @{ Status = 0; Output = [string[]]@('{"state": "missing", "address": null, "fingerprint": null, "expires_at": null}') }
        }
        $report = Invoke-CertificateTool -Target $script:Target -Command 'make' -Address 'home-pc.local'
        $report.State | Should -Be 'missing'
        $report.Fingerprint + $report.ExpiresOn | Should -BeExactly ''
        Should -Invoke -ModuleName HomeNetwork Invoke-NativeCapture -Times 1 -Exactly -ParameterFilter {
            ($Argument -join ' ') -match 'type=volume,source=test-data,target=/data --entrypoint python .* make home-pc\.local$'
        }
    }

    It 'gives the reason of the tool, and names setup.cmd -Rebuild for an image without the tool' {
        Mock -ModuleName HomeNetwork Invoke-NativeCapture { @{ Status = 1; Output = [string[]]@('FAILURE  openssl req failed: no space') } }
        (Invoke-CertificateTool -Target $script:Target -Command 'make' -Address 'home-pc.local').Problem | Should -BeExactly 'openssl req failed: no space'
        Mock -ModuleName HomeNetwork Invoke-NativeCapture { @{ Status = 1; Output = [string[]]@('/usr/local/bin/python: No module named lyrveil.tools.lan_certificate') } }
        (Invoke-CertificateTool -Target $script:Target -Command 'show' -Address 'home-pc.local').Problem | Should -Match 'setup\.cmd -Rebuild'
        Mock -ModuleName HomeNetwork Invoke-NativeCapture { @{ Status = 125; Output = [string[]]@() } }
        (Invoke-CertificateTool -Target $script:Target -Command 'show' -Address 'home-pc.local').Problem | Should -Match 'exited with 125'
    }
}

Describe 'Invoke-HttpsStart' {
    BeforeEach {
        $script:EnvPath = Join-Path $TestDrive 'start.env'
        Set-Content -LiteralPath $script:EnvPath -Encoding Ascii -Value @('LYRVEIL_LAN_ADDRESS=home-pc.local', 'LYRVEIL_HTTPS_PORT=4243')
        $script:State = 'ready'
        Mock -ModuleName HomeNetwork Get-ToolTarget { @{ Volume = 'test-data'; Image = 'lyrveil/backend:test' } }
        Mock -ModuleName HomeNetwork Invoke-CertificateTool { Get-Report -State $script:State }
        Mock -ModuleName HomeNetwork Invoke-NativeShown { 0 }
        $context = Resolve-LifecycleContext -Root $TestDrive -ProjectName 'lyrveil-unit' -ComposeFile @('compose.yaml')
        $script:Parameters = @{ Context = $context; Project = (Get-FakeProject -Path $script:EnvPath); WaitSeconds = 120 }
    }

    It 'does nothing and prints nothing while HTTPS is off' {
        Set-Content -LiteralPath $script:EnvPath -Encoding Ascii -Value @('LYRVEIL_LAN_ADDRESS=home-pc.local', 'LYRVEIL_HTTPS_PORT=')
        $script:Parameters.Project = Get-FakeProject -Path $script:EnvPath
        @(Invoke-HttpsStart @script:Parameters 6>&1 | Where-Object { $_ }) | Should -BeNullOrEmpty
        Should -Invoke -ModuleName HomeNetwork Invoke-NativeShown -Times 0 -Exactly
        Should -Invoke -ModuleName HomeNetwork Invoke-CertificateTool -Times 0 -Exactly
    }

    It 'starts only the HTTPS service, from its built image, and waits for its health' {
        Invoke-HttpsStart @script:Parameters 6>$null | Should -BeNullOrEmpty
        Should -Invoke -ModuleName HomeNetwork Invoke-NativeShown -Times 1 -Exactly -ParameterFilter {
            ($Argument -join ' ') -match '-p lyrveil-unit .*--profile https up --detach --no-build --no-deps --wait --wait-timeout 120 lyrveil-https$'
        }
    }

    It 'does not start with a certificate that is <State>, and names the command that makes one' -ForEach @(
        @{ State = 'missing' }, @{ State = 'wrong_address' }, @{ State = 'expired' }
    ) {
        $script:State = $State
        Invoke-HttpsStart @script:Parameters 6>$null | Should -Match '^not started: .* Run scripts\\lyrveil\.cmd phone'
        Should -Invoke -ModuleName HomeNetwork Invoke-NativeShown -Times 0 -Exactly
    }

    It 'starts with a certificate that ends soon, and warns with the day' {
        $script:State = 'expiring'
        Invoke-HttpsStart @script:Parameters 6>$null | Should -Match 'ends on 2029-03-24'
        Should -Invoke -ModuleName HomeNetwork Invoke-NativeShown -Times 1 -Exactly
    }

    It 'returns a warning when the image was never built or the port is taken, and never throws' {
        Mock -ModuleName HomeNetwork Invoke-NativeShown { 1 }
        Invoke-HttpsStart @script:Parameters 6>$null | Should -Match 'did not start \(docker compose up exited with 1.*lyrveil\.cmd phone'
        Mock -ModuleName HomeNetwork Get-ToolTarget { throw 'docker is gone' }
        Invoke-HttpsStart @script:Parameters 6>$null | Should -BeExactly 'not started: docker is gone'
    }
}

Describe 'Invoke-LyrveilPhone' {
    BeforeEach {
        $script:Folder = Join-Path $TestDrive 'installation'
        $null = New-Item -ItemType Directory -Force -Path $script:Folder
        $script:EnvPath = Join-Path $script:Folder '.env'
        # What setup writes before the owner turns anything on, and what it is once the command has run.
        $script:Fresh = @('LYRVEIL_BIND_ADDRESS=127.0.0.1', 'LYRVEIL_HTTP_PORT=4200', 'LYRVEIL_LAN_ADDRESS=', 'LYRVEIL_LAN_KEY=', 'LYRVEIL_CONTROL_TOKEN=token')
        $script:Complete = @('LYRVEIL_BIND_ADDRESS=0.0.0.0', 'LYRVEIL_HTTP_PORT=4200', 'LYRVEIL_LAN_ADDRESS=home-pc.local', "LYRVEIL_LAN_KEY=$script:Key", 'LYRVEIL_HTTPS_PORT=4243')
        Set-Content -LiteralPath $script:EnvPath -Encoding Ascii -Value $script:Fresh

        # What the mocks read and change: the certificate, the image of the service, the containers and the app's answer.
        $script:World = @{
            State = 'missing'; ImageStatus = 0; Address = 'home-pc.local'; Answer = $null
            Containers = @{ 'lyrveil-backend' = $script:Running }
        }

        Mock -ModuleName Phone Test-DockerReachable { $true }
        Mock -ModuleName Phone Get-ComputerAddress { 'home-pc.local' }
        Mock -ModuleName Phone Get-ComposeProject { Get-FakeProject -Path $script:EnvPath }
        Mock -ModuleName Phone Get-ToolTarget { @{ Volume = 'test-data'; Image = 'lyrveil/backend:test' } }
        Mock -ModuleName Phone Invoke-CertificateTool { Get-Report -State $script:World.State } -ParameterFilter { $Command -eq 'show' }
        Mock -ModuleName Phone Invoke-CertificateTool { Get-Report -State 'ready' } -ParameterFilter { $Command -eq 'make' }
        Mock -ModuleName Phone Invoke-NativeCapture { @{ Status = $script:World.ImageStatus; Output = [string[]]@() } }
        Mock -ModuleName Phone Invoke-NativeShown { 0 }
        Mock -ModuleName Phone Get-ServiceContainer { $script:World.Containers }
        Mock -ModuleName Phone Get-HomeNetworkAnswer { $script:World.Answer }
        Mock -ModuleName Phone Read-Confirmation { $true }
        Mock -ModuleName Phone Invoke-LyrveilRestart { Enable-FakeSecurePage; 0 }
        Mock -ModuleName Phone Invoke-LyrveilStart { Enable-FakeSecurePage; 0 }
        Mock -ModuleName Phone Set-Clipboard { }
        $script:Phone = @{ Root = $script:Folder }
    }

    It 'turns HTTPS on from a fresh installation: one question, a certificate, four values, one restart' {
        $run = Invoke-Captured -Name 'Invoke-LyrveilPhone' -Parameters $script:Phone
        $run.Status | Should -Be 0 -Because $run.Text
        Should -Invoke -ModuleName Phone Read-Confirmation -Times 1 -Exactly
        Should -Invoke -ModuleName Phone Invoke-CertificateTool -Times 1 -Exactly -ParameterFilter { $Command -eq 'make' -and $Address -eq 'home-pc.local' }
        Should -Invoke -ModuleName Phone Invoke-LyrveilRestart -Times 1 -Exactly
        Should -Invoke -ModuleName Phone Invoke-LyrveilStart -Times 0 -Exactly

        $lines = @(Get-Content -LiteralPath $script:EnvPath)
        $lines | Should -Contain 'LYRVEIL_BIND_ADDRESS=0.0.0.0'
        $lines | Should -Contain 'LYRVEIL_LAN_ADDRESS=home-pc.local'
        $lines | Should -Contain 'LYRVEIL_HTTPS_PORT=4243'
        $lines | Should -Contain 'LYRVEIL_CONTROL_TOKEN=token'
        $key = @($lines | Where-Object { $_ -match '^LYRVEIL_LAN_KEY=[0-9a-f]{64}$' })
        $key.Count | Should -Be 1
        $run.Text | Should -Not -Match $key[0].Split('=')[1] -Because 'the key is a password'

        $run.Text | Should -Match '(?m)^  Address:      https://home-pc\.local:4243$'
        $run.Text | Should -Match "(?m)^  Fingerprint:  $script:Fingerprint$"
        $run.Text | Should -Match '(?m)^  Valid until:  2029-03-24$'
        $run.Text | Should -Match 'New-NetFirewallRule .*-LocalPort 4200,4243 '
        $run.Text | Should -Match 'http://home-pc\.local:4200/api/v1/lan/certificate'
        $run.Text | Should -Match '(?s)add a new icon .*Open the new icon and pair ' -Because 'on an iPhone each icon has a pairing of its own'
        $run.Text | Should -Match 'Impostazioni > Microfono dal telefono'
    }

    It 'changes nothing and exits 5 when the owner says no' {
        Mock -ModuleName Phone Read-Confirmation { $false }
        $run = Invoke-Captured -Name 'Invoke-LyrveilPhone' -Parameters $script:Phone
        $run.Status | Should -Be 5
        Get-Content -LiteralPath $script:EnvPath | Should -Be $script:Fresh
        Should -Invoke -ModuleName Phone Invoke-CertificateTool -Times 0 -Exactly -ParameterFilter { $Command -eq 'make' }
        Should -Invoke -ModuleName Phone Invoke-LyrveilRestart -Times 0 -Exactly
    }

    It 'asks nothing and touches nothing when HTTPS already works' {
        Set-Content -LiteralPath $script:EnvPath -Encoding Ascii -Value $script:Complete
        $script:World.State = 'ready'
        Enable-FakeSecurePage
        $run = Invoke-Captured -Name 'Invoke-LyrveilPhone' -Parameters $script:Phone
        $run.Status | Should -Be 0 -Because $run.Text
        $run.Text | Should -Match 'HTTPS for phones is on\.'
        foreach ($name in @('Read-Confirmation', 'Invoke-LyrveilRestart', 'Invoke-LyrveilStart', 'Invoke-NativeShown')) {
            Should -Invoke -ModuleName Phone $name -Times 0 -Exactly
        }
        Should -Invoke -ModuleName Phone Invoke-CertificateTool -Times 0 -Exactly -ParameterFilter { $Command -eq 'make' }
    }

    It 'adds only the port to an installation that already has access from the home network' {
        $lan = @('LYRVEIL_BIND_ADDRESS=192.168.1.20', 'LYRVEIL_HTTP_PORT=4200', 'LYRVEIL_LAN_ADDRESS=192.168.1.20', "LYRVEIL_LAN_KEY=$script:Key")
        Set-Content -LiteralPath $script:EnvPath -Encoding Ascii -Value $lan
        $script:World.Address = '192.168.1.20'
        $run = Invoke-Captured -Name 'Invoke-LyrveilPhone' -Parameters $script:Phone
        $run.Status | Should -Be 0 -Because $run.Text
        Get-Content -LiteralPath $script:EnvPath | Should -Be ($lan + 'LYRVEIL_HTTPS_PORT=4243')
        $run.Text | Should -Not -Match $script:Key
    }

    It 'finishes a run that was cut after the .env was written, with a start and no question' {
        Set-Content -LiteralPath $script:EnvPath -Encoding Ascii -Value $script:Complete
        $script:World.State = 'ready'
        # Everything runs, but the backend still has the old settings.
        $script:World.Containers = @{ 'lyrveil-backend' = $script:Running; 'lyrveil-https' = $script:Running }
        $script:World.Answer = [pscustomobject]@{ https = 'off'; http_url = 'http://home-pc.local:4200'; https_url = $null }
        $run = Invoke-Captured -Name 'Invoke-LyrveilPhone' -Parameters $script:Phone
        $run.Status | Should -Be 0 -Because $run.Text
        Should -Invoke -ModuleName Phone Read-Confirmation -Times 0 -Exactly
        Should -Invoke -ModuleName Phone Invoke-LyrveilStart -Times 1 -Exactly
    }

    It 'builds the image of the service when it was never built, and changes nothing when that fails' {
        $script:World.ImageStatus = 1
        Mock -ModuleName Phone Invoke-NativeShown { 17 }
        $run = Invoke-Captured -Name 'Invoke-LyrveilPhone' -Parameters $script:Phone
        $run.Status | Should -Be 1
        $run.Text | Should -Match 'Image:        lyrveil/https:local is built'
        Should -Invoke -ModuleName Phone Invoke-NativeShown -Times 1 -Exactly -ParameterFilter { ($Argument -join ' ') -match '--profile https build lyrveil-https$' }
        Should -Invoke -ModuleName Phone Invoke-CertificateTool -Times 0 -Exactly -ParameterFilter { $Command -eq 'make' }
        Get-Content -LiteralPath $script:EnvPath | Should -Be $script:Fresh
    }

    It 'leaves the .env as it was when the certificate cannot be made' {
        Mock -ModuleName Phone Invoke-CertificateTool { Get-Report -Problem 'openssl req failed: x' } -ParameterFilter { $Command -eq 'make' }
        $run = Invoke-Captured -Name 'Invoke-LyrveilPhone' -Parameters $script:Phone
        $run.Status | Should -Be 1
        $run.Text | Should -Match 'FAILURE  Certificate: not made: openssl req failed: x'
        Get-Content -LiteralPath $script:EnvPath | Should -Be $script:Fresh
        Should -Invoke -ModuleName Phone Invoke-LyrveilRestart -Times 0 -Exactly
    }

    It 'makes a new certificate and a new container <Why>, without a restart of Lyrveil' -ForEach @(
        @{ Why = 'with -Renew'; State = 'ready'; Argument = @('-Renew') }
        @{ Why = 'when the certificate ends soon'; State = 'expiring'; Argument = @() }
        @{ Why = 'when the certificate is for another address'; State = 'wrong_address'; Argument = @() }
    ) {
        Set-Content -LiteralPath $script:EnvPath -Encoding Ascii -Value $script:Complete
        $script:World.State = $State
        Enable-FakeSecurePage
        $script:Order = New-Object System.Collections.Generic.List[string]
        # The removed container is gone until the start.
        Mock -ModuleName Phone Invoke-NativeShown {
            $script:Order.Add('remove')
            $script:World.Containers = @{ 'lyrveil-backend' = $script:Running }
            0
        }
        Mock -ModuleName Phone Invoke-CertificateTool { $script:Order.Add('make'); Get-Report -State 'ready' } -ParameterFilter { $Command -eq 'make' }
        $run = Invoke-Captured -Name 'Invoke-LyrveilPhone' -Parameters ($script:Phone + @{ Argument = $Argument })
        $run.Status | Should -Be 0 -Because $run.Text
        $script:Order -join ', ' | Should -Be 'remove, make' -Because 'a run cut in between must not leave a service with the old certificate'
        Should -Invoke -ModuleName Phone Read-Confirmation -Times 1 -Exactly
        Should -Invoke -ModuleName Phone Invoke-NativeShown -Times 1 -Exactly -ParameterFilter { ($Argument -join ' ') -match '--profile https rm --stop --force lyrveil-https$' }
        Should -Invoke -ModuleName Phone Invoke-LyrveilStart -Times 1 -Exactly
        Should -Invoke -ModuleName Phone Invoke-LyrveilRestart -Times 0 -Exactly
        Get-Content -LiteralPath $script:EnvPath | Should -Be $script:Complete
    }

    It 'starts the service again with the old certificate when the new one cannot be made, unless it was stopped' {
        Set-Content -LiteralPath $script:EnvPath -Encoding Ascii -Value $script:Complete
        $script:World.State = 'expiring'
        Enable-FakeSecurePage
        Mock -ModuleName Phone Invoke-CertificateTool { Get-Report -Problem 'openssl req failed: x' } -ParameterFilter { $Command -eq 'make' }
        Mock -ModuleName Phone Invoke-HttpsStart { 'the certificate ends on 2029-03-24' }
        $run = Invoke-Captured -Name 'Invoke-LyrveilPhone' -Parameters $script:Phone
        $run.Status | Should -Be 1
        $run.Text | Should -Match 'FAILURE  Certificate: not made: openssl req failed: x'
        $run.Text | Should -Match 'WARNING  HTTPS for phones: the certificate ends on 2029-03-24'
        Should -Invoke -ModuleName Phone Invoke-HttpsStart -Times 1 -Exactly
        Get-Content -LiteralPath $script:EnvPath | Should -Be $script:Complete

        # A stopped Lyrveil has no frontend for the service to reach.
        $script:World.Containers = @{ 'lyrveil-https' = [pscustomobject]@{ State = 'exited'; Health = '' } }
        (Invoke-Captured -Name 'Invoke-LyrveilPhone' -Parameters $script:Phone).Status | Should -Be 1
        Should -Invoke -ModuleName Phone Invoke-HttpsStart -Times 1 -Exactly
    }

    It 'keeps the old certificate when the container cannot be removed' {
        Set-Content -LiteralPath $script:EnvPath -Encoding Ascii -Value $script:Complete
        Enable-FakeSecurePage
        Mock -ModuleName Phone Invoke-NativeShown { 9 }
        $run = Invoke-Captured -Name 'Invoke-LyrveilPhone' -Parameters ($script:Phone + @{ Argument = @('-Renew') })
        $run.Status | Should -Be 1
        $run.Text | Should -Match 'docker compose rm exited with 9'
        Should -Invoke -ModuleName Phone Invoke-CertificateTool -Times 0 -Exactly -ParameterFilter { $Command -eq 'make' }
    }

    It 'returns the status of a restart that fails, and 3 when only the HTTPS service does not work' {
        Mock -ModuleName Phone Invoke-LyrveilRestart { 2 }
        (Invoke-Captured -Name 'Invoke-LyrveilPhone' -Parameters $script:Phone).Status | Should -Be 2

        Set-Content -LiteralPath $script:EnvPath -Encoding Ascii -Value $script:Fresh
        Mock -ModuleName Phone Invoke-LyrveilRestart { 0 }
        $run = Invoke-Captured -Name 'Invoke-LyrveilPhone' -Parameters $script:Phone
        $run.Status | Should -Be 3
        $run.Text | Should -Match 'FAILURE  HTTPS for phones: https://home-pc\.local:4243 does not answer'
    }

    It 'copies the pairing link without showing it' {
        Set-Content -LiteralPath $script:EnvPath -Encoding Ascii -Value $script:Complete
        $script:World.State = 'ready'
        Enable-FakeSecurePage
        $run = Invoke-Captured -Name 'Invoke-LyrveilPhone' -Parameters ($script:Phone + @{ Argument = @('-CopyLink') })
        $run.Status | Should -Be 0 -Because $run.Text
        Should -Invoke -ModuleName Phone Set-Clipboard -Times 1 -Exactly -ParameterFilter {
            ($Value -join '') -ceq "https://home-pc.local:4243/api/v1/lan/pair/$script:Key"
        }
        $run.Text | Should -Not -Match $script:Key
    }

    It 'asks for an address when the computer name cannot be one, and takes it with -Address' {
        Mock -ModuleName Phone Get-ComputerAddress { '' }
        $run = Invoke-Captured -Name 'Invoke-LyrveilPhone' -Parameters $script:Phone
        $run.Status | Should -Be 1
        $run.Text | Should -Match 'phone -Address 192\.168\.1\.20'
        Should -Invoke -ModuleName Phone Read-Confirmation -Times 0 -Exactly

        $script:World.Address = '192.168.1.20'
        $run = Invoke-Captured -Name 'Invoke-LyrveilPhone' -Parameters ($script:Phone + @{ Argument = @('-Address', '192.168.1.20') })
        $run.Status | Should -Be 0 -Because $run.Text
        Get-Content -LiteralPath $script:EnvPath | Should -Contain 'LYRVEIL_LAN_ADDRESS=192.168.1.20'
        $run.Text | Should -Not -Match 'pair there again' -Because 'no phone used another address'
    }

    It 'says that the phones pair again when the address changes' {
        Set-Content -LiteralPath $script:EnvPath -Encoding Ascii -Value $script:Complete
        $script:World.State = 'wrong_address'
        $script:World.Address = '192.168.1.20'
        $run = Invoke-Captured -Name 'Invoke-LyrveilPhone' -Parameters ($script:Phone + @{ Argument = @('-Address', '192.168.1.20') })
        $run.Status | Should -Be 0 -Because $run.Text
        $run.Text | Should -Match 'those that open home-pc\.local open the new address instead, and pair there again'
        Get-Content -LiteralPath $script:EnvPath | Should -Contain "LYRVEIL_LAN_KEY=$script:Key"
    }

    It 'tells the state with -Status and changes nothing' {
        $run = Invoke-Captured -Name 'Invoke-LyrveilPhone' -Parameters ($script:Phone + @{ Argument = @('-Status') })
        $run.Status | Should -Be 0
        $run.Text | Should -Match '^HTTPS for phones: off\.'

        Set-Content -LiteralPath $script:EnvPath -Encoding Ascii -Value $script:Complete
        $script:World.State = 'expired'
        $run = Invoke-Captured -Name 'Invoke-LyrveilPhone' -Parameters ($script:Phone + @{ Argument = @('-Status') })
        $run.Status | Should -Be 0
        $run.Text | Should -Match '(?m)^  Certificate:  expired$'
        $run.Text | Should -Match '(?m)^  lyrveil-https: missing$'
        $run.Text | Should -Match 'WARNING  A phone cannot open the address now'

        $script:World.State = 'ready'
        Enable-FakeSecurePage
        $run = Invoke-Captured -Name 'Invoke-LyrveilPhone' -Parameters ($script:Phone + @{ Argument = @('-Status') })
        $run.Text | Should -Match 'PASS     Lyrveil answers at this address'
        $run.Text | Should -Not -Match $script:Key

        Get-Content -LiteralPath $script:EnvPath | Should -Be $script:Complete
        foreach ($name in @('Read-Confirmation', 'Invoke-LyrveilRestart', 'Invoke-LyrveilStart', 'Invoke-NativeShown')) {
            Should -Invoke -ModuleName Phone $name -Times 0 -Exactly
        }
    }

    It 'turns HTTPS off with -Off, keeps the access over HTTP, and restarts only a Lyrveil that runs' {
        Set-Content -LiteralPath $script:EnvPath -Encoding Ascii -Value $script:Complete
        Enable-FakeSecurePage
        $run = Invoke-Captured -Name 'Invoke-LyrveilPhone' -Parameters ($script:Phone + @{ Argument = @('-Off') })
        $run.Status | Should -Be 0 -Because $run.Text
        Get-Content -LiteralPath $script:EnvPath | Should -Be ($script:Complete[0..3] + 'LYRVEIL_HTTPS_PORT=')
        Should -Invoke -ModuleName Phone Invoke-NativeShown -Times 1 -Exactly -ParameterFilter { ($Argument -join ' ') -match 'rm --stop --force lyrveil-https$' }
        Should -Invoke -ModuleName Phone Invoke-LyrveilRestart -Times 1 -Exactly

        # The same on a stopped Lyrveil: no second restart.
        Set-Content -LiteralPath $script:EnvPath -Encoding Ascii -Value $script:Complete
        $script:World.Containers = @{ 'lyrveil-backend' = [pscustomobject]@{ State = 'exited'; Health = '' } }
        (Invoke-Captured -Name 'Invoke-LyrveilPhone' -Parameters ($script:Phone + @{ Argument = @('-Off') })).Status | Should -Be 0
        Should -Invoke -ModuleName Phone Invoke-LyrveilRestart -Times 1 -Exactly
    }

    It 'has nothing to turn off when HTTPS is off' {
        $run = Invoke-Captured -Name 'Invoke-LyrveilPhone' -Parameters ($script:Phone + @{ Argument = @('-Off') })
        $run.Status | Should -Be 0
        $run.Text | Should -Match 'already off'
        Should -Invoke -ModuleName Phone Read-Confirmation -Times 0 -Exactly
    }

    It 'refuses <Case> before any Docker call' -ForEach @(
        @{ Case = 'an unknown option'; Argument = @('-Now'); Text = "unknown argument '-Now'" }
        @{ Case = '-Status with another option'; Argument = @('-Status', '-Renew'); Text = 'used alone' }
        @{ Case = '-Off with another option'; Argument = @('-Off', '-CopyLink'); Text = 'used alone' }
        @{ Case = 'an address with a space'; Argument = @('-Address', 'home pc'); Text = '-Address takes' }
    ) {
        Mock -ModuleName Phone Test-DockerReachable { throw 'No Docker call was expected.' }
        $run = Invoke-Captured -Name 'Invoke-LyrveilPhone' -Parameters ($script:Phone + @{ Argument = $Argument })
        $run.Status | Should -Be 1
        $run.Text | Should -Match $Text
    }

    It 'exits 2 without a .env and without Docker' {
        Mock -ModuleName Phone Test-DockerReachable { $false }
        $run = Invoke-Captured -Name 'Invoke-LyrveilPhone' -Parameters $script:Phone
        $run.Status | Should -Be 2
        $run.Text | Should -Match 'Docker daemon: unreachable'
        Remove-Item -LiteralPath $script:EnvPath
        $run = Invoke-Captured -Name 'Invoke-LyrveilPhone' -Parameters $script:Phone
        $run.Status | Should -Be 2
        $run.Text | Should -Match 'Run setup\.cmd first'
    }
}
