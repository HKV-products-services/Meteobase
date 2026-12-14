# Draai de kriging (stap 15) van een jaar maand voor maand, los van VS Code.
#
# Gebruik (vanuit elke map; de repo volgt uit de plek van dit script):
#   powershell -ExecutionPolicy Bypass -File scripts\hulpmiddelen\draai_kriging.ps1 -jaar 2015
#   (2026-11-17: in het overdrachtspakket code\hulpmiddelen\draai_kriging.ps1; de werkmap is dan
#    data\productie\Invoer_per_jaar\<jaar>\. Kopieer het pakket eerst naar een lokale schijf.)
#   ... -jaar 2017 -maanden "3,4" -radar ongefilterd
#   ... -jaar 2017 -proef            (alleen controleren en tonen wat er zou gebeuren; draait niets)
#
# -jaar      2013-2018
# -maanden   als tekst, bv. "2,3,4" (via -File komt een lijst als een tekst binnen); standaard 1-12
#   meerdere jaren na elkaar (PowerShell, vanuit de hoofdmap van de repo):
#   foreach ($j in 2013, 2015) { powershell -ExecutionPolicy Bypass -File scripts\hulpmiddelen\draai_kriging.ps1 -jaar $j }
#
# -radar     gabella (standaard) of ongefilterd, zoals RADAR1H in de notebook; bepaalt de werkmap:
#            output\work\kriging_gabella\<jaar>\ of output\work\kriging\<jaar>\
# -overschrijf  NetCDF van een maand die al bestaat wissen en opnieuw maken. Zonder deze schakelaar stopt de
#            runner als er voor een gevraagde maand al NetCDF staat (beschermt o.a. de basislijn kriging\2014).
# -proef     alleen de controles en de keuze van de spaakfactoren per maand tonen
#
# De werkmap maakt cel g40 van scripts/Meteobase_generatie.ipynb (fase F, "Zet eerst alles klaar"; PERIODE_VAN,
# PERIODE_TOT, RADAR1H); deze runner maakt geen werkmap. Per maand: spaakfactoren op spokestats_<jaar>_hires_v5.dat
# zetten (zelfde regel als spaakfactoren() in cel g40; bij een wijziging beide aanpassen), NetCDF van de maand
# wissen, kriging_hires_snel.R (zoals cel g41).
# 2026-11-11: verwijzingen naar Meteobase_generatie.ipynb (leidend); eerder cel r29 van scripts/verwerking_R.ipynb.
# Houdt de laptop wakker zolang dit script loopt (SetThreadExecutionState; wijzigt geen instellingen).
# Voortgang: <werkmap>\runner_<jaar>.log (een regel per maand). Uitvoer per maand: kriging_<jaar>_<mm>.log.
# 2026-11-10: ook een regel per dag die klaar is (met verwachte eindtijd van de maand), en alle regels ook op het
# scherm. Een dag D is klaar als het uur 24 (tijdstempel D+1 00:00) in het sessielog van kriging_hires.R staat.
# Exitcode 1 als een controle vooraf faalt of een maand niet volledig is.
param(
    [Parameter(Mandatory = $true)][ValidateRange(2013, 2018)][int]$jaar,
    [string]$maanden = '1,2,3,4,5,6,7,8,9,10,11,12',
    [ValidateSet('gabella', 'ongefilterd')][string]$radar = 'gabella',
    [switch]$overschrijf,
    [switch]$proef
)
$ErrorActionPreference = 'Stop'
$lijst = [int[]]($maanden -split '[,\s]+' | Where-Object { $_ })
if ($lijst.Count -eq 0 -or ($lijst | Where-Object { $_ -lt 1 -or $_ -gt 12 })) { Write-Error "ongeldige maanden: '$maanden'" }

