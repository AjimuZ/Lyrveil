# Drives the stack of the test project lyrveil-gpu-test for a test file of the quality level: prepares it, makes a text profile active, opens chats, sends messages, waits for the memory work and reads what the backend stored.

Set-StrictMode -Version Latest

Import-Module (Join-Path $PSScriptRoot 'GpuLevel.psm1') -Force

# Every function takes the repository as Root and keeps no state, so any test file can use it. Consistency.Tests.ps1
# still holds its own copy of the first ones: a change of the backend's API has to reach both.

# How long each step may take, in seconds. Queue covers the two waits of a failing memory job, 60 s and 300 s, and its
# three attempts (docs/gpu-orchestration.md, Job kinds and priorities).
$script:Timeout = @{ Ready = 420; Reply = 300; Job = 600; Queue = 600 }

# Background work starts after 20 s without foreground work (jobs.background_idle_seconds), so the queue is read only
# after one second more, and it is done when two reads in a row find nothing left to run.
$script:QuietSecond = 21
$script:QueuePollSecond = 3

# Two programs for the backend's own Python, which opens the test database read-only. Read-QualityDatabase replaces
# __CONVERSATION__ with an id that it has checked. CheckReader prints the checks_json of the shown variant of every
# reply of the chat, by reply id; QueueReader the number of its memory jobs by status and error code.
$script:CheckReader = @'
import json, sqlite3
db = sqlite3.connect('file:/data/db/lyrveil.sqlite3?mode=ro', uri=True)
rows = db.execute(
    "SELECT m.id, v.checks_json FROM messages AS m LEFT JOIN message_variants AS v ON v.id = m.active_variant_id "
    "WHERE m.conversation_id = ? AND m.author = 'character' ORDER BY m.seq", ('__CONVERSATION__',)).fetchall()
print(json.dumps({'replies': [{'id': row[0], 'checks': json.loads(row[1]) if row[1] else None} for row in rows]}, ensure_ascii=True))
'@
$script:QueueReader = @'
import json, sqlite3
db = sqlite3.connect('file:/data/db/lyrveil.sqlite3?mode=ro', uri=True)
rows = db.execute(
    "SELECT status, error_code, COUNT(*) FROM generation_jobs WHERE conversation_id = ? "
    "AND kind IN ('memory_extraction', 'summary_checkpoint', 'memory_reevaluation') GROUP BY status, error_code",
    ('__CONVERSATION__',)).fetchall()
print(json.dumps({'jobs': [{'status': row[0], 'code': row[1], 'count': row[2]} for row in rows]}, ensure_ascii=True))
'@

function Get-QualityField {
    <#
    Returns the member Name of Value (a hashtable, an ordered dictionary or a parsed JSON object), or $null when Value
    is $null or has no such member, so that a missing field of an answer is no error under strict mode.
    #>
    [CmdletBinding()]
    param([AllowNull()] $Value, [Parameter(Mandatory = $true)] [string]$Name)

    if ($null -eq $Value) { return $null }
    if ($Value -is [System.Collections.IDictionary]) {
        if ($Value.Contains($Name)) { return $Value[$Name] }
        return $null
    }
    $property = $Value.PSObject.Properties[$Name]
    if ($null -eq $property) { return $null }
    return $property.Value
}

function Invoke-QualityBackend {
    <#
    Sends Method Path, with Body as JSON when given, to the test backend's REST API and returns the @{ Status; Http;
    Body } of Invoke-GpuServiceApi.
    #>
    [CmdletBinding()]
    [OutputType([hashtable])]
    param(
        [Parameter(Mandatory = $true)] [string]$Root,
        [string]$Method = 'GET',
        [Parameter(Mandatory = $true)] [string]$Path,
        [hashtable]$Body = $null
    )

    return (Invoke-GpuServiceApi -Root $Root -Service 'lyrveil-backend' -Method $Method -Path $Path -Body $Body -TimeoutSecond 60)
}

