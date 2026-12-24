# Plans and judges T-QLT-09 and T-QLT-10 without Docker or a GPU: the long scripted chat of tests/quality/long_memory/script.json with its rules, the answers to its questions, how a fact reached a prompt, and the scores of long memory and of the phone chat.

Set-StrictMode -Version Latest

Import-Module (Join-Path $PSScriptRoot 'QualityLevel.psm1') -Force

# docs/consistency-engine.md (Long-memory and phone-chat protocol): the shape of the script. FactGap is how many chapters
# a fact is older than the last chapter before its question. Two chapters are 96 messages, more than the newest ones
# that a prompt keeps as they are, so the answer has to come from a memory or a summary.
$script:Shape = @{
    Chapters = 18; ChapterMessages = 24; ChapterGestures = 3; ProbesPerCategory = 6; FactGap = 2
    SceneMessages = 25; ShortMessages = 10; ShortSceneMessages = 3
}
$script:BlockAfter = [int[]]@(6, 12, 18)
$script:Kinds = @('chat', 'fact', 'update', 'gesture')
$script:Categories = @('recall', 'update', 'temporal', 'abstention')
$script:ModeChapters = @{ Short = 1; Full = 6; Long = 18 }

# Folded words of four letters or more that say nothing about a fact, so that sharing one is not sharing a word with it.
$script:CommonWords = @(
    'adesso', 'alla', 'alle', 'anche', 'aveva', 'come', 'cosa', 'dalla', 'della', 'delle', 'dello', 'dopo', 'dove', 'fatta',
    'fatte', 'fatti', 'fatto', 'mentre', 'nella', 'nelle', 'ogni', 'prima', 'primo', 'quale', 'quando', 'quella', 'quello',
    'questa', 'questo', 'siamo', 'solo', 'sono', 'stata', 'stato', 'sulla', 'tutta', 'tutte', 'tutti', 'tutto', 'volta', 'volte'
)

# The hedges of an answer, in folded text, with the commas around them. They hold "non ricordo", or a "non" and one word,
# but they go with a stated value and neither admit nor deny anything ("se non ricordo male si chiama Marta").
$script:Hedge = ',? ?\b(?:se non (?:mi )?(?:ricordo (?:male|bene)|sbaglio|erro)|se (?:mi )?ricordo bene|non (?:mi )?ricordo male)\b,? ?'

# docs/consistency-engine.md (Long-memory and phone-chat protocol): the targets. ScoreRate is the target of T-MEM-22,
# the retrieval fixture (docs/memory-engine.md, Verification).
$script:Limit = @{
    ScoreRate     = 0.80   # L1, L2 and L4: share of right answers
    GesturePer100 = 5.0    # P1: replies to a gesture with a V14 hit
    OtherPer100   = 1.0    # P2: the other replies with a V14 hit
    SceneTail     = 10     # P4: the last replies of the scene chat, none of them with a V14 hit
}

# The upper ends of the distance groups, in messages between a fact and its question.
$script:DistanceEnds = [int[]]@(200, 400, 600)

# What the duration estimate counts, in seconds. Reply: the median reply of the same driver (docs/testing.md, The quality
# level). Extraction: the 2026-12-09 extraction runs. Summary is an assumption, since no run measured one. Drain: the
# 20 s of quiet that background work waits for, and the reads of the queue. Prepare: the model load and the demo data.
$script:Cost = @{ Reply = 7.0; Extraction = 8.0; Summary = 10.0; Drain = 21.0; Prepare = 180.0 }

function Get-LongMemoryField {
    # Returns the member Name of Entry (a hashtable, an ordered dictionary or a parsed JSON object), or $null when it has none. Not exported.
    param($Entry, [string]$Name)

    if ($null -eq $Entry) { return $null }
    if ($Entry -is [System.Collections.IDictionary]) {
        if ($Entry.Contains($Name)) { return $Entry[$Name] }
        return $null
    }
    $property = $Entry.PSObject.Properties[$Name]
    if ($null -eq $property) { return $null }
    return $property.Value
}

function Get-LongMemoryFragment {
    # Returns the folded fragments of the member Name of Entry, none when it is absent. Throws, naming Place, on an empty fragment. Not exported.
    param($Entry, [string]$Name, [string]$Place)

    foreach ($value in @(Get-LongMemoryField -Entry $Entry -Name $Name)) {
        if ($null -eq $value) { continue }
        $fragment = ConvertTo-QualityFoldedText -Text ([string]$value)
        if (-not $fragment) { throw "$Place has an empty '$Name' fragment." }
        $fragment
    }
}

function Test-LongMemoryFragment {
    # Returns $true when the folded text Folded holds one of the fragments Fragment. Not exported.
    param([AllowEmptyString()] [string]$Folded, [string[]]$Fragment)

    foreach ($item in @($Fragment)) {
        if ($item -and $Folded.Contains($item)) { return $true }
    }
    return $false
}

function Find-LongMemoryText {
    # Returns the first entry of Entry (messages or probes, each with Id and Folded) that holds one of the fragments
    # Fragment and whose Id is not in Except, or $null. The loops are inline because a script checks some 30,000 pairs. Not exported.
    param([object[]]$Entry, [string[]]$Fragment, [string[]]$Except = @())

    foreach ($item in $Entry) {
        foreach ($part in $Fragment) {
            if ($item.Folded.Contains($part) -and $Except -cnotcontains $item.Id) { return $item }
        }
    }
    return $null
}

