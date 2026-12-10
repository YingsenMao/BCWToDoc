from __future__ import annotations

import os
from pathlib import Path
from typing import Optional

from pydantic import BaseModel, Field, model_validator
from pydantic_settings import BaseSettings


class ReposConfig(BaseModel):
    backend: str = "./yuwell-breathcare-management"
    web: str = "./yuwell-breathcare-management-web"
    admin: str = "./yuwell-breathcare-management-admin"


class ManualConfig(BaseModel):
    source: str = "./manual/source.md"
    img: str = "./manual/img"
    build_dir: str = "./manual/manual_build"
    footer_name: str = "BreathCare WEB 使用说明书"


class ArchiveConfig(BaseModel):
    dir: str = "./archive"
    retention_years: int = 15


class LLMModelsConfig(BaseModel):
    strong: str = "qwen-max"
    weak: str = "qwen-plus"


class LLMConfig(BaseModel):
    base_url: str = "https://dashscope.aliyuncs.com/compatible-mode/v1"
    api_key_env: str = "CODE2DOC_LLM_KEY"
    models: LLMModelsConfig = Field(default_factory=LLMModelsConfig)
    max_tokens_per_run: int = 4_000_000
    timeout_s: int = 120
    retries: int = 3

    def get_api_key(self) -> str:
        key = os.environ.get(self.api_key_env)
        if not key:
            raise ValueError(f"API key not found. Set environment variable {self.api_key_env}")
        return key


class GatesConfig(BaseModel):
    prd_confirm: bool = True
    manual_release: bool = True
    max_rewrite_rounds: int = 3
    tty_prompt: str = "auto"


class FiguresConfig(BaseModel):
    lib_dir: str = "./manual/img"
    registry: str = "./figures/index.json"
    inbox: str = "./figures/inbox"
    min_dpi: int = 150
    waive_policy: str = "gate_recorded"


class LanguagesConfig(BaseModel):
    prd: str = "zh-CN"
    manual: list[str] = Field(default_factory=lambda: ["zh-CN"])


class QualityConfig(BaseModel):
    regulatory_checklist: str = "./knowledge/reg-checklist.md"
    i18n_terms: str = "./yuwell-breathcare-management-web/src/lang"


class ConcurrencyConfig(BaseModel):
    research_workers: int = 2
    chapter_workers: int = 4
    ui_judge_workers: int = 8


class ObservabilityConfig(BaseModel):
    trace: bool = True
    sessions_dir: str = "./sessions"


class Settings(BaseSettings):
    repos: ReposConfig = Field(default_factory=ReposConfig)
    prd: str = "./PRD.md"
    manual: ManualConfig = Field(default_factory=ManualConfig)
    archive: ArchiveConfig = Field(default_factory=ArchiveConfig)
    llm: LLMConfig = Field(default_factory=LLMConfig)
    gates: GatesConfig = Field(default_factory=GatesConfig)
    figures: FiguresConfig = Field(default_factory=FiguresConfig)
    languages: LanguagesConfig = Field(default_factory=LanguagesConfig)
    quality: QualityConfig = Field(default_factory=QualityConfig)
    concurrency: ConcurrencyConfig = Field(default_factory=ConcurrencyConfig)
    observability: ObservabilityConfig = Field(default_factory=ObservabilityConfig)

    @model_validator(mode="after")
    def validate_paths(self) -> "Settings":
        for path_str in [
            self.prd,
            self.manual.source,
            self.manual.img,
            self.archive.dir,
            self.figures.lib_dir,
            self.figures.registry,
            self.figures.inbox,
            self.observability.sessions_dir,
        ]:
            if not path_str:
                raise ValueError("Empty path found in config")
        return self

    @classmethod
    def load(cls, config_path: Optional[Path] = None) -> "Settings":
        if config_path is None:
            config_path = Path("config.yaml")
        if not config_path.exists():
            raise FileNotFoundError(f"Config file not found: {config_path}")
        import yaml

        with open(config_path) as f:
            data = yaml.safe_load(f)
        return cls(**data)
