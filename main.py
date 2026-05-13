"""
hospital_search — standalone microservice
GET /hospitals/search?city=&state=&area=&pincode=&specialty=&insurer=&distance=
Returns top network hospitals from MediAssist. No auth required.
"""

import logging
import os
import httpx
from fastapi import FastAPI, Query
from fastapi.middleware.cors import CORSMiddleware

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

MEDIASSIST_URL = "https://api-eligibility.mediassist.in/network/hospitals"

SPECIALTY_MAP = {
    "cardiology": "Cardiac", "cardiac": "Cardiac", "heart": "Cardiac",
    "gynecology": "Obstetrics", "gynaecology": "Obstetrics", "maternity": "Obstetrics",
    "eye": "Ophthal", "ophthalmology": "Ophthal",
    "ortho": "Orthopedics", "orthopedics": "Orthopedics", "orthopaedics": "Orthopedics",
    "neuro": "Neurology", "neurology": "Neurology",
    "gastro": "Gastroenterology", "gastroenterology": "Gastroenterology",
    "oncology": "Oncology", "cancer": "Oncology",
    "ent": "ENT",
    "pediatrics": "Pediatrics", "paediatrics": "Pediatrics",
    "pulmonology": "Pulmonology", "lung": "Pulmonology",
    "dermatology": "Dermatology", "skin": "Dermatology",
    "endocrinology": "Endocrinology", "diabetes": "Endocrinology",
    "urology": "Uronephrology", "nephrology": "Uronephrology", "kidney": "Uronephrology",
    "psychiatry": "Psychiatric", "mental health": "Psychiatric",
}

app = FastAPI(title="Hospital Search API", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["GET"],
    allow_headers=["*"],
)


async def _geocode(query: str) -> tuple[str, str] | None:
    url = "https://nominatim.openstreetmap.org/search"
    params = {"format": "json", "q": query, "countrycodes": "IN", "limit": "1"}
    headers = {"User-Agent": "Covrly-HospitalSearch/1.0"}
    async with httpx.AsyncClient(timeout=8) as client:
        resp = await client.get(url, params=params, headers=headers)
        results = resp.json()
        if results:
            return results[0]["lat"], results[0]["lon"]
    return None


@app.get("/hospitals/search")
async def hospitals_search(
    city: str = Query(default=""),
    state: str = Query(default=""),
    area: str = Query(default=""),
    pincode: str = Query(default=""),
    specialty: str = Query(default=""),
    insurer: str = Query(default=""),
    distance: str = Query(default="10"),
    limit: int = Query(default=5, le=20),
):
    api_specialty = SPECIALTY_MAP.get(specialty.strip().lower(), specialty.strip())

    lat, lon = "", ""
    geocode_query = (area or pincode).strip()
    if geocode_query:
        full_query = f"{geocode_query}, {city}, India" if city else f"{geocode_query}, India"
        try:
            coords = await _geocode(full_query)
            if coords:
                lat, lon = coords
                logger.info("Geocoded %r → lat=%s lon=%s", full_query, lat, lon)
        except Exception as exc:
            logger.warning("Geocoding failed: %s", exc)

    payload = {
        "HospState": state if not lat else "",
        "HospCity": city if not lat else "",
        "HospId": 0, "HospName": "",
        "HospSpeciality": api_specialty,
        "InsuranceCompany": insurer,
        "HospCount": 0,
        "Latitude": lat, "Longitude": lon,
        "Distance": distance if lat else "25",
    }

    try:
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.post(MEDIASSIST_URL, json=payload)
            resp.raise_for_status()
            hospitals = resp.json().get("hospitals", [])
    except Exception as exc:
        logger.error("MediAssist error: %s", exc)
        return {"error": "Hospital directory unavailable", "hospitals": [], "total": 0}

    shown = hospitals[:limit]
    results = []
    for h in shown:
        results.append({
            "name": h.get("name", "").strip(),
            "address": ", ".join(p.strip() for p in [h.get("address", ""), h.get("city", ""), h.get("state", "")] if p.strip()),
            "pincode": h.get("pinCode", ""),
            "phone": h.get("phone", ""),
            "specialties": h.get("hospSpecialities", [])[:5],
            "is_ppn": h.get("isPPN", False),
            "rating": h.get("avgRating"),
        })

    logger.info("Hospital search city=%r area=%r → %d results", city, area, len(hospitals))
    return {"hospitals": results, "total": len(hospitals), "shown": len(results)}


@app.get("/health")
async def health():
    return {"status": "ok"}
