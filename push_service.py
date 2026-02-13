#!/usr/bin/env python3
"""
Web Push Notification Service for CalSync
Uses VAPID / Web Push Protocol — no Firebase dependency
"""

import json
import os
import traceback
from datetime import datetime
from pywebpush import webpush, WebPushException
from dotenv import load_dotenv

load_dotenv('config.env')

# ── VAPID configuration ─────────────────────────────────────────────
VAPID_PRIVATE_KEY = os.getenv('VAPID_PRIVATE_KEY', '')
VAPID_PUBLIC_KEY = os.getenv('VAPID_PUBLIC_KEY', '')
VAPID_CLAIMS_EMAIL = os.getenv('VAPID_CLAIMS_EMAIL', 'mailto:admin@calsync.com')


def get_vapid_public_key():
    """Return the VAPID public key so the frontend can subscribe."""
    return VAPID_PUBLIC_KEY


def send_push_notification(subscription_info, title, body, data=None, url=None):
    """Send a single Web Push notification.

    Args:
        subscription_info (dict): The PushSubscription object from the browser.
            Must contain ``endpoint``, ``keys.p256dh``, ``keys.auth``.
        title (str): Notification title.
        body  (str): Notification body text.
        data  (dict | None): Extra JSON payload the frontend can use.
        url   (str | None): Click-through URL.

    Returns:
        bool: True on success.
    """
    if not VAPID_PRIVATE_KEY or not VAPID_PUBLIC_KEY:
        print("⚠️ VAPID keys not configured — push notification skipped")
        return False

    if not subscription_info or not subscription_info.get('endpoint'):
        print("⚠️ Invalid push subscription — skipped")
        return False

    payload = json.dumps({
        "title": title,
        "body": body,
        "data": data or {},
        "url": url or "/",
        "timestamp": datetime.utcnow().isoformat()
    })

    try:
        webpush(
            subscription_info=subscription_info,
            data=payload,
            vapid_private_key=VAPID_PRIVATE_KEY,
            vapid_claims={"sub": VAPID_CLAIMS_EMAIL}
        )
        print(f"✅ Push notification sent: {title}")
        return True
    except WebPushException as e:
        status = getattr(e, 'response', None)
        code = status.status_code if status else 'N/A'
        print(f"❌ WebPush error ({code}): {e}")
        # 404 / 410 means the subscription is expired — caller should delete it
        if status and status.status_code in (404, 410):
            return "expired"
        return False
    except Exception as e:
        print(f"❌ Push notification error: {e}")
        traceback.print_exc()
        return False


def send_multicast_notification(subscriptions, title, body, data=None, url=None):
    """Send a push notification to multiple subscriptions.

    Args:
        subscriptions (list[dict]): List of PushSubscription objects.
        title / body / data / url: Same as :func:`send_push_notification`.

    Returns:
        dict: ``{ success_count, failure_count, expired }``
    """
    success = 0
    failed = 0
    expired_subs = []

    for sub in subscriptions:
        result = send_push_notification(sub, title, body, data, url)
        if result is True:
            success += 1
        elif result == "expired":
            failed += 1
            expired_subs.append(sub)
        else:
            failed += 1

    print(f"📤 Multicast push: {success} sent, {failed} failed, {len(expired_subs)} expired")
    return {
        "success_count": success,
        "failure_count": failed,
        "expired": expired_subs
    }


def send_event_reminder_notification(subscriptions, event_title, event_time, event_id):
    """Send event-reminder push notifications (drop-in replacement for old Firebase version).

    Args:
        subscriptions (list[dict]): PushSubscription objects.
        event_title (str): Event title.
        event_time  (str): Human-readable time / description.
        event_id    (str): Event ObjectId string.

    Returns:
        dict: multicast result.
    """
    title = f"📅 Event Reminder: {event_title}"
    body = f"Your event starts at {event_time}"
    data = {
        "event_id": str(event_id),
        "type": "event_reminder",
        "timestamp": datetime.utcnow().isoformat()
    }
    return send_multicast_notification(subscriptions, title, body, data)