function Initialize-QualityStack {
    <#
    Prepares the stack for the first text profile ProfileId: builds the images of the orchestrator and the backend,
    gives the data volume to the backend's user, writes the launch file, creates both runtime containers without
    starting them, and starts the orchestrator and the backend. Returns the result of each step in order, and ready,
    $true when all of them worked; the steps after a failed one do not run.
    #>
    [CmdletBinding()]
    [OutputType([System.Collections.Specialized.OrderedDictionary])]
    param(
        [Parameter(Mandatory = $true)] [string]$Root,
        [Parameter(Mandatory = $true)] [string]$ProfileId
    )

    $textProfile = Get-GpuTestTextProfile -Root $Root -Id $ProfileId
    $steps = [ordered]@{ ready = $false }
    $steps.stack_built = Initialize-GpuStackImage -Root $Root
    # The backend writes the launch file when the profile changes, so it owns runtime/ as an installation's does.
    $steps.owner_set = $steps.stack_built -and (Set-GpuTestDataOwner -Root $Root -WithRuntime)
    $steps.launch_written = $steps.owner_set -and (Set-GpuTestLaunchLine -Root $Root -Line (Get-GpuLaunchLine -TextProfile $textProfile -Level A) -AsBackendUser)
    $steps.containers_created = $steps.launch_written -and ((New-GpuTestRuntimeContainer -Root $Root) -eq 0)
    $steps.orchestrator_up = $steps.containers_created -and ((Start-GpuTestRuntime -Root $Root -Service 'lyrveil-orchestrator' -TimeoutSecond 120) -eq 0)
    $steps.backend_up = $steps.orchestrator_up -and ((Start-GpuTestRuntime -Root $Root -Service 'lyrveil-backend' -TimeoutSecond 180) -eq 0)
    $steps.ready = $steps.backend_up
    return $steps
}

function Wait-QualityTextReady {
    # Asks the orchestrator for mode llm and long-polls its state until LLM_READY, up to the Ready timeout. Returns
    # $true when it was reached. Not exported.
    param([string]$Root)

    $null = Invoke-GpuServiceApi -Root $Root -Service 'lyrveil-orchestrator' -Method 'PUT' -Path '/v1/desired-mode' -Body @{ mode = 'llm'; job_id = 'gpu-test-quality' }
    $clock = [System.Diagnostics.Stopwatch]::StartNew()
    $path = '/v1/state'
    while ($clock.Elapsed.TotalSeconds -lt $script:Timeout.Ready) {
        $answer = Invoke-GpuServiceApi -Root $Root -Service 'lyrveil-orchestrator' -Path $path -TimeoutSecond 40
        if ($answer.Http -eq 200 -and $null -ne $answer.Body) {
            if ((Get-QualityField $answer.Body 'state') -eq 'LLM_READY') { return $true }
            $path = "/v1/state?since=$([long](Get-QualityField $answer.Body 'seq'))&wait=20"
        }
        else {
            $path = '/v1/state'
            Start-Sleep -Seconds 1
        }
    }
    return $false
}

function Wait-QualityBackendJob {
    # Reads the backend job JobId every 2 s until it is completed, failed or cancelled, or the Job timeout passes, and
    # returns its last status, '' when it could not be read. Not exported.
    param([string]$Root, [string]$JobId)

    $deadline = (Get-Date).AddSeconds($script:Timeout.Job)
    $status = ''
    while ((Get-Date) -lt $deadline) {
        $status = [string](Get-QualityField (Invoke-QualityBackend -Root $Root -Path "/api/v1/jobs/$JobId").Body 'status')
        if (@('completed', 'failed', 'cancelled') -contains $status) { break }
        Start-Sleep -Seconds 2
    }
    return $status
}

