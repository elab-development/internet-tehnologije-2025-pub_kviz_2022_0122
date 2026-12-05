"""Pydantic šeme za strukturisan izlaz modela (structured output)."""

from typing import Literal

from pydantic import BaseModel, Field

TipUvida = Literal["RISING", "FORM_DROP", "SURPRISE_POS", "SURPRISE_NEG",
                   "SPECIALIST", "WEAK_CATEGORY", "NEWCOMER", "OTHER"]


class Uvid(BaseModel):
    tim: str = Field(description="Tačan naziv tima, isto kao u podacima")
    tip: TipUvida = Field(description=(
        "RISING=uspon, FORM_DROP=pad forme, SURPRISE_POS/SURPRISE_NEG=neočekivano dobar/loš rezultat, "
        "SPECIALIST=najjača kategorija, WEAK_CATEGORY=najslabija kategorija, NEWCOMER=novi tim, OTHER=ostalo"))
    vaznost: int = Field(description="Važnost od 1 (sitnica) do 5 (najvažnije u kolu)")
    opis: str = Field(description="Jedna rečenica na srpskom. Samo brojevi iz podataka.")


class Analiza(BaseModel):
    uvidi: list[Uvid] = Field(description="Od 3 do 6 najzanimljivijih uvida o timovima u ovom kolu")
