# Calculul jurnalului pentru client: porneste scriptul JurnalCalcul pe o copie separata a MetaTrader-ului
# clientului (facuta de acest program, in -CopyFolder), pe un ecran ascuns al Windows-ului, cu prioritate mica, si
# aduce fisierul cu rezultate. MetaTrader-ul clientului nu e atins, deci poate ramane deschis.
# Pornit din jurnalul lui (jurnal-backtest\lucru\scripts\jurnal-calcul.ps1, 08.12.2026); diferentele: terminalul,
# datele lui si copia sunt parametri, iar scriptul vine gata compilat (JurnalCalcul.ex5 langa program).
#
# Folosire:
#   powershell -NoProfile -ExecutionPolicy Bypass -File calcul-mt5.ps1 -InputFile "<cerere.txt>" -OutputFile "<rezultate.txt>"
#       -TerminalFolder "<folderul cu terminal64.exe>" [-DataFolder "<folderul cu config\accounts.dat>"]
#       -CopyFolder "<folderul copiei pentru calcul>" [-TimeoutSeconds 1800]
#
#   -DataFolder: la o instalare obisnuita (nu portabila) datele stau in %APPDATA%\MetaQuotes\Terminal\<cod>;
#                lipsa = -TerminalFolder (instalare portabila)
#
# Cod de iesire: 0 = rezultatele sunt in -OutputFile
#                2 = calculul nu s-a putut face (motivul e scris pe rand cu "EROARE:")
param(
    [Parameter(Mandatory = $true)][string]$InputFile,
    [Parameter(Mandatory = $true)][string]$OutputFile,
    [Parameter(Mandatory = $true)][string]$TerminalFolder,
    [string]$DataFolder = '',
    [Parameter(Mandatory = $true)][string]$CopyFolder,
    [int]$TimeoutSeconds = 1800
)

$ErrorActionPreference = 'Stop'
trap {
    Write-Output "EROARE: $($_.Exception.Message)"
    exit 2
}

function Stop-Run([string]$Message) {
    [Console]::Out.WriteLine("EROARE: $Message")
    exit 2
}

# Porneste un program pe un ecran separat al Windows-ului si asteapta sa se termine (la fel ca in
# ea-factory\scripts\strategy-test.ps1). MetaTrader nu tine cont de pornirea ascunsa (Hidden): isi
# deschide fereastra si ia mouse-ul si tastatura. Daca pornirea aceasta nu reuseste, calculul nu
# se face: terminalul nu se deschide niciodata pe ecranul omului.
Add-Type -TypeDefinition @'
using System;
using System.ComponentModel;
using System.Runtime.InteropServices;
using System.Text;

