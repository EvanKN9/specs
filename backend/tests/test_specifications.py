import math

from backend.app.domain.specifications import is_valid_specification


def test_numeric_specification_validation_rejects_invalid_values_and_preserves_zero() -> None:
    for field in ("tdp_w", "tgp_w", "psu_min_w", "wattage_w", "length_mm"):
        assert not is_valid_specification(field, 0)
        assert not is_valid_specification(field, -1)
        assert not is_valid_specification(field, True)
        assert not is_valid_specification(field, math.nan)
        assert not is_valid_specification(field, math.inf)

    assert is_valid_specification("m2_slots", 0)
    assert not is_valid_specification("m2_slots", False)
    assert not is_valid_specification("m2_slots", -1)
