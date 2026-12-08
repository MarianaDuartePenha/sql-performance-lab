"""Mascaramento de PII usado nos relatórios (LGPD by design)."""

from __future__ import annotations


def mask_email(email: str) -> str:
    """Mantém a primeira letra do local e o domínio: ``a***@loja01.example``."""
    local, separator, domain = email.partition("@")
    if not separator or not local:
        return "***"
    return f"{local[0]}***@{domain}"


def mask_name(name: str) -> str:
    """Mantém apenas a inicial: ``Cliente 1`` -> ``C***``."""
    cleaned = name.strip()
    if not cleaned:
        return "***"
    return f"{cleaned[0].upper()}***"
