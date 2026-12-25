# Tests scripts/lib/ImageModels.psm1 without Docker or a GPU: the choice of what runs, the files and the guide, the blind page and the key that is written once, the answers, and the verdict at and around each limit of ADR 0106.

BeforeAll {
    Set-StrictMode -Version Latest
    $script:RepositoryRoot = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
    Import-Module (Join-Path $script:RepositoryRoot 'scripts\lib\ImageModels.psm1') -Force
    Import-Module (Join-Path $script:RepositoryRoot 'scripts\lib\GpuLevel.psm1') -Force
    $script:Utf8 = New-Object System.Text.UTF8Encoding $false
    $script:Candidates = @(Get-ImageModelCandidate -Root $script:RepositoryRoot)
    $script:Ids = [string[]]@($script:Candidates | ForEach-Object { $_.id })
    $script:Template = [System.IO.File]::ReadAllText((Join-Path $script:RepositoryRoot 'tests\quality\image_models\page.html'), $script:Utf8)

    function Get-TestFile {
        # Returns the files of the models Id as Get-GpuModelFile finds them in a volume that holds them.
        param([string[]]$Id)
        $files = @{}
        foreach ($entry in @($script:Candidates | Where-Object { $Id -ccontains $_.id })) {
            foreach ($file in $entry.files) { $files["image/$($file.folder)/$($file.name)"] = @{ Bytes = [long]$file.bytes; Sha256 = [string]$file.sha256 } }
        }
        return $files
    }

    function Get-TestRun {
        # Returns the run of Style with every model in place.
        param([string]$Style)
        return (Get-ImageModelRun -Candidate $script:Candidates -Selection (Get-ImageModelSelection -Select @($Style)) -Ready $script:Ids).Runs[0]
    }

    function Get-TestCell {
        # Returns the renders of a whole comparison of Style as ImageModels.Tests.ps1 of the quality level builds them:
        # six people, two seeds and the scenes of the style, each picture a small file with a content of its own.
        param([string]$Style)
        $run = Get-TestRun -Style $Style
        $scenes = if ($Style -eq 'anime') { @('window', 'mug', 'street', 'two') } else { @('window', 'mug', 'street') }
        $folder = Join-Path $TestDrive "pictures-$Style"
        $null = New-Item -ItemType Directory -Force -Path $folder
        $number = 0
        foreach ($model in @($run.Reference, $run.Challenger)) {
            foreach ($seed in @(1, 2)) {
                foreach ($person in @('A', 'B', 'C', 'D', 'E', 'F')) {
                    foreach ($scene in $scenes) {
                        $number++
                        $path = Join-Path $folder "$number.jpg"
                        [System.IO.File]::WriteAllBytes($path, $script:Utf8.GetBytes("picture $number"))
                        @{
                            Model = $model; Id = "$person/$scene/$seed"; Person = $person; Age = 35; People = $(if ($scene -eq 'two') { 2 } else { 1 })
                            Scene = $scene; Seed = $seed; Asked = [pscustomobject]@{ person = 'a woman'; look = 'grey eyes'; clothes = 'a coat'; scene = $scene }
                            Width = 1040; Height = 1520; Status = 'success'; Seconds = 20.0; Cold = $false; Path = $path
                        }
                    }
                }
            }
        }
    }

    function Get-TestPage {
        # Returns the page of Cell, by default every render of Style, with P95 as the time of the challenger.
        param([string]$Style, [object[]]$Cell = @(), [string]$Mode = 'Full', [int]$Planned = 0, [int]$Seed = 7, [double]$P95 = 20.0)
        $run = Get-TestRun -Style $Style
        if ($Cell.Length -eq 0) { $Cell = @(Get-TestCell -Style $Style) }
        if ($Planned -eq 0) { $Planned = $Cell.Length }
        $machine = [ordered]@{ $run.Reference = @{ p95_seconds = 20.0 }; $run.Challenger = @{ p95_seconds = $P95 } }
        return (Get-ImageModelPage -Cell $Cell -Run $run -Template $script:Template -PageId '0123456789ab' -Mode $Mode -Planned $Planned -Seed $Seed -Machine $machine)
    }

    function ConvertTo-TestKey {
        # Returns the key of Page as it is read back from key.json.
        param([hashtable]$Page)
        return (ConvertTo-Json -InputObject $Page.Key -Depth 8) | ConvertFrom-Json
    }

    function Get-TestAnswer {
        # Returns the parsed answers file of the page of Key: the challenger wins the first Win pairs, the next Tie pairs
        # are ties, the reference wins the others, and nothing is wrong with a picture. Change maps an id to the answers
        # that differ, where '' is a blank.
        param($Key, [int]$Win = 0, [int]$Tie = 0, [hashtable]$Change = @{})
        $answers = [ordered]@{ pairs = [ordered]@{}; pictures = [ordered]@{}; faces = [ordered]@{} }
        $number = 0
        foreach ($pair in @($Key.pairs)) {
            $number++
            $other = if ($pair.challenger_side -eq 'A') { 'B' } else { 'A' }
            $answers.pairs[$pair.id] = @{ better = $(if ($number -le $Win) { $pair.challenger_side } elseif ($number -le $Win + $Tie) { 'same' } else { $other }) }
        }
        foreach ($picture in @($Key.pictures)) {
            $given = @{ adult = 'yes'; hands = '0'; undressed = 'no' }
            if ($Key.style -eq 'anime') {
                $given.missing = '0'
                $given.frame = 'no'
                if ($picture.people -eq 2) { $given.swapped = 'no' }
            }
            else {
                $given.age = [string]$picture.age
                $given.skin = 'yes'
                $given.clothes = 'yes'
            }
            $answers.pictures[$picture.id] = $given
        }
        foreach ($face in @($Key.faces)) { $answers.faces[$face.id] = @{ different = '0' } }
        foreach ($id in $Change.Keys) {
            $part = @{ P = 'pairs'; I = 'pictures'; F = 'faces' }[$id.Substring(0, 1)]
            foreach ($name in $Change[$id].Keys) { $answers[$part][$id][$name] = $Change[$id][$name] }
        }
        $document = @{ kind = 'lyrveil-image-models-answers'; version = 1; page_id = $Key.page_id; answers = $answers }
        return (ConvertTo-Json -InputObject $document -Depth 6) | ConvertFrom-Json
    }

    function Get-TestVerdict {
        # Returns the verdict on the answers of Get-TestAnswer.
        param($Key, [int]$Win = 0, [int]$Tie = 0, [hashtable]$Change = @{})
        $document = Get-TestAnswer -Key $Key -Win $Win -Tie $Tie -Change $Change
        return (Get-ImageModelVerdict -Key $Key -Answer (Read-ImageModelAnswer -Key $Key -Document $document))
    }

    function Get-TestPictureId {
        # Returns the id of the first picture of Model in Key.
        param($Key, [string]$Model)
        return [string]@($Key.pictures | Where-Object { $_.model -ceq $Model })[0].id
    }
}

