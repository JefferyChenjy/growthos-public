import os
import tomllib
from pathlib import Path
from typing import Literal
import httpx
from pydantic import Field, field_validator, model_validator
from .report.model import Model, Text


class AI(Model):
    provider: Text | None = None
    model: Text | None = None
    base_url: str | None = None
    api_key_env: str | None = Field(None, pattern=r"^[A-Za-z_][A-Za-z_0-9]*$")

    @model_validator(mode="after")
    def endpoint(self):
        if self.provider == "ollama" and not self.base_url:
            self.base_url = "http://localhost:11434/v1"
        if self.base_url:
            url = httpx.URL(self.base_url)
            if (
                not url.host
                or url.userinfo
                or url.query
                or url.fragment
                or (
                    url.scheme != "https"
                    and not (
                        url.scheme == "http"
                        and url.host in ("127.0.0.1", "localhost", "::1")
                    )
                )
            ):
                raise ValueError("invalid AI endpoint")
        return self


class Options(Model):
    proxy: str | None = None

    @field_validator("proxy")
    @classmethod
    def validate_proxy(cls, value: str | None) -> str | None:
        if value is not None:
            u = httpx.URL(value)
            if (
                u.scheme not in ("http", "https")
                or not u.host
                or u.userinfo
                or u.raw_path != b"/"
                or u.fragment
                or " " in u.host
            ):
                raise ValueError("Use an HTTP(S) proxy origin without credentials")
        return value

    max_pages: int = Field(50, ge=1, le=500)
    max_depth: int = Field(3, ge=0, le=10)
    timeout: int = Field(120, gt=0)
    respect_robots: bool = True
    user_agent: str = Field(
        "GrowthOS/0.2 (+https://github.com/JefferyChenjy/growthos-public)",
        pattern=r"^[A-Za-z][ -~]+$",
    )


class DataRules(Model):
    min_impressions: int = Field(100, gt=0)
    min_sessions: int = Field(100, gt=0)
    max_events_per_session: float = Field(0.01, ge=0, allow_inf_nan=False)
    min_position: float = Field(5, ge=1, allow_inf_nan=False)
    max_position: float = Field(15, ge=1, allow_inf_nan=False)
    ctr_bounds: list[float] = [1, 3, 5, 10]
    expected_ctr: list[float] = [0.25, 0.12, 0.06, 0.03, 0.01]

    @model_validator(mode="after")
    def check_ranges(self):
        if self.min_position > self.max_position:
            raise ValueError("Reversed position range")
        if (
            len(self.expected_ctr) != len(self.ctr_bounds) + 1
            or any(not 0 <= rate <= 1 for rate in self.expected_ctr)
            or any(not 1 <= bound < float("inf") for bound in self.ctr_bounds)
            or self.ctr_bounds != sorted(set(self.ctr_bounds))
        ):
            raise ValueError("Use increasing position bounds and one CTR per band")
        return self


class Config(Model):
    data_rules: DataRules = DataRules()
    ai: AI = AI()
    crawl: Options = Options()
    business: dict[
        Literal["business_type", "offering", "target_audience", "geography"], Text
    ] = {}
    data_dir: Path = (
        Path(os.getenv("XDG_DATA_HOME", Path.home() / ".local/share")) / "growthos"
    )


def load() -> Config:
    path = Path("growthos.toml")
    if not path.exists():
        path = Path.home() / ".config/growthos/config.toml"
    return Config.model_validate(
        tomllib.loads(path.read_text()) if path.exists() else {}
    )
