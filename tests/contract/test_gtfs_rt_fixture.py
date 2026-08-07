from __future__ import annotations

from commute_sentinel.application.ports import RawSourceResult
from commute_sentinel.domain.enums import SourceKey
from commute_sentinel.domain.ids import utc_now
from commute_sentinel.infrastructure.sources.sf511.gtfs_rt import Sf511TripUpdatesNormalizer

try:
    from google.transit import gtfs_realtime_pb2
except ImportError:  # pragma: no cover
    gtfs_realtime_pb2 = None


def test_gtfs_rt_trip_update_fixture() -> None:
    if gtfs_realtime_pb2 is None:
        return
    feed = gtfs_realtime_pb2.FeedMessage()
    feed.header.gtfs_realtime_version = "2.0"
    feed.header.timestamp = int(utc_now().timestamp())
    entity = feed.entity.add()
    entity.id = "1"
    entity.trip_update.trip.trip_id = "TRIP1"
    entity.trip_update.trip.route_id = "BA:Yellow"
    stu = entity.trip_update.stop_time_update.add()
    stu.stop_id = "BA:EMBR"
    stu.arrival.delay = 720
    payload = feed.SerializeToString()
    raw = RawSourceResult(
        source=SourceKey.SF511_TRIP_UPDATES,
        fetched_at=utc_now(),
        content_type="application/x-protobuf",
        payload=payload,
        http_status=200,
        headers={},
        source_timestamp=utc_now(),
    )
    events = Sf511TripUpdatesNormalizer().normalize(raw)
    assert len(events) == 1
    assert events[0].payload["delay_seconds"] == 720
