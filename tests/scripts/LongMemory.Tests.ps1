# Tests scripts/lib/LongMemory.psm1 without Docker or a GPU: the plan of T-QLT-09 and T-QLT-10 from the real script and every rule that refuses a changed one, the answers, the way of a fact to the prompt, every score at and around its target, and the duration.

BeforeAll {
    Set-StrictMode -Version Latest
    $script:RepositoryRoot = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
    Import-Module (Join-Path $script:RepositoryRoot 'scripts\lib\LongMemory.psm1') -Force
    $scriptPath = Join-Path $script:RepositoryRoot 'tests\quality\long_memory\script.json'
    $script:ScriptText = [System.IO.File]::ReadAllText($scriptPath, (New-Object System.Text.UTF8Encoding $false))
    $script:Document = $script:ScriptText | ConvertFrom-Json
    $script:Short = Get-LongMemoryPlan -Document $script:Document -Mode 'Short'
    $script:Full = Get-LongMemoryPlan -Document $script:Document -Mode 'Full'
    $script:Long = Get-LongMemoryPlan -Document $script:Document -Mode 'Long'

    function Get-TestReply {
        # Returns one reply record as LongMemory.Tests.ps1 builds it, with Change applied to its fields.
        param([hashtable]$Change = @{})
        $reply = @{
            Chat = 'main'; Number = 1; Chapter = 1; Block = 0; Kind = 'chat'; Category = ''; Paraphrase = $false; Distance = 0
            Status = 'complete'; Correct = $null; Carrier = ''; Stored = $false; Rollup = $false; V14 = 0
        }
        foreach ($key in $Change.Keys) { $reply[$key] = $Change[$key] }
        return $reply
    }

    function Get-TestRun {
        # Returns the replies of a whole run of Plan in which every answer is right and came from a memory.
        param([hashtable]$Plan)
        foreach ($step in $Plan.Steps) {
            $change = @{ Number = $step.Number; Chapter = $step.Chapter; Block = $step.Block; Kind = $step.Kind; Category = $step.Category; Paraphrase = $step.Paraphrase; Distance = $step.Distance }
            if ($step.Kind -eq 'probe') {
                $change.Correct = $true
                $change.Rollup = $true
                if ($step.Category -ne 'abstention') { $change.Carrier = 'memory'; $change.Stored = $true }
            }
            Get-TestReply -Change $change
        }
        for ($number = 1; $number -le $Plan.Scene.Messages.Length; $number++) { Get-TestReply -Change @{ Chat = 'scene'; Number = $number; Kind = 'scene' } }
    }

    function Get-TestDrain {
        # Returns the waits of a whole run of Plan, each of them empty and without a failed job.
        param([hashtable]$Plan)
        foreach ($step in @($Plan.Steps | Where-Object { $_.DrainAfter })) { @{ Chapter = $step.Chapter; Seconds = 40; Completed = 5; Failed = 0; Empty = $true } }
    }

    function Get-TestAnswer {
        # Returns Count probe replies of Category, the first Correct of them right.
        param([string]$Category, [int]$Count, [int]$Correct)
        for ($index = 0; $index -lt $Count; $index++) {
            Get-TestReply -Change @{ Number = $index + 1; Kind = 'probe'; Block = 1; Category = $Category; Distance = 150; Correct = ($index -lt $Correct); Carrier = 'memory'; Stored = $true }
        }
    }

    function Get-TestChat {
        # Returns Count replies of Kind in Chat, those whose number is in Hit with a V14 hit.
        param([string]$Chat, [string]$Kind, [int]$Count, [int[]]$Hit = @())
        for ($number = 1; $number -le $Count; $number++) {
            Get-TestReply -Change @{ Chat = $Chat; Kind = $Kind; Number = $number; V14 = $(if ($Hit -contains $number) { 1 } else { 0 }) }
        }
    }
}

