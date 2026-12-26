"""Panchanga & Daily Muhurta Calculation Engine.

Every value here is computed from Swiss Ephemeris for the given date, time and
place. Nothing is a fixed string: sunrise/sunset/moonrise/moonset, Rahu Kaal,
Yamaganda, Gulika, Abhijit, Dur Muhurta, Tithi/Nakshatra/Yoga/Karana and their
end times, lunar month, samvatsara, ritu and ayana.
"""
from datetime import datetime
from typing import Dict, Any, Optional, Callable, Tuple
import swisseph as swe

from app.utils.constants import TITHI_NAMES, NAKSHATRAS, YOGA_NAMES, KARANA_NAMES, ZODIAC_SIGNS
from app.services.vedic_engine import (
    calculate_lahiri_ayanamsa,
    resolve_coordinates,
    get_vedic_day_bounds,
    vedic_day_civil_date,
    SUNRISE_FLAGS,
)

NAK_SPAN = 360.0 / 27.0

LUNAR_MONTHS = ["Chaitra", "Vaishakha", "Jyeshtha", "Ashadha", "Shravana", "Bhadrapada",
                "Ashvina", "Kartika", "Margashirsha", "Pausha", "Magha", "Phalguna"]

SAMVATSARA_NAMES = [
    "Prabhava", "Vibhava", "Shukla", "Pramoda", "Prajapati", "Angirasa", "Shrimukha", "Bhava",
    "Yuva", "Dhatri", "Ishvara", "Bahudhanya", "Pramathi", "Vikrama", "Vrisha", "Chitrabhanu",
    "Subhanu", "Tarana", "Parthiva", "Vyaya", "Sarvajit", "Sarvadhari", "Virodhi", "Vikriti",
    "Khara", "Nandana", "Vijaya", "Jaya", "Manmatha", "Durmukhi", "Hevilambi", "Vilambi",
    "Vikari", "Sharvari", "Plava", "Shubhakrit", "Shobhakrit", "Krodhi", "Vishvavasu",
    "Parabhava", "Plavanga", "Kilaka", "Saumya", "Sadharana", "Virodhikrit", "Paridhavi",
    "Pramadi", "Ananda", "Rakshasa", "Nala", "Pingala", "Kalayukta", "Siddharthi", "Raudra",
    "Durmati", "Dundubhi", "Rudhirodgari", "Raktakshi", "Krodhana", "Akshaya",
]

RITU_NAMES = ["Vasanta (Spring)", "Grishma (Summer)", "Varsha (Monsoon)",
              "Sharad (Autumn)", "Hemanta (Pre-Winter)", "Shishira (Winter)"]

VAARA_NAMES = ["Somavara (Moon)", "Mangalavara (Mars)", "Budhavara (Mercury)", "Guruvara (Jupiter)",
               "Shukravara (Venus)", "Shanivara (Saturn)", "Ravivara (Sun)"]  # Python weekday order

# 1-based eighth of the daytime (sunrise->sunset), indexed by Python weekday (Mon=0 .. Sun=6)
RAHU_KAAL_PART = [2, 7, 5, 6, 4, 3, 8]
YAMAGANDA_PART = [4, 3, 2, 1, 7, 6, 5]
GULIKA_PART = [6, 5, 4, 3, 2, 1, 7]
# Dur Muhurta: 1-based day muhurtas (of 15). Tuesday also has night muhurta 7 (handled below).
DUR_MUHURTA_DAY = {0: [9, 12], 1: [4], 2: [8], 3: [6, 12], 4: [4, 9], 5: [1, 2], 6: [14]}


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def _fmt_time(jd_ut: Optional[float], tz: float, seconds: bool = False) -> Optional[str]:
    if jd_ut is None:
        return None
    y, m, d, h = swe.revjul(jd_ut + tz / 24.0)
    total = round(h * 3600)
    hh, rem = divmod(total, 3600)
    mm, ss = divmod(rem, 60)
    hh %= 24
    ampm = "AM" if hh < 12 else "PM"
    h12 = hh % 12 or 12
    return f"{h12:02d}:{mm:02d}:{ss:02d} {ampm}" if seconds else f"{h12:02d}:{mm:02d} {ampm}"


