"""
================================================================================
MCP z/OS BRIDGE v2 - CONFIG.PY
================================================================================
Responsibility: Centralized, typed and validated operational parameters
using Pydantic Settings.

Single source: the .env file at the repository root, organized in sections.
System environment variables take precedence over .env values.
================================================================================
"""

from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent


class Settings(BaseSettings):
    """Typed bridge parameters. Startup fails if a required value is missing."""

    # [Z/OS CONNECTION]
    target_ip: str = Field(..., alias="TARGET_IP", description="IP or DNS name of z/OS (USS)")
    ssh_port: int = Field(default=22, alias="SSH_PORT", ge=1, le=65535)
    ssh_user: str = Field(..., alias="SSH_USER", description="RACF service user with OMVS segment")
    ssh_key_path: str = Field(..., alias="SSH_KEY_PATH", description="SSH private key (OpenSSH or PuTTY PPK)")
    ssh_timeout: int = Field(default=60, alias="SSH_TIMEOUT", ge=1)
    ssh_banner_timeout: int = Field(default=60, alias="SSH_BANNER_TIMEOUT", ge=1)
    ssh_keepalive_interval: int = Field(default=30, alias="SSH_KEEPALIVE_INTERVAL", ge=1)
    ssh_max_retries: int = Field(default=10, alias="SSH_MAX_RETRIES", ge=1)
    ssh_retry_delay: int = Field(default=3, alias="SSH_RETRY_DELAY", ge=0)

    # [MCP SERVER]
    mcp_modules: str = Field(
        default="",
        alias="MCP_MODULES",
        description="Modules to register, comma-separated (e.g. jes,ds)"
    )
    mcp_max_risk: Literal["green", "amber", "red"] = Field(
        default="green",
        alias="MCP_MAX_RISK",
        description="Risk ceiling for registered tools"
    )
    mcp_dev_tools: bool = Field(
        default=False,
        alias="MCP_DEV_TOOLS",
        description="Registers diagnostic tools outside the contract"
    )

    # [AUDIT AND LOG]
    audit_log_path: str = Field(
        default="mcp_zos_audit.log",
        alias="AUDIT_LOG_PATH",
        description="Audit file; relative paths are stored under logs/"
    )
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = Field(default="INFO", alias="LOG_LEVEL")

    # [CONTRACT]
    mcp_max_chars: int = Field(
        default=100000,
        alias="MCP_MAX_CHARS",
        ge=1,
        description="Maximum characters of envelope data returned inline; larger data is staged to a file"
    )
    mcp_staging_dir: str = Field(
        default="tmp",
        alias="MCP_STAGING_DIR",
        description="Directory for staged envelope data; relative paths are resolved from the repository root"
    )

    # [ZERO FOOTPRINT]
    uss_tmp_dir: str = Field(
        alias="USS_TMP_DIR",
        description="USS directory on z/OS where ephemeral REXX scripts are created; deleted after each execution"
    )

    model_config = SettingsConfigDict(
        env_file=BASE_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def modules(self) -> list[str]:
        """Active module list parsed from MCP_MODULES."""
        return [m.strip() for m in self.mcp_modules.split(",") if m.strip()]

    @property
    def resolved_key_path(self) -> Path:
        """Absolute SSH key path; relative paths resolve from the repository root."""
        path = Path(self.ssh_key_path)
        if not path.is_absolute():
            return (BASE_DIR / path).resolve()
        return path.resolve()

    @property
    def resolved_audit_log_path(self) -> Path:
        """Absolute audit log path; relative paths go under logs/."""
        path = Path(self.audit_log_path)
        if not path.is_absolute():
            return BASE_DIR / "logs" / path
        return path


# Global singleton instance
settings = Settings()
