"""External configuration loader reading config/appsettings.json (0 hard-coded paths)."""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class AppSettings:
    root_dir: Path
    app_name: str
    version: str
    as_of_date: str
    billing_period: str
    db_path: Path
    schema_path: Path
    seed_path: Path
    host: str
    port: int
    frontend_dir: Path
    pbkdf2_iterations: int
    demo_password_hint: str = "demo123"
    approval_threshold_vnd: int = 500_000_000
    deposit_months: int = 3
    late_penalty_daily_rate: float = 0.0005
    utility_rate_strategy: str = "tiered"

    @classmethod
    def load(cls, config_path: str | Path | None = None) -> AppSettings:
        root = Path(__file__).resolve().parents[3]
        cfg_file = Path(config_path) if config_path else root / "config" / "appsettings.json"
        if not cfg_file.is_absolute():
            cfg_file = root / cfg_file
        raw = json.loads(cfg_file.read_text(encoding="utf-8"))
        app = raw["app"]
        db = raw["database"]
        srv = raw["server"]
        sec = raw["security"]
        biz = raw.get("business", {})
        return cls(
            root_dir=root,
            app_name=app["name"],
            version=app["version"],
            as_of_date=app["as_of_date"],
            billing_period=app["billing_period"],
            db_path=(root / db["path"]),
            schema_path=(root / db["schema_path"]),
            seed_path=(root / db["seed_path"]),
            host=srv["host"],
            port=int(srv["port"]),
            frontend_dir=(root / srv["frontend_dir"]),
            pbkdf2_iterations=int(sec["pbkdf2_iterations"]),
            demo_password_hint=str(sec.get("demo_password_hint", "demo123")),
            approval_threshold_vnd=int(biz.get("approval_threshold_vnd", 500_000_000)),
            deposit_months=int(biz.get("deposit_months", 3)),
            late_penalty_daily_rate=float(biz.get("late_penalty_daily_rate", 0.0005)),
            utility_rate_strategy=str(biz.get("utility_rate_strategy", "tiered")),
        )
