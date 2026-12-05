"""Runs a rendered REXX script on z/OS: uploads it to a temporary USS file, runs it and deletes it."""

import secrets
import shlex

from config import settings
from daemon import daemon


def execute_rexx(script: str, args: tuple[str, ...] = ()) -> tuple[int, str, str]:
    token = secrets.token_hex(4)
    work_dir = shlex.quote(settings.uss_tmp_dir.rstrip("/"))
    remote = shlex.quote(f"{settings.uss_tmp_dir.rstrip('/')}/_mcp_rexx_{token}.rexx")
    arg_text = " ".join(shlex.quote(arg) for arg in args)
    command = (
        f"mkdir -p -m 700 {work_dir} && "
        f"cat << '__EOF_{token}__' > {remote}\n{script}__EOF_{token}__\n"
        f"chmod 700 {remote} && {remote} {arg_text}; RC_EXEC=$?; rm -f {remote}; exit $RC_EXEC"
    )
    return daemon.execute(command)