function Invoke-QualityTextProfileSwitch {
    <#
    Makes ProfileId the backend's active text profile and loads it as Applica ora does: PATCH /settings/models, POST
    /settings/models/apply, the reload job, then LLM_READY and /api/v1/model naming the profile's file. Returns '' when
    the profile is loaded and otherwise what went wrong.
    #>
    [CmdletBinding()]
    [OutputType([string])]
    param(
        [Parameter(Mandatory = $true)] [string]$Root,
        [Parameter(Mandatory = $true)] [string]$ProfileId
    )

    $textProfile = Get-GpuTestTextProfile -Root $Root -Id $ProfileId
    $patch = Invoke-QualityBackend -Root $Root -Method 'PATCH' -Path '/api/v1/settings/models' -Body @{ llm_profile_id = $ProfileId }
    if ($patch.Http -ne 200) { return "PATCH /settings/models for $ProfileId answered HTTP $($patch.Http)." }
    $apply = Invoke-QualityBackend -Root $Root -Method 'POST' -Path '/api/v1/settings/models/apply'
    $jobId = [string](Get-QualityField $apply.Body 'id')
    if ($apply.Http -ne 202 -or -not $jobId) { return "POST /settings/models/apply answered HTTP $($apply.Http)." }
    $status = Wait-QualityBackendJob -Root $Root -JobId $jobId
    if ($status -ne 'completed') { return "The reload job for $ProfileId ended as '$status'." }
    if (-not (Wait-QualityTextReady -Root $Root)) { return "The text runtime did not reach LLM_READY with $ProfileId." }
    $model = [string](Get-QualityField (Invoke-GpuRuntimeRequest -Root $Root -Service 'lyrveil-llm' -Path '/api/v1/model').Body 'result')
    $stem = [System.IO.Path]::GetFileNameWithoutExtension([string]$textProfile.file)
    if (-not $model.Contains($stem)) { return "The text runtime reports the model '$model', not $($textProfile.file)." }
    return ''
}

function Copy-QualityDemoCharacter {
    <#
    Creates a character with the card of the demo character FirstName, which must be loaded, and the narration
    Narration, and returns its id once the backend shows that narration, '' otherwise. The demo character stays as
    shipped, so another test file of the same run still finds its card.
    #>
    [CmdletBinding()]
    [OutputType([string])]
    param(
        [Parameter(Mandatory = $true)] [string]$Root,
        [Parameter(Mandatory = $true)] [string]$FirstName,
        [Parameter(Mandatory = $true)] [string]$Narration
    )

    $card = $null
    foreach ($item in @(Get-QualityField (Invoke-QualityBackend -Root $Root -Path '/api/v1/characters').Body 'items')) {
        if ([string](Get-QualityField $item 'first_name') -cne $FirstName) { continue }
        $detail = (Invoke-QualityBackend -Root $Root -Path "/api/v1/characters/$(Get-QualityField $item 'id')").Body
        if ((Get-QualityField $detail 'is_demo') -eq $true) { $card = Get-QualityField $detail 'card' }
    }
    if ($null -eq $card) { return '' }
    $body = @{}
    foreach ($property in $card.PSObject.Properties) { $body[$property.Name] = $property.Value }
    $body.communication.narration = $Narration
    $created = Invoke-QualityBackend -Root $Root -Method 'POST' -Path '/api/v1/characters' -Body $body
    $id = [string](Get-QualityField $created.Body 'id')
    if (-not $id) { return '' }
    $stored = Get-QualityField (Invoke-QualityBackend -Root $Root -Path "/api/v1/characters/$id").Body 'card'
    if ((Get-QualityField (Get-QualityField $stored 'communication') 'narration') -cne $Narration) { return '' }
    return $id
}

function Open-QualityConversation {
    <#
    Opens a new chat between the persona PersonaId and the character CharacterId, from the scenario ScenarioId when
    given, and returns its id, '' when the backend refused it.
    #>
    [CmdletBinding()]
    [OutputType([string])]
    param(
        [Parameter(Mandatory = $true)] [string]$Root,
        [Parameter(Mandatory = $true)] [string]$CharacterId,
        [Parameter(Mandatory = $true)] [string]$PersonaId,
        [string]$ScenarioId = ''
    )

    $body = @{ character_id = $CharacterId; persona_id = $PersonaId }
    if ($ScenarioId) { $body.scenario_id = $ScenarioId }
    return [string](Get-QualityField (Invoke-QualityBackend -Root $Root -Method 'POST' -Path '/api/v1/conversations' -Body $body).Body 'id')
}

