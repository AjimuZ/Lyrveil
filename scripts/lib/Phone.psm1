# Runs "scripts\lyrveil.cmd phone": turns HTTPS for the phones of the home network on and off, and tells its state (ADR 0093).

Set-StrictMode -Version Latest

Import-Module (Join-Path $PSScriptRoot 'Lifecycle.psm1') -Force
# Lifecycle.psm1 has just loaded the next three. Importing them again without -Force reuses those instances and only
# makes their helpers visible here.
Import-Module (Join-Path $PSScriptRoot 'Setup.psm1')
Import-Module (Join-Path $PSScriptRoot 'ToolContainer.psm1')
Import-Module (Join-Path $PSScriptRoot 'HomeNetwork.psm1')
Import-Module (Join-Path $PSScriptRoot 'ConsolePrompt.psm1') -Force

$script:BackendService = 'lyrveil-backend'
$script:HttpsService = 'lyrveil-https'
$script:DataVolumeKey = 'lyrveil-data'
$script:HealthWaitSeconds = 120
$script:DefaultHttpPort = '4200'
# The port written when .env has none: the first of the two that HTTP does not use.
$script:SuggestedHttpsPorts = @('4243', '4244')
# The states of the certificate, in words for the owner (lyrveil.lan_certificate).
$script:StateWords = @{
    'missing'       = 'missing'
    'wrong_address' = 'made for another address'
    'expired'       = 'expired'
    'expiring'      = 'good, but it ends soon'
    'ready'         = 'good'
}

function ConvertTo-LanAddress {
    # Returns the name a computer called ComputerName has on the home network, "<name>.local" in lowercase, or '' when
    # ComputerName holds a character that a network name cannot hold, such as an underscore. Pure.
    [CmdletBinding()]
    [OutputType([string])]
    param([Parameter(Mandatory = $true)] [string]$ComputerName)

    $name = $ComputerName.ToLowerInvariant()
    if ($name -cnotmatch '^[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?$') { return '' }
    return "$name.local"
}

function Get-ComputerAddress {
    # Returns ConvertTo-LanAddress of this computer. The host name, unlike %COMPUTERNAME%, is not cut at 15 characters.
    [CmdletBinding()]
    [OutputType([string])]
    param()

    return (ConvertTo-LanAddress -ComputerName ([System.Net.Dns]::GetHostName()))
}

function Read-PhoneOption {
    # Returns the options of the phone command (see Read-CommandOption), or $null after printing why when an argument is
    # unknown, the address cannot be one, or -Status or -Off comes with another option.
    [CmdletBinding()]
    [OutputType([hashtable])]
    param([string[]]$Argument = @())

    $options = Read-CommandOption -Command 'phone' -Argument $Argument -Flag @('-Renew', '-CopyLink', '-Status', '-Off') -Valued @('-Address')
    if ($null -eq $options) { return $null }
    $given = @('Renew', 'CopyLink', 'Status', 'Off', 'Address' | Where-Object { $options[$_] })
    if (($options.Status -or $options.Off) -and $given.Length -gt 1) {
        Write-Host 'phone: -Status and -Off are used alone.'
        return $null
    }
    # The certificate tool judges the address. This only keeps text that no address holds away from the command line.
    if ($options.Address -and $options.Address -notmatch '^[A-Za-z0-9][A-Za-z0-9.-]*$') {
        Write-Host "phone: -Address takes this computer's name or IPv4 address on the home network, such as home-pc.local or 192.168.1.20."
        return $null
    }
    return $options
}

