"""
================================================================================
MCP z/OS BRIDGE v2 - MODULES/JES2/JES2.PY
================================================================================
Responsibility: JES2 job management through SDSF (list jobs, read spool output).
Tool implementations are added one by one; see jes2.yaml for the catalog.
================================================================================
"""

import logging
import re
from typing import Optional

from audit import mask_registered_secrets
from engine.contract import contract, fail, ok
from engine.rexx.loader import render_template
from engine.rexx.output import RexxOutputError, find_native_code, parse_output
from engine.rexx.runner import execute_rexx

logger = logging.getLogger("mcp_zos_audit")

LIST_JOBS_REXNAME = "JESLJ003"
MAX_CRASH_MESSAGE_CHARS = 2000
QUEUES = ("ST", "DA")
DEFAULT_QUEUE = "ST"
FILTER_PATTERN = re.compile(r"[A-Z0-9$#@*]{1,8}")
ROW_FIELDS = ("job_name", "job_id", "owner", "job_status", "job_class", "return_code", "system_name")
NO_JOBS_CODE = "JESLJI01"


def _filter(value: Optional[str], field: str) -> str:
    if value is None or not value.strip():
        return ""
    text = value.strip().upper()
    if not FILTER_PATTERN.fullmatch(text) or "**" in text:
        raise ValueError(f"{field} must be 1 to 8 characters from A-Z 0-9 $ # @ * without '**'; got {value!r}")
    return text


def _queue(value: Optional[str]) -> str:
    text = (value or DEFAULT_QUEUE).strip().upper()
    if text not in QUEUES:
        raise ValueError(f"queue must be one of {', '.join(QUEUES)}; got {value!r}")
    return text


def _limit(value: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise ValueError(f"limit must be an integer >= 1; got {value!r}")
    return value


@contract("jes2", "jes2_list_jobs")
def list_jobs(job_name: Optional[str] = None, job_id: Optional[str] = None, queue: Optional[str] = None,
              owner: Optional[str] = None, system_name: Optional[str] = None, limit: int = 100):
    filters = {
        "job_name": _filter(job_name, "job_name"),
        "job_id": _filter(job_id, "job_id"),
        "owner": _filter(owner, "owner"),
        "system_name": _filter(system_name, "system_name"),
    }
    queue_name = _queue(queue)
    if queue_name == "ST" and filters["system_name"]:
        raise ValueError("system_name is not supported in queue ST; use queue DA or omit system_name")
    max_rows = _limit(limit)

    # One extra row is requested so that truncation can be detected.
    script = render_template(
        LIST_JOBS_REXNAME,
        JOB_NAME=filters["job_name"], JOB_ID=filters["job_id"], QUEUE=queue_name,
        OWNER=filters["owner"], SYSTEM_NAME=filters["system_name"], LIMIT=str(max_rows + 1),
    )
    rc, stdout, stderr = execute_rexx(script)
    try:
        output = parse_output(stdout)
    except RexxOutputError as err:
        logger.error("jes2_list_jobs: %s", mask_registered_secrets(str(err)))
        return fail("INTERNAL_ERROR", message=str(err))

    errors = [m for m in output.messages if m.level == "error"]
    if errors:
        return fail(errors[0].code, message=errors[0].text)
    if rc != 0:
        native = find_native_code([m.text for m in output.messages] + [stderr])
        raw = "\n".join(part.strip() for part in (stdout, stderr) if part.strip())
        return fail("INTERNAL_ERROR", message=raw[:MAX_CRASH_MESSAGE_CHARS] or f"RC={rc}", zos_code=native)

    rows = []
    for values in output.rows:
        if len(values) != len(ROW_FIELDS):
            return fail("INTERNAL_ERROR", message="SDSF row has an unexpected shape")
        rows.append({field: value or None for field, value in zip(ROW_FIELDS, values)})
    matched = output.matched if output.matched is not None else len(rows)
    truncated = matched > max_rows
    jobs = rows[:max_rows]

    code, message = "OK", ""
    info = [m for m in output.messages if m.level == "info"]
    if info:
        code, message = info[0].code, info[0].text
    elif not jobs:
        code, message = NO_JOBS_CODE, "No jobs match the given filters."

    warnings = [{"code": m.code, "message": m.text} for m in output.messages if m.level == "warning"]
    data = {
        "queue": queue_name,
        "returned": len(jobs),
        "matched": matched,
        "jobs": jobs,
        "filters": {**{k: v or None for k, v in filters.items()}, "limit": max_rows},
    }
    return ok(data=data, code=code, message=message, truncated=truncated, warnings=warnings or None)
