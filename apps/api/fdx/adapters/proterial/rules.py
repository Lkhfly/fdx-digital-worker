"""Adapter for the original calculation and matching functions."""
from datetime import date
from decimal import Decimal
from typing import Sequence

from dw_fso_dw2_ccdc.domain.bravo import PurchaseRecord
from dw_fso_dw2_ccdc.domain.lines import RequestLine
from dw_fso_dw2_ccdc.domain.quotes import Quotation, QuoteLine, current
from dw_fso_dw2_ccdc.domain.rules import price_history
from dw_fso_dw2_ccdc.domain.rules.comparison import ComparisonRules, build_table
from dw_fso_dw2_ccdc.domain.rules.line_match import LineIdentity, code, match_lines, norm
from dw_platform.domain.notation import is_ambiguous_number, notation_of, read_number

__all__ = ["DatHistory", "DatBids", "verified_matches", "code", "norm", "is_ambiguous_number",
           "notation_of", "read_number"]


class DatHistory:
    window_start = staticmethod(price_history.window_start)

    @staticmethod
    def compare(net: Decimal, currency: str, records: list[dict], threshold: Decimal):
        purchases = [
            PurchaseRecord(
                r["ref"], date.fromisoformat(r["as_of"]), r["supplier"], r["currency"],
                Decimal(r["qty"]), r["unit"], Decimal(r["net_vnd"]),
            )
            for r in records
        ]
        return price_history.compare(net, currency, purchases, higher_over_pct=threshold)


def verified_matches(wanted: Sequence[LineIdentity], offered: Sequence[LineIdentity]) -> list[int | None]:
    candidates = match_lines(wanted, offered)
    wanted_models = [code(line.model) for line in wanted]
    models = [code(line.model) for line in offered]
    return [
        i if i is not None and key and key == models[i]
        and models.count(key) == 1 and wanted_models.count(key) == 1 else None
        for key, i in zip(wanted_models, candidates, strict=True)
    ]


class DatBids:
    @staticmethod
    def build(request: list[dict], bids: list[dict], *, as_of: date) -> dict:
        lines = [
            RequestLine(i, name=r["name"], model=r["sku"], quantity=Decimal(r["qty"]), unit=r["unit"])
            for i, r in enumerate(request, 1)
        ]
        quotes = []
        for b in bids:
            offered = [
                QuoteLine(line_no=i, name=r["name"], model=r["sku"], quantity=Decimal(r["qty"]),
                          unit=r["unit"], unit_price=Decimal(r["net_vnd"]))
                for i, r in enumerate(b["lines"], 1)
            ]
            matches = verified_matches(lines, offered)
            if None in matches or len(offered) != len(lines):
                raise ValueError("A Dat comparison requires independently matched full basket coverage")
            by_request = tuple(
                QuoteLine(line_no=i, name=offered[j].name, model=offered[j].model,
                          quantity=offered[j].quantity, unit=offered[j].unit, unit_price=offered[j].unit_price)
                for i, j in enumerate(matches, 1)
            )
            quotes.append(Quotation(
                b["id"], "fdx-demo", b["supplier"], b["supplier"],
                date.fromisoformat(b["as_of"]), date.fromisoformat(b["valid_to"]), b["currency"],
                terms={"delivery": b.get("delivery", ""), "payment": b.get("payment", "")},
                lines=by_request, superseded_by=b.get("superseded_by"),
            ))
        return build_table(lines, current(quotes), need_by=None, as_of=as_of, rules=ComparisonRules()).to_dict()


class DatProcurementRules:
    code = staticmethod(code)
    norm = staticmethod(norm)
    notation = staticmethod(notation_of)
    ambiguous = staticmethod(is_ambiguous_number)
    history = staticmethod(DatHistory.compare)
    window_start = staticmethod(DatHistory.window_start)
    compare_bids = staticmethod(DatBids.build)

    @staticmethod
    def number(text, notation=None):
        return read_number(text, notation) if notation is not None else read_number(text)

    @staticmethod
    def candidate_hint(name, model, candidates):
        if not candidates:
            return None
        requested = RequestLine(1, name=name, model=model)
        offered = [QuoteLine(name=c["name"], model=c["model"]) for c in candidates]
        index = match_lines([requested], offered)[0]
        if index is None:
            return None
        line = offered[index]
        if (norm(name) and norm(name) == norm(line.name)) or (code(model) and code(model) == code(line.model)):
            return candidates[index]["id"]
        return None