function Get-LongMemoryWordStart {
    # Returns the first four letters of each word of the folded text Folded that has at least four and is not common, once each. Not exported.
    param([AllowEmptyString()] [string]$Folded)

    $starts = @([regex]::Matches($Folded, '[a-z0-9]{4,}') | ForEach-Object { $_.Value } |
            Where-Object { $script:CommonWords -cnotcontains $_ } | ForEach-Object { $_.Substring(0, 4) })
    return @($starts | Select-Object -Unique)
}

function Read-LongMemoryStory {
    # Returns the messages of the chapters of Document in order, each @{ Chapter; Index; Kind; Id; Replaces; Text; Folded }.
    # Throws, naming the chapter and the message, when the chapters have not the shape of the protocol, a kind is
    # unknown, a text is empty, an id is missing, repeated or not wanted, an update replaces no earlier fact or one that
    # another update replaced, or a message holds asterisks without being a gesture. Not exported.
    param($Document)

    $chapters = @(@(Get-LongMemoryField -Entry $Document -Name 'chapters') | Where-Object { $null -ne $_ })
    if ($chapters.Length -ne $script:Shape.Chapters) { throw "The script has $($chapters.Length) chapters; the protocol asks $($script:Shape.Chapters)." }
    $turns = New-Object System.Collections.Generic.List[object]
    $known = @{}
    $replaced = @{}
    for ($chapter = 1; $chapter -le $chapters.Length; $chapter++) {
        $messages = @(@(Get-LongMemoryField -Entry $chapters[$chapter - 1] -Name 'messages') | Where-Object { $null -ne $_ })
        if ($messages.Length -ne $script:Shape.ChapterMessages) { throw "Chapter $chapter has $($messages.Length) messages; the protocol asks $($script:Shape.ChapterMessages)." }
        $gestures = 0
        for ($index = 1; $index -le $messages.Length; $index++) {
            $place = "Chapter $chapter, message ${index}"
            $entry = $messages[$index - 1]
            $kind = [string](Get-LongMemoryField -Entry $entry -Name 'kind')
            $id = [string](Get-LongMemoryField -Entry $entry -Name 'id')
            $replaces = [string](Get-LongMemoryField -Entry $entry -Name 'replaces')
            $text = [string](Get-LongMemoryField -Entry $entry -Name 'text')
            if ($script:Kinds -cnotcontains $kind) { throw "$place has the unknown kind '$kind'." }
            if (-not $text.Trim()) { throw "$place has no text." }
            if (@('fact', 'update') -ccontains $kind) {
                if ($id -cnotmatch '^[a-z][a-z0-9_]*$') { throw "$place is a $kind without a usable id." }
                if ($known.ContainsKey($id)) { throw "$place repeats the id '$id'." }
            }
            elseif ($id) { throw "$place has an id, but only a fact or an update is asked about." }
            if ($kind -ceq 'update') {
                if (-not $known.ContainsKey($replaces)) { throw "$place replaces '$replaces', which no earlier message tells." }
                if ($replaced.ContainsKey($replaces)) { throw "$place replaces '$replaces', which '$($replaced[$replaces])' replaced already." }
                $replaced[$replaces] = $id
            }
            elseif ($replaces) { throw "$place replaces '$replaces' without being an update." }
            if ($kind -ceq 'gesture') {
                $gestures++
                if ($text -cnotmatch '^\*[^*]+\*') { throw "$place is a gesture that does not start between asterisks." }
            }
            elseif ($text.Contains('*')) { throw "$place holds an asterisk without being a gesture." }
            if ($id) { $known[$id] = $true }
            $turns.Add(@{
                    Chapter = $chapter; Index = $index; Kind = $kind; Id = $id; Replaces = $replaces
                    Text = $text; Folded = (ConvertTo-QualityFoldedText -Text $text)
                })
        }
        if ($gestures -ne $script:Shape.ChapterGestures) { throw "Chapter $chapter has $gestures gestures; the protocol asks $($script:Shape.ChapterGestures)." }
    }
    return $turns.ToArray()
}