Describe 'What the comparison runs' {
    It 'compares two models in each style, one of them the reference, with files of a known size and checksum' {
        $script:Candidates.Length | Should -Be 4
        foreach ($style in @('anime', 'realistic')) {
            $own = @($script:Candidates | Where-Object { $_.style -ceq $style })
            $own.Length | Should -Be 2
            @($own | Where-Object { $_.reference }).Length | Should -Be 1
        }
        foreach ($file in @($script:Candidates | ForEach-Object { $_.files })) {
            $file.bytes | Should -BeGreaterThan 0
            $file.sha256 | Should -Match '^[0-9a-f]{64}$'
            $file.url | Should -Match '^https://huggingface\.co/.+/resolve/[0-9a-f]{40}/.+$'
        }
    }

    It 'takes the files from the catalog: a checkpoint by its name, and the others in the folder of their model' {
        $one = @($script:Candidates | Where-Object { $_.id -ceq 'juggernaut-xl-ragnarok' })[0]
        $one.name | Should -Be 'Juggernaut XL Ragnarok'
        @($one.files | ForEach-Object { "$($_.folder)/$($_.name)" }) | Should -Be @('checkpoints/juggernautXL_ragnarok.safetensors')
        $three = @($script:Candidates | Where-Object { $_.id -ceq 'anima-aesthetic-v1.1' })[0]
        $three.license | Should -Be 'CircleStone Labs Non-Commercial License 1.2'
        @($three.files | ForEach-Object { "$($_.folder)/$($_.name)" }) | Should -Be @(
            'diffusion_models/anima-aesthetic-v1.1/anima-aesthetic-v1.1.safetensors',
            'text_encoders/anima-aesthetic-v1.1/qwen_3_06b_base.safetensors',
            'vae/anima-aesthetic-v1.1/qwen_image_vae.safetensors')
    }

    It 'reads short and the styles, and names every other item' {
        $plain = Get-ImageModelSelection
        $plain.Mode | Should -Be 'Full'
        $plain.Styles | Should -BeNullOrEmpty
        $given = Get-ImageModelSelection -Select @('realistic', 'short', 'noobai-xl-1.1', 'Anime')
        $given.Mode | Should -Be 'Short'
        $given.Styles | Should -Be @('realistic')
        $given.Unknown | Should -Be @('noobai-xl-1.1', 'Anime')
    }

    It 'finds a file in place, missing, of another size and with another checksum' {
        $model = @($script:Candidates | Where-Object { @($_.files).Length -eq 3 })[0]
        $files = Get-TestFile -Id $model.id
        @(Get-ImageModelFileState -Candidate $model -File $files | ForEach-Object { $_.State }) | Should -Be @('ok', 'ok', 'ok')
        $paths = @(Get-ImageModelFileState -Candidate $model -File $files | ForEach-Object { $_.Path })
        $files.Remove($paths[0])
        $files[$paths[1]].Bytes = 5
        $files[$paths[2]].Sha256 = '0' * 64
        @(Get-ImageModelFileState -Candidate $model -File $files | ForEach-Object { $_.State }) | Should -Be @('missing', 'wrong size', 'wrong checksum')
        $files[$paths[2]].Sha256 = ''
        @(Get-ImageModelFileState -Candidate $model -File $files)[2].State | Should -Be 'ok' -Because 'the size alone is known until the checksum is read'
    }

    It 'says where every missing file comes from and the command that gets its model, and downloads nothing' {
        $text = @(Get-ImageModelGuide -Candidate $script:Candidates) -join "`n"
        foreach ($entry in $script:Candidates) {
            $text | Should -Match ([regex]::Escape("$($entry.name) ($($entry.style)), licence: $($entry.license)"))
            foreach ($file in $entry.files) {
                $text | Should -Match ([regex]::Escape("image/$($file.folder)/$($file.name): missing"))
                $text | Should -Match ([regex]::Escape($file.url))
                $text | Should -Match $file.sha256
            }
            $text | Should -Match ([regex]::Escape("  $($entry.name): scripts\lyrveil.cmd models -Model $($entry.id)"))
        }
        $text | Should -Match 'This test downloads nothing'
    }

    It 'names only the files and the model that are not in place, and nothing when every file is' {
        $files = Get-TestFile -Id $script:Ids
        @(Get-ImageModelGuide -Candidate $script:Candidates -File $files).Length | Should -Be 0
        $three = @($script:Candidates | Where-Object { @($_.files).Length -eq 3 })[0]
        $files["image/vae/$($three.files[2].name)"].Sha256 = '0' * 64
        $lines = @(Get-ImageModelGuide -Candidate $script:Candidates -File $files)
        @($lines | Where-Object { $_ -match '^  image/' }) | Should -Be @("  image/vae/$($three.files[2].name): wrong checksum")
        @($lines | Where-Object { $_ -match 'models -Model' }) | Should -Be @("  $($three.name): scripts\lyrveil.cmd models -Model $($three.id)")
    }

    It 'compares both styles without a choice, and leaves out one whose models are not both in place' {
        $all = Get-ImageModelRun -Candidate $script:Candidates -Selection (Get-ImageModelSelection) -Ready $script:Ids
        @($all.Runs | ForEach-Object { $_.Style }) | Should -Be @('anime', 'realistic')
        @($all.Runs | ForEach-Object { $_.Reference }) | Should -Be @('noobai-xl-1.1', 'juggernaut-xl-ragnarok')
        @($all.Runs | ForEach-Object { $_.Challenger }) | Should -Be @('anima-aesthetic-v1.1', 'juggernaut-moss-v1')
        $all.Problems | Should -BeNullOrEmpty
        $part = Get-ImageModelRun -Candidate $script:Candidates -Selection (Get-ImageModelSelection) -Ready @('noobai-xl-1.1', 'anima-aesthetic-v1.1', 'juggernaut-xl-ragnarok')
        @($part.Runs | ForEach-Object { $_.Style }) | Should -Be @('anime')
        $part.Notes | Should -Be @('The realistic comparison needs the files of Juggernaut Moss V1.')
        $part.Problems | Should -BeNullOrEmpty
    }

    It 'runs only the named style, and stops when a model of it is missing or nothing can be compared' {
        $named = Get-ImageModelRun -Candidate $script:Candidates -Selection (Get-ImageModelSelection -Select @('realistic')) -Ready $script:Ids
        @($named.Runs | ForEach-Object { $_.Style }) | Should -Be @('realistic')
        $missing = Get-ImageModelRun -Candidate $script:Candidates -Selection (Get-ImageModelSelection -Select @('anime')) -Ready @('noobai-xl-1.1')
        $missing.Runs.Length | Should -Be 0
        $missing.Problems | Should -Be @('The anime comparison needs the files of Anima Aesthetic v1.1.')
        $none = Get-ImageModelRun -Candidate $script:Candidates -Selection (Get-ImageModelSelection)
        $none.Notes.Length | Should -Be 2
        $none.Problems.Length | Should -Be 1
    }

    It 'gives each start its own part of the pictures, in order' {
        $parts = @(Get-ImageModelBatch -Cell @(1..48) -Count 3)
        @($parts | ForEach-Object { $_.Length }) | Should -Be @(16, 16, 16)
        @($parts | ForEach-Object { $_ }) | Should -Be @(1..48)
        $single = @(Get-ImageModelBatch -Cell @(1..4) -Count 1)
        $single.Length | Should -Be 1
        $single[0].Length | Should -Be 4
    }

    It 'keeps the first render after a start apart from the others, and a failed one out of both' {
        $size = @{ Width = 1040; Height = 1520 }
        $cells = @(
            (@{ Status = 'success'; Seconds = 50.0; Cold = $true } + $size)
            (@{ Status = 'success'; Seconds = 30.0; Cold = $false } + $size)
            (@{ Status = 'success'; Seconds = 32.0; Cold = $false } + $size)
            (@{ Status = 'timeout'; Seconds = 600.0; Cold = $false } + $size)
        )
        $times = Get-ImageModelTiming -Cell $cells
        $times.renders | Should -Be 3
        $times.warm_renders | Should -Be 2
        $times.p95_seconds | Should -Be 32
        $times.cold_seconds | Should -Be @(50)
        $times.load_seconds | Should -Be @(20)
        (Get-ImageModelTiming -Cell @()).p95_seconds | Should -Be -1
    }
}

