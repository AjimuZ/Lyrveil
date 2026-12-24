# T-QLT-12: the blind comparison of the two image models of each style (ADR 0106): the same invented adults, scenes and seeds drawn by both, with files already on the disk and through lyrveil-image alone, and written as a page on which the owner chooses without knowing the model.
#
# "scripts\lyrveil.cmd test quality ImageModels" compares both styles, "anime" or "realistic" after it one of them, and
# "short" is a smoke run with one person and one seed, which decides nothing. A plain "test quality" leaves this file
# out, because a full run takes more than an hour and makes pages for the owner to fill in. The four models, with the
# address, size and checksum of each file, are in backend/tests/fixtures/image_models/candidates.json. For a file that
# is missing the run prints where it comes from and how to put it in place; nothing is ever downloaded.
# The probe backend/tests/gpu_probe/image_models.py gives the graphs, with the app's own prompts and workflow for a
# checkpoint, and the public graph with core nodes for a model in separate files, whose folders are mounted only for it.
# Each model is started three times, so the first load is measured too. Every picture is saved at the same size.
# ImageModels.psm1, which the unit level covers, shuffles the pictures, writes the page and its key, and later gives the
# verdict.
# test-results/quality/models-<style>-<mode>-<time>/ holds page.html, images/ and key.json, which is written once and is
# read-only; a run always makes a new folder. The page saves the owner's answers in a file of their own, which
# "scripts\lyrveil.cmd test quality-rating <file>" reads. test-results/quality/models-<mode>-<time>.json, ignored by Git
# like the folders, holds the run's own record. The pictures wait in a folder of the system's temporary files, which is
# removed at the end, so the results hold them only under their random names.

# Pester passes Select, the items after the level in "test quality", to BeforeAll, which the analyzer does not follow.
[Diagnostics.CodeAnalysis.SuppressMessageAttribute('PSReviewUnusedParameter', 'Select', Justification = 'Read in BeforeAll.')]
param([string[]]$Select = @())

