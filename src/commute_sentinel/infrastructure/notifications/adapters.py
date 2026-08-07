from __future__ import annotations

import httpx

from commute_sentinel.domain.enums import DeliveryStatus, NotificationChannel
from commute_sentinel.domain.models import DeliveryResult, Notification
from commute_sentinel.observability.logging import get_logger

logger = get_logger(__name__)


class ConsoleNotificationAdapter:
    channel = NotificationChannel.CONSOLE.value

    async def send(self, notification: Notification) -> DeliveryResult:
        logger.info(
            "console_notification",
            title=notification.title,
            body=notification.body,
            notification_id=str(notification.notification_id),
        )
        print(f"\n=== {notification.title} ===\n{notification.body}\n")
        return DeliveryResult(status=DeliveryStatus.SENT, detail="console")


class WebhookNotificationAdapter:
    channel = NotificationChannel.WEBHOOK.value

    def __init__(self, url: str, *, http_client: httpx.AsyncClient | None = None) -> None:
        if url and not (url.startswith("http://") or url.startswith("https://")):
            raise ValueError("Webhook URL must be http(s)")
        self._url = url
        self._http = http_client

    async def send(self, notification: Notification) -> DeliveryResult:
        if not self._url:
            return DeliveryResult(status=DeliveryStatus.FAILED, detail="webhook_url_missing")
        client = self._http or httpx.AsyncClient(timeout=10.0)
        owns = self._http is None
        try:
            response = await client.post(
                self._url,
                json={
                    "notification_id": str(notification.notification_id),
                    "assessment_id": str(notification.assessment_id),
                    "profile_id": str(notification.profile_id),
                    "title": notification.title,
                    "body": notification.body,
                    "fingerprint": notification.fingerprint,
                },
            )
            if response.status_code >= 500:
                return DeliveryResult(
                    status=DeliveryStatus.FAILED, detail=f"status_{response.status_code}"
                )
            if response.status_code >= 400:
                return DeliveryResult(
                    status=DeliveryStatus.FAILED, detail=f"client_error_{response.status_code}"
                )
            return DeliveryResult(
                status=DeliveryStatus.SENT, detail=f"status_{response.status_code}"
            )
        except Exception as exc:  # noqa: BLE001
            return DeliveryResult(status=DeliveryStatus.FAILED, detail=str(exc))
        finally:
            if owns:
                await client.aclose()
