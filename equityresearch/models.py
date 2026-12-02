from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, field_validator


class UserContext(BaseModel):
    """Optional facts about the user, rendered into the system prompt."""

    user_name: str | None = None
    language: str | None = "english"
    location: str | None = None
    timezone: str | None = None
    custom_instructions: str | None = None

    @field_validator("timezone")
    @classmethod
    def _known_timezone(cls, value: str | None) -> str | None:
        if value is not None:
            try:
                ZoneInfo(value)
            except (ZoneInfoNotFoundError, ValueError) as exc:
                raise ValueError(f"unknown timezone {value!r}") from exc
        return value