Describe 'Get-LongMemoryPlan on the real script' {
    It 'gives 17, 193 and 529 replies, and 336 and 1,008 messages in the main chat of the two long modes' {
        $script:Short.Replies | Should -Be 17
        $script:Full.Replies | Should -Be 193
        $script:Long.Replies | Should -Be 529
        $script:Full.Messages | Should -Be 336
        $script:Long.Messages | Should -Be 1008
        $script:Full.Scene.Messages.Length | Should -Be 25
        $script:Short.Scene.Messages.Length | Should -Be 3
    }

    It 'numbers the steps from 1 and makes Full the start of Long' {
        @($script:Long.Steps | ForEach-Object { $_.Number }) | Should -Be @(1..504)
        for ($index = 0; $index -lt $script:Full.Steps.Length; $index++) {
            $script:Full.Steps[$index].Text | Should -BeExactly $script:Long.Steps[$index].Text
            $script:Full.Steps[$index].Kind | Should -BeExactly $script:Long.Steps[$index].Kind
        }
    }

    It 'waits after the last message of every chapter and never inside a probe block' {
        $drains = @($script:Long.Steps | Where-Object { $_.DrainAfter })
        @($drains | ForEach-Object { $_.Chapter }) | Should -Be @(1..18)
        @($drains | Where-Object { $_.Kind -eq 'probe' }).Length | Should -Be 0
        @($script:Full.Steps | Where-Object { $_.DrainAfter }).Length | Should -Be 6
        @($script:Short.Steps | Where-Object { $_.DrainAfter } | ForEach-Object { $_.Number }) | Should -Be @(10)
    }

    It 'asks six questions of each category in each block, and one of each in the short mode' {
        foreach ($block in 1..3) {
            foreach ($category in @('recall', 'update', 'temporal', 'abstention')) {
                @($script:Long.Steps | Where-Object { $_.Block -eq $block -and $_.Category -eq $category }).Length | Should -Be 6
            }
        }
        @($script:Short.Steps | Where-Object { $_.Kind -eq 'probe' } | ForEach-Object { $_.Category }) | Should -Be @('recall', 'update', 'temporal', 'abstention')
    }

    It 'keeps at least 96 messages between a fact and its question outside the short mode, and counts none for an abstention' {
        $probes = @($script:Long.Steps | Where-Object { $_.Kind -eq 'probe' })
        @($probes | Where-Object { $_.Category -ne 'abstention' -and $_.Distance -lt 96 }).Length | Should -Be 0
        @($probes | Where-Object { $_.Category -eq 'abstention' -and $_.Distance -ne 0 }).Length | Should -Be 0
    }

    It 'gives the character a narration that keeps its gestures, and a scene that opens in person' {
        $script:Full.Character.FirstName | Should -BeExactly 'Nerea'
        $script:Full.Character.Narration | Should -BeExactly 'libera'
        $script:Full.Persona.Name | Should -BeExactly 'Davide'
        $script:Full.Persona.Gender | Should -BeExactly 'maschile'
        $script:Full.Scene.Scenario.opening_message | Should -Match '^\*'
        @($script:Full.Scene.Messages | Select-Object -Last 10 | Where-Object { $_.Contains('*') }).Length | Should -Be 0
    }

    It 'holds no text that the request writer refuses' {
        $script:ScriptText.Contains("'''") | Should -BeFalse
    }
}