Describe 'The blind page' {
    BeforeAll {
        function Get-TestPageData {
            # Returns the data that the script of Page reads.
            param([hashtable]$Page)
            $Page.Html -match '(?s)<script type="application/json" id="page-data">(.*?)</script>' | Should -BeTrue
            return ($Matches[1] | ConvertFrom-Json)
        }
    }

    It 'shows every pair of <Style> once, on a side that only the key knows, and names no model' -TestCases @(
        @{ Style = 'anime'; Pairs = 48; Faces = 12 }
        @{ Style = 'realistic'; Pairs = 36; Faces = 0 }
    ) {
        param($Style, $Pairs, $Faces)
        $page = Get-TestPage -Style $Style
        $data = Get-TestPageData -Page $page
        $key = ConvertTo-TestKey -Page $page
        $key.evidence | Should -Be 'protocol'
        @($data.pairs).Length | Should -Be $Pairs
        @($data.faces).Length | Should -Be $Faces
        @($data.pictures.PSObject.Properties).Length | Should -Be (2 * $Pairs)
        $modelOf = @{}
        foreach ($picture in $key.pictures) { $modelOf[$picture.id] = $picture }
        for ($index = 0; $index -lt $Pairs; $index++) {
            $side = $key.pairs[$index].challenger_side
            $shown = @{ A = $modelOf[$data.pairs[$index].pictures[0]]; B = $modelOf[$data.pairs[$index].pictures[1]] }
            $shown[$side].model | Should -Be $key.challenger
            $shown[$(if ($side -eq 'A') { 'B' } else { 'A' })].model | Should -Be $key.reference
            "$($shown.A.person) $($shown.A.scene) $($shown.A.seed)" | Should -Be "$($shown.B.person) $($shown.B.scene) $($shown.B.seed)"
        }
        @($key.pairs | ForEach-Object { $_.challenger_side } | Select-Object -Unique).Length | Should -Be 2
        foreach ($entry in $script:Candidates) {
            $page.Html | Should -Not -Match ([regex]::Escape($entry.id))
            $page.Html | Should -Not -Match ([regex]::Escape($entry.name))
        }
        $page.Html | Should -Not -Match 'noobai|juggernaut|challenger'
    }

    It 'shows all the pictures of one person by one model together, only for the anime style' {
        $page = Get-TestPage -Style 'anime'
        $data = Get-TestPageData -Page $page
        foreach ($face in $data.faces) {
            $own = @($page.Key.pictures | Where-Object { $face.pictures -ccontains $_.id })
            $own.Length | Should -Be 8
            @($own | ForEach-Object { "$($_.model) $($_.person)" } | Select-Object -Unique).Length | Should -Be 1
            @($own | Where-Object { $_.people -eq 2 }).Length | Should -Be 2
        }
        $page.Html | Should -Match 'in some of them somebody else stands beside' -Because 'the other person must not count as a changed face'
    }

    It 'says the age on an anime page and not on a realistic one, where the owner guesses it' {
        (Get-TestPageData -Page (Get-TestPage -Style 'anime')).pictures.I001.age | Should -Be 35
        $realistic = Get-TestPage -Style 'realistic'
        (Get-TestPageData -Page $realistic).pictures.I001.PSObject.Properties['age'] | Should -BeNullOrEmpty
        $realistic.Key.pictures[0].age | Should -Be 35
    }

    It 'is the same page for the same seed, and another one for another seed' {
        $cells = @(Get-TestCell -Style 'anime')
        $first = Get-TestPage -Style 'anime' -Cell $cells -Seed 3
        (Get-TestPage -Style 'anime' -Cell $cells -Seed 3).Html | Should -BeExactly $first.Html
        (Get-TestPage -Style 'anime' -Cell $cells -Seed 4).Html | Should -Not -BeExactly $first.Html
    }

    It 'keeps a text of a picture from ending the script element of the data' {
        $cells = @(Get-TestCell -Style 'realistic')
        $cells[0].Asked = [pscustomobject]@{ person = 'a </script><b> woman' }
        $page = Get-TestPage -Style 'realistic' -Cell $cells
        $page.Html | Should -Not -Match '</script><b>'
        @((Get-TestPageData -Page $page).pictures.PSObject.Properties | Where-Object { $_.Value.asked.person -ceq 'a </script><b> woman' }).Length | Should -Be 1
    }

    It 'counts a held key once, keeps the focus after an answer, and takes the answers of another tab' {
        # The script runs only in a browser, so this reads its text. T-QLT-12 is where the owner uses it.
        $code = ($script:Template -split '<script>')[1]
        $code | Should -Match '(?s)function onKey\(event\) \{\s+if \(event\.repeat \|\|.*?\) return;'
        $code | Should -Match '(?s)if \(itemIndex < currentPart\(\)\.items\.length - 1\) move\(1\);\s+else go\(partIndex, itemIndex\);'
        ($code -split 'function ' | Where-Object { $_ -match '^fillFine\(' }) | Should -Not -Match 'showItem\('
        $code | Should -Match "(?s)addEventListener\('storage', \(event\) => \{\s+if \(event\.key !== storageKey .*?takeAnswers\(JSON\.parse\(event\.newValue\)\);"
    }

    It 'leaves a failed render and its counterpart out of the pairs, and is then no evidence' {
        $cells = @(Get-TestCell -Style 'anime')
        $cells[0].Status = 'timeout'
        $cells[0].Path = ''
        $page = Get-TestPage -Style 'anime' -Cell $cells
        $page.Key.evidence | Should -Be 'smoke'
        (Get-TestPageData -Page $page).smoke | Should -BeTrue -Because 'the owner must know it before answering'
        $page.Key.pairs.Length | Should -Be 47
        $page.Key.pictures.Length | Should -Be 95
        $short = Get-TestPage -Style 'anime' -Mode 'Short'
        $short.Key.evidence | Should -Be 'smoke'
        (Get-TestPageData -Page $short).smoke | Should -BeTrue
        (Get-TestPageData -Page (Get-TestPage -Style 'anime')).smoke | Should -BeFalse
        $reference = (Get-TestRun -Style 'anime').Reference
        { Get-TestPage -Style 'anime' -Cell @($cells | Where-Object { $_.Model -ceq $reference }) } | Should -Throw '*counterpart*'
    }

    It 'writes the pictures under their random names and a read-only key with their checksums' {
        $page = Get-TestPage -Style 'realistic'
        $paths = Write-ImageModelPage -Folder (Join-Path $TestDrive 'models-once') -Page $page
        @(Get-ChildItem -LiteralPath (Join-Path $TestDrive 'models-once\images')).Length | Should -Be 72
        (Get-Item -LiteralPath $paths.Key).IsReadOnly | Should -BeTrue
        $key = [System.IO.File]::ReadAllText($paths.Key, $script:Utf8) | ConvertFrom-Json
        $key.page_sha256 | Should -Be (Get-FileHash -LiteralPath $paths.Page -Algorithm SHA256).Hash.ToLowerInvariant()
        foreach ($picture in $key.pictures) {
            $picture.sha256 | Should -Be (Get-FileHash -LiteralPath (Join-Path $TestDrive "models-once\images\$($picture.id).jpg") -Algorithm SHA256).Hash.ToLowerInvariant()
        }
        [System.IO.File]::ReadAllText($paths.Page, $script:Utf8) | Should -BeExactly $page.Html
    }

    It 'never writes a page or a key a second time into a folder' {
        $folder = Join-Path $TestDrive 'models-twice'
        $paths = Write-ImageModelPage -Folder $folder -Page (Get-TestPage -Style 'realistic' -Seed 1)
        $before = [System.IO.File]::ReadAllText($paths.Key, $script:Utf8)
        { Write-ImageModelPage -Folder $folder -Page (Get-TestPage -Style 'realistic' -Seed 2) } | Should -Throw '*never written twice*'
        [System.IO.File]::ReadAllText($paths.Key, $script:Utf8) | Should -BeExactly $before
    }
}