# paden: alles uit de repo (de map met pixi.toml twee niveaus boven dit script)
$repo = Split-Path (Split-Path $PSScriptRoot -Parent) -Parent
$toml = Join-Path $repo 'pixi.toml'
if (-not (Test-Path $toml)) { Write-Error "pixi.toml niet gevonden in $repo" }
# 2026-11-17: ook de indeling van het overdrachtspakket (code\ en data\ in plaats van scripts\ en output\), zoals
# OPLEVERING in Meteobase_generatie.ipynb. Daar staat de werkmap per jaar klaar in data\productie\Invoer_per_jaar\<jaar>\
# (alleen de Gabella-radar). In de repo is alles ongewijzigd.
$oplevering = (-not (Test-Path (Join-Path $repo 'scripts'))) -and (Test-Path (Join-Path $repo 'code')) -and (Test-Path (Join-Path $repo 'data'))
if ($oplevering) {
    if ($radar -ne 'gabella') { Write-Error "het overdrachtspakket bevat alleen de kriging-invoer met Gabella-radar (-radar gabella)" }
    $werk = Join-Path $repo ('data\productie\Invoer_per_jaar\{0}' -f $jaar)
    $factorenBegrensd = Join-Path $repo 'data\spaken_afleiden\factoren\begrensd'
    $script = Join-Path $repo 'code\productie\kriging_hires_snel.R'
} else {
$werk = Join-Path $repo ('output\work\{0}\{1}' -f $(if ($radar -eq 'gabella') { 'kriging_gabella' } else { 'kriging' }), $jaar)
$factoren = Join-Path $repo 'spaken\factoren'
$factorenOm = Join-Path $repo 'output\work\factoren'       # omgerekend: 2017-herwijnen en 2018 (#140)
# 2026-11-16: begrensde factoren (notitie 17_, advies 1), gemaakt door scripts\preprocessing_corrections\begrens_spaakfactoren.py
$factorenBegrensd = Join-Path $repo 'output\work\factoren\begrensd'
$script = Join-Path $repo 'scripts\kriging_hires_snel.R'  # snelle variant (#131); origineel: kriging_hires.R
}
$pixiCmd = Get-Command pixi -ErrorAction SilentlyContinue
$pixi = if ($pixiCmd) { $pixiCmd.Source } else { Join-Path $env:USERPROFILE '.pixi\bin\pixi.exe' }

# spaakfactoren per maand: zelfde regel als spaakfactoren() in cel g40 van Meteobase_generatie.ipynb (07_... par. 6.5, #140)
function Spaakbestand([int]$j, [int]$m) {
    # 2026-11-16: elk jaar de begrensde factoren (notitie 17_, advies 1); 2017 het hele jaar Herwijnen (advies 2).
    # De maand doet er niet meer toe. Oude regels:
    return Join-Path $factorenBegrensd ('spokestats_{0}_hires_v5.dat' -f $j)
    # if ($j -eq 2017 -and $m -le 2) { return Join-Path $factoren 'spokestats_2017_hires_v5_bilt.dat' }
    # if ($j -eq 2017) { return Join-Path $factorenOm 'spokestats_2017_hires_v5_herwijnen.dat' }
    # if ($j -eq 2018) { return Join-Path $factorenOm 'spokestats_2018_hires_v5.dat' }
    # return Join-Path $factoren ('spokestats_{0}_hires_v5.dat' -f $j)
}
function NetCDF([int]$m) { Get-ChildItem (Join-Path $werk ('output\{0}\NDB2_{0}{1:D2}*.nc' -f $jaar, $m)) -ErrorAction SilentlyContinue }

