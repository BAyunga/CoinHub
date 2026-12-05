"""Helpers that build and write audit log entries."""
import ipaddress
import logging
from datetime import date, datetime
from decimal import Decimal

from django.db.models.fields.files import FieldFile
from django.utils.text import capfirst

from .models import AuditLog

logger = logging.getLogger(__name__)

# Never written to the log: secrets and fields that change on their own.
ALWAYS_EXCLUDED = {"password", "updated_at", "last_login"}


def client_ip(request):
    """Best-effort client address. Behind Render's proxy the first X-Forwarded-For entry is the client."""
    if request is None:
        return None
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "")
    candidates = [forwarded.split(",")[0].strip()] if forwarded else []
    candidates.append(request.META.get("REMOTE_ADDR", ""))
    for candidate in candidates:
        try:
            return str(ipaddress.ip_address(candidate))
        except ValueError:
            continue
    return None


def _jsonable(value):
    if value is None or isinstance(value, (bool, int, str)):
        return value
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, FieldFile):
        return value.name or ""
    return str(value)


def snapshot(obj, exclude=()):
    """The audited values of an object as plain JSON-friendly data (fields and many-to-many sets)."""
    skip = ALWAYS_EXCLUDED | set(exclude)
    data = {}
    for field in obj._meta.concrete_fields:
        if field.name in skip:
            continue
        if field.is_relation:
            related = getattr(obj, field.name, None)
            data[field.name] = f"{related} (#{related.pk})" if related is not None else None
        else:
            data[field.name] = _jsonable(getattr(obj, field.attname))
    if obj.pk:
        for field in obj._meta.many_to_many:
            if field.name not in skip:
                data[field.name] = sorted(str(item) for item in getattr(obj, field.name).all())
    return data


def diff(before, after):
    """{field: {"old": ..., "new": ...}} for the values that differ."""
    return {
        key: {"old": before.get(key), "new": after.get(key)}
        for key in after.keys() | before.keys()
        if before.get(key) != after.get(key)
    }


def _label(model, field_name):
    try:
        return capfirst(str(model._meta.get_field(field_name).verbose_name))
    except Exception:
        return capfirst(field_name.replace("_", " "))


def _short(value):
    if isinstance(value, list):
        value = ", ".join(value) if value else "none"
    return "empty" if value in (None, "") else str(value)


def describe(model, changes, limit=3):
    """One readable line: 'Step price kes 15 -> 21, Min coins 600000 -> 800000 (+1 more)'."""
    parts = [f"{_label(model, k)} {_short(v['old'])} -> {_short(v['new'])}" for k, v in sorted(changes.items())]
    text = ", ".join(parts[:limit])
    if len(parts) > limit:
        text += f" (+{len(parts) - limit} more)"
    return text


def record(request=None, *, action, obj=None, actor=None, actor_username="", summary="", changes=None,
           target_type="", target_label="", object_id="", object_repr=""):
    """
    Write one audit entry. Never raises: a problem while logging is reported to the server log
    and must not break the admin action itself.
    """
    try:
        user = actor if actor is not None else getattr(request, "user", None)
        if user is not None and not getattr(user, "is_authenticated", False):
            user = None
        if obj is not None:
            meta = obj._meta
            target_type = target_type or meta.label_lower
            target_label = target_label or capfirst(str(meta.verbose_name))
            object_id = object_id or (str(obj.pk) if obj.pk is not None else "")
            object_repr = object_repr or str(obj)
        meta_info = request.META if request is not None else {}
        return AuditLog.objects.create(
            actor=user,
            actor_username=(user.get_username() if user is not None else actor_username)[:150],
            action=action,
            target_type=target_type[:100],
            target_label=target_label[:100],
            object_id=str(object_id)[:64],
            object_repr=str(object_repr)[:255],
            summary=summary[:500],
            changes=changes or {},
            ip_address=client_ip(request),
            user_agent=meta_info.get("HTTP_USER_AGENT", "")[:255],
            path=(request.path if request is not None else "")[:255],
        )
    except Exception:
        logger.exception("Could not write an audit log entry (action=%s)", action)
        return None