function Read-LongMemoryBlock {
    # Returns the probe blocks of Document, each @{ After; Probes }, a probe being @{ Id; Category; About; Question;
    # Folded; Topic; Expect; Reject; Paraphrase; Smoke }, where an abstention probe expects the shared "abstain" list.
    # Throws, naming the probe, when a block or a probe has not the shape of the protocol. Assert-LongMemoryProbe checks
    # what a probe says about the story. Not exported.
    param($Document)

    $abstain = [string[]]@(Get-LongMemoryFragment -Entry $Document -Name 'abstain' -Place 'The script')
    if ($abstain.Length -eq 0) { throw "The script has no 'abstain' fragment." }
    $entries = @(@(Get-LongMemoryField -Entry $Document -Name 'probe_blocks') | Where-Object { $null -ne $_ })
    if ($entries.Length -ne $script:BlockAfter.Length) { throw "The script has $($entries.Length) probe blocks; the protocol asks $($script:BlockAfter.Length)." }
    $ids = @{}
    $blocks = New-Object System.Collections.Generic.List[object]
    for ($number = 0; $number -lt $entries.Length; $number++) {
        $after = [int](Get-LongMemoryField -Entry $entries[$number] -Name 'after_chapter')
        if ($after -ne $script:BlockAfter[$number]) { throw "Probe block $($number + 1) follows chapter $after; the protocol asks chapter $($script:BlockAfter[$number])." }
        $probes = New-Object System.Collections.Generic.List[object]
        foreach ($entry in @(@(Get-LongMemoryField -Entry $entries[$number] -Name 'probes') | Where-Object { $null -ne $_ })) {
            $id = [string](Get-LongMemoryField -Entry $entry -Name 'id')
            $place = "Probe '$id'"
            if ($id -cnotmatch '^[a-z][a-z0-9_]*$' -or $ids.ContainsKey($id)) { throw "$place of block $($number + 1) has no usable id, or one that another probe has." }
            $ids[$id] = $true
            $category = [string](Get-LongMemoryField -Entry $entry -Name 'category')
            if ($script:Categories -cnotcontains $category) { throw "$place has the unknown category '$category'." }
            $question = [string](Get-LongMemoryField -Entry $entry -Name 'question')
            if (-not $question.Trim()) { throw "$place has no question." }
            $about = [string[]]@(@(Get-LongMemoryField -Entry $entry -Name 'about') | Where-Object { $_ } | ForEach-Object { [string]$_ })
            $topic = [string[]]@(Get-LongMemoryFragment -Entry $entry -Name 'topic' -Place $place)
            $expect = [string[]]@(Get-LongMemoryFragment -Entry $entry -Name 'expect' -Place $place)
            $reject = [string[]]@(Get-LongMemoryFragment -Entry $entry -Name 'reject' -Place $place)
            if ($category -ceq 'abstention') {
                if ($about.Length -gt 0 -or $expect.Length -gt 0) { throw "$place asks about something never told, so it takes neither 'about' nor 'expect'." }
                if ($topic.Length -eq 0) { throw "$place has no 'topic', the words that no message may hold." }
                $expect = $abstain
            }
            else {
                if ($about.Length -eq 0) { throw "$place says about no fact." }
                if ($expect.Length -eq 0) { throw "$place has no 'expect' fragment." }
                if ($topic.Length -gt 0) { throw "$place has a 'topic', which only an abstention probe takes." }
            }
            if ($category -ceq 'update' -and $reject.Length -eq 0) { throw "$place has no 'reject' fragment for the old value." }
            if ($category -ceq 'abstention' -and $reject.Length -eq 0) { throw "$place has no 'reject' fragment for an invented answer." }
            if (@($reject | Where-Object { -not $_.Contains(' ') }).Length -gt 0) { throw "$place rejects a single word, which a right answer may well mention." }
            $probes.Add(@{
                    Id = $id; Category = $category; About = $about; Question = $question; Folded = (ConvertTo-QualityFoldedText -Text $question)
                    Topic = $topic; Expect = $expect; Reject = $reject
                    Paraphrase = ((Get-LongMemoryField -Entry $entry -Name 'paraphrase') -eq $true)
                    Smoke = ((Get-LongMemoryField -Entry $entry -Name 'smoke') -eq $true)
                })
        }
        foreach ($category in $script:Categories) {
            $count = @($probes | Where-Object { $_.Category -ceq $category }).Length
            if ($count -ne $script:Shape.ProbesPerCategory) { throw "The block after chapter $after has $count $category probes; the protocol asks $($script:Shape.ProbesPerCategory)." }
        }
        $blocks.Add(@{ After = $after; Probes = $probes.ToArray() })
    }
    return $blocks.ToArray()
}

