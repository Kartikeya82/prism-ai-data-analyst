# Talks to the analysis engine inside a running Power BI Desktop (the one that opened an exported
# project), using the libraries that ship with Desktop. Windows PowerShell 5.1.
#   refresh: loads the data (the model's Power Query partitions) into the open model
#   query:   runs each DAX query in a JSON file {"name": "EVALUATE ..."} and writes {"name": {"columns", "rows"}}
param([int]$Port, [string]$Action, [string]$In = "", [string]$Out = "", [string]$Bin)
$ErrorActionPreference = "Stop"
foreach ($d in "Microsoft.PowerBI.Tabular.Json.dll", "Microsoft.PowerBI.Tabular.dll", "Microsoft.PowerBI.AdomdClient.dll") {
    [Reflection.Assembly]::LoadFrom("$Bin\$d") | Out-Null
}
if ($Action -eq "refresh") {
    $server = New-Object Microsoft.AnalysisServices.Tabular.Server
    $server.Connect("Data Source=localhost:$Port")
    $model = $server.Databases[0].Model
    $model.RequestRefresh([Microsoft.AnalysisServices.Tabular.RefreshType]::Full)
    $model.SaveChanges()
    $server.Disconnect()
    "refreshed"
    return
}
$server = New-Object Microsoft.AnalysisServices.Tabular.Server
$server.Connect("Data Source=localhost:$Port")
$name = $server.Databases[0].ID
$server.Disconnect()
$connection = New-Object Microsoft.AnalysisServices.AdomdClient.AdomdConnection("Data Source=localhost:$Port;Initial Catalog=$name")
$connection.Open()
$queries = Get-Content $In -Raw -Encoding UTF8 | ConvertFrom-Json
$result = [ordered]@{}
foreach ($property in $queries.PSObject.Properties) {
    $command = $connection.CreateCommand()
    $command.CommandText = $property.Value
    try {
        $reader = $command.ExecuteReader()
        $columns = @(0..($reader.FieldCount - 1) | ForEach-Object { $reader.GetName($_) })
        $rows = New-Object System.Collections.ArrayList
        while ($reader.Read()) {
            $row = @(0..($reader.FieldCount - 1) | ForEach-Object { $v = $reader.GetValue($_); if ($v -is [DBNull]) { $null } elseif ($v -is [datetime]) { $v.ToString("s") } else { $v } })
            [void]$rows.Add($row)
        }
        $reader.Close()
        $result[$property.Name] = @{ columns = $columns; rows = $rows }
    } catch {
        $result[$property.Name] = @{ error = $_.Exception.Message }
    }
}
$connection.Close()
[IO.File]::WriteAllText($Out, ($result | ConvertTo-Json -Depth 8), (New-Object Text.UTF8Encoding($false)))
"queried"
