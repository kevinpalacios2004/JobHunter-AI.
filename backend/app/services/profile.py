"""Perfil del candidato. Edita app/data/profile.json para actualizar tu CV base.

El repo es público: email, teléfono y LinkedIn no van en el JSON, sino en las
variables de entorno PROFILE_EMAIL, PROFILE_PHONE y PROFILE_LINKEDIN.
"""

import json
import os
from functools import lru_cache
from pathlib import Path

from pydantic import BaseModel

PROFILE_PATH = Path(__file__).resolve().parent.parent / "data" / "profile.json"


class Track(BaseModel):
    label: str
    summary: str
    keywords: list[str]


class Profile(BaseModel):
    name: str
    headline: str
    location: str
    email: str = ""
    phone: str = ""
    linkedin: str = ""
    availability: str
    education: list[dict]
    skills: list[str]
    interests: list[str]
    experience: list[dict]
    target_companies: list[str]
    target_locations: list[str]
    tracks: dict[str, Track]

    def as_cv_text(self) -> str:
        lines = [self.name, self.headline, self.location, self.availability, "", "Habilidades: " + ", ".join(self.skills),
                 "Intereses: " + ", ".join(self.interests), ""]
        for exp in self.experience:
            lines.append(exp["title"])
            lines += [f"- {b}" for b in exp["bullets"]]
        return "\n".join(lines)


@lru_cache
def get_profile() -> Profile:
    data = json.loads(PROFILE_PATH.read_text(encoding="utf-8"))
    for field in ("email", "phone", "linkedin"):
        if value := os.environ.get(f"PROFILE_{field.upper()}", "").strip():
            data[field] = value
    return Profile.model_validate(data)
