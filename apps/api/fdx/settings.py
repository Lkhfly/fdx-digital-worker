from dataclasses import dataclass, field, replace
from decimal import Decimal, InvalidOperation
import os
from pathlib import Path
import re
from typing import Literal
from urllib.parse import urlsplit

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[3]
load_dotenv(ROOT / ".env")
IdentityProvider = Literal["deepseek", "qwen"]
IDENTITY_PROVIDER_LABELS: dict[IdentityProvider, str] = {"deepseek": "DeepSeek", "qwen": "Qwen"}
QWEN_HOST = "dashscope-intl.aliyuncs.com"


def bounded_int(key: str, default: int, cap: int) -> int:
    try:
        number = int(os.environ.get(key, default))
        return number if 0 < number <= cap else 0
    except ValueError:
        return 0


def money_env(key: str) -> Decimal:
    try:
        number = Decimal(os.environ.get(key) or "0")
        return number if number.is_finite() and number > 0 else Decimal(0)
    except InvalidOperation:
        return Decimal(0)


@dataclass(frozen=True)
class Settings:
    data: Path = field(default_factory=lambda: Path(os.getenv("FDX_DATA_DIR") or ROOT / ".fdx").resolve())
    web_port: int = field(default_factory=lambda: bounded_int("FDX_WEB_PORT", 3210, 65535))
    api_port: int = field(default_factory=lambda: bounded_int("FDX_API_PORT", 8210, 65535))
    internal_port: int = field(default_factory=lambda: bounded_int("FDX_INTERNAL_PORT", 8211, 65535))
    public_origin: str = field(default_factory=lambda: os.getenv("FDX_PUBLIC_ORIGIN", ""))
    synthetic: bool = field(default_factory=lambda: os.environ.get("FDX_SYNTHETIC", "1") == "1")
    dsh_enabled: bool = field(default_factory=lambda: os.environ.get("FDX_DSH_ENABLED") == "1")
    live_opt_in: bool = field(default_factory=lambda: os.environ.get("FDX_DSH_LIVE_OPT_IN") == "1")
    provider: str = field(default_factory=lambda: os.environ.get("FDX_PROVIDER", "deepseek"))
    model: str = field(default_factory=lambda: os.environ.get("FDX_MODEL", ""))
    provider_host: str = field(default_factory=lambda: os.environ.get("FDX_APPROVED_PROVIDER_HOST", ""))
    provider_url: str = field(default_factory=lambda: os.environ.get("DEEPSEEK_BASE_URL", ""), repr=False)
    provider_key: str = field(default_factory=lambda: os.environ.get("DEEPSEEK_API_KEY", ""), repr=False)
    request_limit: int = field(default_factory=lambda: bounded_int("FDX_DSH_MAX_REQUESTS", 6, 6))
    spend_limit: Decimal = field(default_factory=lambda: money_env("FDX_DSH_MAX_SPEND_USD"))
    input_price: Decimal = field(default_factory=lambda: money_env("FDX_DSH_INPUT_USD_PER_MILLION"))
    output_price: Decimal = field(default_factory=lambda: money_env("FDX_DSH_OUTPUT_USD_PER_MILLION"))
    qwen_enabled: bool = field(default_factory=lambda: os.getenv("FDX_QWEN_ENABLED") == "1")
    qwen_model: str = field(default_factory=lambda: os.getenv("FDX_QWEN_MODEL", "qwen4-35b-a3b"))
    qwen_url: str = field(default_factory=lambda: os.getenv("QWEN_BASE_URL", f"https://{QWEN_HOST}/apps/anthropic"), repr=False)
    qwen_key: str = field(default_factory=lambda: os.getenv("QWEN_API_KEY", ""), repr=False)
    qwen_spend_limit: Decimal = field(default_factory=lambda: money_env("FDX_QWEN_MAX_SPEND_USD"))
    qwen_input_price: Decimal = field(default_factory=lambda: money_env("FDX_QWEN_INPUT_USD_PER_MILLION"))
    qwen_output_price: Decimal = field(default_factory=lambda: money_env("FDX_QWEN_OUTPUT_USD_PER_MILLION"))

    def __post_init__(self):
        if self.public_origin:
            try:
                url = urlsplit(self.public_origin)
                host = url.hostname or ""
                port = f":{url.port}" if url.port and url.port != 443 else ""
                valid = (re.fullmatch(r"[a-z0-9](?:[a-z0-9.-]*[a-z0-9])?", host)
                         and self.public_origin == f"https://{host}{port}")
            except ValueError:
                valid = False
            if not valid:
                raise ValueError("FDX_PUBLIC_ORIGIN must be an exact HTTPS origin without a trailing slash")

    @property
    def origins(self) -> set[str]:
        local = {f"http://{host}:{self.web_port}" for host in ("127.0.0.1", "localhost")}
        return local | {self.public_origin} if self.public_origin else local

    def for_identity(self, provider: IdentityProvider) -> "Settings":
        if provider == "deepseek":
            return self
        return replace(self, provider="qwen", model=self.qwen_model, provider_url=self.qwen_url,
                       provider_key=self.qwen_key, spend_limit=self.qwen_spend_limit,
                       input_price=self.qwen_input_price, output_price=self.qwen_output_price)

    def live_blockers(self) -> list[str]:
        try:
            target = urlsplit(self.provider_url)
            approved = (target.scheme == "https" and target.hostname == self.provider_host
                        and bool(self.provider_host) and not target.username and not target.password
                        and not target.query and not target.fragment)
        except ValueError:
            approved = False
        if self.provider == "qwen":
            approved = bool(re.fullmatch(
                r"https://(?:dashscope-intl\.aliyuncs\.com|[a-z0-9-]+\.ap-southeast-1\.maas\.aliyuncs\.com)/apps/anthropic/?",
                self.provider_url,
            ))
            provider_checks = [
                (self.qwen_enabled, "FDX_QWEN_ENABLED=1"),
                (bool(re.fullmatch(r"qwen[0-9a-z.-]*", self.model)), "FDX_QWEN_MODEL"),
                (approved, "QWEN_BASE_URL (Alibaba Model Studio Singapore Messages)"),
                (bool(self.provider_key), "QWEN_API_KEY"),
            ]
        else:
            provider_checks = [
                (self.provider == "deepseek" and bool(self.model), "FDX_PROVIDER=deepseek và FDX_MODEL"),
                (approved, "DEEPSEEK_BASE_URL và FDX_APPROVED_PROVIDER_HOST"),
                (bool(self.provider_key), "DEEPSEEK_API_KEY"),
            ]
        checks = [
            (self.synthetic, "FDX_SYNTHETIC=1"),
            (self.dsh_enabled, "FDX_DSH_ENABLED=1"),
            (self.live_opt_in, "FDX_DSH_LIVE_OPT_IN=1"),
            *provider_checks,
            (bool(self.request_limit and self.spend_limit and self.input_price and self.output_price),
             "giới hạn lượt gọi, ngân sách và đơn giá token"),
        ]
        return [label for ok, label in checks if not ok]
