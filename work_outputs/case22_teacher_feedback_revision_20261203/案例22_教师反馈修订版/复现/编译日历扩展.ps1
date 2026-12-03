param([string]$SimioPath='D:\Program Files\Simio LLC',[switch]$Observer)
$ErrorActionPreference='Stop'
$releaseDir=Join-Path (Split-Path -Parent $PSScriptRoot) '模型'
$roslynDir=$PSHOME
if (-not (Test-Path -LiteralPath (Join-Path $roslynDir 'Microsoft.CodeAnalysis.CSharp.dll'))) { $roslynDir=$SimioPath }
Add-Type -Path (Join-Path $roslynDir 'Microsoft.CodeAnalysis.dll')
Add-Type -Path (Join-Path $roslynDir 'Microsoft.CodeAnalysis.CSharp.dll')
$runtimeLine = & dotnet --list-runtimes | Where-Object { $_ -match '^Microsoft.NETCore.App 10\.' } | Select-Object -Last 1
if ($runtimeLine -notmatch '^Microsoft.NETCore.App ([^ ]+) \[(.+)\]$') { throw '找不到 Simio 所用的 .NET 10 运行时' }
$runtimeDir=Join-Path $Matches[2] $Matches[1]
$libs=@((Get-ChildItem -LiteralPath $runtimeDir -Filter '*.dll').FullName)+@('SimioAPI.dll','SimioAPI.Extensions.dll','System.Drawing.Common.dll' | ForEach-Object {Join-Path $SimioPath $_})
$refs=[Collections.Generic.List[Microsoft.CodeAnalysis.MetadataReference]]::new()
foreach($file in ($libs | Select-Object -Unique)) {try {$null=[Reflection.AssemblyName]::GetAssemblyName($file);$refs.Add([Microsoft.CodeAnalysis.MetadataReference]::CreateFromFile($file))}catch [BadImageFormatException] {}}
$codeName=if($Observer){'Case22Observer'}else{'Case22Calendar'}
$assemblyName=if($Observer){'Case22Group7Observer'}else{'Case22Group7Calendar'}
[Microsoft.CodeAnalysis.SyntaxTree[]]$tree=@([Microsoft.CodeAnalysis.CSharp.CSharpSyntaxTree]::ParseText([IO.File]::ReadAllText((Join-Path $PSScriptRoot ($codeName+'.cs')))))
$options=[Microsoft.CodeAnalysis.CSharp.CSharpCompilationOptions]::new([Microsoft.CodeAnalysis.OutputKind]::DynamicallyLinkedLibrary)
$options=$options.WithOptimizationLevel([Microsoft.CodeAnalysis.OptimizationLevel]::Release)
$compilation=[Microsoft.CodeAnalysis.CSharp.CSharpCompilation]::Create($assemblyName,$tree,$refs,$options)
$buf=[IO.MemoryStream]::new()
$emit=$compilation.Emit($buf)
if(-not $emit.Success){ $emit.Diagnostics | Where-Object Severity -eq 'Error' | ForEach-Object ToString; throw '编译失败' }
$dll=Join-Path $releaseDir ($assemblyName+'.dll')
[IO.File]::WriteAllBytes($dll,$buf.ToArray())
$buf.Dispose()
$extensionDir=Join-Path ([Environment]::GetFolderPath('MyDocuments')) 'SimioUserExtensions'
$null=[IO.Directory]::CreateDirectory($extensionDir)
Copy-Item -LiteralPath $dll -Destination (Join-Path $extensionDir ($assemblyName+'.dll')) -Force
Get-FileHash -LiteralPath $dll | Select-Object Hash,Path | Format-List