public static class JurnalHiddenDesktop {
    [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Unicode)]
    private struct STARTUPINFO {
        public int cb;
        public string lpReserved;
        public string lpDesktop;
        public string lpTitle;
        public int dwX, dwY, dwXSize, dwYSize, dwXCountChars, dwYCountChars, dwFillAttribute, dwFlags;
        public short wShowWindow, cbReserved2;
        public IntPtr lpReserved2, hStdInput, hStdOutput, hStdError;
    }

    [StructLayout(LayoutKind.Sequential)]
    private struct PROCESS_INFORMATION {
        public IntPtr hProcess, hThread;
        public int dwProcessId, dwThreadId;
    }

    [DllImport("user32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
    private static extern IntPtr CreateDesktopW(string name, IntPtr device, IntPtr mode, int flags, uint access, IntPtr attributes);

    [DllImport("user32.dll", SetLastError = true)]
    private static extern bool CloseDesktop(IntPtr desktop);

    [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
    private static extern bool CreateProcessW(string application, StringBuilder commandLine, IntPtr processAttributes,
        IntPtr threadAttributes, bool inheritHandles, uint flags, IntPtr environment, string folder,
        ref STARTUPINFO startup, out PROCESS_INFORMATION process);

    [DllImport("kernel32.dll", SetLastError = true)]
    private static extern uint WaitForSingleObject(IntPtr handle, uint milliseconds);

    [DllImport("kernel32.dll", SetLastError = true)]
    private static extern bool CloseHandle(IntPtr handle);

    private const uint GenericAll = 0x10000000;
    private const uint BelowNormalPriority = 0x00004000;

    // Raspunde "da" daca programul s-a terminat in timpul dat
    public static bool Run(string desktopName, string commandLine, string folder, int timeoutMilliseconds) {
        IntPtr desktop = CreateDesktopW(desktopName, IntPtr.Zero, IntPtr.Zero, 0, GenericAll, IntPtr.Zero);
        if (desktop == IntPtr.Zero) {
            throw new Win32Exception(Marshal.GetLastWin32Error(), "Ecranul separat nu s-a putut face");
        }
        try {
            STARTUPINFO startup = new STARTUPINFO();
            startup.cb = Marshal.SizeOf(typeof(STARTUPINFO));
            startup.lpDesktop = "WinSta0\\" + desktopName;
            PROCESS_INFORMATION process;
            if (!CreateProcessW(null, new StringBuilder(commandLine), IntPtr.Zero, IntPtr.Zero, false, BelowNormalPriority,
                    IntPtr.Zero, folder, ref startup, out process)) {
                throw new Win32Exception(Marshal.GetLastWin32Error(), "Terminalul nu a pornit pe ecranul separat");
            }
            try {
                return WaitForSingleObject(process.hProcess, (uint)timeoutMilliseconds) == 0;
            }
            finally {
                CloseHandle(process.hThread);
                CloseHandle(process.hProcess);
            }
        }
        finally {
            CloseDesktop(desktop);
        }
    }
}
'@

# Copiaza fisierul doar daca lipseste sau daca originalul e mai nou
function Sync-File([string]$Source, [string]$Target) {
    if ([System.IO.File]::Exists($Target) -and
        [System.IO.File]::GetLastWriteTimeUtc($Source) -le [System.IO.File]::GetLastWriteTimeUtc($Target)) {
        return
    }
    [void][System.IO.Directory]::CreateDirectory([System.IO.Path]::GetDirectoryName($Target))
    [System.IO.File]::Copy($Source, $Target, $true)
}

# Valoarea unei chei dintr-o sectiune a unui fisier .ini al terminalului
function Get-IniValue([string]$File, [string]$Section, [string]$Key) {
    $inSection = $false
    foreach ($line in ([System.IO.File]::ReadAllText($File) -split "`r?`n")) {
        if ($line -match '^\s*\[(.+)\]\s*$') {
            $inSection = ($Matches[1] -ieq $Section)
            continue
        }
        if ($inSection -and $line -match ('^\s*' + [regex]::Escape($Key) + '\s*=\s*(.*?)\s*$')) {
            return $Matches[1]
        }
    }
    return ''
}

# Opreste doar procesele pornite din copie
function Stop-CopyProcesses {
    foreach ($process in @(Get-Process -Name 'terminal64' -ErrorAction SilentlyContinue)) {
        if ($process.Path -and $process.Path -ieq $copyExe) {
            try {
                $process.Kill()
                [void]$process.WaitForExit(10000)
            }
            catch {
                [Console]::Out.WriteLine("Nu am putut opri $copyExe : $($_.Exception.Message)")
            }
        }
    }
}

if (-not [System.IO.File]::Exists($InputFile)) { Stop-Run "lipseste cererea $InputFile." }

$terminalRoot = [System.IO.Path]::GetFullPath($TerminalFolder).TrimEnd('\')
if (-not $DataFolder) { $DataFolder = $terminalRoot }
$dataRoot = [System.IO.Path]::GetFullPath($DataFolder).TrimEnd('\')
$copyRoot = [System.IO.Path]::GetFullPath($CopyFolder).TrimEnd('\')
if ($copyRoot -ieq $terminalRoot -or $copyRoot -ieq $dataRoot) { Stop-Run 'copia pentru calcul trebuie sa fie in alt folder decat MetaTrader-ul tau.' }
$copyExe = Join-Path $copyRoot 'terminal64.exe'

$running = @(Get-Process -Name 'terminal64' -ErrorAction SilentlyContinue | Where-Object { $_.Path -and $_.Path -ieq $copyExe })
if ($running.Count -gt 0) { Stop-Run "copia terminalului ($copyRoot) e deja pornita." }

# Copia: programul terminalului si contul salvat (fara istoric: il descarca singura, doar ce trebuie)
foreach ($relative in 'config', 'MQL5\Scripts\Jurnal', 'MQL5\Files\Jurnal') {
    [void][System.IO.Directory]::CreateDirectory((Join-Path $copyRoot $relative))
}
foreach ($file in 'terminal64.exe', 'config\accounts.dat', 'config\servers.dat', 'config\common.ini') {
    $source = if ($file -eq 'terminal64.exe') { Join-Path $terminalRoot $file } else { Join-Path $dataRoot $file }
    if (-not [System.IO.File]::Exists($source)) { Stop-Run "lipseste $source din MetaTrader-ul tau." }
    Sync-File $source (Join-Path $copyRoot $file)
}
# "Max bars in chart" fara limita in copie: common.ini vine din MetaTrader-ul clientului (de obicei
# 100000 de bare, adica ~3 luni de minute), iar bara semnal se face din minute; cu limita, o
# tranzactie mai veche de ~3 luni nu se mai poate calcula (01.12.2026)
$copyCommonIni = Join-Path $copyRoot 'config\common.ini'
$iniReader = New-Object System.IO.StreamReader($copyCommonIni, [System.Text.Encoding]::Unicode, $true)
$iniText = $iniReader.ReadToEnd()
$iniEncoding = $iniReader.CurrentEncoding
$iniReader.Close()
$unlimitedBars = 'MaxBars=2147483647'
$newIniText = $iniText
if ($iniText -match '(?m)^MaxBars=\d+\s*$') {
    $newIniText = $iniText -replace '(?m)^MaxBars=\d+(?=\s*$)', $unlimitedBars
}
elseif ($iniText -match '(?m)^\[Charts\]\r?\n') {
    $newIniText = $iniText -replace '(?m)^\[Charts\]\r?\n', "[Charts]`r`n$unlimitedBars`r`n"
}
else {
    $newIniText = $iniText.TrimEnd() + "`r`n[Charts]`r`n$unlimitedBars`r`n"
}
if ($newIniText -ne $iniText) { [System.IO.File]::WriteAllText($copyCommonIni, $newIniText, $iniEncoding) }
# MetaEditor si testerul: fara ele copia porneste actualizarea automata (LiveUpdate) ca sa le
# "instaleze", actualizarea nu se termina pe ecranul ascuns si terminalul iese fara calcul
# (26.11.2026, dupa ce MetaQuotes a trimis pachetele build 6230)
foreach ($file in 'MetaEditor64.exe', 'metatester64.exe') {
    $source = Join-Path $terminalRoot $file
    if ([System.IO.File]::Exists($source)) { Sync-File $source (Join-Path $copyRoot $file) }
}
$certificates = Join-Path $dataRoot 'config\certificates'
if ([System.IO.Directory]::Exists($certificates)) {
    foreach ($file in [System.IO.Directory]::GetFiles($certificates, '*', [System.IO.SearchOption]::AllDirectories)) {
        Sync-File $file (Join-Path $copyRoot ('config\certificates\' + $file.Substring($certificates.Length + 1)))
    }
}

# Scriptul compilat vine langa program (clientul nu are MetaEditor)
$compiledSource = Join-Path $PSScriptRoot 'JurnalCalcul.ex5'
if (-not [System.IO.File]::Exists($compiledSource)) { Stop-Run "lipseste $compiledSource." }
Sync-File $compiledSource (Join-Path $copyRoot 'MQL5\Scripts\Jurnal\JurnalCalcul.ex5')
# Cererea si simbolul din ea
$filesFolder = Join-Path $copyRoot 'MQL5\Files\Jurnal'
$request = Join-Path $filesFolder 'cerere.txt'
$result = Join-Path $filesFolder 'rezultate.txt'
[System.IO.File]::Copy([System.IO.Path]::GetFullPath($InputFile), $request, $true)
if ([System.IO.File]::Exists($result)) { [System.IO.File]::Delete($result) }
$symbol = 'US30'
foreach ($line in [System.IO.File]::ReadAllLines($request)) {
    $parts = $line.Split("`t")
    if ($parts.Count -ge 3 -and $parts[0] -eq 'S' -and $parts[1] -eq 'SYMBOL') { $symbol = $parts[2] }
}

$commonIni = Join-Path $copyRoot 'config\common.ini'
$login = Get-IniValue $commonIni 'Common' 'Login'
$server = Get-IniValue $commonIni 'Common' 'Server'
if (-not $login -or -not $server) { Stop-Run 'MetaTrader-ul tau nu are un cont salvat (Login si Server, in common.ini).' }
# Doar conturi demo: calculul nu are ce cauta pe un cont real (serverul demo are "Demo" in nume la brokeri)
if ($server -notmatch '(?i)demo') { Stop-Run "MetaTrader-ul tau e logat acum pe serverul $server, care nu e demo. Logheaza-te pe contul demo si incearca din nou." }

# Scriptul porneste singur pe un grafic al copiei, iar terminalul se inchide cand termina
$ini = "[Common]`r`nLogin=$login`r`nServer=$server`r`nProxyEnable=0`r`nNewsEnable=0`r`n" +
    "[Experts]`r`nAllowLiveTrading=0`r`nAllowDllImport=0`r`nEnabled=1`r`nAccount=0`r`nProfile=0`r`n" +
    "[StartUp]`r`nScript=Jurnal\JurnalCalcul`r`nSymbol=$symbol`r`nPeriod=M1`r`nShutdownTerminal=1`r`n"
$iniPath = Join-Path $copyRoot 'config\jurnal.ini'
[System.IO.File]::WriteAllText($iniPath, $ini, [System.Text.Encoding]::Unicode)

$desktopName = 'JurnalBacktest-' + [guid]::NewGuid().ToString('N').Substring(0, 8)
$started = Get-Date
$finished = [JurnalHiddenDesktop]::Run($desktopName, "`"$copyExe`" /portable /config:`"$iniPath`"", $copyRoot, $TimeoutSeconds * 1000)
$seconds = [int]((Get-Date) - $started).TotalSeconds
if (-not $finished) {
    Stop-CopyProcesses
    Start-Sleep -Seconds 1
}

# O actualizare automata pornita de copie ramane agatata pe ecranul ascuns: o opresc si o spun
$updaters = @(Get-CimInstance Win32_Process -Filter "Name='terminal64.exe'" -ErrorAction SilentlyContinue |
    Where-Object { $_.CommandLine -and $_.CommandLine -like '*/update*' -and $_.CommandLine -like ('*' + $copyRoot + '*') })
foreach ($process in $updaters) {
    try { Stop-Process -Id $process.ProcessId -Force -ErrorAction Stop } catch { }
}
if (-not [System.IO.File]::Exists($result)) {
    if ($updaters.Count -gt 0) {
        Stop-Run ("copia a pornit actualizarea automata a MetaTrader (LiveUpdate) si s-a inchis fara calcul; am oprit actualizarea. " +
            "Verifica daca MetaTrader-ul tau are fisiere pe care copia nu le are (ex. MetaEditor64.exe, metatester64.exe) sau o versiune mai noua.")
    }
    Stop-Run "scriptul nu a scris rezultatele (terminalul a mers $seconds s)."
}
$lines = [System.IO.File]::ReadAllLines($result)
if ($lines.Count -eq 0 -or $lines[$lines.Count - 1] -ne '# GATA') {
    Stop-Run "rezultatele au ramas neterminate dupa $seconds s ($($lines.Count) randuri), in $result."
}
[void][System.IO.Directory]::CreateDirectory([System.IO.Path]::GetDirectoryName([System.IO.Path]::GetFullPath($OutputFile)))
[System.IO.File]::Copy($result, [System.IO.Path]::GetFullPath($OutputFile), $true)

$ok = @($lines | Where-Object { $_ -match "^T`t[^`t]*`tok" }).Count
$bad = @($lines | Where-Object { $_ -match "^T`t[^`t]*`teroare" })
$warnings = @($lines | Where-Object { $_.StartsWith("W`t") })
Write-Output "Calcul facut in $seconds s: $ok intrari calculate, $($bad.Count) cu eroare."
foreach ($line in $warnings) { Write-Output ("Avertisment: " + $line.Substring(2)) }
foreach ($line in $bad) { $p = $line.Split("`t"); Write-Output ("Eroare la " + $p[1] + ": " + $p[3]) }
Write-Output "Rezultatele: $([System.IO.Path]::GetFullPath($OutputFile))"
exit 0