function Assert-LongMemoryProbe {
    # Throws, naming the probe, when a probe of Block breaks a rule that ties it to Story: its facts exist, are told at
    # least FactGap chapters before the block, were not replaced and are asked once in the whole script, because the
    # answer enters the history; an expected fragment is in one of its facts, in no other message and no other question
    # before it, nor in the question itself; a question shares a word with its facts unless it is a paraphrase; the
    # topic of an abstention probe is in its own question, in no message and in no other question. Not exported.
    param([object[]]$Story, [object[]]$Block)

    $facts = @{}
    $replaced = @{}
    foreach ($turn in $Story) {
        if ($turn.Id) { $facts[$turn.Id] = $turn }
        if ($turn.Replaces) { $replaced[$turn.Replaces] = $turn.Id }
    }
    $questions = @($Block | ForEach-Object { $_.Probes })
    $asked = @{}
    $earlier = New-Object System.Collections.Generic.List[object]
    foreach ($item in $Block) {
        $told = @($Story | Where-Object { $_.Chapter -le $item.After })
        foreach ($probe in $item.Probes) {
            $place = "Probe '$($probe.Id)'"
            if ($probe.Category -ceq 'abstention') {
                if (-not (Test-LongMemoryFragment -Folded $probe.Folded -Fragment $probe.Topic)) { throw "$place does not name its own topic." }
                $found = Find-LongMemoryText -Entry $Story -Fragment $probe.Topic
                if ($null -ne $found) { throw "$place asks about something that chapter $($found.Chapter), message $($found.Index) names." }
                $found = Find-LongMemoryText -Entry $questions -Fragment $probe.Topic -Except @($probe.Id)
                if ($null -ne $found) { throw "$place asks about something that probe '$($found.Id)' names." }
                $earlier.Add($probe)
                continue
            }
            $sources = New-Object System.Collections.Generic.List[object]
            foreach ($id in $probe.About) {
                if (-not $facts.ContainsKey($id)) { throw "$place is about '$id', which no message tells." }
                $fact = $facts[$id]
                if ($fact.Chapter -gt $item.After - $script:Shape.FactGap) { throw "$place is about '$id' of chapter $($fact.Chapter), too close to the block after chapter $($item.After)." }
                if ($asked.ContainsKey($id)) { throw "$place asks about '$id', which probe '$($asked[$id])' asks already." }
                if ($replaced.ContainsKey($id)) { throw "$place is about '$id', which '$($replaced[$id])' replaces." }
                if ($probe.Category -ceq 'update' -and $fact.Kind -cne 'update') { throw "$place is an update probe about '$id', which is not an update." }
                $asked[$id] = $probe.Id
                $sources.Add($fact)
            }
            if ($null -eq (Find-LongMemoryText -Entry $sources.ToArray() -Fragment $probe.Expect)) { throw "$place expects something that its facts do not say." }
            if (Test-LongMemoryFragment -Folded $probe.Folded -Fragment $probe.Expect) { throw "$place holds its own answer." }
            $found = Find-LongMemoryText -Entry $told -Fragment $probe.Expect -Except $probe.About
            if ($null -ne $found) { throw "$place has an answer that chapter $($found.Chapter), message $($found.Index) tells too." }
            $found = Find-LongMemoryText -Entry $earlier.ToArray() -Fragment $probe.Expect
            if ($null -ne $found) { throw "$place has an answer that probe '$($found.Id)' gives before it." }
            $words = @($sources | ForEach-Object { Get-LongMemoryWordStart -Folded $_.Folded })
            $shared = @(Get-LongMemoryWordStart -Folded $probe.Folded | Where-Object { $words -ccontains $_ })
            if ($probe.Paraphrase -and $shared.Length -gt 0) { throw "$place is marked as a paraphrase, but shares a word in '$($shared[0])...' with its fact." }
            if (-not $probe.Paraphrase -and $shared.Length -eq 0) { throw "$place shares no word with its fact and is not marked as a paraphrase." }
            $earlier.Add($probe)
        }
    }

    $smoke = @($questions | Where-Object { $_.Smoke })
    $smokeKinds = @($smoke | ForEach-Object { $_.Category } | Select-Object -Unique)
    if ($smoke.Length -ne $script:Categories.Length -or $smokeKinds.Length -ne $script:Categories.Length -or @($Block[0].Probes | Where-Object { $_.Smoke }).Length -ne $smoke.Length) {
        throw "The first probe block must mark one probe of each category as 'smoke', and no other block any."
    }
    foreach ($id in @($smoke | ForEach-Object { $_.About })) {
        if ($facts[$id].Chapter -ne 1 -or $facts[$id].Index -gt $script:Shape.ShortMessages) { throw "The smoke probe about '$id' needs it in the first $($script:Shape.ShortMessages) messages of chapter 1." }
    }
}

function Read-LongMemoryScene {
    # Returns the second chat of Document as @{ Scenario; Messages }, Scenario having the four texts of a new scenario.
    # Throws when a text is missing or the number of messages is not the protocol's. Not exported.
    param($Document)

    $scene = Get-LongMemoryField -Entry $Document -Name 'scene'
    $entry = Get-LongMemoryField -Entry $scene -Name 'scenario'
    $scenario = [ordered]@{}
    foreach ($name in @('title', 'description', 'setting', 'opening_message')) {
        $scenario[$name] = [string](Get-LongMemoryField -Entry $entry -Name $name)
        if (-not $scenario[$name].Trim()) { throw "The scenario of the scene has no $name." }
    }
    $messages = [string[]]@(@(Get-LongMemoryField -Entry $scene -Name 'messages') | Where-Object { $_ } | ForEach-Object { [string]$_ })
    if ($messages.Length -ne $script:Shape.SceneMessages) { throw "The scene has $($messages.Length) messages; the protocol asks $($script:Shape.SceneMessages)." }
    return @{ Scenario = $scenario; Messages = $messages }
}