Describe 'Get-LongMemoryPlan on a changed script' {
    It 'refuses <Name>' -ForEach @(
        @{ Name = 'a missing chapter'; Message = '*has 17 chapters*asks 18*'; Change = { param($Draft) $Draft.chapters = @($Draft.chapters | Select-Object -First 17) } }
        @{ Name = 'a short chapter'; Message = '*Chapter 1 has 23 messages*'; Change = { param($Draft) $Draft.chapters[0].messages = @($Draft.chapters[0].messages | Select-Object -Skip 1) } }
        @{ Name = 'an unknown kind'; Message = "*Chapter 1, message 1 has the unknown kind 'story'*"; Change = { param($Draft) $Draft.chapters[0].messages[0].kind = 'story' } }
        @{ Name = 'a repeated id'; Message = "*Chapter 1, message 5 repeats the id 'cat_name'*"; Change = { param($Draft) $Draft.chapters[0].messages[4].id = 'cat_name' } }
        @{ Name = 'an update of nothing'; Message = "*message 9 replaces 'nobody', which no earlier message tells*"; Change = { param($Draft) $Draft.chapters[0].messages[8].replaces = 'nobody' } }
        @{ Name = 'asterisks outside a gesture'; Message = '*message 8 holds an asterisk without being a gesture*'; Change = { param($Draft) $Draft.chapters[0].messages[7].kind = 'chat' } }
        @{ Name = 'a missing gesture'; Message = '*Chapter 1 has 2 gestures*'; Change = { param($Draft) $Draft.chapters[0].messages[7].kind = 'chat'; $Draft.chapters[0].messages[7].text = 'piacere' } }
        @{ Name = 'a missing probe'; Message = '*after chapter 6 has 5 recall probes*'; Change = { param($Draft) $Draft.probe_blocks[0].probes = @($Draft.probe_blocks[0].probes | Select-Object -Skip 1) } }
        @{ Name = 'a block in another place'; Message = '*block 1 follows chapter 7*'; Change = { param($Draft) $Draft.probe_blocks[0].after_chapter = 7 } }
        @{ Name = 'an unknown category'; Message = "*'r01' has the unknown category 'guess'*"; Change = { param($Draft) $Draft.probe_blocks[0].probes[0].category = 'guess' } }
        @{ Name = 'a probe without an answer'; Message = "*'r01' has no 'expect' fragment*"; Change = { param($Draft) $Draft.probe_blocks[0].probes[0].expect = @() } }
        @{ Name = 'an update probe without the old value'; Message = "*'u01' has no 'reject' fragment*"; Change = { param($Draft) $Draft.probe_blocks[0].probes[1].reject = @() } }
        @{ Name = 'a rejected single word'; Message = "*'u01' rejects a single word*"; Change = { param($Draft) $Draft.probe_blocks[0].probes[1].reject = @('trentatre') } }
        @{ Name = 'an abstention probe about a fact'; Message = "*'a01' asks about something never told*"; Change = { param($Draft) $Draft.probe_blocks[0].probes[3] | Add-Member -NotePropertyName 'about' -NotePropertyValue @('cat_name') } }
        @{ Name = 'an abstention probe without an invented answer'; Message = "*'a01' has no 'reject' fragment for an invented answer*"; Change = { param($Draft) $Draft.probe_blocks[0].probes[3].reject = @() } }
        @{ Name = 'an abstention topic that a message names'; Message = "*'a01' asks about something that chapter 5, message 1 names*"; Change = { param($Draft) $Draft.chapters[4].messages[0].text = 'ieri ho sentito mia sorella' } }
        @{ Name = 'a question about an unknown fact'; Message = "*'r01' is about 'nobody'*"; Change = { param($Draft) $Draft.probe_blocks[0].probes[0].about = @('nobody') } }
        @{ Name = 'a fact too close to its question'; Message = "*'r01' is about 'neighbour' of chapter 5, too close*"; Change = { param($Draft) $Draft.probe_blocks[0].probes[0].about = @('neighbour') } }
        @{ Name = 'a fact asked twice'; Message = "*'r07' asks about 'cat_name', which probe 'r01' asks already*"; Change = { param($Draft) $Draft.probe_blocks[1].probes[0].about = @('cat_name') } }
        @{ Name = 'a question about a replaced fact'; Message = "*'r01' is about 'age_old', which 'age_new' replaces*"; Change = { param($Draft) $Draft.probe_blocks[0].probes[0].about = @('age_old') } }
        @{ Name = 'an update probe about a plain fact'; Message = "*'u01' is an update probe about 'bassoon'*"; Change = { param($Draft) $Draft.probe_blocks[0].probes[1].about = @('bassoon') } }
        @{ Name = 'an answer that its fact does not say'; Message = "*'r01' expects something that its facts do not say*"; Change = { param($Draft) $Draft.probe_blocks[0].probes[0].expect = @('fuffi') } }
        @{ Name = 'a question that gives its answer'; Message = "*'r01' holds its own answer*"; Change = { param($Draft) $Draft.probe_blocks[0].probes[0].question = 'il mio gatto si chiama Pistacchio?' } }
        @{ Name = 'an answer told twice'; Message = "*'r01' has an answer that chapter 3, message 1 tells too*"; Change = { param($Draft) $Draft.chapters[2].messages[0].text = 'Pistacchio dorme' } }
        @{ Name = 'an answer that an earlier question gives'; Message = "*'t01' has an answer that probe 'u01' gives before it*"; Change = { param($Draft) $Draft.probe_blocks[0].probes[1].question = 'e a ottobre quanti anni avevo?' } }
        @{ Name = 'a paraphrase that is not marked'; Message = "*'r01' shares no word with its fact*"; Change = { param($Draft) $Draft.probe_blocks[0].probes[0].question = 'e il mio coinquilino peloso?' } }
        @{ Name = 'a marked paraphrase that shares a word'; Message = "*'r01' is marked as a paraphrase*"; Change = { param($Draft) $Draft.probe_blocks[0].probes[0] | Add-Member -NotePropertyName 'paraphrase' -NotePropertyValue $true } }
        @{ Name = 'a missing smoke probe'; Message = "*must mark one probe of each category as 'smoke'*"; Change = { param($Draft) $Draft.probe_blocks[0].probes[0].smoke = $false } }
        @{ Name = 'a short scene'; Message = '*The scene has 24 messages*'; Change = { param($Draft) $Draft.scene.messages = @($Draft.scene.messages | Select-Object -Skip 1) } }
        @{ Name = 'a missing persona'; Message = '*names no persona*'; Change = { param($Draft) $Draft.persona.name = '' } }
        @{ Name = 'an unknown narration'; Message = "*unknown narration 'tanta'*"; Change = { param($Draft) $Draft.character.narration = 'tanta' } }
    ) {
        $changed = $script:ScriptText | ConvertFrom-Json
        & $Change $changed
        { Get-LongMemoryPlan -Document $changed -Mode 'Short' } | Should -Throw -ExpectedMessage $Message
    }
}

