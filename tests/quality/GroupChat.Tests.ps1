# T-QLT-11: the group chat evaluation of docs/consistency-engine.md, the measurement that accepts or rejects the group chats of ADR 0090 and ADR 0120, on one, several or every catalog text profile of the real text runtime.
#
# "scripts\lyrveil.cmd test quality GroupChat" runs it on every catalog text profile, "... GroupChat rocinante-x-12b" on
# that one, and "short" on a few replies only, a smoke run that is no evidence. "three" plays the group of three instead
# of the pairs, only in the layout "transcript", the one of the product.
# backend/tests/gpu_probe/group_chat.py, in the backend's test stage with no network (Invoke-GpuBackendProbe), writes
# every prompt from the product's own blocks, plays the scripts of backend/tests/fixtures/group_chat/script.json, judges
# each reply and gives the decision. For each profile this file starts lyrveil-llm alone at the catalog's level A and
# generates what the probe asks for: the time to read a prompt when the speaker changes, the chats of each group in every
# prompt layout, and the same members alone with today's prompt. A second load, with the other SMART_CACHE value,
# repeats only the reading times, for the record. The unit level covers the probe (backend/tests/unit/
# test_gpu_group_chat_probe.py). test-results/quality/group-<mode>-<time>.json, or group-three-<mode>-<time>.json for
# "three", ignored by Git, holds every reply, verdict, time and decision.
#
# The test passes when everything was measured. A layout that misses a target is a result, not a failed test.

# Pester passes Select, the items after the level in "test quality", to BeforeAll, which the analyzer does not follow.
[Diagnostics.CodeAnalysis.SuppressMessageAttribute('PSReviewUnusedParameter', 'Select', Justification = 'Read in BeforeAll.')]
param([string[]]$Select = @())