function Get-EnvironmentChange {
    <#
    Returns the variables that the .env lacks for HTTPS at Address, as an ordered dictionary from name to value, empty
    when it lacks none. Setting is the present one (see Get-HomeNetworkSetting). A key and a port that are there stay,
    and so does a bind address other than loopback, which the home network cannot reach.
    #>
    [CmdletBinding()]
    [OutputType([System.Collections.Specialized.OrderedDictionary])]
    param([Parameter(Mandatory = $true)] [hashtable]$Setting, [Parameter(Mandatory = $true)] [string]$Address)

    $change = [ordered]@{}
    if ($Setting.Address -ne $Address) { $change['LYRVEIL_LAN_ADDRESS'] = $Address }
    if (-not $Setting.Key) { $change['LYRVEIL_LAN_KEY'] = Get-RandomToken }
    if (-not $Setting.BindAddress -or $Setting.BindAddress -like '127.*') { $change['LYRVEIL_BIND_ADDRESS'] = '0.0.0.0' }
    if (-not $Setting.HttpsPort) {
        $change['LYRVEIL_HTTPS_PORT'] = @($script:SuggestedHttpsPorts | Where-Object { $_ -ne $Setting.HttpPort })[0]
    }
    return $change
}

function Write-PhonePlan {
    # Prints what the command is about to do. OldAddress is the LAN address of the .env, '' when it has none. The key is
    # named and never shown.
    [CmdletBinding()]
    param(
        [Parameter(Mandatory = $true)] [string]$Url,
        [Parameter(Mandatory = $true)] [System.Collections.IDictionary]$Change,
        [string]$OldAddress,
        [string]$MissingImage,
        [string]$CertificateState,
        [bool]$NewCertificate
    )

    Write-Host 'HTTPS for phones: this will be done'
    Write-Host "  Address:      $Url"
    if ($MissingImage) { Write-Host "  Image:        $MissingImage is built" }
    if ($NewCertificate) {
        $phones = if ($CertificateState -eq 'missing') { 'Each phone installs it once' } else { 'It replaces the one that is there, and each phone installs the new one' }
        Write-Host "  Certificate:  made on this computer, valid for more than two years. $phones"
    }
    foreach ($name in $Change.Keys) {
        $value = if ($name -eq 'LYRVEIL_LAN_KEY') { '(a new secret key)' } else { $Change[$name] }
        Write-Host "  .env:         $name=$value"
    }
    if ($OldAddress -and $Change.Contains('LYRVEIL_LAN_ADDRESS')) {
        Write-Host "  Phones:       those that open $OldAddress open the new address instead, and pair there again"
    }
    if ($Change.Count -gt 0) { Write-Host '  Lyrveil:      restarts, to read the new settings' }
}

function Get-PhoneAccess {
    <#
    Returns the answer of the running app about the home network (see Get-HomeNetworkAnswer) when HTTPS works: the
    service runs and is healthy, and the backend serves Url with a certificate that a phone takes. Returns $null
    otherwise, also when the backend still runs with older settings. Reads only.
    #>
    [CmdletBinding()]
    [OutputType([pscustomobject])]
    param(
        [Parameter(Mandatory = $true)] [hashtable]$Context,
        [Parameter(Mandatory = $true)] $Project,
        [Parameter(Mandatory = $true)] [string]$Url
    )

    $container = (Get-ServiceContainer -Context $Context)[$script:HttpsService]
    if ($null -eq $container -or $container.State -ne 'running' -or $container.Health -ne 'healthy') { return $null }
    $answer = Get-HomeNetworkAnswer -ProbeUrl (Get-AppUrl -Project $Project).ProbeUrl
    if (@('ready', 'expiring') -notcontains [string](Get-ObjectProperty -Object $answer -Name 'https')) { return $null }
    if ([string](Get-ObjectProperty -Object $answer -Name 'https_url') -ne $Url) { return $null }
    return $answer
}