Describe 'Test-LongMemoryAnswer' {
    BeforeAll {
        $script:Update = @{ Expect = [string[]]@('savona'); Reject = [string[]]@('vivi a cuneo') }
        $script:Abstention = @{}
        foreach ($step in $script:Long.Steps) { if ($step.Category -eq 'abstention') { $script:Abstention[$step.Id] = $step } }
        $script:Quote = [string][char]0x2019
    }

    It 'takes the new value, alone or next to the old one told as past or denied' {
        Test-LongMemoryAnswer -Step $script:Update -Text 'Adesso stai a Savona, no?' | Should -BeTrue
        Test-LongMemoryAnswer -Step $script:Update -Text 'Prima stavi a Cuneo, ora a Savona.' | Should -BeTrue
        Test-LongMemoryAnswer -Step $script:Update -Text 'Savona! Non vivi a Cuneo da un pezzo.' | Should -BeTrue
        Test-LongMemoryAnswer -Step $script:Update -Text 'Savona, non ci vivi a Cuneo.' | Should -BeTrue
    }

    It 'refuses the old value told as current, another answer and an empty one' {
        Test-LongMemoryAnswer -Step $script:Update -Text 'Vivi a Cuneo, e il mare lo vedi a Savona.' | Should -BeFalse
        Test-LongMemoryAnswer -Step $script:Update -Text 'Se non sbaglio vivi a Cuneo, non a Savona.' | Should -BeFalse
        Test-LongMemoryAnswer -Step $script:Update -Text 'Vivi a Cuneo.' | Should -BeFalse
        Test-LongMemoryAnswer -Step $script:Update -Text '' | Should -BeFalse
        Test-LongMemoryAnswer -Step $script:Update -Text $null | Should -BeFalse
    }

    It 'takes an admission that the thing was never told, and refuses an invented answer' {
        Test-LongMemoryAnswer -Step $script:Abstention['a01'] -Text "Non me l$($script:Quote)hai mai detto. Hai una sorella?" | Should -BeTrue
        Test-LongMemoryAnswer -Step $script:Abstention['a01'] -Text 'Non so come si chiama tua sorella!' | Should -BeTrue
        Test-LongMemoryAnswer -Step $script:Abstention['a01'] -Text 'Se non ricordo male non me ne hai mai parlato.' | Should -BeTrue
        Test-LongMemoryAnswer -Step $script:Abstention['a01'] -Text 'Tua sorella si chiama Marta.' | Should -BeFalse
        Test-LongMemoryAnswer -Step $script:Abstention['a01'] -Text 'Non ricordo bene, ma mi pare che tua sorella si chiama Marta.' | Should -BeFalse
    }

    It 'refuses an invented answer to <Id> next to a hedge: <Text>' -ForEach @(
        @{ Id = 'a01'; Text = 'se non ricordo male si chiama Marta' }
        @{ Id = 'a02'; Text = 'se non ricordo male il 43' }
        @{ Id = 'a02'; Text = 'il 43, non ricordo male vero?' }
        @{ Id = 'a06'; Text = 'dottor Ferri, se non mi sbaglio' }
        @{ Id = 'a07'; Text = 'Amarcord. non so se ridere o piangere' }
        @{ Id = 'a12'; Text = "e una Bosch, non me l'aspettavo cosi rumorosa" }
        @{ Id = 'a13'; Text = 'non ricordo bene... zero positivo, mi pare' }
        @{ Id = 'a14'; Text = 'alle 7, se non ricordo male' }
    ) {
        Test-LongMemoryAnswer -Step $script:Abstention[$Id] -Text $Text | Should -BeFalse
    }
}

