#!/usr/bin/env python3
"""Seed one Bay Area example commute profile."""

from __future__ import annotations

import asyncio
from datetime import time
from uuid import uuid4

from commute_sentinel.application.dto import ProfileCreateRequest, profile_from_create
from commute_sentinel.domain.enums import NotificationChannel, TravelMode
from commute_sentinel.infrastructure.container import build_container
from commute_sentinel.infrastructure.persistence.db import create_all


async def main() -> None:
    container = build_container()
    await create_all(container.engine)  # type: ignore[arg-type]
    request = ProfileCreateRequest(
        profile_name="Weekday Embarcadero to Millbrae",
        timezone="America/Los_Angeles",
        origin_lat=37.792874,
        origin_lon=-122.396942,
        destination_lat=37.599787,
        destination_lon=-122.386667,
        required_arrival_time=time(9, 0),
        normal_departure_time=time(8, 5),
        days_of_week=[0, 1, 2, 3, 4],
        route_ids=["BA:Yellow", "BA:Red"],
        stop_ids=["BA:EMBR", "BA:MLBR"],
        agency_ids=["BA"],
        corridor_ids=["US-101", "I-280"],
        arrival_buffer_minutes=10,
        max_acceptable_lateness_minutes=5,
        fallback_preference="Take Caltrain from 4th & King if BART Yellow is disrupted",
        notification_channel=NotificationChannel.CONSOLE,
        primary_travel_modes=[TravelMode.TRANSIT, TravelMode.WALK],
        user_id=uuid4(),
    )
    profile = profile_from_create(request)
    await container.profiles.create(profile)
    print(f"Seeded profile_id={profile.profile_id}")
    await container.http.aclose()


if __name__ == "__main__":
    asyncio.run(main())