function Write-PhoneGuide {
    # Prints the address, the certificate, the firewall command and what to do on each phone. Access is the answer of
    # Get-PhoneAccess, Certificate the report of Invoke-CertificateTool. The menus are the Italian ones of the phones.
    [CmdletBinding()]
    param(
        [Parameter(Mandatory = $true)] $Access,
        [Parameter(Mandatory = $true)] [hashtable]$Certificate,
        [Parameter(Mandatory = $true)] [hashtable]$Setting
    )

    $httpPort = if ($Setting.HttpPort) { $Setting.HttpPort } else { $script:DefaultHttpPort }
    # [char] keeps this file ASCII for PowerShell 5.1.
    $trust = "Attendibilit$([char]0x00E0) certificati"
    Write-Host ''
    Write-Host 'HTTPS for phones is on.'
    Write-Host "  Address:      $($Access.https_url)"
    Write-Host "  Fingerprint:  $($Certificate.Fingerprint)"
    Write-Host "  Valid until:  $($Certificate.ExpiresOn)"
    Write-Host ''
    Write-Host 'If a phone does not reach the address, let the home network in once, from a PowerShell window opened as administrator:'
    Write-Host "  New-NetFirewallRule -DisplayName 'Lyrveil (home network)' -Direction Inbound -Protocol TCP -LocalPort $httpPort,$($Setting.HttpsPort) -RemoteAddress LocalSubnet -Profile Private -Action Allow"
    Write-Host ''
    Write-Host 'On each phone, on the same Wi-Fi (docs/operations.md, Use from a phone):'
    Write-Host "  1. Download the certificate, on an iPhone with Safari: $($Access.http_url)/api/v1/lan/certificate"
    Write-Host '  2. iPhone: within 8 minutes, Impostazioni > Profilo scaricato > Installa.'
    Write-Host "     Then Impostazioni > Generali > Info > ${trust}: turn on the one called Lyrveil."
    Write-Host '     Android: in Impostazioni look for "certificato CA", then choose the file lyrveil.crt.'
    Write-Host "  3. Open $($Access.https_url), add a new icon to the Home Screen and delete an old one."
    Write-Host '  4. Open the new icon and pair the phone there: on an iPhone each icon has a pairing of its own.'
    Write-Host 'The app shows the same steps in Impostazioni > Microfono dal telefono.'
}

function Copy-PairingLink {
    # Puts the pairing link of the address Url on the clipboard and says so, without showing it. A clipboard that cannot
    # be reached prints a warning, because everything else is done.
    [CmdletBinding()]
    param([Parameter(Mandatory = $true)] [string]$Url, [Parameter(Mandatory = $true)] [string]$Key)

    Write-Host ''
    try {
        Set-Clipboard -Value "$Url/api/v1/lan/pair/$Key"
    }
    catch {
        Write-Host "WARNING  Pairing link: not copied ($($_.Exception.Message)). The key is LYRVEIL_LAN_KEY in .env"
        return
    }
    Write-Host 'The pairing link is on the clipboard. It opens your chats to whoever has it: paste it only where you alone read,'
    Write-Host 'and delete it there when the phone is paired.'
}

function Write-PhoneStatus {
    # Prints the state of HTTPS for phones for the settings Setting of Project. Reads only.
    [CmdletBinding()]
    param(
        [Parameter(Mandatory = $true)] [hashtable]$Context,
        [Parameter(Mandatory = $true)] $Project,
        [Parameter(Mandatory = $true)] [hashtable]$Setting,
        [Parameter(Mandatory = $true)] [hashtable]$Target
    )

    if (-not $Setting.HttpsPort -or -not $Setting.Address) {
        Write-Host 'HTTPS for phones: off. scripts\lyrveil.cmd phone turns it on.'
        return
    }
    $url = Get-HttpsUrl -Address $Setting.Address -Port $Setting.HttpsPort
    $certificate = Invoke-CertificateTool -Target $Target -Command 'show' -Address $Setting.Address
    $container = (Get-ServiceContainer -Context $Context)[$script:HttpsService]
    $service = if ($null -eq $container) { 'missing' } elseif ($container.Health) { "$($container.State), $($container.Health)" } else { $container.State }
    Write-Host 'HTTPS for phones: on in .env'
    Write-Host "  Address:      $url"
    if ($certificate.Problem) { Write-Host "  Certificate:  not read: $($certificate.Problem)" }
    else { Write-Host "  Certificate:  $($script:StateWords[$certificate.State])" }
    if ($certificate.Fingerprint) {
        Write-Host "  Fingerprint:  $($certificate.Fingerprint)"
        Write-Host "  Valid until:  $($certificate.ExpiresOn)"
    }
    Write-Host "  ${script:HttpsService}: $service"
    $incomplete = (Get-EnvironmentChange -Setting $Setting -Address $Setting.Address).Count -gt 0
    if ($incomplete -or $null -eq (Get-PhoneAccess -Context $Context -Project $Project -Url $url)) {
        Write-Host 'WARNING  A phone cannot open the address now. scripts\lyrveil.cmd phone repairs what is missing.'
    }
    else {
        Write-Host 'PASS     Lyrveil answers at this address.'
    }
}

