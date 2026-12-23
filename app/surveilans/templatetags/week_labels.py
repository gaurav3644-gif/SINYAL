"""Readable labels for ISO week keys in user-facing templates."""
import re

from django import template
from django.utils.translation import get_language


register = template.Library()


def _label(year, week):
    word = "Week" if (get_language() or "").startswith("en") else "Minggu"
    return f"{word} {int(week)}, {year}"


@register.simple_tag
def week_label(year, week):
    try:
        return _label(year, week)
    except (TypeError, ValueError):
        return "—"


@register.filter
def week_display(value):
    match = re.fullmatch(r"(\d{4})-W0?(\d{1,2})", str(value or ""))
    return _label(*match.groups()) if match else value