BeforeAll {
    Set-StrictMode -Version Latest
    $script:Root = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
    Import-Module (Join-Path $script:Root 'scripts\lib\GpuLevel.psm1') -Force
    Import-Module (Join-Path $script:Root 'scripts\lib\ImageModels.psm1') -Force
    Import-Module (Join-Path $script:Root 'scripts\lib\QualityLevel.psm1') -Force
    $script:Utf8 = New-Object System.Text.UTF8Encoding $false
    $script:Card = Get-GpuSample
    $script:BaselineMiB = $script:Card.UsedMiB
    $script:StartedAt = Get-Date

    $script:Candidates = @(Get-ImageModelCandidate -Root $script:Root)
    $script:Selection = Get-ImageModelSelection -Select $Select
    $script:Mode = $script:Selection.Mode.ToLowerInvariant()
    $script:Stamp = $script:StartedAt.ToString('yyyyMMdd-HHmmss')
    $script:ResultFile = Join-Path $script:Root "test-results\quality\models-$script:Mode-$script:Stamp.json"
    $script:Staging = Join-Path ([System.IO.Path]::GetTempPath()) "lyrveil-image-models-$([guid]::NewGuid().ToString('N'))"
    $script:Workload = [ordered]@{
        starts = $(if ($script:Selection.Mode -eq 'Full') { 3 } else { 1 })
        start_timeout_s = 180; render_timeout_s = 600; release_limit_mib = $script:BaselineMiB + 1024
    }
    $script:Record = [ordered]@{
        selection = [string[]]@($Select); mode = $script:Selection.Mode; workload = $script:Workload
        docker_memory_mib = Get-GpuDockerMemoryTotal; files_in_place = [string[]]@(); notes = [string[]]@(); styles = [ordered]@{}
    }
    $script:Problems = New-Object System.Collections.Generic.List[string]

    function Get-Field {
        # Returns the property Name of Value, or $null when Value is $null or has no such property, under strict mode.
        param($Value, [string]$Name)
        if ($null -eq $Value) { return $null }
        $property = $Value.PSObject.Properties[$Name]
        if ($null -eq $property) { return $null }
        return $property.Value
    }

    function Get-CandidateById {
        param([string]$Id)
        return @($script:Candidates | Where-Object { $_.id -ceq $Id })[0]
    }

    function Get-ModelPlan {
        # Returns the cells of the probe's plan for the model Id as records without a render yet. Throws without a plan.
        param([string]$Id)
        $answer = Invoke-GpuBackendProbe -Root $script:Root -Probe 'image_models' -Action 'plan' -Body @{ candidate = $Id; mode = $script:Mode }
        if ($answer.Status -ne 0 -or $null -eq $answer.Body) { throw "The probe gave no plan for $Id (exit $($answer.Status))." }
        return @($answer.Body.cells | ForEach-Object {
                [ordered]@{
                    Model = $Id; Id = [string]$_.id; Person = [string]$_.person; Age = [int]$_.age; People = [int]$_.people; Scene = [string]$_.scene
                    Seed = [int]$_.seed; Width = [int]$_.width; Height = [int]$_.height; ShowWidth = [int]$_.show_width; ShowHeight = [int]$_.show_height
                    Asked = $_.asked; Workflow = [string]$_.workflow; Status = 'planned'; Seconds = -1.0; Cold = $false; Path = ''
                }
            })
    }

    function Invoke-CellRender {
        # Renders Cell on the running lyrveil-image and saves its picture, at the size every model is shown at, in the
        # staging folder. Sets Status to 'success' only when the client ran to the end, ComfyUI reported success, exactly
        # one image of the planned size was drawn and the file was written; otherwise to the first thing that failed.
        param($Cell)
        $path = Join-Path $script:Staging "$([guid]::NewGuid().ToString('N')).jpg"
        $job = Invoke-GpuImageGraph -Root $script:Root -WorkflowJson $Cell.Workflow -TimeoutSecond $script:Workload.render_timeout_s `
            -SavePath $path -SaveWidth $Cell.ShowWidth -SaveHeight $Cell.ShowHeight
        $result = $job.Result
        $Cell.Seconds = [double](Get-Field $result 'seconds')
        $status = [string](Get-Field $result 'status')
        if ($job.Status -ne 0) { $Cell.Status = "client exit $($job.Status)" }
        elseif ($status -ne 'success') { $Cell.Status = "ComfyUI status '$status'" }
        elseif ([int](Get-Field $result 'images') -ne 1) { $Cell.Status = "$([int](Get-Field $result 'images')) images saved" }
        elseif ([int](Get-Field $result 'width') -ne $Cell.Width -or [int](Get-Field $result 'height') -ne $Cell.Height) {
            $Cell.Status = "size $([int](Get-Field $result 'width')) x $([int](Get-Field $result 'height'))"
        }
        elseif ((Get-Field $result 'saved') -ne $true) { $Cell.Status = 'image not copied out' }
        else {
            $Cell.Status = 'success'
            $Cell.Path = $path
        }
        if ($Cell.Status -ne 'success') { $script:Problems.Add("$($Cell.Model) $($Cell.Id): $($Cell.Status).") }
        Write-Host ("      {0} {1}: {2} in {3} s" -f $Cell.Model, $Cell.Id, $Cell.Status, $Cell.Seconds)
    }

    function Invoke-ModelStart {
        # Starts lyrveil-image for the model Id, renders the cells Batch and removes the runtime. Returns the record of
        # this start: the time to its health check, the peak VRAM of the card, the peak RAM of the runtime and the swap in
        # use in the Docker VM before and after. The first cell also loads the model, so it is marked Cold.
        param([string]$Id, [object[]]$Batch)
        $entry = [ordered]@{ released_before = (Wait-GpuMemoryBelow -LimitMiB $script:Workload.release_limit_mib -TimeoutSecond 90) }
        if (-not $entry.released_before) { $script:Problems.Add("The VRAM was not released before $Id.") }
        $isSeparate = @((Get-CandidateById -Id $Id).files | Where-Object { $_.folder -ne 'checkpoints' }).Length -gt 0
        $sampler = $null
        try {
            $sampler = Start-GpuMemorySampler
            $clock = [System.Diagnostics.Stopwatch]::StartNew()
            $entry.up_status = Start-GpuTestRuntime -Root $script:Root -Service 'lyrveil-image' -TimeoutSecond $script:Workload.start_timeout_s -WithModelFolder:$isSeparate
            $entry.ready_seconds = [math]::Round($clock.Elapsed.TotalSeconds, 1)
            if ($entry.up_status -ne 0) { $script:Problems.Add("lyrveil-image did not become healthy for $Id (exit $($entry.up_status)).") }
            else {
                $entry.swap_before_mib = (Get-GpuImageMemory -Root $script:Root).SwapMiB
                $Batch[0].Cold = $true
                foreach ($cell in $Batch) { Invoke-CellRender -Cell $cell }
                $memory = Get-GpuImageMemory -Root $script:Root
                $entry.peak_ram_mib = $memory.PeakMiB
                $entry.swap_after_mib = $memory.SwapMiB
            }
        }
        finally {
            $entry.peak_vram_mib = (Stop-GpuMemorySampler -Job $sampler).PeakMiB
            $null = Remove-GpuTestRuntime -Root $script:Root -Service 'lyrveil-image'
        }
        return $entry
    }

    function Invoke-StyleRun {
        # Draws every cell of the two models of Run (Get-ImageModelRun), start by start and model after model, writes the
        # blind page and returns the record of the style.
        param([hashtable]$Run)
        $style = $Run.Style
        $models = @($Run.Reference, $Run.Challenger)
        $record = [ordered]@{ reference = $Run.Reference; challenger = $Run.Challenger; planned = 0; rendered = 0; page = ''; page_problem = ''; machine = [ordered]@{} }
        $cells = [ordered]@{}
        $starts = @{}
        foreach ($id in $models) {
            $cells[$id] = @(Get-ModelPlan -Id $id)
            $starts[$id] = New-Object System.Collections.Generic.List[object]
            $record.planned += $cells[$id].Length
        }
        $plans = @($models | ForEach-Object { @($cells[$_] | ForEach-Object { $_.Id }) -join '|' })
        if ($plans[0] -cne $plans[1]) { throw "The two $style models were given different people, scenes or seeds." }
        for ($start = 0; $start -lt $script:Workload.starts; $start++) {
            foreach ($id in $models) {
                $batch = @(Get-ImageModelBatch -Cell $cells[$id] -Count $script:Workload.starts)[$start]
                Write-Host "    T-QLT-12 $($script:Selection.Mode), ${style}: $id, start $($start + 1) of $($script:Workload.starts)"
                $starts[$id].Add((Invoke-ModelStart -Id $id -Batch $batch))
            }
        }
        $all = @(foreach ($id in $models) { $cells[$id] })
        $record.rendered = @($all | Where-Object { $_.Status -eq 'success' }).Length
        foreach ($id in $models) {
            $machine = Get-ImageModelTiming -Cell $cells[$id]
            $machine.peak_vram_mib = (@($starts[$id] | ForEach-Object { $_.peak_vram_mib }) | Measure-Object -Maximum).Maximum
            $machine.starts = $starts[$id].ToArray()
            $record.machine[$id] = $machine
        }
        try {
            $template = [System.IO.File]::ReadAllText((Join-Path $PSScriptRoot 'image_models\page.html'), $script:Utf8)
            $page = Get-ImageModelPage -Cell $all -Run $Run -Template $template -PageId ([guid]::NewGuid().ToString('N').Substring(0, 12)) `
                -Mode $script:Selection.Mode -Planned $record.planned -Seed (Get-Random -Maximum 1000000) -Machine $record.machine
            $folder = Join-Path $script:Root "test-results\quality\models-$style-$script:Mode-$script:Stamp"
            $record.page = (Write-ImageModelPage -Folder $folder -Page $page).Page
            Write-Host "    Blind page: $($record.page)"
        }
        catch { $record.page_problem = "The page could not be written: $($_.Exception.Message)" }
        return $record
    }

    try {
        if ($script:Selection.Unknown.Length -gt 0) { throw "Unknown items: $($script:Selection.Unknown -join ', ')." }
        $paths = [string[]]@($script:Candidates | ForEach-Object { Get-ImageModelFileState -Candidate $_ } | ForEach-Object { $_.Path } | Select-Object -Unique)
        $sizes = Get-GpuModelFile -Root $script:Root -Path $paths
        if ($null -eq $sizes) { throw 'The models volume could not be read.' }
        $script:Record.files_in_place = [string[]]@($sizes.Keys | Sort-Object)
        $ready = [string[]]@($script:Candidates | Where-Object { @(Get-ImageModelFileState -Candidate $_ -File $sizes | Where-Object { $_.State -ne 'ok' }).Length -eq 0 } | ForEach-Object { $_.id })
        $asked = @($script:Candidates | Where-Object { $script:Selection.Styles.Length -eq 0 -or $script:Selection.Styles -ccontains $_.style })
        $catalog = [System.IO.File]::ReadAllText((Join-Path $script:Root 'config\model-catalog.json'), $script:Utf8) | ConvertFrom-Json
        $catalogIds = Get-QualityImageProfileId -Catalog $catalog
        foreach ($line in @(Get-ImageModelGuide -Candidate $asked -File $sizes -CatalogId $catalogIds)) { Write-Host "    $line" }
        $choice = Get-ImageModelRun -Candidate $script:Candidates -Selection $script:Selection -Ready $ready
        $script:Record.notes = $choice.Notes
        foreach ($note in $choice.Notes) { Write-Host "    $note" }
        if ($choice.Problems.Length -gt 0) { throw ($choice.Problems -join ' ') }

        # The checksums are read only for the models that run: they take minutes, and a wrong file would waste the run.
        $chosen = @($choice.Runs | ForEach-Object { $_.Reference, $_.Challenger } | ForEach-Object { Get-CandidateById -Id $_ })
        $wanted = [string[]]@($chosen | ForEach-Object { Get-ImageModelFileState -Candidate $_ } | ForEach-Object { $_.Path } | Select-Object -Unique)
        Write-Host "    Reading the checksums of $($wanted.Length) files"
        $sums = Get-GpuModelFile -Root $script:Root -Path $wanted -Hash
        if ($null -eq $sums) { throw 'The model files could not be read.' }
        $wrong = @($chosen | ForEach-Object { Get-ImageModelFileState -Candidate $_ -File $sums } | Where-Object { $_.State -ne 'ok' } | ForEach-Object { "$($_.Path): $($_.State)" } | Select-Object -Unique)
        if ($wrong.Length -gt 0) {
            foreach ($line in @(Get-ImageModelGuide -Candidate $chosen -File $sums -CatalogId $catalogIds)) { Write-Host "    $line" }
            throw "Not the files of the study: $($wrong -join ', ')."
        }
        if (-not (Initialize-GpuBackendProbe -Root $script:Root)) { throw 'The backend test stage did not build.' }
        $null = New-Item -ItemType Directory -Path $script:Staging
        foreach ($run in $choice.Runs) { $script:Record.styles[$run.Style] = Invoke-StyleRun -Run $run }
    }
    catch { $script:Problems.Add("The comparison stopped: $($_.Exception.Message)") }
}

