"""SQLAlchemy models for the Notifications domain."""

from notifications.models.notification import Notification
from notifications.models.push_device import PushDevice

__all__ = ["Notification", "PushDevice"]