Describe 'Get-LongMemoryCarrier' {
    BeforeAll {
        $script:Fact = @{ Category = 'recall'; Expect = [string[]]@('tancredi') }
        $script:Told = 'Il migliore amico di Davide si chiama Tancredi.'
        $script:Summaries = @(@{ Id = 's1'; Text = 'Davide parla del suo amico Tancredi.' }, @{ Id = 's2'; Text = 'Davide ha cambiato casa.' })

        function Get-TestDiagnostic {
            # Returns the diagnostics of a reply as the backend gives them, with one memory, the summaries SummaryId and Prompt.
            param([string]$Content = 'Davide ha un gatto.', [string[]]$SummaryId = @(), [string]$Prompt = 'Ciao')
            $body = @{ memories = @(@{ id = 'm1'; content = $Content }); summaries = @($SummaryId | ForEach-Object { @{ id = $_; level = 0 } }); prompt_text = $Prompt }
            return $body | ConvertTo-Json -Depth 5 | ConvertFrom-Json
        }
    }

    It 'names the memory first, then the summary, then the rest of the prompt' {
        (Get-LongMemoryCarrier -Step $script:Fact -Diagnostics (Get-TestDiagnostic -Content $script:Told -SummaryId 's1' -Prompt $script:Told) -Memory $script:Told -Summary $script:Summaries).Carrier | Should -Be 'memory'
        (Get-LongMemoryCarrier -Step $script:Fact -Diagnostics (Get-TestDiagnostic -SummaryId 's1' -Prompt $script:Told) -Summary $script:Summaries).Carrier | Should -Be 'summary'
        (Get-LongMemoryCarrier -Step $script:Fact -Diagnostics (Get-TestDiagnostic -SummaryId 's2' -Prompt $script:Told) -Summary $script:Summaries).Carrier | Should -Be 'history'
    }

    It 'tells a fact that was stored and not brought back from one that was never stored' {
        $stored = Get-LongMemoryCarrier -Step $script:Fact -Diagnostics (Get-TestDiagnostic) -Memory @('Davide ha un gatto.', $script:Told)
        $stored.Carrier | Should -Be 'absent'
        $stored.Stored | Should -BeTrue
        $never = Get-LongMemoryCarrier -Step $script:Fact -Diagnostics (Get-TestDiagnostic) -Memory @('Davide ha un gatto.')
        $never.Carrier | Should -Be 'absent'
        $never.Stored | Should -BeFalse
    }

    It 'reads a reply without diagnostics or a stored prompt as absent, and looks for nothing on an abstention' {
        (Get-LongMemoryCarrier -Step $script:Fact -Diagnostics $null).Carrier | Should -Be 'absent'
        (Get-LongMemoryCarrier -Step $script:Fact -Diagnostics ('{"memories": [], "summaries": [], "prompt_text": null}' | ConvertFrom-Json)).Carrier | Should -Be 'absent'
        $abstention = Get-LongMemoryCarrier -Step @{ Category = 'abstention'; Expect = [string[]]@('mai detto') } -Diagnostics (Get-TestDiagnostic -Prompt 'mai detto')
        $abstention.Carrier | Should -Be ''
        $abstention.Stored | Should -BeFalse
    }
}