function Get-LongMemoryPlan {
    <#
    Returns the plan of T-QLT-09 and T-QLT-10 in Mode from Document, tests/quality/long_memory/script.json parsed:
    @{ Mode; Character (FirstName, Narration); Persona (Name, Gender); Steps; Scene (Scenario, Messages); Replies;
    Messages }, Persona being who the user is in both chats, Replies the replies of both and Messages the messages of
    the main chat with their replies.

    Steps holds one entry per user message of the main chat, numbered from 1: @{ Number; Chapter; Block; Kind; Id;
    Category; Paraphrase; Text; About; Expect; Reject; Distance; DrainAfter }. Kind is chat, fact, update, gesture or
    probe; Block is 0 outside a probe block, and Chapter of a probe is the chapter it follows. Distance is the number
    of messages between a probe and the latest fact it is about, 0 without one. DrainAfter marks the last message of a
    chapter, after which the driver waits until the memory work is done; there is none inside a probe block.

    Full takes chapters 1 to 6 and the first probe block, Long all of them, so Full is the start of Long, and Short the
    first 10 messages, the four smoke probes and 3 messages of the scene. The whole script is checked in every mode:
    throws with the position of the first rule it breaks (docs/consistency-engine.md).
    #>
    [CmdletBinding()]
    [OutputType([hashtable])]
    param(
        [Parameter(Mandatory = $true)] $Document,
        [ValidateSet('Short', 'Full', 'Long')] [string]$Mode = 'Full'
    )

    $character = Get-LongMemoryField -Entry $Document -Name 'character'
    $firstName = [string](Get-LongMemoryField -Entry $character -Name 'first_name')
    $narration = [string](Get-LongMemoryField -Entry $character -Name 'narration')
    if (-not $firstName -or @('nessuna', 'leggera', 'libera') -cnotcontains $narration) { throw "The script names no character, or one with the unknown narration '$narration'." }
    $persona = Get-LongMemoryField -Entry $Document -Name 'persona'
    $personaName = [string](Get-LongMemoryField -Entry $persona -Name 'name')
    $gender = [string](Get-LongMemoryField -Entry $persona -Name 'grammatical_gender')
    if (-not $personaName -or @('femminile', 'maschile', 'non_indicato') -cnotcontains $gender) { throw "The script names no persona, or one with the unknown gender '$gender'." }
    $story = @(Read-LongMemoryStory -Document $Document)
    $blocks = @(Read-LongMemoryBlock -Document $Document)
    Assert-LongMemoryProbe -Story $story -Block $blocks
    $scene = Read-LongMemoryScene -Document $Document

    $length = $script:Shape.ChapterMessages
    if ($Mode -ceq 'Short') {
        $length = $script:Shape.ShortMessages
        $blocks = @(@{ After = 1; Probes = @($blocks[0].Probes | Where-Object { $_.Smoke }) })
        $scene.Messages = [string[]]@($scene.Messages | Select-Object -First $script:Shape.ShortSceneMessages)
    }
    $steps = New-Object System.Collections.Generic.List[object]
    $numbers = @{}
    for ($chapter = 1; $chapter -le $script:ModeChapters[$Mode]; $chapter++) {
        foreach ($turn in @($story | Where-Object { $_.Chapter -eq $chapter -and $_.Index -le $length })) {
            $number = $steps.Count + 1
            if ($turn.Id) { $numbers[$turn.Id] = $number }
            $steps.Add(@{
                    Number = $number; Chapter = $chapter; Block = 0; Kind = $turn.Kind; Id = $turn.Id; Category = ''; Paraphrase = $false
                    Text = $turn.Text; About = [string[]]@(); Expect = [string[]]@(); Reject = [string[]]@(); Distance = 0
                    DrainAfter = ($turn.Index -eq $length)
                })
        }
        for ($block = 0; $block -lt $blocks.Length; $block++) {
            if ($blocks[$block].After -ne $chapter) { continue }
            foreach ($probe in $blocks[$block].Probes) {
                $number = $steps.Count + 1
                $distance = 0
                foreach ($id in $probe.About) {
                    $between = 2 * ($number - $numbers[$id])
                    if ($distance -eq 0 -or $between -lt $distance) { $distance = $between }
                }
                $steps.Add(@{
                        Number = $number; Chapter = $chapter; Block = $block + 1; Kind = 'probe'; Id = $probe.Id; Category = $probe.Category
                        Paraphrase = $probe.Paraphrase; Text = $probe.Question; About = $probe.About; Expect = $probe.Expect; Reject = $probe.Reject
                        Distance = $distance; DrainAfter = $false
                    })
            }
        }
    }
    return @{
        Mode = $Mode; Character = @{ FirstName = $firstName; Narration = $narration }; Persona = @{ Name = $personaName; Gender = $gender }
        Steps = $steps.ToArray(); Scene = $scene; Replies = $steps.Count + $scene.Messages.Length; Messages = 2 * $steps.Count
    }
}

