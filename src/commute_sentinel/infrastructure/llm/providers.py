from __future__ import annotations

import re

import httpx

from commute_sentinel.domain.models import AssessmentEvidence, CommuteAssessment, Explanation
from commute_sentinel.observability.logging import get_logger

logger = get_logger(__name__)


class TemplateExplanationProvider:
    async def explain(
        self, evidence: AssessmentEvidence, assessment: CommuteAssessment
    ) -> Explanation:
        text = " ".join(assessment.human_readable_reasons[:3]) or "No disruption detected."
        return Explanation(text=text, provider="template", model=None, validated=True, latency_ms=0)


def validate_explanation(text: str, assessment: CommuteAssessment) -> bool:
    # Reject invented route IDs not present in alternatives
    mentioned_routes = set(re.findall(r"\b([A-Z]{1,3}:[A-Za-z0-9_-]+)\b", text))
    known = set()
    for alt in assessment.alternatives:
        known.update(alt.route_ids)
    if mentioned_routes and not mentioned_routes.issubset(known):
        return False
    # Reject invented large delay numbers that disagree with evidence by >5 minutes
    numbers = [int(n) for n in re.findall(r"(\d+)\s*minutes?", text.casefold())]
    evidence_delay_min = assessment.evidence.max_delay_seconds // 60
    for n in numbers:
        if evidence_delay_min and abs(n - evidence_delay_min) > 5 and n > evidence_delay_min + 5:
            return False
    return True


class OllamaExplanationProvider:
    def __init__(
        self,
        *,
        base_url: str,
        model: str,
        fallback: TemplateExplanationProvider,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._model = model
        self._fallback = fallback
        self._http = http_client

    async def explain(
        self, evidence: AssessmentEvidence, assessment: CommuteAssessment
    ) -> Explanation:
        prompt = (
            "You explain commute risk. Use ONLY the provided facts. "
            "Do not invent routes, delays, cancellations, or times.\n"
            f"Risk level: {assessment.risk_level.value}\n"
            f"Score: {assessment.risk_score}\n"
            f"Reasons: {list(assessment.human_readable_reasons)}\n"
            f"Delay seconds: {evidence.max_delay_seconds}\n"
            f"Cancelled: {evidence.cancelled}\n"
            f"Alternatives: {[a.summary for a in assessment.alternatives]}\n"
            "Write 2-3 concise sentences."
        )
        client = self._http or httpx.AsyncClient(timeout=8.0)
        owns = self._http is None
        try:
            response = await client.post(
                f"{self._base_url}/api/generate",
                json={"model": self._model, "prompt": prompt, "stream": False},
            )
            response.raise_for_status()
            data = response.json()
            text = str(data.get("response", "")).strip()
            if not text or not validate_explanation(text, assessment):
                logger.warning("llm_output_rejected")
                return await self._fallback.explain(evidence, assessment)
            return Explanation(
                text=text,
                provider="ollama",
                model=self._model,
                validated=True,
                latency_ms=None,
            )
        except Exception as exc:  # noqa: BLE001
            logger.warning("llm_unavailable", error=str(exc))
            return await self._fallback.explain(evidence, assessment)
        finally:
            if owns:
                await client.aclose()
