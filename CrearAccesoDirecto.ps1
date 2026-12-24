# Run after build_desktop.py. Windows may redirect the Desktop to OneDrive.
$ErrorActionPreference = 'Stop'
$target = Join-Path $PSScriptRoot 'dist\Magic Deck Printer.exe'
if (-not (Test-Path -LiteralPath $target -PathType Leaf)) {
    throw 'Primero ejecuta python build_desktop.py para crear el ejecutable.'
}
$desktop = [Environment]::GetFolderPath('DesktopDirectory')
$path = Join-Path $desktop 'Magic Deck Printer.lnk'
$shell = New-Object -ComObject WScript.Shell
$link = $shell.CreateShortcut($path)
if ((Test-Path -LiteralPath $path) -and ($link.TargetPath -ne $target)) {
    throw 'Ya existe otro acceso directo de Magic Deck Printer en el escritorio.'
}
$link.TargetPath = $target
$link.Arguments = ''
$link.WorkingDirectory = $PSScriptRoot
$link.Description = 'Magic Deck Printer'
$link.IconLocation = "$target,0"
$link.Save()
if ($shell.CreateShortcut($path).TargetPath -ne $target) {
    throw 'No se pudo verificar el acceso directo.'
}
Write-Output $path