def _fmt_datetime(jd_ut: float, tz: float) -> str:
    y, m, d, _ = swe.revjul(jd_ut + tz / 24.0)
    return f"{_fmt_time(jd_ut, tz)}, {datetime(y, m, d).strftime('%d %b')}"


def _fmt_duration(days: float) -> str:
    minutes = round(days * 24 * 60)
    return f"{minutes // 60} Hours, {minutes % 60} Minutes"


def _rise_or_set(jd_start: float, body: int, flag: int, geopos) -> Optional[float]:
    ret, tret = swe.rise_trans(jd_start, body, flag, geopos)
    return tret[0] if ret == 0 else None  # ret == -2 -> body never rises/sets (polar)


def _sun_moon(jd_ut: float, ayanamsa_key: str, custom_ayanamsa: Optional[float]) -> Tuple[float, float, float]:
    """Sidereal Sun, sidereal Moon, tropical Sun."""
    ayan = calculate_lahiri_ayanamsa(jd_ut, ayanamsa_key, custom_ayanamsa)
    sun_t = swe.calc_ut(jd_ut, swe.SUN, swe.FLG_SWIEPH)[0][0]
    moon_t = swe.calc_ut(jd_ut, swe.MOON, swe.FLG_SWIEPH)[0][0]
    return (sun_t - ayan) % 360.0, (moon_t - ayan) % 360.0, sun_t


def _find_crossing(func: Callable[[float], float], jd_start: float, target: float, rate: float) -> float:
    """Newton-style search for the moment func(jd) == target (angles, degrees)."""
    jd = jd_start + ((target - func(jd_start)) % 360.0) / rate
    for _ in range(30):
        err = (func(jd) - target + 180.0) % 360.0 - 180.0
        if abs(err) < 1e-7:
            break
        jd -= err / rate
    return jd