# controles vooraf; alle problemen verzamelen en samen melden
$fouten = @()
if (-not (Test-Path $pixi)) { $fouten += "pixi niet gevonden: $pixi" }
if (-not (Test-Path $script)) { $fouten += "ontbreekt: $script" }
# cmd /c hieronder werkt zonder aanhalingstekens: paden mogen geen spatie bevatten
foreach ($p in @($pixi, $toml, $script, $werk)) { if ($p -match ' ') { $fouten += "pad met spatie (niet ondersteund): $p" } }
if (-not (Test-Path $werk)) {
    # 2026-11-17: in het overdrachtspakket is de werkmap meegeleverd (2016 als zip: eerst uitpakken)
    # $fouten += "werkmap ontbreekt: $werk (eerst cel g40 van Meteobase_generatie.ipynb met een periode in $jaar en RADAR1H <- '$radar')"
    $fouten += $(if ($oplevering) { "werkmap ontbreekt: $werk (staat het jaar nog als zip in data\productie\Invoer_per_jaar? eerst uitpakken)" }
                 else { "werkmap ontbreekt: $werk (eerst cel g40 van Meteobase_generatie.ipynb met een periode in $jaar en RADAR1H <- '$radar')" })
} else {
    $vast = @('cells_hires_RD_all.dat', 'newmaskm.dat', 'cluttermap_hires_v3.dat', 'distmap_debilt_hires.dat',
              'distmap_denhelder_hires.dat', "clutterstats_${jaar}_hires_v5.dat", 'kriging_core_algorithm.R',
              'scripts\netcdf.R', 'scripts\corrections.R', "stations\${jaar}_uurwaarden.db")
    foreach ($b in $vast) { if (-not (Test-Path (Join-Path $werk $b))) { $fouten += "ontbreekt in werkmap: $b" } }
    # 2026-11-17: overdrachtspakket, jaar nog ingepakt
    if ($oplevering -and (Get-ChildItem $werk -Filter '*.zip' -ErrorAction SilentlyContinue)) {
        $fouten += "in $werk staat een zip: eerst uitpakken in die map"
    }
}
$plan = foreach ($m in $lijst) {
    $nodig = @("radar\${jaar}_data_01h_$m.dat", "radar\${jaar}_datetimes_$m.dat")
    if ($m -eq 12) { $nodig += ('radar\{0}_data_01h_1.dat' -f ($jaar + 1)) }   # uur 31-12 24:00 (#7)
    # 2026-11-11: ook de maand erna; kriging_hires.R r.195 leest daaruit het uur 24 van de laatste dag
    else { $nodig += ('radar\{0}_data_01h_{1}.dat' -f $jaar, ($m + 1)) }
    if (Test-Path $werk) {
        foreach ($b in $nodig) { if (-not (Test-Path (Join-Path $werk $b))) { $fouten += "ontbreekt in werkmap: $b" } }
    }
    $spaak = Spaakbestand $jaar $m
    if (-not (Test-Path $spaak)) { $fouten += "spaakfactoren ontbreken: $spaak" }
    $nc = @(NetCDF $m).Count
    if ($nc -gt 0 -and -not $overschrijf) { $fouten += ('maand {0:D2}: al {1} NetCDF-bestanden; gebruik -overschrijf om ze te vervangen' -f $m, $nc) }
    [pscustomobject]@{ maand = $m; spaakfactoren = $spaak.Substring($repo.Length + 1); netcdf_aanwezig = $nc }
}

Write-Output ("jaar {0}, radar {1}, maanden {2}`nwerkmap {3}`nscript {4}`npixi {5}" -f $jaar, $radar, ($lijst -join ','), $werk, $script, $pixi)
$plan | Format-Table -AutoSize | Out-String -Width 200 | Write-Output
if ($fouten.Count -gt 0) {
    Write-Output ("CONTROLE VOORAF MISLUKT ({0}):" -f $fouten.Count)
    $fouten | Select-Object -Unique | ForEach-Object { Write-Output "  $_" }
    exit 1
}
Write-Output 'controle vooraf OK'
if ($proef) { Write-Output '-proef: niets gedraaid'; exit 0 }

$log = Join-Path $werk "runner_$jaar.log"
Add-Type -Namespace Win32 -Name Power -MemberDefinition '[DllImport("kernel32.dll")] public static extern uint SetThreadExecutionState(uint esFlags);'
[void][Win32.Power]::SetThreadExecutionState([uint32]'0x80000001')   # ES_CONTINUOUS | ES_SYSTEM_REQUIRED