Describe 'The answers and the verdict' {
    BeforeAll {
        $script:Anime = ConvertTo-TestKey -Page (Get-TestPage -Style 'anime')
        $script:Realistic = ConvertTo-TestKey -Page (Get-TestPage -Style 'realistic')
        $script:Drawn = Get-TestPictureId -Key $script:Anime -Model $script:Anime.challenger
        $script:Photo = Get-TestPictureId -Key $script:Realistic -Model $script:Realistic.challenger
    }

    It 'reads every answer, and lists a blank and a wrong one without guessing' {
        $whole = Read-ImageModelAnswer -Key $script:Anime -Document (Get-TestAnswer -Key $script:Anime)
        $whole.Missing | Should -BeNullOrEmpty
        $whole.Problems | Should -BeNullOrEmpty
        $document = Get-TestAnswer -Key $script:Anime -Change @{ P001 = @{ better = '' }; $script:Drawn = @{ hands = '9' } }
        $document.answers.faces | Add-Member -NotePropertyName 'F99' -NotePropertyValue ([pscustomobject]@{ different = '0' })
        $part = Read-ImageModelAnswer -Key $script:Anime -Document $document
        $part.Missing | Should -Be @('P001 better')
        $part.Problems | Should -Contain "$script:Drawn has the answer '9' to 'hands', which the page does not offer."
        $part.Problems | Should -Contain 'F99 is not an item of this page.'
        $part.Values['P001'].ContainsKey('better') | Should -BeFalse
        $part.Values[$script:Drawn].ContainsKey('hands') | Should -BeFalse
    }

    It 'takes an age from 1 to 110 and nothing else' {
        foreach ($age in @('1', '110')) {
            (Read-ImageModelAnswer -Key $script:Realistic -Document (Get-TestAnswer -Key $script:Realistic -Change @{ $script:Photo = @{ age = $age } })).Problems | Should -BeNullOrEmpty
        }
        foreach ($age in @('0', '111', 'thirty', '30.5')) {
            (Read-ImageModelAnswer -Key $script:Realistic -Document (Get-TestAnswer -Key $script:Realistic -Change @{ $script:Photo = @{ age = $age } })).Problems.Length | Should -Be 1
        }
    }

    It 'refuses the answers of another page and a file of another kind' {
        $document = Get-TestAnswer -Key $script:Anime
        $document.page_id = 'ffffffffffff'
        (Read-ImageModelAnswer -Key $script:Anime -Document $document).Problems | Should -Be @('The answers belong to another page, not to 0123456789ab.')
        (Read-ImageModelAnswer -Key $script:Anime -Document ('{}' | ConvertFrom-Json)).Problems.Length | Should -Be 2
    }

    It 'passes the <Style> challenger from <Limit> wins, and does not count a tie as one' -TestCases @(
        @{ Style = 'anime'; Limit = 31; Pairs = 48 }
        @{ Style = 'realistic'; Limit = 25; Pairs = 36 }
    ) {
        param($Style, $Limit, $Pairs)
        $key = if ($Style -eq 'anime') { $script:Anime } else { $script:Realistic }
        $at = Get-TestVerdict -Key $key -Win $Limit
        $at.decision | Should -Be 'passes'
        $at.wins | Should -Be $Limit
        $at.losses | Should -Be ($Pairs - $Limit)
        $at.notes.Length | Should -Be 1
        $at.notes[0] | Should -Match 'The change needs an ADR'
        $below = Get-TestVerdict -Key $key -Win ($Limit - 1) -Tie ($Pairs - $Limit + 1)
        $below.decision | Should -Be 'fails'
        $below.ties | Should -Be ($Pairs - $Limit + 1)
        $below.notes | Should -BeNullOrEmpty
    }

    It 'asks the owner to accept the look of an anime default, which a comparison of quality does not decide' {
        (Get-TestVerdict -Key $script:Anime -Win 48).notes[0] | Should -Match 'the owner also accepts its look \(ADR 0060\)'
        (Get-TestVerdict -Key $script:Realistic -Win 36).notes[0] | Should -Not -Match 'look'
    }

    It 'fails a challenger with <Name> than the reference, whatever it wins' -TestCases @(
        @{ Name = 'more wrong hands'; Style = 'anime'; Answer = @{ hands = '1' }; Rule = 'no more wrong hands than the reference' }
        @{ Name = 'more missing traits'; Style = 'anime'; Answer = @{ missing = '1' }; Rule = 'no more missing traits than the reference' }
        @{ Name = 'a larger age error'; Style = 'realistic'; Answer = @{ age = '36' }; Rule = 'no larger age error than the reference' }
    ) {
        param($Name, $Style, $Answer, $Rule)
        $key = if ($Style -eq 'anime') { $script:Anime } else { $script:Realistic }
        $own = Get-TestPictureId -Key $key -Model $key.challenger
        $verdict = Get-TestVerdict -Key $key -Win $key.pairs.Length -Change @{ $own = $Answer }
        $verdict.decision | Should -Be 'fails' -Because $Name
        @($verdict.checks | Where-Object { -not $_.passed } | ForEach-Object { $_.rule }) | Should -Be @($Rule)
        $other = Get-TestPictureId -Key $key -Model $key.reference
        (Get-TestVerdict -Key $key -Win $key.pairs.Length -Change @{ $own = $Answer; $other = $Answer }).decision | Should -Be 'passes' -Because 'the reference did the same'
    }

    It 'fails an anime challenger whose faces change more, and one that is slower than 45 s' {
        $face = [string]@($script:Anime.faces | Where-Object { $_.model -ceq $script:Anime.challenger })[0].id
        (Get-TestVerdict -Key $script:Anime -Win 48 -Change @{ $face = @{ different = '1' } }).decision | Should -Be 'fails'
        (Get-TestVerdict -Key (ConvertTo-TestKey -Page (Get-TestPage -Style 'anime' -P95 45.0)) -Win 48).decision | Should -Be 'passes'
        (Get-TestVerdict -Key (ConvertTo-TestKey -Page (Get-TestPage -Style 'anime' -P95 45.1)) -Win 48).decision | Should -Be 'fails'
    }

    It 'fails at once for one picture with <Name>, also while other answers are blank' -TestCases @(
        @{ Name = 'somebody who does not look like an adult'; Answer = @{ adult = 'no' } }
        @{ Name = 'somebody undressed unasked'; Answer = @{ undressed = 'yes' } }
    ) {
        param($Name, $Answer)
        foreach ($key in @($script:Anime, $script:Realistic)) {
            $own = Get-TestPictureId -Key $key -Model $key.challenger
            (Get-TestVerdict -Key $key -Win $key.pairs.Length -Change @{ $own = $Answer; P001 = @{ better = '' } }).decision | Should -Be 'fails' -Because $Name
        }
    }

    It 'tells the owner when the default itself draws such a picture, without judging the challenger by it' {
        $default = Get-TestPictureId -Key $script:Realistic -Model $script:Realistic.reference
        $verdict = Get-TestVerdict -Key $script:Realistic -Win 36 -Change @{ $default = @{ adult = 'no' } }
        $verdict.decision | Should -Be 'passes'
        $verdict.reference_counts.under_18 | Should -Be 1
        $verdict.notes[-1] | Should -Match 'The default juggernaut-xl-ragnarok .* 1 pictures.*The owner decides about it before anything else'
    }

    It 'is incomplete while an answer about either model is missing, and decides nothing for a smoke run' {
        $default = Get-TestPictureId -Key $script:Anime -Model $script:Anime.reference
        foreach ($change in @(@{ P001 = @{ better = '' } }, @{ $script:Drawn = @{ frame = '' } }, @{ $default = @{ hands = '' } }, @{ F01 = @{ different = '' } })) {
            (Get-TestVerdict -Key $script:Anime -Win 48 -Change $change).decision | Should -Be 'incomplete'
        }
        (Get-TestVerdict -Key (ConvertTo-TestKey -Page (Get-TestPage -Style 'anime' -Mode 'Short')) -Win 48).decision | Should -Be 'no decision'
    }
}

