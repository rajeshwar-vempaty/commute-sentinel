from __future__ import annotations

from commute_sentinel.domain.enums import EntityType
from commute_sentinel.domain.models import CanonicalEvent, CommuteProfile, MatchedEvent


class ExactRouteMatcher:
    """MVP relevance: exact agency/route/trip/stop/corridor + always include weather/source_health."""

    def match(
        self,
        profile: CommuteProfile,
        events: list[CanonicalEvent],
    ) -> list[MatchedEvent]:
        matched: list[MatchedEvent] = []
        profile_routes = set(profile.route_ids)
        profile_stops = set(profile.stop_ids)
        profile_agencies = set(profile.agency_ids)
        profile_corridors = {c.casefold() for c in profile.corridor_ids}

        for event in events:
            reasons: list[str] = []
            score = 0.0

            if event.entity_type in {EntityType.WEATHER_FORECAST, EntityType.WEATHER_ALERT}:
                reasons.append("weather_geography")
                score = 0.5
            elif event.entity_type == EntityType.SOURCE_HEALTH:
                reasons.append("source_health")
                score = 0.1
            else:
                if profile_agencies and set(event.agency_ids) & profile_agencies:
                    reasons.append("agency")
                    score += 0.25
                if profile_routes and set(event.route_ids) & profile_routes:
                    reasons.append("route")
                    score += 0.4
                if set(event.trip_ids) and profile_routes:
                    # trip relevance inferred via route match already; keep trip id evidence
                    if set(event.route_ids) & profile_routes:
                        reasons.append("trip")
                        score += 0.1
                if profile_stops and set(event.stop_ids) & profile_stops:
                    reasons.append("stop")
                    score += 0.25
                if profile_corridors:
                    event_corridors = {c.casefold() for c in event.corridor_ids}
                    payload_roads = []
                    roads = event.payload.get("roads")
                    if isinstance(roads, list):
                        payload_roads = [str(r).casefold() for r in roads]
                    names = event_corridors.union(payload_roads)
                    for corridor in profile_corridors:
                        if any(corridor in name or name in corridor for name in names):
                            reasons.append("corridor")
                            score += 0.35
                            break

            if reasons:
                matched.append(
                    MatchedEvent(
                        event=event,
                        match_reasons=tuple(sorted(set(reasons))),
                        relevance_score=min(1.0, score),
                    )
                )
        return matched
