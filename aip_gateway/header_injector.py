"""Strip spoofed and inject verified AIP headers."""
from __future__ import annotations

STRIPPED_HEADER_NAMES = {"x-aip-verified", "x-aip-issuer", "x-aip-subject", "x-aip-scope", "x-aip-depth", "x-aip-budget-usd", "x-aip-request-id"}


def strip_aip_headers(headers: dict[str, str]) -> dict[str, str]:
    return {k: v for k, v in headers.items() if k.lower() not in STRIPPED_HEADER_NAMES}


def inject_aip_headers(headers: dict[str, str], issuer: str, subject: str, scope: list[str], depth: int, budget_usd: float | None, request_id: str) -> dict[str, str]:
    result = dict(headers)
    result["X-AIP-Verified"] = "true"
    result["X-AIP-Issuer"] = issuer
    result["X-AIP-Subject"] = subject
    result["X-AIP-Scope"] = ",".join(scope)
    result["X-AIP-Depth"] = str(depth)
    if budget_usd is not None:
        result["X-AIP-Budget-USD"] = f"{budget_usd:.2f}"
    result["X-AIP-Request-ID"] = request_id
    return result
