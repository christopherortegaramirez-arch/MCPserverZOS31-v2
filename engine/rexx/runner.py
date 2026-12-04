"""Runs a rendered REXX script on z/OS: uploads it to a temporary USS file, runs it and deletes it."""

import secrets
import shlex

from daemon import daemon


def execute_rexx(script: str, args: tuple[str, ...] = ()) -> tuple[int, str, str]:
    token = secrets.token_hex(4)
    remote = f"/tmp/_mcp_rexx_{token}.rexx"
    arg_text = " ".join(shlex.quote(arg) for arg in args)
    command = (
        f"cat << '__EOF_{token}__' > '{remote}'\n{script}__EOF_{token}__\n"
        f"chmod 700 '{remote}' && '{remote}' {arg_text}; RC_EXEC=$?; rm -f '{remote}'; exit $RC_EXEC"
    )
    return daemon.execute(command)