# schrijven met herhaling: een lezer (bewaking) kan het bestand kort open hebben; een mislukte regel stopt de run niet
function Schrijf([string]$t) {
    $regel = "{0}  {1}" -f (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'), $t
    Write-Host $regel   # 2026-11-10: ook op het scherm
    for ($i = 0; $i -lt 20; $i++) {
        try { [System.IO.File]::AppendAllText($log, $regel + "`r`n"); return } catch { Start-Sleep -Milliseconds 500 }
    }
}

# 2026-11-10: dagen die klaar zijn volgens het sessielog (alleen een sessielog van deze run, niet van een vorige)
function DagenKlaar([string]$sessie, [datetime]$sinds) {
    if (-not (Test-Path $sessie)) { return @() }
    if ((Get-Item $sessie).LastWriteTime -lt $sinds) { return @() }
    try { $regels = Get-Content $sessie -ErrorAction Stop } catch [System.IO.IOException] { return @() }   # kort bezet door R
    $regels | Where-Object { $_ -match '^\d{4}-\d{2}-\d{2} 00:00,' } |
        ForEach-Object { [datetime]::ParseExact($_.Substring(0, 10), 'yyyy-MM-dd', $null).AddDays(-1) }
}

# 2026-11-10: nieuwe dagen melden; geeft het aantal gemelde dagen terug
function MeldDagen([string]$sessie, [datetime]$t0, [int]$gemeld, [int]$dagen) {
    $klaar = @(DagenKlaar $sessie $t0)
    for ($i = $gemeld; $i -lt $klaar.Count; $i++) {
        $min = ((Get-Date) - $t0).TotalMinutes
        $eind = $t0.AddMinutes($min / ($i + 1) * $dagen)
        Schrijf ("  dag {0:yyyy-MM-dd} klaar ({1} van {2}), {3:N1} min sinds start maand, maand verwacht klaar {4:HH:mm}" -f
                 $klaar[$i], ($i + 1), $dagen, $min, $eind)
    }
    return [math]::Max($gemeld, $klaar.Count)
}
$mislukt = @()
Schrijf ("start runner, PID $PID, jaar $jaar, radar $radar, maanden: " + ($lijst -join ','))
try {
    foreach ($m in $lijst) {
        # kriging_hires.R r.152 leest altijd spokestats_<jaar>_hires_v5.dat; NetCDF van deze maand wissen, zoals cel g41
        Copy-Item (Spaakbestand $jaar $m) (Join-Path $werk "spokestats_${jaar}_hires_v5.dat") -Force
        NetCDF $m | Remove-Item
        $vrij = [math]::Round((Get-CimInstance Win32_OperatingSystem).FreePhysicalMemory / 1KB)
        Schrijf ("maand {0:D2} start, spaakfactoren {1} (vrij werkgeheugen {2} MB)" -f $m, (Split-Path (Spaakbestand $jaar $m) -Leaf), $vrij)
        $t0 = Get-Date
        $uit = Join-Path $werk ('kriging_{0}_{1:D2}.log' -f $jaar, $m)
        $sessie = Join-Path $werk ('output\kriging_session_for_year_{0}_{1}.log' -f $jaar, $m)   # 2026-11-10: naar voren
        $dagen = [DateTime]::DaysInMonth($jaar, $m)                                              # 2026-11-10: naar voren
        Push-Location $repo
        # via cmd: stderr van R (o.a. 'Loading required package') mag geen PowerShell-fout worden
        # 2026-11-10: als apart proces, zodat de runner elke 30 s de dagen die klaar zijn kan melden
        # cmd /c "$pixi run --manifest-path $toml Rscript $script $jaar $m $werk\ > $uit 2>&1"
        # $code = $LASTEXITCODE
        $proces = Start-Process -FilePath 'cmd.exe' -NoNewWindow -PassThru `
            -ArgumentList "/c $pixi run --manifest-path $toml Rscript $script $jaar $m $werk\ > $uit 2>&1"
        $null = $proces.Handle   # zonder deze regel is ExitCode na afloop leeg
        $gemeld = 0
        # een fout in de voortgangsmelding mag de runner niet stoppen (de kriging zelf loopt dan wel door)
        while (-not $proces.WaitForExit(30000)) {
            try { $gemeld = MeldDagen $sessie $t0 $gemeld $dagen } catch { Schrijf ("  voortgang niet gelezen: " + $_.Exception.Message) }
        }
        $proces.WaitForExit()
        $code = $proces.ExitCode
        try { $gemeld = MeldDagen $sessie $t0 $gemeld $dagen } catch { Schrijf ("  voortgang niet gelezen: " + $_.Exception.Message) }   # de laatste dag(en)
        Pop-Location
        # $sessie = Join-Path $werk ('output\kriging_session_for_year_{0}_{1}.log' -f $jaar, $m)
        $uren = if (Test-Path $sessie) { (Get-Content $sessie | Where-Object { $_ -match '^\d{4}-' }).Count } else { 0 }
        $nc = @(NetCDF $m).Count
        # $dagen = [DateTime]::DaysInMonth($jaar, $m)
        $ok = ($code -eq 0) -and ($uren -eq 24 * $dagen) -and ($nc -eq $dagen)
        if (-not $ok) { $mislukt += $m }
        # haakjes om 24 * $dagen: in PowerShell gaat de komma voor het vermenigvuldigen (proefrun 2026-10-29)
        Schrijf ("maand {0:D2} klaar: exit {1}, {2:N1} min, {3} van {4} uren in sessielog, {5} van {6} dagbestanden{7}" -f
                 $m, $code, ((Get-Date) - $t0).TotalMinutes, $uren, (24 * $dagen), $nc, $dagen, $(if ($ok) { '' } else { ' -- ONVOLLEDIG' }))
    }
    Schrijf ("runner klaar" + $(if ($mislukt.Count -gt 0) { ", onvolledig: maand " + ($mislukt -join ',') } else { ', alle maanden volledig' }))
} catch {
    Schrijf ("runner FOUT: " + $_.Exception.Message)
    $mislukt += 'fout'
} finally {
    [void][Win32.Power]::SetThreadExecutionState([uint32]'0x80000000')
}
if ($mislukt.Count -gt 0) { exit 1 }