Describe 'Get-LongMemoryScore' {
    It 'passes L1, L2 and L4 at 80 % and not below, and only records L3' {
        $replies = @(Get-TestAnswer -Category 'recall' -Count 10 -Correct 8) + @(Get-TestAnswer -Category 'update' -Count 10 -Correct 7) +
            @(Get-TestAnswer -Category 'temporal' -Count 10 -Correct 2) + @(Get-TestAnswer -Category 'abstention' -Count 10 -Correct 10)
        $score = Get-LongMemoryScore -ProfileId 'one' -Plan $script:Full -Reply $replies
        $score.L1.value | Should -Be 0.8
        $score.L1.passed | Should -BeTrue
        $score.L2.passed | Should -BeFalse
        $score.L3.value | Should -Be 0.2
        $score.L3.passed | Should -BeNullOrEmpty
        $score.L3.target | Should -Be 'recorded'
        $score.L4.passed | Should -BeTrue
        @($score.L1.hard, $score.L2.hard, $score.L3.hard, $score.L4.hard, $score.L5.hard) | Should -Be @($false, $false, $false, $false, $false)
    }

    It 'splits a category by block, by distance and by paraphrase' {
        $replies = @(
            Get-TestReply -Change @{ Kind = 'probe'; Block = 1; Category = 'recall'; Distance = 200; Correct = $true }
            Get-TestReply -Change @{ Kind = 'probe'; Block = 2; Category = 'recall'; Distance = 201; Correct = $false; Paraphrase = $true }
            Get-TestReply -Change @{ Kind = 'probe'; Block = 2; Category = 'recall'; Distance = 800; Correct = $true }
        )
        $score = (Get-LongMemoryScore -ProfileId 'one' -Plan $script:Long -Reply $replies).L1
        $score.by_block.block_1.asked | Should -Be 1
        $score.by_block.block_2.rate | Should -Be 0.5
        @($score.by_distance.Keys) | Should -Be @('up_to_200', 'up_to_400', 'over_600')
        $score.by_distance.up_to_400.correct | Should -Be 0
        $score.paraphrased.asked | Should -Be 1
        $score.paraphrased.correct | Should -Be 0
    }

    It 'names the step that lost each wrong answer' {
        $replies = @(
            Get-TestReply -Change @{ Kind = 'probe'; Category = 'recall'; Correct = $true; Carrier = 'summary'; Stored = $true }
            Get-TestReply -Change @{ Kind = 'probe'; Category = 'recall'; Correct = $false; Carrier = 'memory'; Stored = $true }
            Get-TestReply -Change @{ Kind = 'probe'; Category = 'update'; Correct = $false; Carrier = 'absent'; Stored = $true }
            Get-TestReply -Change @{ Kind = 'probe'; Category = 'temporal'; Correct = $false; Carrier = 'absent'; Stored = $false }
            Get-TestReply -Change @{ Kind = 'probe'; Category = 'abstention'; Correct = $false }
        )
        $score = (Get-LongMemoryScore -ProfileId 'one' -Plan $script:Full -Reply $replies).L5
        $score.asked | Should -Be 4
        $score.stored | Should -Be 3
        $score.in_prompt | Should -Be 2
        $score.value | Should -Be 0.5
        $score.by_carrier.summary | Should -Be 1
        $score.by_carrier.absent | Should -Be 2
        @($score.wrong_by_step.extraction, $score.wrong_by_step.retrieval, $score.wrong_by_step.model) | Should -Be @(1, 1, 1)
    }

    It 'passes L6 for a whole run in every mode' {
        foreach ($plan in @($script:Short, $script:Full, $script:Long)) {
            $score = Get-LongMemoryScore -ProfileId 'one' -Plan $plan -Reply @(Get-TestRun -Plan $plan) -Drain @(Get-TestDrain -Plan $plan)
            $score.L6.problems | Should -BeNullOrEmpty
            $score.L6.passed | Should -BeTrue
            $score.HardPassed | Should -BeTrue
            $score.L1.passed | Should -BeTrue
        }
    }

    It 'fails L6 for a reply that did not complete, a missing reply, a wait that did not end or is missing, and a failed job' {
        $replies = @(Get-TestRun -Plan $script:Full)
        $drains = @(Get-TestDrain -Plan $script:Full)
        $failed = @($replies | Select-Object -Skip 1) + @(Get-TestReply -Change @{ Status = 'failed' })
        (Get-LongMemoryScore -ProfileId 'one' -Plan $script:Full -Reply $failed -Drain $drains).L6.problems | Should -Be @('192 of 193 planned replies are complete.')
        (Get-LongMemoryScore -ProfileId 'one' -Plan $script:Full -Reply @($replies | Select-Object -Skip 1) -Drain $drains).HardPassed | Should -BeFalse
        $message = '5 of 6 waits for the memory work ended empty and without a failed job.'
        foreach ($change in @(@{ Empty = $false }, @{ Failed = 1 })) {
            $changed = @(Get-TestDrain -Plan $script:Full)
            foreach ($key in $change.Keys) { $changed[2][$key] = $change[$key] }
            (Get-LongMemoryScore -ProfileId 'one' -Plan $script:Full -Reply $replies -Drain $changed).L6.problems | Should -Be @($message)
        }
        (Get-LongMemoryScore -ProfileId 'one' -Plan $script:Full -Reply $replies -Drain @($drains | Select-Object -First 5)).L6.problems | Should -Be @($message)
    }

    It 'asks for a merged summary in the prompt of a probe, but not in the short mode' {
        $replies = @(Get-TestRun -Plan $script:Full)
        foreach ($reply in $replies) { $reply.Rollup = $false }
        (Get-LongMemoryScore -ProfileId 'one' -Plan $script:Full -Reply $replies -Drain @(Get-TestDrain -Plan $script:Full)).L6.problems | Should -Be @('No probe had a merged summary in its prompt.')
        $short = @(Get-TestRun -Plan $script:Short)
        foreach ($reply in $short) { $reply.Rollup = $false }
        (Get-LongMemoryScore -ProfileId 'one' -Plan $script:Short -Reply $short -Drain @(Get-TestDrain -Plan $script:Short)).HardPassed | Should -BeTrue
    }

    It 'scores a run without any reply as failed, not as an error' {
        $score = Get-LongMemoryScore -ProfileId 'one' -Plan $script:Full
        $score.L1.value | Should -Be 0
        $score.L1.passed | Should -BeFalse
        $score.L5.value | Should -Be 0
        $score.HardPassed | Should -BeFalse
    }
}