function Send-QualityMessage {
    <#
    Sends Text to the chat ConversationId, waits for the reply and returns @{ ReplyId; Status; Text; Seconds }. Status
    is the reply's own (complete, failed or interrupted), "timeout" when it had not ended after 300 s, or "not_sent"
    when the backend took no message. Seconds is the time until the reply was read as ended, polling included.
    #>
    [CmdletBinding()]
    [OutputType([hashtable])]
    param(
        [Parameter(Mandatory = $true)] [string]$Root,
        [Parameter(Mandatory = $true)] [string]$ConversationId,
        [Parameter(Mandatory = $true)] [string]$Text
    )

    $clock = [System.Diagnostics.Stopwatch]::StartNew()
    $send = Invoke-QualityBackend -Root $Root -Method 'POST' -Path "/api/v1/conversations/$ConversationId/messages" -Body @{
        client_message_id = [guid]::NewGuid().ToString(); content = $Text; intent = 'text'
    }
    $replyId = [string](Get-QualityField (Get-QualityField $send.Body 'reply') 'id')
    if ($send.Http -ne 202 -or -not $replyId) { return @{ ReplyId = ''; Status = 'not_sent'; Text = ''; Seconds = [math]::Round($clock.Elapsed.TotalSeconds, 1) } }
    $status = 'timeout'
    $reply = $null
    while ($clock.Elapsed.TotalSeconds -lt $script:Timeout.Reply) {
        $items = @(Get-QualityField (Invoke-QualityBackend -Root $Root -Path "/api/v1/conversations/$ConversationId/messages?limit=4").Body 'items')
        $reply = @($items | Where-Object { (Get-QualityField $_ 'id') -eq $replyId }) | Select-Object -First 1
        $read = [string](Get-QualityField $reply 'status')
        if (@('complete', 'failed', 'interrupted') -ccontains $read) {
            $status = $read
            break
        }
        Start-Sleep -Seconds 1
    }
    return @{ ReplyId = $replyId; Status = $status; Text = [string](Get-QualityField $reply 'content'); Seconds = [math]::Round($clock.Elapsed.TotalSeconds, 1) }
}

function Read-QualityDatabase {
    # Runs Reader, one of the two Python programs above, for ConversationId in the backend's container and returns the
    # object it printed, or $null when it failed. The id must be letters, digits and hyphens, so it cannot leave the
    # string that holds it. Not exported.
    param([string]$Root, [string]$Reader, [string]$ConversationId)

    if ($ConversationId -cnotmatch '^[A-Za-z0-9-]+$') { return $null }
    $run = Invoke-GpuCompose -Root $Root -Capture -InputText $Reader.Replace('__CONVERSATION__', $ConversationId) -Argument @('exec', '-T', 'lyrveil-backend', 'python', '-')
    $last = @($run.Output | Where-Object { $_.Trim() } | Select-Object -Last 1)
    if ($run.Status -ne 0 -or $last.Length -ne 1) { return $null }
    try { return ($last[0] | ConvertFrom-Json) }
    catch { return $null }
}

function Read-QualityConversationCheck {
    <#
    Returns a hashtable from the id of each reply of the chat ConversationId to its parsed checks_json, $null for a
    reply without one, or an empty hashtable when the database could not be read.
    #>
    [CmdletBinding()]
    [OutputType([hashtable])]
    param(
        [Parameter(Mandatory = $true)] [string]$Root,
        [Parameter(Mandatory = $true)] [string]$ConversationId
    )

    $checks = @{}
    foreach ($row in @(Get-QualityField (Read-QualityDatabase -Root $Root -Reader $script:CheckReader -ConversationId $ConversationId) 'replies')) {
        if ($null -ne $row) { $checks[[string]$row.id] = $row.checks }
    }
    return $checks
}

