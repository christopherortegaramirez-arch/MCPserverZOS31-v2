  target_job_name = "{{JOB_NAME}}"
  target_job_id   = "{{JOB_ID}}"
  target_queue    = "{{QUEUE}}"
  target_owner    = "{{OWNER}}"
  target_system   = "{{SYSTEM_NAME}}"
  max_rows        = {{LIMIT}}
  numeric digits 10

  if target_queue <> "ST" & target_queue <> "DA" then do
    call addMcpErr pref || "E03", "Unsupported SDSF queue: "target_queue
    call finish
  end

  rc_isf = isfcalls("ON")
  if rc_isf <> 0 then do
    call addMcpErr pref || "E01", "ISFCALLS ON failed, RC "rc_isf
    call finish
  end

  isfprefix = target_job_name
  if isfprefix = "" then isfprefix = "*"
  isfowner = target_owner
  isfsysname = target_system
  isffilter = ""
  if target_job_id <> "" then
    if pos("*", target_job_id) = 0 then ,
      isffilter = "JOBID EQ " || target_job_id

  address SDSF
  "ISFEXEC "target_queue
  rc_exec = rc
  if rc_exec <> 0 then do
    msg = ""
    if symbol("ISFMSG.0") = "VAR" then do
      do m = 1 to isfmsg.0
        msg = msg || " " || isfmsg.m
      end
    end
    if msg = "" then msg = "ISFEXEC_QUEUE_FAILED"
    rc_off = isfcalls("OFF")
    call addMcpErr pref || "E02", "ISFEXEC RC "rc_exec": "strip(msg)
    call finish
  end

  row_count = 0
  if symbol("JNAME.0") = "VAR" then row_count = jname.0

  emitted = 0
  matched = 0
  sysname_skipped = 0
  do i = 1 to row_count
    row_jname = stem_value("JNAME."i)
    row_jobid = stem_value("JOBID."i)

    if target_job_name <> "" then
      if match_pattern(row_jname, target_job_name) = 0 then iterate
    if target_job_id <> "" then
      if match_pattern(row_jobid, target_job_id) = 0 then iterate
/* MOD - P700 - INI */
    if target_owner <> "" then
      if match_pattern(stem_value("OWNERID."i), target_owner) = 0 then iterate
    if target_system <> "" then do
      row_sysname = stem_value("SYSNAME."i)
      if row_sysname = "" then do
        sysname_skipped = 1
        iterate
      end
      if match_pattern(row_sysname, target_system) = 0 then iterate
    end
/* MOD - P700 - END */

    matched = matched + 1
    if emitted >= max_rows then iterate

    if target_queue = "ST" then do
      row_status  = stem_value("PHASENAME."i)
      row_retcode = stem_value("RETCODE."i)
    end
    else do
      /* DA: active address spaces have no PHASENAME or RETCODE */
      row_status  = "ACTIVE"
      row_retcode = ""
    end

    say "MCP_ROW|" || c2x(row_jname) || "|" || ,
        c2x(row_jobid) || "|" || ,
        c2x(stem_value("OWNERID."i)) || "|" || ,
        c2x(row_status) || "|" || ,
        c2x(stem_value("JCLASS."i)) || "|" || ,
        c2x(row_retcode) || "|" || ,
        c2x(stem_value("SYSNAME."i))
    emitted = emitted + 1
  end

  say "MCP_CNT|"matched

  if sysname_skipped then ,
    call addMcpWarn pref || "W01", "Rows without SYSNAME were excluded by the system_name filter"

  rc_off = isfcalls("OFF")
  call finish

stem_value:
parse arg stem_name
if symbol(stem_name) = "VAR" then return value(stem_name)
return ""

match_pattern:
parse arg value, pattern
if pos("*", pattern) = 0 then return value = pattern

if left(pattern, 1) <> "*" then do
  first_wildcard = pos("*", pattern)
  initial = left(pattern, first_wildcard - 1)
  if left(value, length(initial)) <> initial then return 0
  value = substr(value, length(initial) + 1)
  pattern = substr(pattern, first_wildcard)
end

do while pattern <> ""
  if left(pattern, 1) = "*" then pattern = substr(pattern, 2)
  if pattern = "" then return 1

  next_wildcard = pos("*", pattern)
  if next_wildcard = 0 then do
    if right(value, length(pattern)) = pattern then return 1
    return 0
  end

  segment = left(pattern, next_wildcard - 1)
  segment_position = pos(segment, value)
  if segment_position = 0 then return 0
  value = substr(value, segment_position + length(segment))
  pattern = substr(pattern, next_wildcard)
end
return 1
