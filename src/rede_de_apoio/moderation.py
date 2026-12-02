from __future__ import annotations

import asyncio
import json
import os
import re
import time
import unicodedata
import urllib.error
import urllib.request
from dataclasses import dataclass



@dataclass(slots=True)
class ModerationResult:
    blocked: bool = False
    risk: bool = False
    reason: str = ""
    source: str = "regras_locais"


def _normalize(text: str) -> str:
    normalized = unicodedata.normalize("NFKD", text.casefold())
    return "".join(char for char in normalized if not unicodedata.combining(char))


# Filtro simples de apoio. Ele não substitui moderação humana nem avaliação profissional.
_ABUSE_PATTERNS = [
    re.compile(r"\b(idiota|imbecil|babaca|otario|burro|inutil)\b", re.I),
    re.compile(r"\b(vai se ferrar|cala a boca|te odeio)\b", re.I),
]

_OLLAMA_CHECK_CACHE: dict[str, tuple[float, bool]] = {}
_OLLAMA_CHECK_INTERVAL = 12.0


def _check_ollama_model(base_url: str, model: str) -> bool:
    now = time.monotonic()
    cached = _OLLAMA_CHECK_CACHE.get(base_url)
    if cached and now - cached[0] < _OLLAMA_CHECK_INTERVAL:
        return cached[1]

    available = False
    try:
        request = urllib.request.Request(f"{base_url}/api/tags", method="GET")
        with urllib.request.urlopen(request, timeout=0.5) as response:
            tags = json.loads(response.read().decode("utf-8"))
        names = {item.get("name", "") for item in tags.get("models", []) if isinstance(item, dict)}
        available = model in names
    except (urllib.error.URLError, TimeoutError, ValueError, TypeError, AttributeError):
        available = False
    _OLLAMA_CHECK_CACHE[base_url] = (now, available)
    return available


_RISK_PHRASES = (
    "estou em crise",
    "preciso de ajuda urgente",
    "nao me sinto seguro",
    "nao estou seguro",
    "quero me machucar",
    "pensando em me machucar",
    "nao aguento mais",
    "nao vejo saida",
    "preciso falar com alguem agora",
)


def _local_result(message: str) -> ModerationResult:
    normalized = _normalize(message)
    if any(pattern.search(normalized) for pattern in _ABUSE_PATTERNS):
        return ModerationResult(
            blocked=True,
            reason="A mensagem contém linguagem ofensiva. Reformule com respeito para continuar.",
        )

    if any(phrase in normalized for phrase in _RISK_PHRASES):
        return ModerationResult(risk=True, reason="Foi identificada uma possível necessidade de apoio imediato.")

    return ModerationResult()


async def moderate_message(message: str) -> ModerationResult:
    """Analisa uma mensagem com regras locais e, quando disponível, Ollama.

    O LLM classifica apenas abuso e possível necessidade de apoio urgente. Sua resposta
    nunca é usada para diagnosticar o estudante ou substituir ajuda humana.
    """
    local = _local_result(message)
    if local.blocked or local.risk:
        return local

    base_url = os.getenv("OLLAMA_URL", "http://localhost:11434").rstrip("/")
    model = os.getenv("OLLAMA_MODEL", "llama3.2:3b")
    available = await asyncio.to_thread(_check_ollama_model, base_url, model)
    if not available:
        return ModerationResult(source="regras_locais")

    prompt = (
        "Classifique a mensagem de um chat escolar de acolhimento. Não responda ao conteúdo. "
        "Retorne somente JSON válido com as chaves booleanas abusive e risk. "
        "abusive=true somente para insultos, assédio ou discurso de ódio direcionado. "
        "risk=true quando a pessoa indicar uma crise grave, risco à própria integridade "
        "ou necessidade de ajuda urgente. Não diagnostique. Na dúvida, use false.\n"
        f"Mensagem: {message[:700]}"
    )

    def request_ollama() -> dict:
        body = json.dumps(
            {
                "model": model,
                "stream": False,
                "format": "json",
                "messages": [
                    {"role": "system", "content": "Você é um classificador de segurança. Responda somente JSON."},
                    {"role": "user", "content": prompt},
                ],
                "options": {"temperature": 0},
            }
        ).encode("utf-8")
        request = urllib.request.Request(
            f"{base_url}/api/chat",
            data=body,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(request, timeout=6.0) as response:
            return json.loads(response.read().decode("utf-8"))

    try:
        response_data = await asyncio.to_thread(request_ollama)
        content = response_data.get("message", {}).get("content", "")
        result = json.loads(content)
        abusive = result.get("abusive") is True
        risk = result.get("risk") is True
        return ModerationResult(
            blocked=abusive,
            risk=risk,
            reason=(
                "A mensagem contém linguagem ofensiva. Reformule com respeito para continuar."
                if abusive
                else "Foi identificada uma possível necessidade de apoio imediato."
                if risk
                else ""
            ),
            source="ollama",
        )
    except (urllib.error.URLError, TimeoutError, ValueError, TypeError, KeyError, AttributeError):
        # O chat continua funcional sem o Ollama; as regras locais permanecem ativas.
        return ModerationResult(source="regras_locais")
