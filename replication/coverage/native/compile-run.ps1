param([Parameter(Mandatory=$true)][string]$InputFile, [Parameter(Mandatory=$true)][string]$OutputFile)
$ErrorActionPreference='Stop'
$units = @(
    @('AnalysisPublisher.cs','33078b98ce868f9b57cb8d0ee349e0c4fdcbe58327a61732640339feec1908eb',
      @('private async Task<Dictionary<string, JsonObject?>> ResolveDestinationsAsync','private static bool MatchesIssue','private async Task<JsonArray> LoadIssueInventoryAsync')),
    @('AnalysisPublicationQueries.cs','763fdc82067a31e2f52de8f38f37b5c8b6200bb4648e5852e8bbdab7049be6a1',
      @('internal async Task<(JsonArray Open, JsonArray Closed)> GetCauseIssuesAsync'))
)
$template = Get-Content -LiteralPath (Join-Path $PSScriptRoot 'Harness.cs.in') -Raw
foreach($unit in $units) {
    $path = Join-Path $PSScriptRoot ('sources/' + $unit[0])
    if((Get-FileHash -LiteralPath $path).Hash -ne $unit[1]) { throw "Source file hash mismatch: $path" }
    $source = [IO.File]::ReadAllText($path).Replace("`r`n","`n")
    $members = foreach($marker in $unit[2]) {
        $start = $source.IndexOf('    '+$marker, [StringComparison]::Ordinal)
        if($start -lt 0) { throw "Member not found: $marker" }
        $end = $source.IndexOf("`n    }", $start, [StringComparison]::Ordinal)
        if($end -lt 0) { throw "Member ending not found: $marker" }
        $source.Substring($start,$end+6-$start)
    }
    $template = $template.Replace('/* '+$unit[0]+' */', ($members -join [Environment]::NewLine))
}
Add-Type -TypeDefinition $template -Language CSharp -CompilerOptions '/nullable:enable'
$inputJson=[IO.File]::ReadAllText((Resolve-Path -LiteralPath $InputFile).Path)
$result=[AspireDestinationProbe]::Run($inputJson).GetAwaiter().GetResult()
[IO.File]::WriteAllText($ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($OutputFile), $result)
