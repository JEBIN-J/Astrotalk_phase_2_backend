"""D1 chart accuracy: backend engine vs an independent Swiss Ephemeris calculation.

Reference = swe.calc_ut / swe.houses_ex with FLG_SIDEREAL (Lahiri), which applies
the ayanamsa correctly. Tolerance 1 arcsec (backend rounds to 4 decimals = 0.36").
"""
import pytest
import swisseph as swe

from app.services.vedic_engine import generate_full_kundli, get_vedic_day_bounds, vedic_day_civil_date

CASES = [
    ("2026-11-14", "12:36:00", 8.0883, 77.5385, 5.5),
    ("1990-05-15", "06:30:00", 28.6139 + 1e-4, 77.2090, 5.5),
    ("1985-01-03", "23:45:00", 19.0760, 72.8777, 5.5),
    ("2000-07-20", "14:10:00", 51.5074, -0.1278, 1.0),
]
BODIES = {"Sun": swe.SUN, "Moon": swe.MOON, "Mars": swe.MARS, "Mercury": swe.MERCURY,
          "Jupiter": swe.JUPITER, "Venus": swe.VENUS, "Saturn": swe.SATURN, "Rahu": swe.TRUE_NODE}


def _reference(dob, tob, lat, lon, tz):
    y, m, d = map(int, dob.split("-"))
    h, mi, s = map(int, tob.split(":"))
    jd = swe.julday(y, m, d, h + mi / 60 + s / 3600 - tz)
    swe.set_sid_mode(swe.SIDM_LAHIRI)
    flags = swe.FLG_SWIEPH | swe.FLG_SIDEREAL
    ref = {k: swe.calc_ut(jd, v, flags)[0][0] for k, v in BODIES.items()}
    ref["Ketu"] = (ref["Rahu"] + 180) % 360
    ref["Ascendant"] = swe.houses_ex(jd, lat, lon, b"W", swe.FLG_SIDEREAL)[1][0]
    return ref


@pytest.mark.parametrize("dob,tob,lat,lon,tz", CASES)
def test_d1_positions_match_swiss_ephemeris(dob, tob, lat, lon, tz):
    ref = _reference(dob, tob, lat, lon, tz)
    k = generate_full_kundli("Test", dob, tob, "Test", lat, lon, tz, ayanamsa="LAHIRI")
    got = {p["planet_name_simple"]: p["degree_decimal"] for p in k["planets"] if p.get("planet_name_simple")}
    for body, expected in ref.items():
        diff_arcsec = abs(((got[body] - expected + 180) % 360 - 180) * 3600)
        assert diff_arcsec < 1.0, f"{body}: {diff_arcsec:.2f} arcsec off"


def test_pre_sunrise_birth_belongs_to_previous_vaara():
    # Kolkata, Tue 15 May 1990 04:10 IST is before sunrise (~04:56) -> Monday
    jd = swe.julday(1990, 5, 15, 4 + 10 / 60 - 5.5)
    sunrise, sunset, next_sunrise = get_vedic_day_bounds(jd, 88.3639, 22.5726)
    assert sunrise <= jd < next_sunrise
    assert vedic_day_civil_date(sunrise, 5.5).strftime("%A") == "Monday"


def test_birth_panchanga_is_computed_not_static():
    a = generate_full_kundli("A", "2026-11-14", "12:36:00", "X", 8.0883, 77.5385, 5.5)["panchanga"]
    b = generate_full_kundli("B", "1990-05-15", "06:30:00", "X", 28.6140, 77.2090, 5.5)["panchanga"]
    for key in ("sunrise", "sunset", "sidereal_time", "samvatsara_shaka"):
        assert a[key] != b[key], key
    assert a["tithi"]["name"].startswith("Panchami")
    assert a["nakshatra"]["name"] == "Purva Ashadha"
    assert a["rahu_kaal"]["start_time"] == "09:07 AM"   # Saturday: 3rd eighth of the actual day
