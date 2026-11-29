"""Validation helpers for normalized component specifications."""

from math import isfinite
from numbers import Real
from typing import Any

from ..models.component import Component, ComponentCategory


POSITIVE_NUMERIC_FIELDS = {
    "tdp_w",
    "tgp_w",
    "psu_min_w",
    "wattage_w",
    "length_mm",
    "max_gpu_length_mm",
    "height_mm",
    "max_cpu_cooler_mm",
    "capacity_gb",
}
NON_NEGATIVE_INTEGER_FIELDS = {"m2_slots"}


def is_finite_positive_number(value: Any) -> bool:
    """Return whether value is a non-boolean, finite number greater than zero."""
    return isinstance(value, Real) and not isinstance(value, bool) and isfinite(value) and value > 0


def is_finite_non_negative_integer(value: Any) -> bool:
    """Return whether value is an integer, including zero, but never a boolean."""
    return isinstance(value, int) and not isinstance(value, bool) and value >= 0


def is_valid_specification(field: str, value: Any) -> bool:
    """Validate a specification value where its physical meaning is known."""
    if isinstance(value, bool):
        return False
    if isinstance(value, Real) and not isfinite(value):
        return False
    if field in POSITIVE_NUMERIC_FIELDS:
        return is_finite_positive_number(value)
    if field in NON_NEGATIVE_INTEGER_FIELDS:
        return is_finite_non_negative_integer(value)
    if value is None or value == "" or value == []:
        return False
    return True


def is_valid_required_specification(component: Component, field: str) -> bool:
    """Validate one field required by the recommendation candidate filter."""
    return is_valid_specification(field, component.specifications.get(field))


REQUIRED_SPECIFICATIONS: dict[ComponentCategory, tuple[str, ...]] = {
    ComponentCategory.CPU: ("socket", "supported_chipsets", "tdp_w"),
    ComponentCategory.MOTHERBOARD: ("socket", "chipset", "form_factor", "ram_type", "m2_slots"),
    ComponentCategory.MEMORY: ("ram_type", "capacity_gb"),
    ComponentCategory.STORAGE: ("interface", "capacity_gb"),
    ComponentCategory.GPU: ("tgp_w", "psu_min_w", "length_mm"),
    ComponentCategory.PSU: ("wattage_w",),
    ComponentCategory.CASE: ("supports_form_factors", "max_gpu_length_mm", "max_cpu_cooler_mm"),
    ComponentCategory.CPU_COOLER: ("socket_support", "height_mm"),
}