BeforeAll {
    Set-StrictMode -Version Latest
    $script:Root = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
    Import-Module (Join-Path $script:Root 'scripts\lib\GpuLevel.psm1') -Force
    Import-Module (Join-Path $script:Root 'scripts\lib\QualityLevel.psm1') -Force
    $script:Utf8 = New-Object System.Text.UTF8Encoding $false
    $script:Card = Get-GpuSample
    $script:BaselineMiB = $script:Card.UsedMiB
    $script:StartedAt = Get-Date

    $catalog = [System.IO.File]::ReadAllText((Join-Path $script:Root 'config\model-catalog.json'), $script:Utf8) | ConvertFrom-Json
    $script:ProfileIds = [string[]]@(Get-QualityTextProfileId -Catalog $catalog)
    # Image profile ids are accepted and ignored, so "test quality <image profile>" reaches ImageGrid.Tests.ps1 too.
    $script:Selection = Get-QualitySelection -Select $Select -TextProfileId $script:ProfileIds -ImageProfileId @(Get-QualityImageProfileId -Catalog $catalog)
    $short = $script:Selection.Mode -eq 'Short'

    $script:Layouts = @('transcript', 'roles')
    $fixture = [System.IO.File]::ReadAllText((Join-Path $script:Root 'backend\tests\fixtures\group_chat\script.json'), $script:Utf8) | ConvertFrom-Json
    $script:Groups = @($fixture.pairs)
    $script:Run = 'pairs'
    if ($script:Selection.Three) {
        $script:Layouts = @('transcript')
        $script:Groups = @($fixture.threes)
        $script:Run = 'three'
    }
    $script:MessageCount = @($fixture.messages).Length
    # The history of the reading times, by the product's own estimate of one token for three characters. The longer one
    # still fits the 12288 tokens of the catalog profiles when chatml writes its markers as plain text.
    $script:HistoryTokens = [int[]]@(2500, 5000)
    # The prompts of each schedule; the first one follows another chat and is not measured.
    $script:Steps = 7
    if ($short) {
        # Three messages reach the first question to each member, so a smoke run goes through every step.
        $script:Groups = @(, $script:Groups[0])
        $script:MessageCount = 3
        $script:HistoryTokens = [int[]]@(2500)
        $script:Steps = 3
    }

    $prefix = if ($script:Selection.Three) { 'group-three' } else { 'group' }
    $script:ResultFile = Join-Path $script:Root ('test-results\quality\{0}-{1}-{2}.json' -f $prefix, $script:Selection.Mode.ToLowerInvariant(), $script:StartedAt.ToString('yyyyMMdd-HHmmss'))
    $script:Record = [ordered]@{
        selection = [string[]]@($Select); mode = $script:Selection.Mode; groups = $script:Run; profiles_selected = $script:Selection.Profiles
        messages = $script:MessageCount; history_tokens = $script:HistoryTokens; steps = $script:Steps
        preparation = [ordered]@{}; profiles = [ordered]@{}
    }
    $script:Problems = New-Object System.Collections.Generic.List[string]

    function Get-Field {
        # Returns the property Name of Value, or $null when Value is $null or has no such property, under strict mode.
        param($Value, [string]$Name)
        if ($null -eq $Value) { return $null }
        if ($Value -is [System.Collections.IDictionary]) {
            if ($Value.Contains($Name)) { return $Value[$Name] }
            return $null
        }
        $property = $Value.PSObject.Properties[$Name]
        if ($null -eq $property) { return $null }
        return $property.Value
    }

    function Get-TokenCount {
        # Returns the number of tokens of Text for the loaded model (/api/extra/tokencount), or -1 when it failed.
        param([string]$Text)
        $count = Get-Field (Invoke-GpuTextPost -Root $script:Root -Path '/api/extra/tokencount' -Body @{ prompt = $Text } -TimeoutSecond 60).Body 'value'
        if ($null -eq $count) { return -1 }
        return [int]$count
    }

    function Test-PromptSize {
        # Adds a problem when Prompt and Length more tokens do not fit Context, because the runtime would then drop the
        # start of the prompt and the measurement would read another text. Returns the tokens of Prompt.
        param([string]$Name, [string]$Prompt, [int]$Length, [int]$Context, [System.Collections.Generic.List[string]]$Problem)
        $tokens = Get-TokenCount -Text $Prompt
        if ($tokens -lt 0) { $Problem.Add("${Name}: the prompt could not be counted.") }
        elseif ($tokens + $Length -gt $Context) { $Problem.Add("${Name}: $tokens tokens and $Length to write do not fit the context of $Context.") }
        return $tokens
    }

    function Invoke-Generation {
        # Sends Field, the request the probe gave, with the runtime's Context and its own genkey. Returns the raw text,
        # curl's status and time, and stop_reason and last_process of /api/extra/perf. last_process behaves as
        # milliseconds per prompt token (Get-QualitySmartCacheDecision), so the time measured is curl's. A request that
        # fails is aborted by its genkey, so it never holds the runtime for the next one.
        param([hashtable]$Field, [int]$Context)
        $genkey = 'gputest' + [guid]::NewGuid().ToString('N').Substring(0, 12)
        $body = @{ max_context_length = $Context; genkey = $genkey } + $Field
        $answer = Invoke-GpuTextTimed -Root $script:Root -Path '/api/v1/generate' -Body $body -TimeoutSecond 300
        if ($answer.Status -ne 0) {
            $null = Invoke-GpuTextPost -Root $script:Root -Path '/api/extra/abort' -Body @{ genkey = $genkey } -TimeoutSecond 30
        }
        $results = @(Get-Field $answer.Body 'results')
        $perf = (Invoke-GpuRuntimeRequest -Root $script:Root -Service 'lyrveil-llm' -Path '/api/extra/perf').Body
        return [ordered]@{
            curl_status = $answer.Status; seconds = $answer.Seconds; text = [string](Get-Field ($results | Select-Object -First 1) 'text')
            stop_reason = Get-Field $perf 'stop_reason'; last_process = Get-Field $perf 'last_process'
        }
    }

    function Invoke-RuntimeLoad {
        # Loads Line on lyrveil-llm alone. Returns the true context size, or 0 after adding a problem.
        param([string[]]$Line, [System.Collections.Generic.List[string]]$Problem)
        $null = Wait-GpuMemoryBelow -LimitMiB ($script:BaselineMiB + 1024) -TimeoutSecond 90
        if (-not (Set-GpuTestLaunchLine -Root $script:Root -Line $Line -AsBackendUser)) {
            $Problem.Add('The launch file could not be written.')
            return 0
        }
        $up = Start-GpuTestRuntime -Root $script:Root -Service 'lyrveil-llm' -TimeoutSecond 240
        if ($up -ne 0) {
            $Problem.Add("lyrveil-llm did not become healthy (exit $up).")
            return 0
        }
        $context = [int](Get-Field (Invoke-GpuRuntimeRequest -Root $script:Root -Service 'lyrveil-llm' -Path '/api/extra/true_max_context_length').Body 'value')
        if ($context -le 0) { $Problem.Add('The runtime gave no context size.') }
        return $context
    }

    function Measure-SpeakerChange {
        # Times the prompts of the first group on the loaded runtime, for each layout and length of the history: "same",
        # where one member always answers, then "alternating", where they take turns. A request writes one token, so
        # its time is the time to read the prompt. Returns one trial for each layout and length, with the seconds of
        # every prompt but the first of a schedule.
        param([string]$Family, [int]$Context, [int]$SmartCache, [System.Collections.Generic.List[string]]$Problem)
        $trials = New-Object System.Collections.Generic.List[object]
        foreach ($layout in $script:Layouts) {
            foreach ($size in $script:HistoryTokens) {
                $name = "Reading, $layout, history $size, SMART_CACHE $SmartCache"
                $plan = Invoke-GpuBackendProbe -Root $script:Root -Probe 'group_chat' -Action 'plan' -Body @{
                    family = $Family; layout = $layout; members = [string[]]@($script:Groups[0]); history_tokens = $size; steps = $script:Steps
                }
                if ($plan.Status -ne 0 -or $null -eq $plan.Body) {
                    $Problem.Add("${name}: the probe gave no prompts (exit $($plan.Status)).")
                    continue
                }
                $trial = [ordered]@{ layout = $layout; smart_cache = $SmartCache; history_tokens = $size }
                foreach ($schedule in @('same', 'alternating')) {
                    $prompts = [string[]]@(Get-Field $plan.Body.schedules $schedule)
                    $seconds = New-Object System.Collections.Generic.List[double]
                    $process = New-Object System.Collections.Generic.List[object]
                    for ($index = 0; $index -lt $prompts.Length; $index++) {
                        $sent = Invoke-Generation -Field @{ prompt = $prompts[$index]; max_length = 1 } -Context $Context
                        if ($sent.curl_status -ne 0) {
                            $Problem.Add("${name}: prompt $($index + 1) of $schedule failed (curl $($sent.curl_status)).")
                            break
                        }
                        if ($index -gt 0) {
                            $seconds.Add([double]$sent.seconds)
                            $process.Add($sent.last_process)
                        }
                    }
                    $trial[$schedule] = [double[]]$seconds.ToArray()
                    $trial["${schedule}_last_process"] = [object[]]$process.ToArray()
                }
                $trial.prompt_tokens = Test-PromptSize -Name $name -Prompt $prompts[-1] -Length 1 -Context $Context -Problem $Problem
                $trials.Add($trial)
                Write-Host ("    {0}: same {1} s, alternating {2} s" -f $name, (Get-QualityMedian -Value $trial.same), (Get-QualityMedian -Value $trial.alternating))
            }
        }
        return $trials.ToArray()
    }

    function Invoke-ScriptedChat {
        # Plays one chat of the script on the loaded runtime: the probe gives each prompt from the replies so far, until
        # every reply is written. Returns the chat with its raw outputs, which the probe's "score" takes. A failed step
        # ends the chat with a problem.
        param([string]$Family, [int]$Context, [string]$Layout, [string[]]$Member, [System.Collections.Generic.List[string]]$Problem)
        $name = "Chat, $Layout, $($Member -join ' and ')"
        $outputs = New-Object System.Collections.Generic.List[object]
        $prompt = ''
        $length = 0
        while ($true) {
            $next = Invoke-GpuBackendProbe -Root $script:Root -Probe 'group_chat' -Action 'prompt' -Body @{
                family = $Family; layout = $Layout; members = $Member; messages = $script:MessageCount; outputs = [object[]]$outputs.ToArray()
            }
            if ($next.Status -ne 0 -or $null -eq $next.Body) {
                $Problem.Add("${name}: the probe gave no prompt after $($outputs.Count) replies (exit $($next.Status)).")
                break
            }
            if ($next.Body.done) { break }
            $field = @{}
            foreach ($property in $next.Body.request.PSObject.Properties) { $field[$property.Name] = $property.Value }
            $prompt = [string]$field.prompt
            $length = [int]$field.max_length
            $sent = Invoke-Generation -Field $field -Context $Context
            if ($sent.curl_status -ne 0 -or $null -eq $sent.stop_reason) {
                $Problem.Add("${name}: reply $($outputs.Count + 1) failed (curl $($sent.curl_status)).")
                break
            }
            # docs/runtime-contracts.md: stop_reason is 0 when the reply ended at its length.
            $finish = if ([int]$sent.stop_reason -eq 0) { 'length' } else { 'stop' }
            $outputs.Add([ordered]@{ text = $sent.text; finish_reason = $finish; seconds = $sent.seconds })
        }
        $tokens = if ($prompt) { Test-PromptSize -Name $name -Prompt $prompt -Length $length -Context $Context -Problem $Problem } else { 0 }
        Write-Host ("    {0}: {1} replies, last prompt {2} tokens" -f $name, $outputs.Count, $tokens)
        return [ordered]@{
            layout = $Layout; members = $Member; messages = $script:MessageCount; last_prompt_tokens = $tokens; outputs = [object[]]$outputs.ToArray()
        }
    }

    function Invoke-ProfileMeasurement {
        # Measures TextProfile and returns its record, with the probe's score and decision, or with its problems. The
        # first load, at the profile's own SMART_CACHE, gives the reading times that count and every chat.
        param($TextProfile)
        $family = [string]$TextProfile.template
        $own = [int]$TextProfile.smart_cache
        $other = if ($own -eq 0) { 2 } else { 0 }
        $launch = [string[]](Get-GpuLaunchLine -TextProfile $TextProfile -Level A)
        $problems = New-Object System.Collections.Generic.List[string]
        $reading = New-Object System.Collections.Generic.List[object]
        $chats = New-Object System.Collections.Generic.List[object]
        $entry = [ordered]@{ launch = $launch; family = $family; smart_cache = $own; docker_memory_mib = Get-GpuDockerMemoryTotal; ram_mib = [ordered]@{} }
        try {
            foreach ($value in @($own, $other)) {
                $line = if ($value -eq $own) { $launch } else { Get-QualityTrialLaunchLine -Line $launch -Setting @{ SMART_CACHE = "$value" } }
                $context = Invoke-RuntimeLoad -Line $line -Problem $problems
                if ($context -gt 0) {
                    foreach ($trial in @(Measure-SpeakerChange -Family $family -Context $context -SmartCache $value -Problem $problems)) { $reading.Add($trial) }
                    # The memory after every prompt was read, page cache included: what the slots of SmartCache add to.
                    $entry.ram_mib["smart_cache_$value"] = Get-GpuTestContainerMemory -Root $script:Root -Service 'lyrveil-llm'
                    if ($value -eq $own) {
                        $entry.context = $context
                        foreach ($layout in $script:Layouts) {
                            foreach ($group in $script:Groups) {
                                $chats.Add((Invoke-ScriptedChat -Family $family -Context $context -Layout $layout -Member $group -Problem $problems))
                            }
                        }
                        foreach ($member in @($script:Groups | ForEach-Object { $_ } | Select-Object -Unique)) {
                            $chats.Add((Invoke-ScriptedChat -Family $family -Context $context -Layout 'alone' -Member $member -Problem $problems))
                        }
                    }
                }
                $null = Remove-GpuTestRuntime -Root $script:Root -Service 'lyrveil-llm'
            }
            $entry.reading = $reading.ToArray()
            $entry.conversations = $chats.ToArray()
            $scored = Invoke-GpuBackendProbe -Root $script:Root -Probe 'group_chat' -Action 'score' -Body @{
                family = $family; smart_cache = $own; conversations = $entry.conversations; reading = $entry.reading; run = $script:Run
            }
            if ($scored.Status -ne 0 -or $null -eq $scored.Body) { $problems.Add("The probe gave no score (exit $($scored.Status)).") }
            else { $entry.score = $scored.Body }
        }
        finally {
            $null = Remove-GpuTestRuntime -Root $script:Root -Service 'lyrveil-llm'
            $entry.problems = $problems.ToArray()
        }
        return $entry
    }

    $prep = $script:Record.preparation
    Open-GpuCommandLog
    try {
        if ($script:Selection.Unknown.Length -gt 0) { throw "Unknown items: $($script:Selection.Unknown -join ', ')." }
        $prep.probe_built = Initialize-GpuBackendProbe -Root $script:Root
        # Consistency.Tests.ps1 hands runtime/ to the backend's user; this file does the same, so any may run first.
        $prep.owner_set = $prep.probe_built -and (Set-GpuTestDataOwner -Root $script:Root -WithRuntime)
        if ($prep.owner_set) {
            foreach ($profileId in $script:Selection.Profiles) {
                Write-Host "    T-QLT-11 $($script:Selection.Mode) on $profileId"
                $entry = Invoke-ProfileMeasurement -TextProfile (Get-GpuTestTextProfile -Root $script:Root -Id $profileId)
                $script:Record.profiles[$profileId] = $entry
                $score = Get-Field $entry 'score'
                if ($null -ne $score) {
                    foreach ($layout in $script:Layouts) {
                        $found = Get-Field $score.layouts $layout
                        $shown = @($found.values.PSObject.Properties | ForEach-Object { '{0} {1} ({2})' -f $_.Name, $_.Value.value, $_.Value.target })
                        Write-Host ("    {0} {1}: {2}; a round takes {3} s" -f $profileId, $layout, ($shown -join ', '), $found.median_round_s)
                    }
                    Write-Host ("    {0}: decision {1}. {2}" -f $profileId, $score.decision, (@($score.reasons) -join '; '))
                }
            }
        }
        else { $script:Problems.Add('The backend probe image or the test data volume was not prepared.') }
    }
    catch { $script:Problems.Add("The measurement stopped: $($_.Exception.Message)") }
    finally { $prep.commands = [string[]](Close-GpuCommandLog) }
}

