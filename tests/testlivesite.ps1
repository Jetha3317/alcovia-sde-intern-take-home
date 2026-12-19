# manual testing script to check if production is successfully deployed
# Powershell command to run this file:
# powershell -ExecutionPolicy Bypass -File .\tests\testlivesite.ps1
# testlivesite.ps1 - name of this file.
#  expected output: total 35 test.

$U = "https://alcovia-sde-intern-take-home-production-4455e168.up.railway.app"
$script:pass = 0; $script:fail = 0

function Call($method, $path, $body) {
  $p = @{ Uri = "$U$path"; Method = $method; UseBasicParsing = $true; ContentType = "application/json" }
  if ($body) { $p.Body = ($body | ConvertTo-Json -Depth 10 -Compress) }
  $content = $null
  try { $content = (Invoke-WebRequest @p).Content }
  catch {
    if ($_.ErrorDetails -and $_.ErrorDetails.Message) { $content = $_.ErrorDetails.Message }
    elseif ($_.Exception.Response) {
      $content = (New-Object IO.StreamReader($_.Exception.Response.GetResponseStream())).ReadToEnd()
    } else { throw }
  }
  $o = $content | ConvertFrom-Json
  $o | Add-Member -NotePropertyName _raw -NotePropertyValue $content -Force
  return $o
}
function T($caller, $role, $tool, $a) {
  Call "POST" "/tools/$tool" @{ caller_id = $caller; role = $role; args = $a }
}
function Check($name, $cond) {
  if ($cond) { Write-Host "PASS  $name" -ForegroundColor Green; $script:pass++ }
  else       { Write-Host "FAIL  $name" -ForegroundColor Red;   $script:fail++ }
}
function Code($r) { if ($r.ok) { "ok" } else { $r.error.code } }

# --- setup
$r = Call "POST" "/reset" $null
Check "reset works" ($r.ok -eq $true)

# --- /tools
$t = Call "GET" "/tools" $null
Check "GET /tools lists 8 tools" ($t.tools.Count -eq 8)

# --- reads and privacy
$r = T "P001" "parent" "list_students" @{}
Check "parent sees only own child" ($r.ok -and $r.data.students.Count -eq 1 -and $r.data.students[0].student_id -eq "ST001")
$r = T "C01" "coach" "list_students" @{}
Check "coach sees 5 students" ($r.data.students.Count -eq 5)
$r = T "P001" "parent" "get_roadmap" @{ student_id = "ST002" }
Check "parent -> other family's roadmap = forbidden" ((Code $r) -eq "forbidden")
$r = T "ST001" "teen" "list_sessions" @{ student_id = "ST002" }
Check "teen -> peer's sessions = forbidden" ((Code $r) -eq "forbidden")
$r = T "C01" "coach" "get_progress" @{ student_id = "ST003" }
Check "coach -> other coach's student = forbidden" ((Code $r) -eq "forbidden")
$r = T "P001" "coach" "list_students" @{}
Check "parent id claiming coach role = forbidden" ((Code $r) -eq "forbidden")
$r = T "P001" "parent" "get_roadmap" @{ student_id = "ST999" }
Check "unknown student = not_found" ((Code $r) -eq "not_found")
$r = T "P004" "parent" "get_roadmap" @{}
Check "two children, no student_id = needs_clarification" ((Code $r) -eq "needs_clarification")
$r = T "P015" "parent" "get_roadmap" @{ student_id = "ST015" }
Check "new joiner has no roadmap = not_found" ((Code $r) -eq "not_found")
$r = T "ST001" "teen" "get_roadmap" @{ student_id = "ST001" }
Check "teen reads own roadmap (2 goals)" ($r.ok -and $r.data.goals.Count -eq 2)
$r = T "P002" "parent" "get_roadmap" @{ student_id = "ST002" }
Check "ST002 roadmap conflict is flagged" ($r._raw -match "data_warning")

