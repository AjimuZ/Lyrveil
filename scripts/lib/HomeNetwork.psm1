# Reads what an installation says about HTTPS on the home network, runs the certificate tool, and starts the service lyrveil-https (ADR 0093).

Set-StrictMode -Version Latest

# Lifecycle.psm1 loads Setup.psm1 and ToolContainer.psm1 with -Force before this module. Importing them again without
# -Force reuses those instances and only makes their helpers visible here.
Import-Module (Join-Path $PSScriptRoot 'Setup.psm1')
Import-Module (Join-Path $PSScriptRoot 'ToolContainer.psm1')

$script:BackendService = 'lyrveil-backend'
$script:HttpsService = 'lyrveil-https'
$script:DataVolumeKey = 'lyrveil-data'
$script:CertificateModule = 'lyrveil.tools.lan_certificate'
$script:ProbeTimeoutMilliseconds = 5000
# The states of lyrveil.lan_certificate with which no phone opens the page, in words for the owner.
$script:UnusableCertificate = @{
    'missing'       = 'there is no certificate yet'
    'wrong_address' = 'the certificate is for another address'
    'expired'       = 'the certificate has expired'
}

function Get-HomeNetworkSetting {
    <#
    Returns @{ Address; Key; BindAddress; HttpPort; HttpsPort }: the home network settings of the .env as Compose passes
    them to the backend of Project, as text, with '' for a missing or empty one. Address is lowercase. Key is the LAN
    key, a password that callers never print. Pure.
    #>
    [CmdletBinding()]
    [OutputType([hashtable])]
    param([Parameter(Mandatory = $true)] $Project)

    $backend = Get-ObjectProperty -Object (Get-ObjectProperty -Object $Project -Name 'services') -Name $script:BackendService
    $environment = Get-ObjectProperty -Object $backend -Name 'environment'
    return @{
        Address     = ([string](Get-ObjectProperty -Object $environment -Name 'LYRVEIL_LAN_ADDRESS')).ToLowerInvariant()
        Key         = [string](Get-ObjectProperty -Object $environment -Name 'LYRVEIL_LAN_KEY')
        BindAddress = [string](Get-ObjectProperty -Object $environment -Name 'LYRVEIL_BIND_ADDRESS')
        HttpPort    = [string](Get-ObjectProperty -Object $environment -Name 'LYRVEIL_HTTP_PORT')
        HttpsPort   = [string](Get-ObjectProperty -Object $environment -Name 'LYRVEIL_HTTPS_PORT')
    }
}

function Get-HttpsUrl {
    # Returns the address a phone opens, "https://<Address>:<Port>", without the port when it is 443. Pure.
    [CmdletBinding()]
    [OutputType([string])]
    param([Parameter(Mandatory = $true)] [string]$Address, [Parameter(Mandatory = $true)] [string]$Port)

    if ($Port -eq '443') { return "https://$Address" }
    return "https://${Address}:$Port"
}

function Invoke-CertificateTool {
    <#
    Runs "python -m lyrveil.tools.lan_certificate <Command> <Address>" in a one-off container on the data volume of
    Target (see Get-ToolTarget) and returns @{ Problem; State; Fingerprint; ExpiresOn }. "show" mounts the volume
    read-only and tells the state of the certificate for Address; "make" writes a new one and leaves the old one as it
    was when it fails. Problem is '' on success and otherwise the reason as one line, and the other values are then
    ''. ExpiresOn is the day the certificate ends, as yyyy-MM-dd.
    #>
    [CmdletBinding()]
    [OutputType([hashtable])]
    param(
        [Parameter(Mandatory = $true)] [hashtable]$Target,
        [Parameter(Mandatory = $true)] [ValidateSet('make', 'show')] [string]$Command,
        [Parameter(Mandatory = $true)] [string]$Address
    )

    $mount = @{ Type = 'volume'; Source = $Target.Volume; Target = '/data'; ReadOnly = ($Command -eq 'show') }
    $arguments = Get-ToolContainerArgument -Image $Target.Image -Mount @($mount) -Module $script:CertificateModule -ToolArgument @($Command, $Address)
    $result = Invoke-NativeCapture -Command 'docker' -Argument $arguments -IncludeErrorStream
    $report = @{ Problem = ''; State = ''; Fingerprint = ''; ExpiresOn = '' }
    $lines = @($result.Output | Where-Object { $_.Trim() })
    $answers = @($lines | Where-Object { $_.StartsWith('{') })
    if ($result.Status -eq 0 -and $answers.Length -eq 1) {
        $answer = $answers[0] | ConvertFrom-Json
        $report.State = [string](Get-ObjectProperty -Object $answer -Name 'state')
        $report.Fingerprint = [string](Get-ObjectProperty -Object $answer -Name 'fingerprint')
        $expires = [string](Get-ObjectProperty -Object $answer -Name 'expires_at')
        if ($expires) { $report.ExpiresOn = $expires.Substring(0, 10) }
        return $report
    }
    if (($lines -join ' ') -match 'No module named') {
        $report.Problem = 'the installed images are older than HTTPS for phones. Run setup.cmd -Rebuild, then run the command again'
    }
    elseif ($lines.Length -gt 0) {
        $report.Problem = $lines[-1] -replace '^FAILURE\s+', ''
    }
    else {
        $report.Problem = "docker run exited with $($result.Status) and no message"
    }
    return $report
}