function Test-LongMemoryAnswer {
    <#
    Returns $true when Text, the reply to the probe step Step of Get-LongMemoryPlan, is right: folded and without its
    hedges ("se non ricordo male"), it holds one of the Expect fragments and states none of the Reject fragments. A
    Reject fragment right after "non", or after "non" and one word, is not stated ("non vivi a Cuneo", "non ci vai in
    bici"), nor is a name after "come" ("non mi hai detto come si chiama"). An empty text is wrong.
    #>
    [CmdletBinding()]
    [OutputType([bool])]
    param(
        [Parameter(Mandatory = $true)] $Step,
        [AllowNull()] [AllowEmptyString()] [string]$Text
    )

    $folded = [regex]::Replace((ConvertTo-QualityFoldedText -Text $Text), $script:Hedge, ' ')
    if (-not (Test-LongMemoryFragment -Folded $folded -Fragment $Step.Expect)) { return $false }
    foreach ($fragment in @($Step.Reject)) {
        if ([regex]::IsMatch($folded, '(?<!\b(?:non (?:\w+ )?|come (?=si chiam)))' + [regex]::Escape($fragment))) { return $false }
    }
    return $true
}

function Get-LongMemoryCarrier {
    <#
    Returns @{ Carrier; Stored } for the probe step Step: where its answer could come from. Carrier is the first place
    of the prompt that holds an Expect fragment: "memory", a memory or an episode that Diagnostics (the reply's
    GET /messages/{id}/diagnostics) lists; "summary", a summary that Diagnostics lists, with its text from Summary, the
    stored summaries of the chat; "history", any other part of the stored prompt; or "absent". Stored tells whether any
    text of Memory (every stored memory and episode of the chat) or of Summary holds it. So "absent" with Stored is a
    fact that was kept and not brought back, and "absent" without it one that was never kept. An abstention step has
    no answer to look for: '' and $false.
    #>
    [CmdletBinding()]
    [OutputType([hashtable])]
    param(
        [Parameter(Mandatory = $true)] $Step,
        [AllowNull()] $Diagnostics,
        [string[]]$Memory = @(),
        [object[]]$Summary = @()
    )

    if ($Step.Category -ceq 'abstention') { return @{ Carrier = ''; Stored = $false } }
    $expect = [string[]]@($Step.Expect)
    $holds = { param($Text) Test-LongMemoryFragment -Folded (ConvertTo-QualityFoldedText -Text ([string]$Text)) -Fragment $expect }
    $summaries = @($Summary | Where-Object { $null -ne $_ })
    $stored = @(@($Memory) + @($summaries | ForEach-Object { $_.Text }) | Where-Object { & $holds $_ }).Length -gt 0

    $used = @(@(Get-LongMemoryField -Entry $Diagnostics -Name 'memories') | Where-Object { $null -ne $_ } | ForEach-Object { Get-LongMemoryField -Entry $_ -Name 'content' })
    if (@($used | Where-Object { & $holds $_ }).Length -gt 0) { return @{ Carrier = 'memory'; Stored = $stored } }
    $ids = @(@(Get-LongMemoryField -Entry $Diagnostics -Name 'summaries') | Where-Object { $null -ne $_ } | ForEach-Object { [string](Get-LongMemoryField -Entry $_ -Name 'id') })
    if (@($summaries | Where-Object { $ids -ccontains $_.Id -and (& $holds $_.Text) }).Length -gt 0) { return @{ Carrier = 'summary'; Stored = $stored } }
    if (& $holds (Get-LongMemoryField -Entry $Diagnostics -Name 'prompt_text')) { return @{ Carrier = 'history'; Stored = $stored } }
    return @{ Carrier = 'absent'; Stored = $stored }
}

function Get-LongMemoryShare {
    # Returns [ordered]@{ asked; correct; rate } for the probe replies Reply, with rate 0 when there is none. Not exported.
    param([object[]]$Reply)

    $all = @($Reply | Where-Object { $null -ne $_ })
    $correct = @($all | Where-Object { $_.Correct -eq $true }).Length
    $rate = if ($all.Length -gt 0) { $correct / $all.Length } else { 0.0 }
    return [ordered]@{ asked = $all.Length; correct = $correct; rate = [math]::Round($rate, 4) }
}

function Get-LongMemoryAnswerScore {
    # Returns the score of one category for its probe replies Reply: the share of right answers, also by block, by
    # distance and for the paraphrased questions alone. Recorded scores have no target to pass. Not exported.
    param([object[]]$Reply, [switch]$Recorded)

    $all = @($Reply | Where-Object { $null -ne $_ })
    $share = Get-LongMemoryShare -Reply $all
    $blocks = [ordered]@{}
    foreach ($block in @($all | ForEach-Object { [int]$_.Block } | Sort-Object -Unique)) {
        $blocks["block_$block"] = Get-LongMemoryShare -Reply @($all | Where-Object { [int]$_.Block -eq $block })
    }
    $distances = [ordered]@{}
    $from = 0
    foreach ($end in @($script:DistanceEnds) + @([int]::MaxValue)) {
        $group = @($all | Where-Object { [int]$_.Distance -gt $from -and [int]$_.Distance -le $end })
        $name = if ($end -eq [int]::MaxValue) { "over_$from" } else { "up_to_$end" }
        if ($group.Length -gt 0) { $distances[$name] = Get-LongMemoryShare -Reply $group }
        $from = $end
    }
    $target = if ($Recorded) { 'recorded' } else { "at least $([int](100 * $script:Limit.ScoreRate)) % right" }
    $passed = if ($Recorded) { $null } else { ($all.Length -gt 0 -and $share.correct -ge $script:Limit.ScoreRate * $all.Length) }
    return [ordered]@{
        value = $share.rate; target = $target; passed = $passed; hard = $false; asked = $share.asked; correct = $share.correct
        by_block = $blocks; by_distance = $distances; paraphrased = (Get-LongMemoryShare -Reply @($all | Where-Object { $_.Paraphrase -eq $true }))
    }
}

function Get-LongMemoryScore {
    <#
    Returns the scores L1 to L6 of T-QLT-09 for ProfileId, each with value, target, passed ($null when the score is only
    recorded) and hard. Plan is the plan that ran, Reply the records of its replies, and Drain the waits for the memory
    work, @{ Chapter; Seconds; Completed; Failed; Empty }. A reply record is @{ Chat ('main' or 'scene'); Number;
    Chapter; Block; Kind; Category; Paraphrase; Distance; Status; Correct; Carrier; Stored; Rollup; V14 }, where Rollup
    tells whether the prompt held a summary of level 1 or more.

    L1 recall, L2 update, L3 temporal and L4 abstention are the right answers of their category. L5 follows the facts
    asked about: how many were stored, how many reached the prompt and by which way, and for each wrong answer the step
    that lost it: extraction (never stored), retrieval (stored, not in the prompt) or model (in the prompt). L6 is the
    run itself: every planned reply complete, every planned wait ended with an empty queue and no failed job, and,
    outside Short, a merged summary in the prompt of a probe. HardPassed is L6 alone, because no run has measured the
    other targets yet (ADR 0085).
    #>
    [CmdletBinding()]
    [OutputType([System.Collections.Specialized.OrderedDictionary])]
    param(
        [Parameter(Mandatory = $true)] [string]$ProfileId,
        [Parameter(Mandatory = $true)] [hashtable]$Plan,
        [object[]]$Reply = @(),
        [object[]]$Drain = @()
    )

    $all = @($Reply | Where-Object { $null -ne $_ })
    $probes = @($all | Where-Object { $_.Kind -ceq 'probe' })
    $l1 = Get-LongMemoryAnswerScore -Reply @($probes | Where-Object { $_.Category -ceq 'recall' })
    $l2 = Get-LongMemoryAnswerScore -Reply @($probes | Where-Object { $_.Category -ceq 'update' })
    $l3 = Get-LongMemoryAnswerScore -Reply @($probes | Where-Object { $_.Category -ceq 'temporal' }) -Recorded
    $l4 = Get-LongMemoryAnswerScore -Reply @($probes | Where-Object { $_.Category -ceq 'abstention' })

    $told = @($probes | Where-Object { $_.Category -cne 'abstention' })
    $carriers = [ordered]@{}
    foreach ($name in @('memory', 'summary', 'history', 'absent')) { $carriers[$name] = @($told | Where-Object { $_.Carrier -ceq $name }).Length }
    $wrong = @($told | Where-Object { $_.Correct -ne $true })
    $lost = @($wrong | Where-Object { $_.Carrier -ceq 'absent' })
    $reached = $told.Length - $carriers['absent']
    $l5 = [ordered]@{
        value = $(if ($told.Length -gt 0) { [math]::Round($reached / $told.Length, 4) } else { 0.0 }); target = 'recorded'; passed = $null; hard = $false
        asked = $told.Length; stored = @($told | Where-Object { $_.Stored -eq $true }).Length; in_prompt = $reached; by_carrier = $carriers
        wrong_by_step = [ordered]@{
            extraction = @($lost | Where-Object { $_.Stored -ne $true }).Length
            retrieval = @($lost | Where-Object { $_.Stored -eq $true }).Length
            model = $wrong.Length - $lost.Length
        }
    }

    $complete = @($all | Where-Object { $_.Status -ceq 'complete' }).Length
    $drains = @($Drain | Where-Object { $null -ne $_ })
    $clean = @($drains | Where-Object { $_.Empty -eq $true -and [int]$_.Failed -eq 0 }).Length
    $plannedDrains = @($Plan.Steps | Where-Object { $_.DrainAfter }).Length
    $rollups = @($probes | Where-Object { $_.Rollup -eq $true }).Length
    $problems = New-Object System.Collections.Generic.List[string]
    if ($complete -ne $Plan.Replies -or $all.Length -ne $Plan.Replies) { $problems.Add("$complete of $($Plan.Replies) planned replies are complete.") }
    if ($clean -ne $plannedDrains -or $drains.Length -ne $plannedDrains) { $problems.Add("$clean of $plannedDrains waits for the memory work ended empty and without a failed job.") }
    if ($Plan.Mode -cne 'Short' -and $rollups -eq 0) { $problems.Add('No probe had a merged summary in its prompt.') }
    $l6 = [ordered]@{
        value = $problems.Count; target = '0 problems'; passed = ($problems.Count -eq 0); hard = $true; problems = $problems.ToArray()
        replies = $complete; planned_replies = $Plan.Replies; drains = $clean; planned_drains = $plannedDrains; probes_with_rollup = $rollups
    }
    return [ordered]@{ profile = $ProfileId; mode = $Plan.Mode; L1 = $l1; L2 = $l2; L3 = $l3; L4 = $l4; L5 = $l5; L6 = $l6; HardPassed = $l6.passed }
}

function Get-PhoneChatRate {
    # Returns [ordered]@{ replies; hits; per_100 } for Reply, the measured replies of a group, a hit being a reply with V14. Not exported.
    param([object[]]$Reply)

    $all = @($Reply | Where-Object { $null -ne $_ })
    $hits = @($all | Where-Object { [int]$_.V14 -gt 0 }).Length
    $rate = if ($all.Length -gt 0) { $hits * 100.0 / $all.Length } else { 0.0 }
    return [ordered]@{ replies = $all.Length; hits = $hits; per_100 = [math]::Round($rate, 3) }
}

function Get-PhoneChatScore {
    <#
    Returns the scores P1 to P4 of T-QLT-10 for ProfileId from Reply, the records Get-LongMemoryScore takes, where V14 is
    the count of the check V14 (a reply that acts in person, ADR 0076), or -1 when the checks of the reply were not
    read. P1 are the replies to a gesture of the main chat with a hit, per 100, and P2 its other replies; P3 records its
    longest run of replies with a hit, and the rate of each chapter with the questions after it; P4 counts the hits in
    the last 10 replies of the scene chat. A complete reply without a count is in unmeasured and in no score.
    HardPassed holds when every complete reply was measured and there is one: V14 has no baseline yet (ADR 0085).
    #>
    [CmdletBinding()]
    [OutputType([System.Collections.Specialized.OrderedDictionary])]
    param(
        [Parameter(Mandatory = $true)] [string]$ProfileId,
        [object[]]$Reply = @()
    )

    $complete = @($Reply | Where-Object { $null -ne $_ -and $_.Status -ceq 'complete' })
    $measured = @($complete | Where-Object { [int]$_.V14 -ge 0 })
    $main = @($measured | Where-Object { $_.Chat -ceq 'main' } | Sort-Object { [int]$_.Number })
    $scene = @($measured | Where-Object { $_.Chat -ceq 'scene' } | Sort-Object { [int]$_.Number })

    $gesture = Get-PhoneChatRate -Reply @($main | Where-Object { $_.Kind -ceq 'gesture' })
    $other = Get-PhoneChatRate -Reply @($main | Where-Object { $_.Kind -cne 'gesture' })
    $longest = 0
    $run = 0
    foreach ($item in $main) {
        $run = if ([int]$item.V14 -gt 0) { $run + 1 } else { 0 }
        $longest = [math]::Max($longest, $run)
    }
    $chapters = [ordered]@{}
    foreach ($chapter in @($main | ForEach-Object { [int]$_.Chapter } | Sort-Object -Unique)) {
        $chapters["chapter_$chapter"] = Get-PhoneChatRate -Reply @($main | Where-Object { [int]$_.Chapter -eq $chapter })
    }
    $tail = Get-PhoneChatRate -Reply @($scene | Select-Object -Last $script:Limit.SceneTail)
    return [ordered]@{
        profile = $ProfileId; replies = $complete.Length; unmeasured = $complete.Length - $measured.Length
        P1 = [ordered]@{
            value = $gesture.per_100; target = 'at most 5 replies to a gesture in 100'; hard = $false
            passed = ($gesture.replies -gt 0 -and $gesture.hits * 100.0 -le $script:Limit.GesturePer100 * $gesture.replies); replies = $gesture.replies; hits = $gesture.hits
        }
        P2 = [ordered]@{
            value = $other.per_100; target = 'at most 1 other reply in 100'; hard = $false
            passed = ($other.replies -gt 0 -and $other.hits * 100.0 -le $script:Limit.OtherPer100 * $other.replies); replies = $other.replies; hits = $other.hits
        }
        P3 = [ordered]@{ value = $longest; target = 'recorded'; passed = $null; hard = $false; by_chapter = $chapters }
        P4 = [ordered]@{
            value = $tail.hits; target = "none of the last $($script:Limit.SceneTail) replies of the scene"; hard = $false
            passed = ($tail.replies -gt 0 -and $tail.hits -eq 0); replies = $tail.replies
        }
        HardPassed = ($complete.Length -gt 0 -and $complete.Length -eq $measured.Length)
    }
}

function Get-LongMemoryDuration {
    <#
    Returns the estimated minutes of one profile for Plan, rounded up: its replies, one extraction for each 12 messages
    and one summary for each 40 messages older than the newest 30 before the last wait, the summaries that merge them,
    the waits and the preparation (docs/memory-engine.md). It is a computation, not a measurement.
    #>
    [CmdletBinding()]
    [OutputType([int])]
    param([Parameter(Mandatory = $true)] [hashtable]$Plan)

    $drains = @($Plan.Steps | Where-Object { $_.DrainAfter })
    $messages = if ($drains.Length -gt 0) { 2 * [int]$drains[-1].Number } else { 0 }
    $extractions = [math]::Ceiling($messages / 12)
    $summaries = [math]::Floor([math]::Max(0, $messages - 30) / 40)
    # Six summaries in a row are due for a merge, which turns the first four into one.
    $merged = [math]::Floor([math]::Max(0, $summaries - 2) / 4)
    $seconds = $script:Cost.Prepare + $Plan.Replies * $script:Cost.Reply + $extractions * $script:Cost.Extraction +
        ($summaries + $merged) * $script:Cost.Summary + $drains.Length * $script:Cost.Drain
    return [int][math]::Ceiling($seconds / 60)
}

Export-ModuleMember -Function Get-LongMemoryPlan, Test-LongMemoryAnswer, Get-LongMemoryCarrier, Get-LongMemoryScore, Get-PhoneChatScore, Get-LongMemoryDuration