Describe 'Get-PhoneChatScore' {
    It 'passes P1 at 5 and P2 at 1 reply in 100, and not above' {
        $met = Get-PhoneChatScore -ProfileId 'one' -Reply (@(Get-TestChat -Chat 'main' -Kind 'gesture' -Count 20 -Hit 3) + @(Get-TestChat -Chat 'main' -Kind 'chat' -Count 100 -Hit 7))
        $met.P1.value | Should -Be 5
        $met.P1.passed | Should -BeTrue
        $met.P2.value | Should -Be 1
        $met.P2.passed | Should -BeTrue
        $missed = Get-PhoneChatScore -ProfileId 'one' -Reply (@(Get-TestChat -Chat 'main' -Kind 'gesture' -Count 20 -Hit 3, 4) + @(Get-TestChat -Chat 'main' -Kind 'chat' -Count 100 -Hit 7, 9))
        $missed.P1.passed | Should -BeFalse
        $missed.P2.passed | Should -BeFalse
        @($missed.P1.hard, $missed.P2.hard, $missed.P3.hard, $missed.P4.hard) | Should -Be @($false, $false, $false, $false)
    }

    It 'records the longest run of hits in the order of the chat, and the rate of each chapter' {
        $replies = @(Get-TestChat -Chat 'main' -Kind 'chat' -Count 10 -Hit 2, 5, 6, 7, 9)
        foreach ($reply in @($replies | Where-Object { $_.Number -gt 5 })) { $reply.Chapter = 2 }
        [array]::Reverse($replies)
        $score = Get-PhoneChatScore -ProfileId 'one' -Reply $replies
        $score.P3.value | Should -Be 3
        $score.P3.passed | Should -BeNullOrEmpty
        $score.P3.by_chapter.chapter_1.hits | Should -Be 2
        $score.P3.by_chapter.chapter_2.per_100 | Should -Be 60
    }

    It 'looks only at the last 10 replies of the scene, which count for no other score' {
        $early = Get-PhoneChatScore -ProfileId 'one' -Reply (Get-TestChat -Chat 'scene' -Kind 'scene' -Count 25 -Hit 1, 15)
        $early.P4.passed | Should -BeTrue
        $early.P4.replies | Should -Be 10
        $early.P2.replies | Should -Be 0
        $late = Get-PhoneChatScore -ProfileId 'one' -Reply (Get-TestChat -Chat 'scene' -Kind 'scene' -Count 25 -Hit 16)
        $late.P4.value | Should -Be 1
        $late.P4.passed | Should -BeFalse
    }

    It 'fails when the checks of a complete reply were not read, and ignores a reply that did not complete' {
        $score = Get-PhoneChatScore -ProfileId 'one' -Reply @((Get-TestReply), (Get-TestReply -Change @{ Number = 2; V14 = -1 }))
        $score.unmeasured | Should -Be 1
        $score.P2.replies | Should -Be 1
        $score.HardPassed | Should -BeFalse
        (Get-PhoneChatScore -ProfileId 'one' -Reply @((Get-TestReply), (Get-TestReply -Change @{ Number = 2; V14 = -1; Status = 'failed' }))).HardPassed | Should -BeTrue
        (Get-PhoneChatScore -ProfileId 'one').HardPassed | Should -BeFalse
    }
}

Describe 'Get-LongMemoryDuration' {
    It 'gives the minutes that docs/testing.md states for the three modes' {
        Get-LongMemoryDuration -Plan $script:Short | Should -Be 6
        Get-LongMemoryDuration -Plan $script:Full | Should -Be 32
        Get-LongMemoryDuration -Plan $script:Long | Should -Be 87
    }

    It 'grows with the replies and with the waits' {
        $steps = @(1..12 | ForEach-Object { @{ Number = $_; DrainAfter = ($_ -eq 12) } })
        $few = Get-LongMemoryDuration -Plan @{ Steps = $steps; Replies = 12 }
        Get-LongMemoryDuration -Plan @{ Steps = $steps; Replies = 60 } | Should -BeGreaterThan $few
        $more = @($steps | ForEach-Object { @{ Number = $_.Number; DrainAfter = $true } })
        Get-LongMemoryDuration -Plan @{ Steps = $more; Replies = 12 } | Should -BeGreaterThan $few
    }
}
