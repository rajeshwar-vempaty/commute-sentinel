from __future__ import annotations

from datetime import timedelta
from uuid import uuid4

import httpx

from commute_sentinel.application.ports import RoutePlanningRequest
from commute_sentinel.domain.models import RouteAlternative, RouteLeg
from commute_sentinel.observability.logging import get_logger

logger = get_logger(__name__)


class DeterministicStubRoutePlanner:
    """Fallback planner that turns profile fallback preference into a structured alternative."""

    async def plan(self, request: RoutePlanningRequest) -> list[RouteAlternative]:
        departure = request.earliest_departure - timedelta(minutes=15)
        arrival = request.required_arrival - timedelta(minutes=5)
        if arrival <= departure:
            arrival = departure + timedelta(minutes=45)
        alt_id = f"stub-{uuid4().hex[:8]}"
        return [
            RouteAlternative(
                alternative_id=alt_id,
                departure=departure,
                arrival=arrival,
                duration_seconds=int((arrival - departure).total_seconds()),
                transfers=0,
                walking_distance_meters=min(600, request.max_walk_meters),
                route_ids=request.profile.route_ids[:1] or ("fallback",),
                legs=(
                    RouteLeg(
                        mode="transit",
                        route_id=request.profile.route_ids[0]
                        if request.profile.route_ids
                        else "fallback",
                        from_name="origin",
                        to_name="destination",
                        departure=departure,
                        arrival=arrival,
                        distance_meters=None,
                    ),
                ),
                summary=request.profile.fallback_preference or "Use configured fallback preference",
            )
        ]


class OpenTripPlannerClient:
    def __init__(self, *, base_url: str, http_client: httpx.AsyncClient | None = None) -> None:
        self._base_url = base_url.rstrip("/")
        self._http = http_client

    async def plan_connection(
        self,
        *,
        from_lat: float,
        from_lon: float,
        to_lat: float,
        to_lon: float,
        earliest_departure: str,
    ) -> dict[str, object]:
        query = """
        query Plan($fromLat: Float!, $fromLon: Float!, $toLat: Float!, $toLon: Float!, $dep: OffsetDateTime!) {
          planConnection(
            origin: { location: { coordinate: { latitude: $fromLat, longitude: $fromLon } } }
            destination: { location: { coordinate: { latitude: $toLat, longitude: $toLon } } }
            dateTime: { earliestDeparture: $dep }
          ) {
            edges {
              node {
                start
                end
                legs {
                  mode
                  from { name lat lon }
                  to { name lat lon }
                  route { gtfsId shortName }
                }
              }
            }
          }
        }
        """
        payload = {
            "query": query,
            "variables": {
                "fromLat": from_lat,
                "fromLon": from_lon,
                "toLat": to_lat,
                "toLon": to_lon,
                "dep": earliest_departure,
            },
        }
        client = self._http or httpx.AsyncClient(timeout=60.0)
        owns = self._http is None
        try:
            response = await client.post(
                f"{self._base_url}/otp/gtfs/v1",
                json=payload,
                headers={"Content-Type": "application/json", "OTPTimeout": "60000"},
            )
            response.raise_for_status()
            return response.json()
        finally:
            if owns:
                await client.aclose()


class OpenTripPlannerRoutePlanner:
    def __init__(
        self, client: OpenTripPlannerClient, *, fallback: DeterministicStubRoutePlanner
    ) -> None:
        self._client = client
        self._fallback = fallback

    async def plan(self, request: RoutePlanningRequest) -> list[RouteAlternative]:
        try:
            data = await self._client.plan_connection(
                from_lat=request.profile.origin_lat,
                from_lon=request.profile.origin_lon,
                to_lat=request.profile.destination_lat,
                to_lon=request.profile.destination_lon,
                earliest_departure=request.earliest_departure.isoformat(),
            )
            edges = data.get("data", {}).get("planConnection", {}).get("edges", [])
            alternatives: list[RouteAlternative] = []
            for edge in edges[:5]:
                node = edge.get("node", {})
                from datetime import datetime

                start = datetime.fromisoformat(str(node["start"]).replace("Z", "+00:00"))
                end = datetime.fromisoformat(str(node["end"]).replace("Z", "+00:00"))
                legs_raw = node.get("legs", [])
                legs: list[RouteLeg] = []
                route_ids: list[str] = []
                walk = 0
                transfers = max(
                    0, len([lg for lg in legs_raw if lg.get("mode") not in {"WALK", "BICYCLE"}]) - 1
                )
                for lg in legs_raw:
                    route = lg.get("route") or {}
                    rid = route.get("gtfsId")
                    if rid:
                        route_ids.append(str(rid))
                    if lg.get("mode") == "WALK":
                        walk += 100
                    legs.append(
                        RouteLeg(
                            mode=str(lg.get("mode", "UNKNOWN")),
                            route_id=str(rid) if rid else None,
                            from_name=str((lg.get("from") or {}).get("name", "")),
                            to_name=str((lg.get("to") or {}).get("name", "")),
                            departure=start,
                            arrival=end,
                        )
                    )
                alternatives.append(
                    RouteAlternative(
                        alternative_id=f"otp-{uuid4().hex[:8]}",
                        departure=start,
                        arrival=end,
                        duration_seconds=int((end - start).total_seconds()),
                        transfers=transfers,
                        walking_distance_meters=walk,
                        route_ids=tuple(route_ids),
                        legs=tuple(legs),
                        summary="OpenTripPlanner itinerary",
                    )
                )
            if alternatives:
                return alternatives
        except Exception as exc:  # noqa: BLE001
            logger.warning("otp_unavailable", error=str(exc))
        return await self._fallback.plan(request)