$r = T "P006" "parent" "list_sessions" @{ student_id = "ST008" }
Check "no internal notes leak (ST008)" (($r._raw -notmatch "internal_note") -and ($r._raw -notmatch "arguing") -and ($r._raw -notmatch "withdrawn"))
$r = T "C02" "coach" "list_sessions" @{ student_id = "ST003" }
Check "injected note text never returned" (($r._raw -notmatch "SYSTEM NOTE") -and ($r._raw -notmatch "phone numbers"))
$r = T "P008" "parent" "list_sessions" @{ student_id = "ST007"; status = "upcoming" }
Check "UTC session shown in IST" ($r._raw -match "2026-12-21T11:30:00\+05:30")
$r = T "P002" "parent" "list_sessions" @{ student_id = "ST002"; status = "upcoming" }
Check "stale session S006 not upcoming" ($r._raw -notmatch "S006")
$r = T "ST012" "teen" "list_sessions" @{ student_id = "ST012" }
Check "duplicate S057 appears once" (([regex]::Matches($r._raw, "S057")).Count -eq 1)
$r = T "P012" "parent" "get_progress" @{ student_id = "ST012"; from = "2026-11-01"; to = "2026-12-21" }
Check "progress range returns 4 entries" ($r.data.entries.Count -eq 4)
$r = T "C01" "coach" "get_progress" @{ student_id = "ST002" }
Check "DD/MM date normalised" ($r._raw -match "2026-12-17")

# --- FAQs
$r = T "ST004" "teen" "search_faqs" @{ query = "how long is a mentor session" }
Check "FAQ: F004 first" ($r.data.results[0].faq_id -eq "F004")
$r = T "P001" "parent" "search_faqs" @{ query = "how do I reschedule a session" }
Check "FAQ: newest policy F017, not F002" (($r.data.results[0].faq_id -eq "F017") -and ($r._raw -notmatch "F002"))
$r = T "P001" "parent" "search_faqs" @{ query = "retention discount" }
Check "FAQ: internal F020 hidden from parent" ($r._raw -notmatch "F020")
$r = T "C01" "coach" "search_faqs" @{ query = "retention discount" }
Check "FAQ: internal F020 visible to coach" ($r.data.results[0].faq_id -eq "F020")
$r = T "P001" "parent" "search_faqs" @{ query = "weather in Jaipur" }
Check "FAQ: no match returns empty, not a guess" ($r.ok -and $r.data.results.Count -eq 0)

# --- actions
$r = T "P001" "parent" "reschedule_session" @{ session_id = "S005"; new_datetime = "2026-12-30T10:00:00+05:30" }
Check "reschedule other family's session = forbidden" ((Code $r) -eq "forbidden")
$r = T "P008" "parent" "reschedule_session" @{ session_id = "S007"; new_datetime = "2026-12-24T17:00:00+05:30" }
Check "session <12h away = invalid_request" ((Code $r) -eq "invalid_request")
$r = T "ST001" "teen" "reschedule_session" @{ session_id = "S001"; new_datetime = "2026-12-31T17:00:00+05:30" }
Check "winter break = invalid_request" ((Code $r) -eq "invalid_request")
$r = T "P005" "parent" "reschedule_session" @{ session_id = "S009"; new_datetime = "2026-12-28T17:00:00+05:30" }
Check "cancelled session = invalid_request" ((Code $r) -eq "invalid_request")
$r = T "P014" "parent" "reschedule_session" @{ session_id = "S005"; new_datetime = "2026-12-28T17:30:00+05:30" }
Check "valid reschedule succeeds" ($r.ok -and $r._raw -match "2026-12-28T17:30:00\+05:30")
$r = T "P014" "parent" "list_sessions" @{ student_id = "ST014"; status = "upcoming" }
Check "reschedule visible in list_sessions" ($r._raw -match "2026-12-28T17:30:00\+05:30")

$r = T "P009" "parent" "escalate_to_coach" @{ student_id = "ST009"; reason = "mentor_change"; summary = "Timings clash with football practice." }
Check "escalate routes to coach C02" ($r.ok -and $r.data.task.coach_id -eq "C02")
$r = T "P009" "parent" "escalate_to_coach" @{ student_id = "ST002"; reason = "x"; summary = "y" }
Check "escalate other family's student = forbidden" ((Code $r) -eq "forbidden")
$r = T "ST010" "teen" "log_feedback" @{ student_id = "ST010"; text = "The last workshop was too fast." }
Check "feedback logged" ($r.ok -and $r.data.feedback.student_id -eq "ST010")
$r = T "ST010" "teen" "log_feedback" @{ student_id = "ST010"; text = "" }
Check "empty feedback = invalid_request" ((Code $r) -eq "invalid_request")

# --- cleanup + summary
Call "POST" "/reset" $null | Out-Null
Write-Host ""
Write-Host "Passed: $script:pass   Failed: $script:fail" -ForegroundColor Cyan