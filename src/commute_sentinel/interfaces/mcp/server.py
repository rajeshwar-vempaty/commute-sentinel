from __future__ import annotations

import json
from typing import Any
from uuid import UUID

from commute_sentinel.application.dto import ProfileResponse
from commute_sentinel.infrastructure.container import AppContainer, build_container
from commute_sentinel.interfaces.rest.main import assessment_to_response

try:
    from mcp.server.mcpserver import MCPServer
except ImportError:  # pragma: no cover - compatibility
    from mcp.server.fastmcp import FastMCP as MCPServer  # type: ignore[assignment]


def create_mcp_server(container: AppContainer | None = None) -> Any:
    container = container or build_container()
    mcp = MCPServer("commute-sentinel")

    @mcp.tool()
    async def evaluate_commute(profile_id: str, run_ingestion: bool = False) -> dict[str, Any]:
        """Evaluate commute risk for a profile using the same services as the REST API."""
        assessment, _ = await container.evaluation.evaluate_profile(
            UUID(profile_id),
            run_ingestion=run_ingestion,
        )
        return assessment_to_response(assessment).model_dump(mode="json")

    @mcp.tool()
    async def get_current_commute_risk(profile_id: str) -> dict[str, Any]:
        assessment = await container.assessments.get_current(UUID(profile_id))
        if assessment is None:
            return {"error": "not_found"}
        return {
            "risk_level": assessment.risk_level.value,
            "risk_score": assessment.risk_score,
            "recommended_action": assessment.recommended_action.value,
            "confidence": assessment.confidence,
            "assessment_id": str(assessment.assessment_id),
        }

    @mcp.tool()
    async def get_commute_assessment(assessment_id: str) -> dict[str, Any]:
        assessment = await container.assessments.get(UUID(assessment_id))
        if assessment is None:
            return {"error": "not_found"}
        return assessment_to_response(assessment).model_dump(mode="json")

    @mcp.tool()
    async def list_route_alternatives(profile_id: str) -> list[dict[str, Any]]:
        assessment = await container.assessments.get_current(UUID(profile_id))
        if assessment is None:
            return []
        return [
            {
                "alternative_id": a.alternative_id,
                "summary": a.summary,
                "departure": a.departure.isoformat(),
                "arrival": a.arrival.isoformat(),
                "transfers": a.transfers,
                "walking_distance_meters": a.walking_distance_meters,
                "route_ids": list(a.route_ids),
            }
            for a in assessment.alternatives
        ]

    @mcp.tool()
    async def get_source_health() -> list[dict[str, Any]]:
        rows = await container.health.list_all()
        return [
            {
                "source": h.source.value,
                "status": h.status.value,
                "feed_age_seconds": h.feed_age_seconds,
                "message": h.message,
            }
            for h in rows
        ]

    @mcp.resource("commute://profiles/{profile_id}")
    async def profile_resource(profile_id: str) -> str:
        profile = await container.profiles.get(UUID(profile_id))
        if profile is None:
            return json.dumps({"error": "not_found"})
        return ProfileResponse.from_domain(profile).model_dump_json()

    @mcp.resource("commute://assessments/{assessment_id}")
    async def assessment_resource(assessment_id: str) -> str:
        assessment = await container.assessments.get(UUID(assessment_id))
        if assessment is None:
            return json.dumps({"error": "not_found"})
        return assessment_to_response(assessment).model_dump_json()

    @mcp.resource("commute://sources/health")
    async def sources_health_resource() -> str:
        rows = await container.health.list_all()
        return json.dumps(
            [
                {
                    "source": h.source.value,
                    "status": h.status.value,
                    "feed_age_seconds": h.feed_age_seconds,
                }
                for h in rows
            ]
        )

    return mcp


def run() -> None:
    mcp = create_mcp_server()
    mcp.run()


if __name__ == "__main__":
    run()
