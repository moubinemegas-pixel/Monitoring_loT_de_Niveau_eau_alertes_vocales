import logging
import math

import httpx2 as httpx


log = logging.getLogger(f"app.{__name__}")


async def fetch_level(url: str) -> int:
    """Fetch and validate a level from an ESP32 HTTP endpoint."""
    async with httpx.AsyncClient(timeout=4) as client:
        response = await client.get(url)
        response.raise_for_status()

    try:
        payload = response.json()
    except ValueError:
        payload = response.text

    if isinstance(payload, dict):
        if "niv" not in payload:
            raise ValueError("La réponse JSON doit contenir la clé 'niv'.")
        payload = payload["niv"]

    if isinstance(payload, str):
        payload = payload.strip()
        if "=" in payload:
            payload = payload.split("=", 1)[1].strip()

    try:
        value = float(payload)
    except (TypeError, ValueError) as exc:
        raise ValueError("Le niveau reçu n'est pas un nombre.") from exc

    if not math.isfinite(value):
        raise ValueError("Le niveau reçu doit être un nombre fini.")

    level = max(0, min(100, round(value)))
    log.debug("Niveau reçu de l'ESP32 : %d", level)
    return level