function Get-HomeNetworkAnswer {
    <#
    Returns what the running backend says about the home network, the object of GET /api/v1/lan (docs/api.md, Home
    network), or $null when the app does not answer or is older than that route. ProbeUrl is the app on this computer
    (see Get-AppUrl). Never throws.
    #>
    [CmdletBinding()]
    [OutputType([pscustomobject])]
    param([Parameter(Mandatory = $true)] [string]$ProbeUrl)

    try {
        $request = [System.Net.WebRequest]::Create("${ProbeUrl}api/v1/lan")
        $request.Proxy = $null
        $request.Timeout = $script:ProbeTimeoutMilliseconds
        $request.AllowAutoRedirect = $false
        $response = $request.GetResponse()
        try {
            $reader = New-Object System.IO.StreamReader($response.GetResponseStream(), [System.Text.Encoding]::UTF8)
            return ($reader.ReadToEnd() | ConvertFrom-Json)
        }
        finally {
            $response.Close()
        }
    }
    catch {
        return $null
    }
}

function Invoke-HttpsStart {
    <#
    Starts lyrveil-https with "docker compose --profile https up --detach --no-build --no-deps --wait" when Project has
    an HTTPS port, and waits up to WaitSeconds for its health. Call it when the core services are healthy. Returns
    $null when HTTPS is off or the service serves a good certificate, and otherwise one line for a warning: no usable
    certificate, a service that does not start, for example because its image was never built or its port is taken, or
    a certificate that ends within 30 days. The app works without this service, so the caller never fails for it.
    Never throws.
    #>
    [CmdletBinding()]
    [OutputType([string])]
    param(
        [Parameter(Mandatory = $true)] [hashtable]$Context,
        [Parameter(Mandatory = $true)] $Project,
        [Parameter(Mandatory = $true)] [int]$WaitSeconds
    )

    try {
        $setting = Get-HomeNetworkSetting -Project $Project
        if (-not $setting.HttpsPort) { return $null }
        Write-Host 'Phones'
        $target = Get-ToolTarget -Project $Project -VolumeKey $script:DataVolumeKey
        if ($null -eq $target) { return 'not started, because the certificate cannot be read (see the line above)' }
        $certificate = Invoke-CertificateTool -Target $target -Command 'show' -Address $setting.Address
        if ($certificate.Problem) { return "not started: $($certificate.Problem)" }
        if ($script:UnusableCertificate.ContainsKey($certificate.State)) {
            return "not started: $($script:UnusableCertificate[$certificate.State]). Run scripts\lyrveil.cmd phone to make one"
        }
        $up = (Get-ComposeArgument -Context $Context) + @('--profile', 'https', 'up', '--detach', '--no-build', '--no-deps', '--wait', '--wait-timeout', "$WaitSeconds", $script:HttpsService)
        $status = Invoke-NativeShown -Command 'docker' -Argument $up
        if ($status -ne 0) {
            return "$script:HttpsService did not start (docker compose up exited with $status, see the output above). Run scripts\lyrveil.cmd phone, which builds what is missing and tries again. The rest of Lyrveil works"
        }
        Write-Host "PASS     HTTPS for phones: $script:HttpsService is healthy, and $(Get-HttpsUrl -Address $setting.Address -Port $setting.HttpsPort) is the address to open"
        if ($certificate.State -eq 'expiring') {
            return "the certificate ends on $($certificate.ExpiresOn), and no phone opens the page after that day. Run scripts\lyrveil.cmd phone to make a new one, then install it on each phone"
        }
    }
    catch {
        return "not started: $($_.Exception.Message)"
    }
    return $null
}

Export-ModuleMember -Function Get-HomeNetworkSetting, Get-HttpsUrl, Invoke-CertificateTool, Get-HomeNetworkAnswer,
Invoke-HttpsStart
