"""Execute the original Proterial pricing, matching and RFQ functions."""
from datetime import date
from decimal import Decimal
import sys

from fdx.adapters.proterial import provenance, rules


def main() -> None:
    day = date(2026, 12, 1)
    po = dict(ref="P1", as_of="2026-11-08", supplier="S1", currency="VND", qty=50,
              unit="EA", net_vnd="21500000")
    history = rules.DatHistory.compare(Decimal("21600000"), "VND", [po], Decimal("5"))
    assert history.change_pct == Decimal("0.5") and history.verdict.value == "not_higher"
    for quote in ("105.04", "105.00"):
        boundary = rules.DatHistory.compare(
            Decimal(quote), "VND", [dict(po, net_vnd="100")], Decimal("5")
        )
        assert boundary.change_pct == Decimal("5.0") and boundary.verdict.value == "not_higher"
    assert rules.DatHistory.window_start(day, 2) == date(2024, 12, 1)
    line = dict(sku="LAP-A", name="Laptop A", qty=50, unit="EA")
    bids = [dict(id=key, supplier=key, as_of="2026-12-01", valid_to="2026-12-31", currency="VND",
                 lines=[dict(line, net_vnd=price)]) for key, price in (("A", "21600000"), ("B", "19900000"))]
    assert rules.DatBids.build([line], bids, as_of=day)["lowest_quote_id"] == "B"
    assert rules.DatBids.build([line], [bids[0], dict(bids[1], lines=bids[0]["lines"])],
                               as_of=day)["lowest_quote_id"] is None
    a, b, c = (rules.RequestLine(1, name=k, model=k) for k in ("A", "B", "C"))
    assert rules.verified_matches([a, b], [b, a]) == [1, 0]
    assert rules.verified_matches([a], [c]) == [None]
    assert rules.read_number("21.600.000") == Decimal(21600000)
    assert rules.read_number("1.250,50", rules.notation_of("1.250,50")) == Decimal("1250.50")
    assert rules.is_ambiguous_number("1.250") and rules.read_number("1.250") is None
    files = provenance.imported_files()
    if "--initial" not in sys.argv:
        provenance.check()
    print(f"PASS original history {history.change_pct}%, exact boundary, RFQ B and tie, row identity, notation")
    print(f"PASS import provenance ({len(files)} source files)")


if __name__ == "__main__":
    main()