function Invoke-PhoneOff {
    <#
    Turns HTTPS for phones off and returns the exit status of the command: empties LYRVEIL_HTTPS_PORT, removes the
    container of lyrveil-https and restarts Lyrveil when it runs, after one question. The certificate and the access
    over HTTP stay. Run holds the parameters of Invoke-LyrveilRestart.
    #>
    [CmdletBinding()]
    [OutputType([int])]
    param(
        [Parameter(Mandatory = $true)] [hashtable]$Context,
        [Parameter(Mandatory = $true)] [hashtable]$Setting,
        [Parameter(Mandatory = $true)] [hashtable]$Run
    )

    $containers = Get-ServiceContainer -Context $Context
    if (-not $Setting.HttpsPort -and $null -eq $containers[$script:HttpsService]) {
        Write-Host 'HTTPS for phones is already off.'
        return 0
    }
    $backend = $containers[$script:BackendService]
    $running = $null -ne $backend -and $backend.State -eq 'running'
    Write-Host 'HTTPS for phones is turned off: LYRVEIL_HTTPS_PORT in .env becomes empty and the service is removed.'
    if ($running -and $Setting.HttpsPort) { Write-Host 'Lyrveil restarts, to read the new settings.' }
    Write-Host 'Phones lose the microphone. The address over HTTP, its pairing and the certificate stay.'
    if (-not (Read-Confirmation -Question 'Do this now?')) {
        Write-Host 'Nothing was changed (exit status 5).'
        return 5
    }
    if ($Setting.HttpsPort -and -not (Save-PhoneSetting -Path $Context.InstallationEnvPath -Change @{ LYRVEIL_HTTPS_PORT = '' })) { return 1 }
    if ($null -ne $containers[$script:HttpsService] -and -not (Clear-HttpsContainer -Context $Context)) { return 1 }
    if ($running -and $Setting.HttpsPort) {
        $status = [int](Invoke-LyrveilRestart @Run)
        if ($status -ne 0) { return $status }
    }
    Write-Host 'HTTPS for phones is off.'
    return 0
}

function Save-PhoneSetting {
    # Writes the variables of Change to the .env at Path, and returns $true, or $false after printing why. Prints names
    # and never values, because one of them is the key.
    [CmdletBinding()]
    [OutputType([bool])]
    param([Parameter(Mandatory = $true)] [string]$Path, [Parameter(Mandatory = $true)] [System.Collections.IDictionary]$Change)

    try {
        Edit-EnvironmentFile -Path $Path -Value $Change
    }
    catch {
        Write-Host "FAILURE  .env: not changed: $($_.Exception.Message)"
        Write-Host '         Close the program that has it open, then run the command again.'
        return $false
    }
    Write-Host "PASS     .env: $(@($Change.Keys) -join ', ') written"
    return $true
}

function Clear-HttpsContainer {
    # Stops and removes the container of lyrveil-https, and returns $true, or $false after printing why. nginx reads the
    # certificate when it starts, and a container keeps the folder of the old one, so only a new container serves a new
    # certificate.
    [CmdletBinding()]
    [OutputType([bool])]
    param([Parameter(Mandatory = $true)] [hashtable]$Context)

    $status = Invoke-NativeShown -Command 'docker' -Argument ((Get-ComposeArgument -Context $Context) + @('--profile', 'https', 'rm', '--stop', '--force', $script:HttpsService))
    if ($status -eq 0) { return $true }
    Write-Host "FAILURE  ${script:HttpsService}: its container was not removed (docker compose rm exited with $status, see the output above)"
    return $false
}