AfterAll {
    $null = Remove-GpuTestRuntime -Root $script:Root -Service 'lyrveil-image'
    if (Test-Path -LiteralPath $script:Staging) { Remove-Item -LiteralPath $script:Staging -Recurse -Force }
    $script:Record.problems = $script:Problems.ToArray()
    $folder = Split-Path -Parent $script:ResultFile
    if (-not (Test-Path -LiteralPath $folder)) { $null = New-Item -ItemType Directory -Path $folder }
    $document = [ordered]@{
        test         = 'T-QLT-12'
        file         = 'tests/quality/ImageModels.Tests.ps1'
        started      = $script:StartedAt.ToString('yyyy-MM-ddTHH:mm:ssK')
        gpu          = $script:Card.Name
        total_mib    = $script:Card.TotalMiB
        baseline_mib = $script:BaselineMiB
        run          = $script:Record
    }
    [System.IO.File]::WriteAllText($script:ResultFile, (ConvertTo-Json -InputObject $document -Depth 10), $script:Utf8)
    Write-Host "    Results: $script:ResultFile"
}

Describe 'T-QLT-12: the blind comparison of image models' {
    It 'takes only short and the two styles' {
        $script:Selection.Unknown | Should -BeNullOrEmpty -Because 'ImageModels takes short, anime and realistic'
    }

    It 'finds the two models of a style in place, with the checksums of the study, and compares them' {
        $script:Problems | Should -BeNullOrEmpty
        $script:Record.styles.Count | Should -BeGreaterThan 0
    }

    It 'draws every planned picture with every model of each style' {
        $script:Record.styles.Count | Should -BeGreaterThan 0
        foreach ($style in $script:Record.styles.Keys) {
            $entry = $script:Record.styles[$style]
            $entry.planned | Should -BeGreaterThan 0
            $entry.rendered | Should -Be $entry.planned -Because "every picture of the $style comparison must be drawn"
        }
    }

    It 'records the times, the VRAM and the RAM of every model' {
        $script:Record.styles.Count | Should -BeGreaterThan 0
        foreach ($entry in $script:Record.styles.Values) {
            foreach ($id in @($entry.reference, $entry.challenger)) {
                $entry.machine[$id].p95_seconds | Should -BeGreaterThan 0 -Because "$id must have renders with the model loaded"
                $entry.machine[$id].cold_seconds.Length | Should -Be $script:Workload.starts
                $entry.machine[$id].peak_vram_mib | Should -BeGreaterThan $script:BaselineMiB
                foreach ($start in $entry.machine[$id].starts) { $start.peak_ram_mib | Should -BeGreaterThan 0 }
            }
        }
    }

    It 'writes one blind page for each style, which names no model, with a key that cannot be written over' {
        $script:Record.styles.Count | Should -BeGreaterThan 0
        foreach ($style in $script:Record.styles.Keys) {
            $entry = $script:Record.styles[$style]
            $entry.page_problem | Should -BeNullOrEmpty
            $text = [System.IO.File]::ReadAllText($entry.page, $script:Utf8)
            foreach ($candidate in $script:Candidates) {
                $text | Should -Not -Match ([regex]::Escape($candidate.id)) -Because 'the page is blind'
                $text | Should -Not -Match ([regex]::Escape($candidate.name)) -Because 'the page is blind'
            }
            $folder = Split-Path -Parent $entry.page
            (Get-Item -LiteralPath (Join-Path $folder 'key.json')).IsReadOnly | Should -BeTrue
            @(Get-ChildItem -LiteralPath (Join-Path $folder 'images') -Filter '*.jpg').Length | Should -Be $entry.rendered
        }
    }
}