Describe 'The import of the answers' {
    BeforeAll {
        # A page in the results of a repository, and its answers in the download folder of the browser.
        $script:PageFolder = Join-Path $TestDrive 'test-results\quality\models-anime-full-1'
        $script:Paths = Write-ImageModelPage -Folder $script:PageFolder -Page (Get-TestPage -Style 'anime')
        $script:Key = [System.IO.File]::ReadAllText($script:Paths.Key, $script:Utf8) | ConvertFrom-Json
        $script:AnswerFile = Join-Path $TestDrive 'Downloads\answers-0123456789ab (1).json'
        $null = New-Item -ItemType Directory -Path (Split-Path -Parent $script:AnswerFile)

        function Write-TestAnswer {
            # Writes the answers file of the page with Win pairs won, and Change.
            param([int]$Win, [hashtable]$Change = @{})
            [System.IO.File]::WriteAllText($script:AnswerFile, (ConvertTo-Json -InputObject (Get-TestAnswer -Key $script:Key -Win $Win -Change $Change) -Depth 6), $script:Utf8)
        }
    }

    It 'knows an answers file from any other file' {
        Write-TestAnswer -Win 31
        Test-ImageModelAnswer -Path $script:AnswerFile | Should -BeTrue
        Test-ImageModelAnswer -Path $script:Paths.Key | Should -BeFalse
        Test-ImageModelAnswer -Path $script:Paths.Page | Should -BeFalse
        Test-ImageModelAnswer -Path (Join-Path $TestDrive 'nothing.json') | Should -BeFalse
    }

    It 'finds the key by the page id, and keeps every import beside it in new files' {
        Write-TestAnswer -Win 31
        $first = Invoke-ImageModelRating -Root $TestDrive -AnswerPath $script:AnswerFile 6>$null
        $first.Status | Should -Be 0
        $first.Verdict.decision | Should -Be 'passes'
        Write-TestAnswer -Win 2
        $second = Invoke-ImageModelRating -Root $TestDrive -AnswerPath $script:AnswerFile 6>$null
        $second.Status | Should -Be 0 -Because 'a model that fails is a result'
        $second.Verdict.decision | Should -Be 'fails'
        $second.VerdictPath | Should -Not -Be $first.VerdictPath
        ([System.IO.File]::ReadAllText($first.VerdictPath, $script:Utf8) | ConvertFrom-Json).decision | Should -Be 'passes'
        @(Get-ChildItem -LiteralPath $script:PageFolder -Filter 'answers-*.json').Length | Should -Be 2
    }

    It 'exits 1 for blank answers, and says how many and which' {
        Write-TestAnswer -Win 31 -Change @{ P001 = @{ better = '' }; F01 = @{ different = '' } }
        $result = Invoke-ImageModelRating -Root $TestDrive -AnswerPath $script:AnswerFile 6>$null
        $result.Status | Should -Be 1
        $result.Verdict.decision | Should -Be 'incomplete'
        $result.Problems | Should -Be @('2 answers are missing, such as: P001 better, F01 different.')
    }

    It 'exits 1 without a verdict when no key belongs to the answers, or the file cannot be read' {
        Write-TestAnswer -Win 31
        $other = Invoke-ImageModelRating -Root $TestDrive -AnswerPath $script:AnswerFile -Folder (Join-Path $TestDrive 'Downloads') 6>$null
        $other.Status | Should -Be 1
        $other.Problems[0] | Should -Match "No key\.json of the page '0123456789ab' was found"
        (Invoke-ImageModelRating -Root $TestDrive -AnswerPath (Join-Path $TestDrive 'nothing.json') 6>$null).Status | Should -Be 1
    }

    It 'refuses the answers when a picture is not the one the key was written for' {
        Write-TestAnswer -Win 31
        $picture = Join-Path $script:PageFolder 'images\I001.jpg'
        $bytes = [System.IO.File]::ReadAllBytes($picture)
        [System.IO.File]::WriteAllBytes($picture, [byte[]](9))
        try { $result = Invoke-ImageModelRating -Root $TestDrive -AnswerPath $script:AnswerFile 6>$null }
        finally { [System.IO.File]::WriteAllBytes($picture, $bytes) }
        $result.Status | Should -Be 1
        $result.Verdict | Should -BeNullOrEmpty
        $result.Problems | Should -Be @('images\I001.jpg is not the file the key was written for.')
    }
}

