param([int]$Rounds = 2)
# Same-window measurement of every version for the performance page. Writes perf_all.json.
$sp = "<scratch>"
$root = "<repo>\sim_cpp"
$cur = "$root\build\sim_cpp.exe"; $pre = "$sp\pre_hot\sim_cpp.exe"; $old = "$sp\old_src\build\sim_cpp.exe"
$out = [ordered]@{ ladder = @(); stages = @(); scaling = @(); ceiling = @(); started = (Get-Date).ToString("s") }
function Parse($lines) { foreach ($l in $lines) { $c = $l.Line -split '\|'; [pscustomobject]@{ case = $c[1].Trim(); n = [int]$c[2].Trim(); threads = [int]$c[3].Trim(); ms = [double]$c[4].Trim() } } }
function Invoke-Sim($exe, [string[]]$a) { Parse (& $exe @a --reps 3 --label perftmp | Select-String "^\| (tile|flat|map)_") }

# A. version ladder on two standard workloads
$ladder = @(@("flat_cross", 3200), @("map_trip", 1600))
for ($r = 1; $r -le $Rounds; $r++) {
  foreach ($w in $ladder) {
    $case = $w[0]; $n = $w[1]
    foreach ($cfg in "base", "opt") {
      $j = py -3.12 "$sp\perf_py.py" $cfg $case $n 3 | ConvertFrom-Json
      $out.ladder += [pscustomobject]@{ round = $r; case = $case; n = $n; ver = "py_$cfg"; ms = $j.ms }
    }
    $vers = @(@("cpp_float", @("bench", "--only", $case, "--sizes", "$n", "--threads", "1")),
              @("cpp_fixed", @("bench", "--fixed", "--only", $case, "--sizes", "$n", "--threads", "1")),
              @("cpp_t16_global", @("bench", "--fixed", "--only", $case, "--sizes", "$n", "--threads", "16")),
              @("cpp_t16_colored", @("bench", "--fixed", "--colored", "--only", $case, "--sizes", "$n", "--threads", "16")))
    foreach ($v in $vers) { foreach ($p in (Invoke-Sim $cur $v[1])) { $out.ladder += [pscustomobject]@{ round = $r; case = $case; n = $n; ver = $v[0]; ms = $p.ms } } }
  }
}
# B. parallel optimization stages at 51200 units (each binary with its own defaults)
$bins = @(@("s5", $old, @("--no-local")), @("local", $old, @()), @("serial", $pre, @()), @("hot", $cur, @()))
for ($r = 1; $r -le $Rounds; $r++) {
  foreach ($b in $bins) {
    foreach ($p in (Invoke-Sim $b[1] (@("bench", "--fixed", "--colored", "--scale", "--only", "tile_cross", "tile_hetero", "tile_mixed", "--sizes", "51200", "--threads", "1", "8", "16") + $b[2]))) {
      $out.stages += [pscustomobject]@{ round = $r; ver = $b[0]; mode = "colored"; case = $p.case; threads = $p.threads; ms = $p.ms } }
    foreach ($p in (Invoke-Sim $b[1] (@("bench", "--fixed", "--scale", "--only", "tile_cross", "tile_hetero", "tile_mixed", "--sizes", "51200", "--threads", "1") + $b[2]))) {
      $out.stages += [pscustomobject]@{ round = $r; ver = $b[0]; mode = "global"; case = $p.case; threads = $p.threads; ms = $p.ms } }
  }
}
# C. strong scaling of the current version + hardware ceiling
foreach ($p in (Invoke-Sim $cur @("bench", "--fixed", "--colored", "--scale", "--only", "tile_cross", "tile_hetero", "tile_mixed", "tile_sparse", "--sizes", "51200", "--threads", "1", "2", "4", "8", "16"))) {
  $out.scaling += [pscustomobject]@{ case = $p.case; threads = $p.threads; ms = $p.ms } }
$env:OMP_WAIT_POLICY = "ACTIVE"
foreach ($l in (& "$sp\omp_overhead\omp_overhead.exe" scale | Select-String "^\s+\d+ \|")) {
  $c = $l.Line -split '\|'; $t = [int]$c[0].Trim(); $comp = ($c[1].Trim() -split '\s+'); $str = ($c[2].Trim() -split '\s+')
  $out.ceiling += [pscustomobject]@{ threads = $t; compute_ms = [double]$comp[0]; stream_gbs = [double]$str[1] } }
Remove-Item Env:OMP_WAIT_POLICY
$out.finished = (Get-Date).ToString("s")
$out.power = ((powercfg /getactivescheme) -join " ")
Get-ChildItem "$root\bench_results", "$sp\pre_hot\bench_results", "$sp\old_src\bench_results" -Filter "*perftmp.json" -ErrorAction SilentlyContinue | Remove-Item -Confirm:$false
$out | ConvertTo-Json -Depth 5 | Out-File -Encoding utf8 "$sp\perf_all.json"
"ladder $($out.ladder.Count) stages $($out.stages.Count) scaling $($out.scaling.Count) ceiling $($out.ceiling.Count)"