def _find_new_moon(jd_ut: float, direction: int) -> float:
    """Previous (direction=-1) or next (+1) new moon (Moon-Sun elongation = 0)."""
    elong = lambda j: (swe.calc_ut(j, swe.MOON)[0][0] - swe.calc_ut(j, swe.SUN)[0][0]) % 360.0
    e = elong(jd_ut)
    guess = jd_ut - e / 12.19 if direction < 0 else jd_ut + (360.0 - e) / 12.19
    for _ in range(30):
        err = (elong(guess) + 180.0) % 360.0 - 180.0
        if abs(err) < 1e-7:
            break
        guess -= err / 12.19
    return guess


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
def calculate_daily_panchang(
    target_date: str = None,
    latitude: float = 28.6139,
    longitude: float = 77.2090,
    timezone: float = 5.5,
    place_name: str = "New Delhi",
    target_time: str = None,
    ayanamsa_key: str = "LAHIRI",
    custom_ayanamsa: float = None,
) -> Dict[str, Any]:
    """Panchanga for a moment (target_date + target_time, local time) and place.
    Without target_time it is evaluated at local sunrise (the convention for a daily Panchang)."""
    if place_name and (latitude == 28.6139 and longitude == 77.2090):
        latitude, longitude, timezone = resolve_coordinates(place_name, latitude, longitude, timezone)

    day = datetime.strptime(target_date, "%Y-%m-%d") if target_date else datetime.now()
    geopos = (longitude, latitude, 0.0)

    if target_time:
        parts = [int(p) for p in target_time.split(":")]
        hours = parts[0] + parts[1] / 60.0 + (parts[2] if len(parts) > 2 else 0) / 3600.0
        jd_moment = swe.julday(day.year, day.month, day.day, hours - timezone)
        sunrise, sunset, next_sunrise = get_vedic_day_bounds(jd_moment, longitude, latitude)
    else:
        local_midnight = swe.julday(day.year, day.month, day.day, 0.0 - timezone)
        sunrise, sunset, next_sunrise = get_vedic_day_bounds(local_midnight + 0.99, longitude, latitude)
        if vedic_day_civil_date(sunrise, timezone).date() != day.date():
            sunrise, sunset, next_sunrise = get_vedic_day_bounds(local_midnight + 1.2, longitude, latitude)
        jd_moment = sunrise

    vaara_date = vedic_day_civil_date(sunrise, timezone)   # weekday runs sunrise -> sunrise
    weekday = vaara_date.weekday()

    # --- Rise / set -------------------------------------------------------
    hindu_flags = swe.BIT_DISC_CENTER | swe.BIT_NO_REFRACTION
    vedic_sunrise = _rise_or_set(sunrise - 0.25, swe.SUN, swe.CALC_RISE | hindu_flags, geopos)
    vedic_sunset = _rise_or_set(sunset - 0.25, swe.SUN, swe.CALC_SET | hindu_flags, geopos)
    moonrise = _rise_or_set(sunrise, swe.MOON, swe.CALC_RISE | SUNRISE_FLAGS, geopos)
    moonset = _rise_or_set(sunrise, swe.MOON, swe.CALC_SET | SUNRISE_FLAGS, geopos)

    day_len = sunset - sunrise
    night_len = next_sunrise - sunset

    # --- Five limbs at the moment -----------------------------------------
    sun_sid, moon_sid, sun_trop = _sun_moon(jd_moment, ayanamsa_key, custom_ayanamsa)
    elong_f = lambda j: (swe.calc_ut(j, swe.MOON)[0][0] - swe.calc_ut(j, swe.SUN)[0][0]) % 360.0
    moon_sid_f = lambda j: _sun_moon(j, ayanamsa_key, custom_ayanamsa)[1]
    yoga_f = lambda j: sum(_sun_moon(j, ayanamsa_key, custom_ayanamsa)[:2]) % 360.0

    elong = elong_f(jd_moment)
    tithi_index = int(elong // 12.0) % 30
    tithi_num = tithi_index % 15 + 1
    tithi_end = _find_crossing(elong_f, jd_moment, ((tithi_index + 1) * 12.0) % 360.0, 12.19)
    paksha = "Shukla Paksha (Bright Fortnight)" if tithi_index < 15 else "Krishna Paksha (Dark Fortnight)"

    nak_idx = int(moon_sid // NAK_SPAN) % 27
    nak_info = NAKSHATRAS[nak_idx]
    nak_pada = int((moon_sid % NAK_SPAN) // (NAK_SPAN / 4)) + 1
    nak_end = _find_crossing(moon_sid_f, jd_moment, ((nak_idx + 1) * NAK_SPAN) % 360.0, 13.18)

    yoga_sum = (sun_sid + moon_sid) % 360.0
    yoga_idx = int(yoga_sum // NAK_SPAN) % 27
    yoga_end = _find_crossing(yoga_f, jd_moment, ((yoga_idx + 1) * NAK_SPAN) % 360.0, 14.17)

    karana_idx = int(elong // 6.0) % 60
    if karana_idx == 0:
        karana_name = KARANA_NAMES[10]                  # Kimstughna
    elif karana_idx >= 57:
        karana_name = KARANA_NAMES[7 + karana_idx - 57]  # Shakuni, Chatushpada, Naga
    else:
        karana_name = KARANA_NAMES[(karana_idx - 1) % 7]
    karana_end = _find_crossing(elong_f, jd_moment, ((karana_idx + 1) * 6.0) % 360.0, 12.19)

    # --- Kaal / Muhurta windows from the actual day length ------------------
    def eighth(part: int) -> Tuple[float, float]:
        start = sunrise + (part - 1) * day_len / 8.0
        return start, start + day_len / 8.0

    def window(name, start, end, auspicious, desc):
        return {"name": name, "start_time": _fmt_time(start, timezone), "end_time": _fmt_time(end, timezone),
                "is_auspicious": auspicious, "description": desc}

    rahu = eighth(RAHU_KAAL_PART[weekday])
    yama = eighth(YAMAGANDA_PART[weekday])
    gulika = eighth(GULIKA_PART[weekday])
    muhurta = day_len / 15.0
    abhijit = (sunrise + 7 * muhurta, sunrise + 8 * muhurta)   # 8th of 15 day muhurtas
    dur_slots = [(sunrise + (n - 1) * muhurta, sunrise + n * muhurta) for n in DUR_MUHURTA_DAY[weekday]]
    if weekday == 1:  # Tuesday: also 7th night muhurta
        night_m = night_len / 15.0
        dur_slots.append((sunset + 6 * night_m, sunset + 7 * night_m))

    # --- Lunar month (amanta), adhika check, samvatsara ----------------------
    prev_nm = _find_new_moon(jd_moment, -1)
    next_nm = _find_new_moon(jd_moment + 0.5, +1)
    sun_sign_prev_nm = int(_sun_moon(prev_nm, ayanamsa_key, custom_ayanamsa)[0] // 30)
    sun_sign_next_nm = int(_sun_moon(next_nm, ayanamsa_key, custom_ayanamsa)[0] // 30)
    amanta_idx = (sun_sign_prev_nm + 1) % 12          # Sun in Meena at new moon -> Chaitra
    is_adhika = sun_sign_prev_nm == sun_sign_next_nm
    amanta = ("Adhika " if is_adhika else "") + LUNAR_MONTHS[amanta_idx]
    purnimanta_idx = (amanta_idx + 1) % 12 if tithi_index >= 15 else amanta_idx
    purnimanta = ("Adhika " if is_adhika else "") + LUNAR_MONTHS[purnimanta_idx]

    local_y, local_m, _, _ = swe.revjul(jd_moment + timezone / 24.0)
    # New year starts at Chaitra Shukla Pratipada: Jan-Apr dates still in Pausha..Phalguna belong to the old year.
    before_new_year = local_m <= 4 and amanta_idx >= 9
    shaka_year = local_y - 78 - (1 if before_new_year else 0)
    vikram_year = local_y + 57 - (1 if before_new_year else 0)
    shaka_name = SAMVATSARA_NAMES[(shaka_year + 11) % 60]
    vikram_name = SAMVATSARA_NAMES[(vikram_year + 9) % 60]

    # --- Ritu / Ayana -------------------------------------------------------
    vedic_ritu = RITU_NAMES[amanta_idx // 2]                       # Chaitra+Vaishakha = Vasanta
    drika_ritu = RITU_NAMES[int(((sun_trop + 30.0) % 360.0) // 60)]  # tropical: Vasanta from 330 deg
    drika_ayana = "Uttarayana (Northern)" if (sun_trop >= 270.0 or sun_trop < 90.0) else "Dakshinayana (Southern)"
    vedic_ayana = "Uttarayana (Northern)" if (sun_sid >= 270.0 or sun_sid < 90.0) else "Dakshinayana (Southern)"

    lst_hours = (swe.sidtime(jd_moment) + longitude / 15.0) % 24.0
    lst_h, lst_rem = divmod(round(lst_hours * 3600), 3600)
    lst_m, lst_s = divmod(lst_rem, 60)

    sun_sign_idx = int(sun_sid // 30)
    moon_sign_idx = int(moon_sid // 30)

    return {
        "date": day.strftime("%Y-%m-%d"),
        "formatted_date": day.strftime("%A, %d %B %Y"),
        "place": place_name,
        "evaluated_at": _fmt_datetime(jd_moment, timezone),
        "weekday": vaara_date.strftime("%A"),
        "vaara": VAARA_NAMES[weekday],
        "sunrise": _fmt_time(sunrise, timezone),
        "sunset": _fmt_time(sunset, timezone),
        "moonrise": _fmt_time(moonrise, timezone) or "No moonrise",
        "moonset": _fmt_time(moonset, timezone) or "No moonset",
        "vedic_sunrise": _fmt_time(vedic_sunrise, timezone, seconds=True),
        "vedic_sunset": _fmt_time(vedic_sunset, timezone, seconds=True),
        "day_duration": _fmt_duration(day_len),
        "night_duration": _fmt_duration(night_len),
        "sidereal_time": f"{lst_h % 24:02d}:{lst_m:02d}:{lst_s:02d}",
        "paksha": paksha,
        "tithi": {
            "name": f"{TITHI_NAMES[tithi_index]} ({tithi_num})",
            "sanskrit_name": f"तिथि: {TITHI_NAMES[tithi_index]}",
            "number": tithi_num,
            "timing": f"Up to {_fmt_datetime(tithi_end, timezone)}",
            "deity_or_nature": paksha.split(" (")[0],
        },
        "nakshatra": {
            "name": nak_info["name"],
            "sanskrit_name": f"नक्षत्र: {nak_info['name']}",
            "number": nak_idx + 1,
            "pada": nak_pada,
            "timing": f"Up to {_fmt_datetime(nak_end, timezone)} (Lord: {nak_info['lord']})",
            "deity_or_nature": f"Gana: {nak_info['gana']}, Yoni: {nak_info['yoni']}",
        },
        "yoga": {
            "name": YOGA_NAMES[yoga_idx],
            "sanskrit_name": f"योग: {YOGA_NAMES[yoga_idx]}",
            "number": yoga_idx + 1,
            "timing": f"Up to {_fmt_datetime(yoga_end, timezone)}",
            "deity_or_nature": f"Yoga {yoga_idx + 1} of 27",
        },
        "karana": {
            "name": karana_name,
            "sanskrit_name": f"करण: {karana_name}",
            "number": karana_idx + 1,
            "timing": f"Up to {_fmt_datetime(karana_end, timezone)}",
            "deity_or_nature": "First half of Tithi" if karana_idx % 2 == 0 else "Second half of Tithi",
        },
        "rahu_kaal": window("Rahu Kala", *rahu, False, "Inauspicious time window. Avoid initiating new projects."),
        "abhijit_muhurta": window("Abhijit Muhurta", *abhijit, True, "8th of the 15 daytime muhurtas (solar noon)."),
        "yamaganda": window("Yamaganda Kala", *yama, False, "Period governed by Yama. Avoid starting journeys."),
        "gulika_kaal": window("Gulika Kala", *gulika, False, "Saturnian influence. Repeat actions flourish."),
        "dur_muhurta": {
            **window("Dur Muhurta", *dur_slots[0], False, "Inauspicious muhurta(s) of the weekday."),
            "all_slots": [f"{_fmt_time(s, timezone)} - {_fmt_time(e, timezone)}" for s, e in dur_slots],
        },
        # Amrita Kala and Varjyam need the classical per-nakshatra ghati tables,
        # which are not in this codebase yet; return nothing rather than a fake time.
        "amrita_kala": {"name": "Amrita Kala", "start_time": None, "end_time": None, "is_auspicious": True,
                        "description": "Not calculated yet (needs nakshatra ghati table)."},
        "varjyam": {"name": "Varjyam (Vishagatika)", "start_time": None, "end_time": None, "is_auspicious": False,
                    "description": "Not calculated yet (needs nakshatra ghati table)."},
        "sun_sign": ZODIAC_SIGNS[sun_sign_idx]["sanskrit"].split(" (")[0],
        "moon_sign": ZODIAC_SIGNS[moon_sign_idx]["sanskrit"].split(" (")[0],
        "samvatsara_shaka": f"{shaka_year} {shaka_name}",
        "samvatsara_vikram": f"{vikram_year} {vikram_name}",
        "chandra_maasa_amanta": amanta,
        "chandra_maasa_purnimanta": purnimanta,
        "drika_ritu": drika_ritu,
        "vedic_ritu": vedic_ritu,
        "drika_ayana": drika_ayana,
        "vedic_ayana": vedic_ayana,
        "daily_insights": [
            {"title": "Abhijit Muhurta", "desc": "8th daytime muhurta, centred on local solar noon.",
             "timing": f"{_fmt_time(abhijit[0], timezone)} - {_fmt_time(abhijit[1], timezone)}", "type": "auspicious"},
            {"title": f"Moon in {nak_info['name']} Nakshatra (Pada {nak_pada})",
             "desc": f"Nakshatra lord {nak_info['lord']}; Gana {nak_info['gana']}.",
             "timing": f"Up to {_fmt_datetime(nak_end, timezone)}", "type": "insight"},
            {"title": "Rahu Kaal", "desc": "Avoid initiating important work during this window.",
             "timing": f"{_fmt_time(rahu[0], timezone)} - {_fmt_time(rahu[1], timezone)}", "type": "caution"},
        ],
    }