AfterAll {
    $null = Remove-GpuTestRuntime -Root $script:Root -Service 'lyrveil-llm'
    $script:Record.released_after = Wait-GpuMemoryBelow -LimitMiB ($script:BaselineMiB + 1024) -TimeoutSecond 90
    $script:Record.problems = $script:Problems.ToArray()
    $folder = Split-Path -Parent $script:ResultFile
    if (-not (Test-Path -LiteralPath $folder)) { $null = New-Item -ItemType Directory -Path $folder }
    $document = [ordered]@{
        test         = 'T-QLT-11'
        file         = 'tests/quality/GroupChat.Tests.ps1'
        started      = $script:StartedAt.ToString('yyyy-MM-ddTHH:mm:ssK')
        gpu          = $script:Card.Name
        total_mib    = $script:Card.TotalMiB
        baseline_mib = $script:BaselineMiB
        evidence     = $(if ($script:Selection.Mode -eq 'Full') { 'protocol' } else { 'smoke run only: the short mode is no evidence for ADR 0090 or ADR 0120' })
        run          = $script:Record
    }
    [System.IO.File]::WriteAllText($script:ResultFile, (ConvertTo-Json -InputObject $document -Depth 14), $script:Utf8)
    Write-Host "    Results: $script:ResultFile"
}

