# T-QLT-09 and T-QLT-10: the long-memory and phone-chat protocol of docs/consistency-engine.md on the real stack of the project lyrveil-gpu-test, on one, several or every catalog text profile (ADR 0085).
#
# It takes more than half an hour for each profile, so a plain "scripts\lyrveil.cmd test quality" leaves it out:
# "... test quality LongMemory" runs 336 messages on every catalog text profile, "... LongMemory rocinante-x-12b" on that
# one, "long" makes the chat 1,008 messages long and "short" is a smoke run of 17 replies.
#
# For each profile it makes that profile active through the backend, creates a character with the card of the demo Nerea
# and narration "libera", and sends the messages of tests/quality/long_memory/script.json in order. After each chapter it
# waits until the extraction and the summaries are done. After each question it reads the diagnostics of the reply, to
# tell a memory that was never stored from one that did not reach the prompt and from one that the model did not use.
# Then it plays the scene, a second chat that opens in person. LongMemory.psm1, which the unit level covers, holds the
# plan and every score, and QualityStack.psm1 the calls to the stack.
# test-results/quality/long-memory-<mode>-<time>.json, ignored by Git, holds the invented messages, every reply and the
# scores. It is written again after each chapter, so a run that stops keeps what it measured.

# Pester passes Select, the items after the file name in "test quality", to BeforeAll, which the analyzer does not follow.
[Diagnostics.CodeAnalysis.SuppressMessageAttribute('PSReviewUnusedParameter', 'Select', Justification = 'Read in BeforeAll.')]
param([string[]]$Select = @())