function Invoke-LyrveilPhone {
    <#
    Runs "scripts\lyrveil.cmd phone [-Address <name or IPv4 address>] [-Renew] [-CopyLink]", "phone -Status" or
    "phone -Off", and returns its exit status (docs/operations.md, Scripts): 0 on success, 1 on a wrong argument or a
    failed step, 2 when Docker is not running or setup never ran, 3 when the service does not serve the address, 5
    when the user declined, and the status of stop or start when they fail. Steps, each skipped when its result is
    already there, so a second run changes nothing and repairs what a cut run left out:
      1. the plan and one question, only when something is to be changed;
      2. the image of lyrveil-https, built when missing, as on an installation from before this command;
      3. the certificate, made when there is none for the address, when it ends within 30 days, or with -Renew. The
         container of the service is removed first. A failure leaves the old certificate and the .env as they were, and
         starts a service that was running again;
      4. the .env: only what is missing (Get-EnvironmentChange), unless -Address asks for another address;
      5. a restart when the .env changed, otherwise start.cmd when HTTPS does not work yet. Start runs the service;
      6. the check that the running app serves the address, then the address, the fingerprint, the firewall command and
         the steps on the phone.
    The LAN key is never printed. -CopyLink puts the pairing link on the clipboard. The parameters after Argument are
    for tests (see Invoke-LyrveilStart).
    #>
    [CmdletBinding()]
    [OutputType([int])]
    param(
        [Parameter(Mandatory = $true)] [string]$Root,
        [string[]]$Argument = @(),
        [string]$ProjectName = 'lyrveil',
        [string[]]$ComposeFile = @('compose.yaml'),
        [string]$EnvPath = '',
        [string]$ExamplePath = '',
        [hashtable]$PreflightFact = $null,
        [switch]$SkipGpuPreflight,
        [int]$WaitSeconds = $script:HealthWaitSeconds,
        [string]$BackupFolder = ''
    )

    $options = Read-PhoneOption -Argument $Argument
    if ($null -eq $options) { return 1 }
    $common = @{ Root = $Root; ProjectName = $ProjectName; ComposeFile = $ComposeFile; EnvPath = $EnvPath; ExamplePath = $ExamplePath }
    $run = $common + @{ PreflightFact = $PreflightFact; SkipGpuPreflight = $SkipGpuPreflight; WaitSeconds = $WaitSeconds; BackupFolder = $BackupFolder }
    $context = Resolve-LifecycleContext @common
    if (-not (Test-Path -LiteralPath $context.InstallationEnvPath -PathType Leaf)) {
        Write-Host 'FAILURE  .env is missing. Run setup.cmd first.'
        return 2
    }
    if (-not (Test-DockerReachable)) {
        Write-Host 'FAILURE  Docker daemon: unreachable. Start Docker Desktop, then run the command again.'
        return 2
    }
    $project = Get-ComposeProject -Context $context -IncludeHttps
    $setting = Get-HomeNetworkSetting -Project $project
    if ($options.Off) { return (Invoke-PhoneOff -Context $context -Setting $setting -Run $run) }
    $target = Get-ToolTarget -Project $project -VolumeKey $script:DataVolumeKey
    if ($null -eq $target) { return 2 }
    if ($options.Status) {
        Write-PhoneStatus -Context $context -Project $project -Setting $setting -Target $target
        return 0
    }

    $address = if ($options.Address) { $options.Address.ToLowerInvariant() } elseif ($setting.Address) { $setting.Address } else { Get-ComputerAddress }
    if (-not $address) {
        Write-Host "FAILURE  Address: this computer's name holds characters that a network name cannot hold, such as an underscore."
        Write-Host '         Give its IPv4 address instead, which "ipconfig" shows: scripts\lyrveil.cmd phone -Address 192.168.1.20'
        return 1
    }
    $certificate = Invoke-CertificateTool -Target $target -Command 'show' -Address $address
    if ($certificate.Problem) {
        Write-Host "FAILURE  Certificate: $($certificate.Problem)."
        return 1
    }
    $newCertificate = $options.Renew -or $certificate.State -ne 'ready'
    $change = Get-EnvironmentChange -Setting $setting -Address $address
    $port = if ($change.Contains('LYRVEIL_HTTPS_PORT')) { $change['LYRVEIL_HTTPS_PORT'] } else { $setting.HttpsPort }
    $url = Get-HttpsUrl -Address $address -Port $port
    $service = Get-ObjectProperty -Object (Get-ObjectProperty -Object $project -Name 'services') -Name $script:HttpsService
    $image = [string](Get-ObjectProperty -Object $service -Name 'image')
    $built = (Invoke-NativeCapture -Command 'docker' -Argument @('image', 'inspect', '--format', '{{.Id}}', $image) -IncludeErrorStream).Status -eq 0
    if ($newCertificate -or $change.Count -gt 0 -or -not $built) {
        Write-PhonePlan -Url $url -Change $change -OldAddress $setting.Address -MissingImage $(if ($built) { '' } else { $image }) -CertificateState $certificate.State -NewCertificate $newCertificate
        if (-not (Read-Confirmation -Question 'Do this now?')) {
            Write-Host 'Nothing was changed (exit status 5).'
            return 5
        }
    }

    if (-not $built) {
        $status = Invoke-NativeShown -Command 'docker' -Argument ((Get-ComposeArgument -Context $context) + @('--profile', 'https', 'build', $script:HttpsService))
        if ($status -ne 0) {
            Write-Host "FAILURE  Image: docker compose build exited with $status (see the output above). Nothing was changed."
            return 1
        }
    }
    if ($newCertificate) {
        # Before the certificate changes, because nginx keeps the one it started with: a run cut in between would leave
        # a healthy service with the old certificate beside the new files, and no later run would see the difference.
        $container = (Get-ServiceContainer -Context $context)[$script:HttpsService]
        if ($null -ne $container -and -not (Clear-HttpsContainer -Context $context)) {
            Write-Host '         The .env and the certificate are unchanged. Run the command again.'
            return 1
        }
        $certificate = Invoke-CertificateTool -Target $target -Command 'make' -Address $address
        if ($certificate.Problem) {
            Write-Host "FAILURE  Certificate: not made: $($certificate.Problem)"
            Write-Host '         The .env and the certificate that was there are unchanged.'
            if ($null -ne $container -and $container.State -eq 'running') {
                $warning = Invoke-HttpsStart -Context $context -Project $project -WaitSeconds $WaitSeconds
                if ($warning) { Write-Host "WARNING  HTTPS for phones: $warning" }
            }
            return 1
        }
        Write-Host "PASS     Certificate: made for $address, valid until $($certificate.ExpiresOn)"
    }
    if ($change.Count -gt 0) {
        if (-not (Save-PhoneSetting -Path $context.InstallationEnvPath -Change $change)) { return 1 }
        $project = Get-ComposeProject -Context $context -IncludeHttps
        $setting = Get-HomeNetworkSetting -Project $project
    }

    $access = $null
    if ($change.Count -eq 0) { $access = Get-PhoneAccess -Context $context -Project $project -Url $url }
    if ($null -eq $access) {
        $status = if ($change.Count -gt 0) { [int](Invoke-LyrveilRestart @run) } else { [int](Invoke-LyrveilStart @run) }
        if ($status -ne 0) {
            Write-Host "HTTPS for phones is not on yet, because Lyrveil did not start (exit status $status). Follow the advice above, then run the command again."
            return $status
        }
        $access = Get-PhoneAccess -Context $context -Project $project -Url $url
    }
    if ($null -eq $access) {
        Write-Host "FAILURE  HTTPS for phones: $url does not answer, while the rest of Lyrveil works. See the warnings above and logs.cmd $script:HttpsService"
        Write-Host "         When port $port is taken by another program, write another LYRVEIL_HTTPS_PORT in .env and run the command again."
        return 3
    }
    Write-PhoneGuide -Access $access -Certificate $certificate -Setting $setting
    if ($options.CopyLink) { Copy-PairingLink -Url $access.https_url -Key $setting.Key }
    return 0
}

Export-ModuleMember -Function Invoke-LyrveilPhone, ConvertTo-LanAddress, Get-EnvironmentChange