function Wait-QualityMemoryQueue {
    <#
    Waits until the backend has finished the memory work of the chat ConversationId: its extraction, summary and
    re-evaluation jobs, which start after 20 s without a new message and queue each other until nothing is due. A job
    that waits for its next attempt counts as work. Returns @{ Seconds; Completed; Failed; Empty; Errors }: Completed
    and Failed count the jobs of the chat since it was opened, Empty is $false when TimeoutSecond passed first, and
    Errors are the error codes that jobs of any status carry.
    #>
    [CmdletBinding()]
    [OutputType([hashtable])]
    param(
        [Parameter(Mandatory = $true)] [string]$Root,
        [Parameter(Mandatory = $true)] [string]$ConversationId,
        [int]$TimeoutSecond = $script:Timeout.Queue
    )

    $clock = [System.Diagnostics.Stopwatch]::StartNew()
    $count = @{ completed = 0; failed = 0 }
    $errors = [string[]]@()
    $quiet = 0
    Start-Sleep -Seconds $script:QuietSecond
    while ($true) {
        $read = Read-QualityDatabase -Root $Root -Reader $script:QueueReader -ConversationId $ConversationId
        if ($null -eq $read) { $quiet = 0 }
        else {
            $count = @{ completed = 0; failed = 0 }
            $open = 0
            $jobs = @(@(Get-QualityField $read 'jobs') | Where-Object { $null -ne $_ })
            foreach ($job in $jobs) {
                if ($count.ContainsKey([string]$job.status)) { $count[[string]$job.status] += [int]$job.count }
                elseif (@('queued', 'running') -ccontains [string]$job.status) { $open += [int]$job.count }
            }
            $errors = [string[]]@($jobs | ForEach-Object { [string]$_.code } | Where-Object { $_ } | Select-Object -Unique)
            $quiet = if ($open -eq 0) { $quiet + 1 } else { 0 }
        }
        if ($quiet -ge 2 -or $clock.Elapsed.TotalSeconds -ge $TimeoutSecond) { break }
        Start-Sleep -Seconds $script:QueuePollSecond
    }
    return @{ Seconds = [math]::Round($clock.Elapsed.TotalSeconds, 1); Completed = $count.completed; Failed = $count.failed; Empty = ($quiet -ge 2); Errors = $errors }
}

function Get-QualityMemoryRecord {
    <#
    Returns what the backend remembers of the chat ConversationId with the character CharacterId: @{ Memory; Episode;
    Summary }, the texts of its memories in every status, the title and description of its episodes, and its summaries
    as @{ Id; Level; Status; Text }. Returns $null when one of the three could not be read.
    #>
    [CmdletBinding()]
    [OutputType([hashtable])]
    param(
        [Parameter(Mandatory = $true)] [string]$Root,
        [Parameter(Mandatory = $true)] [string]$CharacterId,
        [Parameter(Mandatory = $true)] [string]$ConversationId
    )

    $filter = "character_id=$CharacterId&conversation_id=$ConversationId"
    $memories = New-Object System.Collections.Generic.List[string]
    $cursor = ''
    do {
        $next = if ($cursor) { "&cursor=$([uri]::EscapeDataString($cursor))" } else { '' }
        $page = Invoke-QualityBackend -Root $Root -Path "/api/v1/memories?$filter&limit=200$next"
        if ($page.Http -ne 200) { return $null }
        foreach ($item in @(Get-QualityField $page.Body 'items')) { if ($null -ne $item) { $memories.Add([string]$item.content) } }
        $cursor = [string](Get-QualityField $page.Body 'next_cursor')
    } while ($cursor)
    $episodes = Invoke-QualityBackend -Root $Root -Path "/api/v1/episodes?$filter"
    $summaries = Invoke-QualityBackend -Root $Root -Path "/api/v1/conversations/$ConversationId/summaries"
    if ($episodes.Http -ne 200 -or $summaries.Http -ne 200) { return $null }
    return @{
        Memory  = $memories.ToArray()
        Episode = [string[]]@(@(Get-QualityField $episodes.Body 'items') | Where-Object { $null -ne $_ } | ForEach-Object { "$($_.title). $($_.description)" })
        Summary = @(@(Get-QualityField $summaries.Body 'items') | Where-Object { $null -ne $_ } | ForEach-Object { @{ Id = [string]$_.id; Level = [int]$_.level; Status = [string]$_.status; Text = [string]$_.text } })
    }
}

Export-ModuleMember -Function Get-QualityField, Invoke-QualityBackend, Initialize-QualityStack, Invoke-QualityTextProfileSwitch,
    Copy-QualityDemoCharacter, Open-QualityConversation, Send-QualityMessage, Read-QualityConversationCheck, Wait-QualityMemoryQueue,
    Get-QualityMemoryRecord
