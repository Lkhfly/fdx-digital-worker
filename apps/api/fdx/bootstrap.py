from dataclasses import dataclass

from fdx.adapters.harness.docker_runner import approved
from fdx.adapters.proterial import provenance
from fdx.adapters.proterial.rules import DatProcurementRules
from fdx.adapters.sqlite.store import Store
from fdx.application.investigate import Investigator
from fdx.application.fpt_identity import FptInvestigator
from fdx.application.learning import Learning
from fdx.application.tool_gateway import ToolGateway
from fdx.settings import Settings


@dataclass(frozen=True)
class Services:
    settings: Settings
    store: Store
    rules: DatProcurementRules
    gateway: ToolGateway
    investigator: Investigator
    learning: Learning
    fpt_investigator: FptInvestigator
    commit: str | None


def compose(settings=None, *, verify=True):
    settings = settings or Settings()
    commit = provenance.check() if verify else None
    store = Store(settings.data)
    rules = DatProcurementRules()
    gateway = ToolGateway(store, rules)
    investigator = Investigator(store, gateway, lambda: approved(settings), settings.model)
    learning = Learning(store, rules, gateway, lambda: approved(settings), settings)
    fpt_investigator = FptInvestigator(store, rules, gateway, lambda: approved(settings), settings.model)
    return Services(settings, store, rules, gateway, investigator, learning, fpt_investigator, commit)