Describe 'T-QLT-11: the group chat evaluation' {
    It 'takes only short, three and catalog text profiles' {
        $script:Selection.Unknown | Should -BeNullOrEmpty -Because 'GroupChat takes short, three and catalog text profile ids'
    }

    It 'prepares the probe and measures every selected profile without a failed step' {
        $script:Problems | Should -BeNullOrEmpty
        foreach ($profileId in $script:Selection.Profiles) {
            $entry = $script:Record.profiles[$profileId]
            $entry | Should -Not -BeNullOrEmpty -Because "$profileId must have run"
            @($entry.problems) | Should -BeNullOrEmpty -Because "every step on $profileId must succeed"
            Get-Field $entry 'score' | Should -Not -BeNullOrEmpty -Because "$profileId must have been scored"
        }
    }

    It 'gives a decision after a full run, and none after a smoke run' {
        # A full run says which of its layouts meets every target, or "none"; both answer ADR 0090, and ADR 0120 with
        # "three". "undecided" means that something was not measured, which is what a smoke run always gives.
        $expected = if ($script:Selection.Mode -eq 'Full') { @($script:Layouts) + @('none') } else { @('undecided') }
        foreach ($profileId in $script:Selection.Profiles) {
            $score = Get-Field $script:Record.profiles[$profileId] 'score'
            $score | Should -Not -BeNullOrEmpty -Because "$profileId must have been scored"
            $score.decision | Should -BeIn $expected -Because "the reasons on $profileId are: $(@($score.reasons) -join '; ')"
        }
    }
}
