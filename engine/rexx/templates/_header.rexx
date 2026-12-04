/* REXX ***************************************************************/
/* NAME   : {{REXNAME}}                                               */
/**********************************************************************/
  address TSO
  "PROFILE MSGID"
  mRc = 0
  rexname = "{{REXNAME}}"
  pref    = substr(rexname,1,5)
  mcpMsg.0 = 0
  signal on syntax name onSyn
  signal on novalue name onNov
