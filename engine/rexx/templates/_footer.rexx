onSyn:
  synTxt = "SYNTAX line "sigl": "condition('C')" "condition('D')
  call addMcpErr pref || "E90", synTxt
  call finish

onNov:
  call addMcpErr pref || "E91", "NOVALUE line "sigl": "condition('D')
  call finish

addMcpErr: procedure expose mcpMsg.
parse arg vCode, vTxt
  call storeMsg vCode, vTxt
return

addMcpWarn: procedure expose mcpMsg.
parse arg vCode, vTxt
  call storeMsg vCode, vTxt
return

addMcpInfo: procedure expose mcpMsg.
parse arg vCode, vTxt
  call storeMsg vCode, vTxt
return

storeMsg: procedure expose mcpMsg.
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
    say "{{MSG_KEYWORD}}|" || mcpMsg.v.code || "|" || c2x(mcpMsg.v.txt)
  end
  exit 0