BeforeAll {
    Set-StrictMode -Version Latest
    $script:Root = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
    # The two modules that load others go first. An import of GpuLevel.psm1 with -Force after them would make a second
    # copy of it, and the command record below would miss the commands of QualityStack.psm1.
    Import-Module (Join-Path $script:Root 'scripts\lib\QualityStack.psm1') -Force
    Import-Module (Join-Path $script:Root 'scripts\lib\LongMemory.psm1') -Force
    Import-Module (Join-Path $script:Root 'scripts\lib\GpuLevel.psm1')
    Import-Module (Join-Path $script:Root 'scripts\lib\QualityLevel.psm1')
    $script:Utf8 = New-Object System.Text.UTF8Encoding $false
    $script:Card = Get-GpuSample
    $script:StartedAt = Get-Date

    $script:Catalog = [System.IO.File]::ReadAllText((Join-Path $script:Root 'config\model-catalog.json'), $script:Utf8) | ConvertFrom-Json
    # Image profile ids are accepted and ignored, as in Consistency.Tests.ps1.
    $script:Selection = Get-QualitySelection -Select $Select -TextProfileId @(Get-QualityTextProfileId -Catalog $script:Catalog) -ImageProfileId @(Get-QualityImageProfileId -Catalog $script:Catalog)
    $script:ScriptPath = Join-Path $script:Root 'tests\quality\long_memory\script.json'
    $script:Plan = Get-LongMemoryPlan -Document ([System.IO.File]::ReadAllText($script:ScriptPath, $script:Utf8) | ConvertFrom-Json) -Mode $script:Selection.Mode
    $script:ResultFile = Join-Path $script:Root ('test-results\quality\long-memory-{0}-{1}.json' -f $script:Plan.Mode.ToLowerInvariant(), $script:StartedAt.ToString('yyyyMMdd-HHmmss'))
    $script:Problems = New-Object System.Collections.Generic.List[string]
    $script:Preparation = [ordered]@{ ready = $false }
    # One run for each profile that started: @{ Replies; Drains; Stored; Finished }.
    $script:Runs = [ordered]@{}
    # The setting chat.real_time before the run, $null until it was read.
    $script:RealTime = $null

    function Get-RunScore {
        # Returns both score tables of the run of ProfileId, from the replies it has so far.
        param([string]$ProfileId)
        $run = $script:Runs[$ProfileId]
        return [ordered]@{
            'T-QLT-09' = Get-LongMemoryScore -ProfileId $ProfileId -Plan $script:Plan -Reply $run.Replies.ToArray() -Drain $run.Drains.ToArray()
            'T-QLT-10' = Get-PhoneChatScore -ProfileId $ProfileId -Reply $run.Replies.ToArray()
        }
    }

    function Save-Result {
        # Writes the result file with everything measured so far. Complete tells that every selected profile finished.
        param([switch]$Complete)
        $profiles = @(foreach ($profileId in @($script:Runs.Keys)) {
                $run = $script:Runs[$profileId]
                [ordered]@{
                    id = $profileId; finished = $run.Finished; scores = Get-RunScore -ProfileId $profileId
                    stored = [ordered]@{
                        memories = [string[]]@($run.Stored.Memory); episodes = [string[]]@($run.Stored.Episode)
                        summaries = @($run.Stored.Summary | ForEach-Object { [ordered]@{ level = $_.Level; status = $_.Status; text = $_.Text } })
                    }
                    drains = @($run.Drains | ForEach-Object { [ordered]@{ chapter = $_.Chapter; seconds = $_.Seconds; completed = $_.Completed; failed = $_.Failed; empty = $_.Empty; errors = [string[]]@($_.Errors) } })
                    replies = @($run.Replies | ForEach-Object {
                            [ordered]@{
                                chat = $_.Chat; number = $_.Number; chapter = $_.Chapter; block = $_.Block; kind = $_.Kind; id = $_.Id; category = $_.Category
                                question = $_.Question; text = $_.Text; status = $_.Status; seconds = $_.Seconds; correct = $_.Correct; carrier = $_.Carrier
                                stored = $_.Stored; distance = $_.Distance; paraphrase = $_.Paraphrase; rollup = $_.Rollup; v14 = $_.V14
                            }
                        })
                }
            })
        $document = [ordered]@{
            test          = 'T-QLT-09, T-QLT-10'
            file          = 'tests/quality/LongMemory.Tests.ps1'
            started       = $script:StartedAt.ToString('yyyy-MM-ddTHH:mm:ssK')
            gpu           = $script:Card.Name
            total_mib     = $script:Card.TotalMiB
            baseline_mib  = $script:Card.UsedMiB
            evidence      = $(if ($script:Plan.Mode -eq 'Short') { 'smoke run only: the short mode is no evidence for the catalog' } else { 'protocol' })
            script_sha256 = (Get-FileHash -LiteralPath $script:ScriptPath -Algorithm SHA256).Hash.ToLowerInvariant()
            run           = [ordered]@{
                selection = [string[]]@($Select); mode = $script:Plan.Mode; complete = [bool]$Complete; profiles_selected = $script:Selection.Profiles
                planned_replies = $script:Plan.Replies; estimated_minutes = (Get-LongMemoryDuration -Plan $script:Plan)
                preparation = $script:Preparation; problems = $script:Problems.ToArray(); profiles = $profiles
            }
        }
        $folder = Split-Path -Parent $script:ResultFile
        if (-not (Test-Path -LiteralPath $folder)) { $null = New-Item -ItemType Directory -Path $folder }
        [System.IO.File]::WriteAllText($script:ResultFile, (ConvertTo-Json -InputObject $document -Depth 14), $script:Utf8)
    }

    function Read-RunCheck {
        # Sets V14 of every reply of Run in the chat ConversationId, named Chat in the records, from its checks_json. A
        # reply whose checks could not be read keeps -1.
        param([hashtable]$Run, [string]$ConversationId, [string]$Chat)
        $checks = Read-QualityConversationCheck -Root $script:Root -ConversationId $ConversationId
        foreach ($item in @($Run.Replies | Where-Object { $_.Chat -eq $Chat -and $_.ReplyId })) {
            $stored = $checks[$item.ReplyId]
            if ($null -ne $stored) { $item.V14 = [int](Get-QualityField (Get-QualityField $stored 'checks') 'V14') }
        }
    }

    function Invoke-ChatStep {
        # Sends the text of Step to ConversationId and returns the record of the reply that both score functions read.
        # For a probe it also judges the answer and finds the way of the fact, against Stored, what the backend held
        # when the questions began.
        param([string]$ConversationId, [string]$Chat, [hashtable]$Step, [hashtable]$Stored)
        $reply = Send-QualityMessage -Root $script:Root -ConversationId $ConversationId -Text $Step.Text
        $item = @{
            Chat = $Chat; Number = $Step.Number; Chapter = $Step.Chapter; Block = $Step.Block; Kind = $Step.Kind; Id = $Step.Id; Category = $Step.Category
            Paraphrase = $Step.Paraphrase; Distance = $Step.Distance; Question = $Step.Text; Text = $reply.Text; Status = $reply.Status; Seconds = $reply.Seconds
            ReplyId = $reply.ReplyId; Correct = $null; Carrier = ''; Stored = $false; Rollup = $false; V14 = -1
        }
        if ($Step.Kind -eq 'probe') {
            $item.Correct = ($reply.Status -eq 'complete') -and (Test-LongMemoryAnswer -Step $Step -Text $reply.Text)
            $diagnostics = if ($reply.ReplyId) { (Invoke-QualityBackend -Root $script:Root -Path "/api/v1/messages/$($reply.ReplyId)/diagnostics").Body } else { $null }
            $way = Get-LongMemoryCarrier -Step $Step -Diagnostics $diagnostics -Memory ([string[]]@(@($Stored.Memory) + @($Stored.Episode))) -Summary $Stored.Summary
            $item.Carrier = $way.Carrier
            $item.Stored = $way.Stored
            $item.Rollup = @(@(Get-QualityField $diagnostics 'summaries') | Where-Object { [int](Get-QualityField $_ 'level') -ge 1 }).Length -gt 0
            Write-Host ("      {0} {1}: {2}{3}" -f $Step.Id, $Step.Category, $(if ($item.Correct) { 'right' } else { 'WRONG' }), $(if ($way.Carrier) { ", $($way.Carrier)" } else { '' }))
        }
        return $item
    }

    function Invoke-MainChat {
        # Runs the steps of the plan in ConversationId, waits for the memory work after each chapter and reads what the
        # backend stored before each probe block. Returns $true when every step ran. It stops at the first reply that is
        # not complete and at the first wait that does not end, because the rest would no longer be the protocol.
        param([hashtable]$Run, [string]$CharacterId, [string]$ConversationId)
        $block = 0
        $before = @{ Completed = 0; Failed = 0 }
        foreach ($step in $script:Plan.Steps) {
            if ($step.Block -gt 0 -and $step.Block -ne $block) {
                $block = $step.Block
                $stored = Get-QualityMemoryRecord -Root $script:Root -CharacterId $CharacterId -ConversationId $ConversationId
                if ($null -eq $stored) {
                    $script:Problems.Add("The memories could not be read before probe block $block.")
                    return $false
                }
                $Run.Stored = $stored
            }
            $item = Invoke-ChatStep -ConversationId $ConversationId -Chat 'main' -Step $step -Stored $Run.Stored
            $Run.Replies.Add($item)
            if ($item.Status -ne 'complete') {
                $script:Problems.Add("Message $($step.Number) of the main chat got no complete reply ($($item.Status)).")
                return $false
            }
            if (-not $step.DrainAfter) { continue }
            $wait = Wait-QualityMemoryQueue -Root $script:Root -ConversationId $ConversationId
            # The wait counts the jobs of the whole chat; a record keeps those of its own chapter.
            $drain = @{ Chapter = $step.Chapter; Seconds = $wait.Seconds; Completed = $wait.Completed - $before.Completed; Failed = $wait.Failed - $before.Failed; Empty = $wait.Empty; Errors = $wait.Errors }
            $before = $wait
            $Run.Drains.Add($drain)
            Write-Host ("    chapter {0}: {1} of {2} replies, memory work {3} s, {4} jobs done, {5} failed" -f $step.Chapter, $Run.Replies.Count, $script:Plan.Replies, $drain.Seconds, $drain.Completed, $drain.Failed)
            Read-RunCheck -Run $Run -ConversationId $ConversationId -Chat 'main'
            Save-Result
            if (-not $drain.Empty) {
                $script:Problems.Add("The memory work after chapter $($step.Chapter) did not end in time.")
                return $false
            }
        }
        return $true
    }

    function Invoke-SceneChat {
        # Opens the second chat from a scenario written in person and sends its messages. Returns the id of the chat, ''
        # when it was not opened.
        param([hashtable]$Run, [string]$CharacterId, [string]$PersonaId)
        $body = @{ character_id = $CharacterId }
        foreach ($name in $script:Plan.Scene.Scenario.Keys) { $body[$name] = $script:Plan.Scene.Scenario[$name] }
        $scenarioId = [string](Get-QualityField (Invoke-QualityBackend -Root $script:Root -Method 'POST' -Path '/api/v1/scenarios' -Body $body).Body 'id')
        $conversationId = if ($scenarioId) { Open-QualityConversation -Root $script:Root -CharacterId $CharacterId -PersonaId $PersonaId -ScenarioId $scenarioId } else { '' }
        if (-not $conversationId) {
            $script:Problems.Add('The scene chat could not be opened.')
            return ''
        }
        $number = 0
        foreach ($text in $script:Plan.Scene.Messages) {
            $number++
            $step = @{ Number = $number; Chapter = 0; Block = 0; Kind = 'scene'; Id = ''; Category = ''; Paraphrase = $false; Text = $text; Distance = 0 }
            $item = Invoke-ChatStep -ConversationId $conversationId -Chat 'scene' -Step $step -Stored $Run.Stored
            $Run.Replies.Add($item)
            if ($item.Status -ne 'complete') {
                $script:Problems.Add("Message $number of the scene got no complete reply ($($item.Status)).")
                break
            }
        }
        return $conversationId
    }

    function Invoke-ProfileRun {
        # Runs both chats on ProfileId for the persona PersonaId and records them in Runs. What goes wrong is in Problems.
        param([string]$ProfileId, [string]$PersonaId)
        $run = @{
            Replies = New-Object System.Collections.Generic.List[object]; Drains = New-Object System.Collections.Generic.List[object]
            Stored = @{ Memory = [string[]]@(); Episode = [string[]]@(); Summary = @() }; Finished = $false
        }
        $script:Runs[$ProfileId] = $run
        $problem = Invoke-QualityTextProfileSwitch -Root $script:Root -ProfileId $ProfileId
        if ($problem) {
            $script:Problems.Add($problem)
            return
        }
        $characterId = Copy-QualityDemoCharacter -Root $script:Root -FirstName $script:Plan.Character.FirstName -Narration $script:Plan.Character.Narration
        if (-not $characterId) {
            $script:Problems.Add("The character with the card of $($script:Plan.Character.FirstName) and narration $($script:Plan.Character.Narration) could not be created.")
            return
        }
        $conversationId = Open-QualityConversation -Root $script:Root -CharacterId $characterId -PersonaId $PersonaId
        if (-not $conversationId) { $script:Problems.Add('The main chat could not be opened.') }
        elseif (Invoke-MainChat -Run $run -CharacterId $characterId -ConversationId $conversationId) {
            $sceneId = Invoke-SceneChat -Run $run -CharacterId $characterId -PersonaId $PersonaId
            if ($sceneId) { Read-RunCheck -Run $run -ConversationId $sceneId -Chat 'scene' }
            $run.Finished = ($run.Replies.Count -eq $script:Plan.Replies)
        }
        if ($conversationId) { Read-RunCheck -Run $run -ConversationId $conversationId -Chat 'main' }
        # Two active characters named Nerea would confuse a test file that runs after this one.
        $null = Invoke-QualityBackend -Root $script:Root -Method 'POST' -Path "/api/v1/characters/$characterId/archive"
        Save-Result
    }

    try {
        if ($script:Selection.Unknown.Length -gt 0) { throw "Unknown items: $($script:Selection.Unknown -join ', ')." }
        $personaId = ''
        Open-GpuCommandLog
        try {
            $script:Preparation = Initialize-QualityStack -Root $script:Root -ProfileId $script:Selection.Profiles[0]
            if ($script:Preparation.ready) {
                $script:RealTime = Get-QualityField (Invoke-QualityBackend -Root $script:Root -Path '/api/v1/settings').Body 'chat.real_time'
                # Diagnostic mode keeps the prompt of each reply, where the way of a fact is read. The real date is off,
                # because the story goes through more than a year and every message is sent today.
                $script:Preparation.settings = (Invoke-QualityBackend -Root $script:Root -Method 'PATCH' -Path '/api/v1/settings' -Body @{ 'app.diagnostic_mode' = $true; 'chat.real_time' = $false }).Http
                $script:Preparation.demo = (Invoke-QualityBackend -Root $script:Root -Method 'POST' -Path '/api/v1/characters/demo').Http
                $personaId = [string](Get-QualityField (Invoke-QualityBackend -Root $script:Root -Method 'POST' -Path '/api/v1/personas' -Body @{ name = $script:Plan.Persona.Name; grammatical_gender = $script:Plan.Persona.Gender }).Body 'id')
            }
        }
        finally { $script:Preparation.commands = [string[]](Close-GpuCommandLog) }
        if (-not $script:Preparation.ready) { $script:Problems.Add('The test stack was not prepared.') }
        elseif ($script:Preparation.settings -ne 200) { $script:Problems.Add("PATCH /settings answered HTTP $($script:Preparation.settings).") }
        elseif (-not $personaId) { $script:Problems.Add('The persona of the script could not be created.') }
        else {
            foreach ($profileId in $script:Selection.Profiles) {
                Write-Host "    T-QLT-09 and T-QLT-10 $($script:Plan.Mode) on ${profileId}: $($script:Plan.Replies) replies, about $(Get-LongMemoryDuration -Plan $script:Plan) minutes (estimated)"
                Invoke-ProfileRun -ProfileId $profileId -PersonaId $personaId
                $score = Get-RunScore -ProfileId $profileId
                $memory = $score['T-QLT-09']
                $phone = $score['T-QLT-10']
                Write-Host ("    {0}: run {1}; L1 {2}/{3}, L2 {4}/{5}, L3 {6}/{7}, L4 {8}/{9}; P1 {10} and P2 {11} per 100, P3 {12}, P4 {13}" -f $profileId, $(if ($memory.HardPassed) { 'complete' } else { 'NOT COMPLETE' }),
                    $memory.L1.correct, $memory.L1.asked, $memory.L2.correct, $memory.L2.asked, $memory.L3.correct, $memory.L3.asked, $memory.L4.correct, $memory.L4.asked, $phone.P1.value, $phone.P2.value, $phone.P3.value, $phone.P4.value)
            }
        }
    }
    catch { $script:Problems.Add("The protocol stopped: $($_.Exception.Message)") }
}

