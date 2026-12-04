onSyn:
  txt = "SYNTAX line "sigl": "condition('C')" "condition('D')
  call addMcpMsg pref || "E90", txt
  call finish

onNov:
  call addMcpMsg pref || "E91", "NOVALUE line "sigl": "condition('D')
  call finish

addMcpMsg: procedure expose mcpMsg.
parse arg vCode, vTxt
  x = mcpMsg.0 + 1
  mcpMsg.0 = x
  mcpMsg.x.code = vCode
  mcpMsg.x.txt = vTxt
return

finish:
  signal off syntax
  signal off novalue
  do v = 1 to mcpMsg.0
    say "{{DIAG_KEYWORD}}|" || mcpMsg.v.code || "|" || c2x(mcpMsg.v.txt)
  end
  exit 0
