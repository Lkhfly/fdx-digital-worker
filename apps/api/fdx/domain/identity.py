"""Candidate retrieval and independent product identity validation."""
from dataclasses import dataclass
import re
import unicodedata

TOKEN = re.compile(r"[a-z0-9]+")


def folded(rules, text):
    return "".join(c for c in unicodedata.normalize("NFKD", rules.norm(text)) if not unicodedata.combining(c)).replace("đ", "d")


def identity_code(rules, value):
    return "".join(TOKEN.findall(folded(rules, rules.code(value))))


def known_value(rules, field, value):
    simple = identity_code(rules, value)
    equivalents = {
        "brand": {"logi": "logitech"},
        "color": {"xam": "grey", "gray": "grey", "charcoal": "grey", "xamthan": "grey",
                  "xanh": "blue", "xanhduong": "blue", "do": "red"},
        "connection": {"nanousb24ghz": "usb24g", "usb24ghz": "usb24g", "usb24greceiver": "usb24g"},
    }
    return equivalents.get(field, {}).get(simple, simple)


@dataclass(frozen=True)
class Identity:
    status: str
    product_id: str | None
    reasons: tuple[str, ...]
    candidates: tuple[dict, ...]


MATERIAL = ("color", "connection", "pack_size")


def resolve(rules, observed, catalogue, confirmation=None, *, mapped_product=None) -> Identity:
    fields = ("brand", "model", "mpn", *MATERIAL)
    supplied = {key: known_value(rules, key, str(observed.get(key) or "")) for key in fields}
    label = folded(rules, observed.get("name", ""))
    tokens = set(TOKEN.findall(label))
    choices, verified, exact_conflicts = [], [], []
    mapped = None
    named_models = {identity_code(rules, p["model"]) for p in catalogue} & tokens if mapped_product else set()
    possible_aliases = [
        {"name": alias, "model": product["model"], "id": product["id"]}
        for product in catalogue for alias in product["aliases"]
    ]
    hint = rules.candidate_hint(observed.get("name", ""), observed.get("model", ""), possible_aliases)
    for product in catalogue:
        expected = {key: known_value(rules, key, str(product[key])) for key in fields}
        exact_part = bool(supplied["mpn"] and supplied["mpn"] == expected["mpn"])
        known_model = bool(supplied["model"] and supplied["model"] == expected["model"])
        aliases = [folded(rules, alias) for alias in product["aliases"]]
        exact_alias = label in aliases
        overlap = max((len(set(TOKEN.findall(alias)) & tokens) for alias in aliases), default=0)
        in_text = expected["model"] in tokens
        is_mapped = product["id"] == mapped_product
        if not (exact_part or known_model or exact_alias or in_text or overlap >= 2 or is_mapped):
            continue
        conflicts = tuple(key for key in fields if supplied[key] and supplied[key] != expected[key])
        supporting = tuple(key for key in fields if supplied[key] and supplied[key] == expected[key])
        score = ((60 if exact_part else 0) + (20 if known_model else 0) + (15 if exact_alias else 0)
                 + (6 if in_text else 0) + min(overlap, 5) + (1 if hint == product["id"] else 0)
                 + len(supporting) * 2 - len(conflicts) * 5)
        if is_mapped:
            score += 100
        candidate = dict(product_id=product["id"], name=product["name"], mpn=product["mpn"], color=product["color"],
                         connection=product["connection"], pack_size=product["pack_size"],
                         evidence_id=product["evidence_id"], matching=list(supporting), conflicts=list(conflicts),
                         rank=score)
        if is_mapped:
            if named_models and expected["model"] not in named_models and "model" not in candidate["conflicts"]:
                candidate["conflicts"].append("model")
            mapped = candidate
        choices.append(candidate)
        if candidate["conflicts"]:
            if exact_part:
                exact_conflicts.append(candidate)
            continue
        if exact_part:
            verified.append((candidate, "manufacturer_part"))
        elif (known_model or exact_alias) and supplied["brand"] == expected["brand"] and all(
            supplied[key] == expected[key] for key in MATERIAL
        ):
            verified.append((candidate, "complete_specification"))
    choices.sort(key=lambda item: (-item["rank"], item["product_id"]))
    suggestions = tuple(choices[:6])
    if exact_conflicts or (supplied["mpn"] and not any("mpn" in c["matching"] for c in choices)):
        details = ("identity_conflict", *(exact_conflicts[0]["conflicts"] if exact_conflicts else ("mpn",)))
        return Identity("conflict", None, details, suggestions)
    if mapped:
        if (mapped["conflicts"] or any(c["product_id"] != mapped_product for c, _ in verified)
                or (confirmation and confirmation["product_key"] != mapped_product)):
            return Identity("conflict", None, ("local_mapping_conflict",), suggestions)
    if len(verified) == 1:
        candidate, why = verified[0]
        return Identity("verified", candidate["product_id"], (why,), suggestions)
    if confirmation:
        candidate = next((c for c in choices if c["product_id"] == confirmation["product_key"]), None)
        if candidate and not candidate["conflicts"]:
            return Identity("confirmed", candidate["product_id"], ("analyst_confirmed_part",), suggestions)
    if mapped:
        return Identity("confirmed", mapped_product, ("approved_local_code",), suggestions)
    if choices:
        return Identity("review", None, ("identity_ambiguous" if len(choices) > 1 else "identity_incomplete",),
                        suggestions)
    return Identity("unknown", None, ("identity_unknown",), ())