AfterAll {
    # Another test file of the same run finds the setting as it was.
    if ($null -ne $script:RealTime) { $null = Invoke-QualityBackend -Root $script:Root -Method 'PATCH' -Path '/api/v1/settings' -Body @{ 'chat.real_time' = [bool]$script:RealTime } }
    # The orchestrator goes before the runtimes, so it cannot start one of them again while they are removed.
    foreach ($service in @('lyrveil-backend', 'lyrveil-orchestrator', 'lyrveil-image', 'lyrveil-llm')) {
        $null = Remove-GpuTestRuntime -Root $script:Root -Service $service
    }
    $null = Wait-GpuMemoryBelow -LimitMiB ($script:Card.UsedMiB + 1024) -TimeoutSecond 90
    $finished = @($script:Runs.Values | Where-Object { $_.Finished }).Length
    Save-Result -Complete:($finished -eq $script:Selection.Profiles.Length)
    Write-Host "    Results: $script:ResultFile"
}

Describe 'T-QLT-09: long memory' {
    It 'takes only short, long and catalog text profiles' {
        $script:Selection.Unknown | Should -BeNullOrEmpty -Because 'LongMemory takes short, long and catalog text profile ids'
    }

    It 'prepares the stack, the settings and the persona of the script' {
        $script:Preparation.ready | Should -BeTrue -Because ($script:Problems -join ' ')
        $script:Preparation.settings | Should -Be 200
    }

    It 'gets every reply, finishes the memory work of every chapter and brings a merged summary to a question (L6)' {
        foreach ($profileId in $script:Selection.Profiles) {
            $script:Runs.Contains($profileId) | Should -BeTrue -Because "$profileId must have run. $($script:Problems -join ' ')"
            $score = (Get-RunScore -ProfileId $profileId)['T-QLT-09']
            $score.L6.problems | Should -BeNullOrEmpty -Because "$profileId must finish the protocol. $($script:Problems -join ' ')"
            $score.HardPassed | Should -BeTrue
        }
        $script:Problems | Should -BeNullOrEmpty
    }

    It 'scores every planned question of the four categories (L1 to L4)' {
        $planned = @($script:Plan.Steps | Where-Object { $_.Category -eq 'recall' }).Length
        foreach ($profileId in $script:Selection.Profiles) {
            $script:Runs.Contains($profileId) | Should -BeTrue -Because "$profileId must have run"
            $score = (Get-RunScore -ProfileId $profileId)['T-QLT-09']
            foreach ($name in @('L1', 'L2', 'L3', 'L4')) { $score[$name].asked | Should -Be $planned -Because "$profileId must answer every question of $name" }
        }
    }
}

Describe 'T-QLT-10: the phone chat' {
    It 'reads the check V14 of every reply of both chats' {
        foreach ($profileId in $script:Selection.Profiles) {
            $script:Runs.Contains($profileId) | Should -BeTrue -Because "$profileId must have run"
            $score = (Get-RunScore -ProfileId $profileId)['T-QLT-10']
            $score.unmeasured | Should -Be 0 -Because "the checks of every reply on $profileId must be read"
            $score.replies | Should -Be $script:Plan.Replies
            $score.P4.replies | Should -Be ([math]::Min(10, $script:Plan.Scene.Messages.Length))
        }
    }
}