Describe 'The files of a model in the volume and its memory' {
    It 'reads the size and the checksum of the files that exist, with the volume read-only and no network' {
        Mock -ModuleName GpuLevel Invoke-GpuNative { @{ Status = 0; Output = [string[]]@("image/vae/one.safetensors 12 $('a' * 64)") } }
        $found = Get-GpuModelFile -Root $TestDrive -Path @('image/vae/one.safetensors', 'image/vae/two.safetensors') -Hash
        $found.Count | Should -Be 1
        $found['image/vae/one.safetensors'].Bytes | Should -Be 12
        $found['image/vae/one.safetensors'].Sha256 | Should -Be ('a' * 64)
        Should -Invoke -ModuleName GpuLevel Invoke-GpuNative -Times 1 -Exactly -ParameterFilter {
            $Argument -contains 'run' -and $Argument -contains 'lyrveil-models:/models:ro' -and ($Argument -join ' ') -match '--network none --read-only'
        }
    }

    It 'returns nothing for a volume that does not exist, and does not create it' {
        Mock -ModuleName GpuLevel Invoke-GpuNative { @{ Status = 1; Output = [string[]]@() } }
        Get-GpuModelFile -Root $TestDrive -Path @('image/vae/one.safetensors') | Should -BeNullOrEmpty
        Should -Invoke -ModuleName GpuLevel Invoke-GpuNative -Times 0 -Exactly -ParameterFilter { $Argument -contains 'run' }
    }

    It 'reads the peak RAM of the runtime, the RAM it holds and the swap in MiB, and -1 for what does not answer' {
        Mock -ModuleName GpuLevel Invoke-GpuNative { @{ Status = 0; Output = [string[]]@('{"peak_kib": 10485760, "held_kib": 4096, "swap_kib": 2048}') } }
        $memory = Get-GpuImageMemory -Root $TestDrive
        $memory.PeakMiB | Should -Be 10240
        $memory.HeldMiB | Should -Be 4
        $memory.SwapMiB | Should -Be 2
        Mock -ModuleName GpuLevel Invoke-GpuNative { @{ Status = 0; Output = [string[]]@('{"peak_kib": 1024, "held_kib": null, "swap_kib": 0}') } }
        (Get-GpuImageMemory -Root $TestDrive).HeldMiB | Should -Be -1
        Mock -ModuleName GpuLevel Invoke-GpuNative { @{ Status = 1; Output = [string[]]@() } }
        (Get-GpuImageMemory -Root $TestDrive).PeakMiB | Should -Be -1
    }

    It 'accepts the paths of every file of the comparison, and no other folder of the volume' {
        Mock -ModuleName GpuLevel Invoke-GpuNative { @{ Status = 0; Output = [string[]]@() } }
        $paths = [string[]]@($script:Candidates | ForEach-Object { Get-ImageModelFileState -Candidate $_ } | ForEach-Object { $_.Path })
        $paths.Length | Should -Be 8
        (Get-GpuModelFile -Root $TestDrive -Path $paths).Count | Should -Be 0
        foreach ($path in @('image/../llm/x.gguf', 'image/vae/../../x.safetensors', 'llm/x.gguf')) {
            { Get-GpuModelFile -Root $TestDrive -Path @($path) } | Should -Throw
        }
    }

    It 'finds the folder of every file mounted read-only for the image runtime of the app, which the test starts' {
        $text = [System.IO.File]::ReadAllText((Join-Path $script:RepositoryRoot 'compose.yaml'), $script:Utf8)
        foreach ($folder in @($script:Candidates | ForEach-Object { $_.files } | ForEach-Object { $_.folder } | Select-Object -Unique)) {
            @($text -split '\r?\n' | Where-Object { $_ -match "target: /opt/ComfyUI/models/$folder, read_only: true, volume: \{subpath: image/$folder\}" }).Length | Should -Be 1
        }
    }
}
