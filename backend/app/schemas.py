from datetime import datetime, timezone
import re
from typing import Annotated, Any
from typing import Annotated, Any, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    field_validator,
    model_validator,
)

# --------------------------------------------------
# Shared configuration
# --------------------------------------------------

class BaseSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# --------------------------------------------------
# Geographic coordinate validation
# --------------------------------------------------

# Coordinate order: (longitude, latitude)
Coordinate = tuple[float, float]


def validate_coordinate_pair(coordinate: Coordinate) -> Coordinate:
    longitude, latitude = coordinate

    if not -180 <= longitude <= 180:
        raise ValueError("Longitude must be between -180 and 180.")

    if not -90 <= latitude <= 90:
        raise ValueError("Latitude must be between -90 and 90.")

    return coordinate


# --------------------------------------------------
# ROUTE SCHEMAS
# --------------------------------------------------

class RouteCreate(BaseSchema):
    code: Annotated[str, Field(min_length=1, max_length=30)]
    name: Annotated[str, Field(min_length=2, max_length=150)]
    description: str | None = None
    is_active: bool = True

    # Ordered coordinates defining the route's geographic path.
    # Each coordinate is (longitude, latitude).
    path: list[Coordinate] | None = None

    @field_validator("path")
    @classmethod
    def validate_path(cls, path):
        if path is not None:
            if len(path) < 2:
                raise ValueError("A route path requires at least two coordinates.")

            for coordinate in path:
                validate_coordinate_pair(coordinate)

        return path


class RouteUpdate(BaseSchema):
    code: Annotated[str | None, Field(default=None, min_length=1, max_length=30)]
    name: Annotated[str | None, Field(default=None, min_length=2, max_length=150)]
    description: str | None = None
    is_active: bool | None = None
    path: list[Coordinate] | None = None

    @model_validator(mode="before")
    @classmethod
    def reject_explicit_nulls(cls, values):
        if isinstance(values, dict):
            invalid = {"code", "name", "is_active"} & values.keys()
            nulls = [field for field in invalid if values[field] is None]
            if nulls:
                raise ValueError(
                    f"These fields may not be null: {', '.join(sorted(nulls))}."
                )
        return values

    @field_validator("path")
    @classmethod
    def validate_path(cls, path):
        if path is not None:
            if len(path) < 2:
                raise ValueError("A route path requires at least two coordinates.")

            for coordinate in path:
                validate_coordinate_pair(coordinate)

        return path



class RouteResponse(BaseSchema):
    id: int
    code: str
    name: str
    description: str | None
    is_active: bool
    created_at: datetime
    path: list[Coordinate] | None = None


# --------------------------------------------------
# STOP SCHEMAS
# --------------------------------------------------


class StopCreate(BaseSchema):
    name: Annotated[str, Field(min_length=2, max_length=150)]
    description: str | None = None
    stop_type: Annotated[str, Field(min_length=1, max_length=30)] = "informal"

    latitude: float
    longitude: float

    is_verified: bool = False
    is_active: bool = True

    @field_validator("latitude")
    @classmethod
    def validate_latitude(cls, value):
        if not -90 <= value <= 90:
            raise ValueError("Latitude must be between -90 and 90.")
        return value

    @field_validator("longitude")
    @classmethod
    def validate_longitude(cls, value):
        if not -180 <= value <= 180:
            raise ValueError("Longitude must be between -180 and 180.")
        return value


class StopUpdate(BaseSchema):
    name: Annotated[str | None, Field(default=None, min_length=2, max_length=150)]
    description: str | None = None
    stop_type: Annotated[str | None, Field(default=None, min_length=1, max_length=30)]

    latitude: float | None = None
    longitude: float | None = None

    is_verified: bool | None = None
    is_active: bool | None = None

    @model_validator(mode="before")
    @classmethod
    def reject_explicit_nulls(cls, values):
        if isinstance(values, dict):
            non_nullable = {
                "name", "stop_type", "latitude", "longitude",
                "is_verified", "is_active",
            }
            nulls = [field for field in non_nullable if values.get(field) is None and field in values]
            if nulls:
                raise ValueError(
                    f"These fields may not be null: {', '.join(sorted(nulls))}."
                )
        return values

    @field_validator("latitude")
    @classmethod
    def validate_latitude(cls, value):
        if value is not None and not -90 <= value <= 90:
            raise ValueError("Latitude must be between -90 and 90.")
        return value

    @field_validator("longitude")
    @classmethod
    def validate_longitude(cls, value):
        if value is not None and not -180 <= value <= 180:
            raise ValueError("Longitude must be between -180 and 180.")
        return value

    @model_validator(mode="after")
    def validate_location_pair(self):
        if (self.latitude is None) != (self.longitude is None):
            raise ValueError(
                "Latitude and longitude must be provided together."
            )
        return self


class StopResponse(BaseSchema):
    id: int
    name: str
    description: str | None
    stop_type: str
    latitude: float
    longitude: float
    is_verified: bool
    is_active: bool
    created_at: datetime



class RouteStopCreate(BaseSchema):
    stop_id: int = Field(gt=0)
    sequence: int = Field(gt=0)
    destination_board: str | None = Field(default=None, max_length=150)


class RouteStopUpdate(BaseSchema):
    sequence: int | None = Field(default=None, gt=0)
    destination_board: str | None = Field(default=None, max_length=150)


class RouteStopResponse(BaseSchema):
    id: int
    route_id: int
    stop_id: int
    sequence: int
    destination_board: str | None


class TransferCreate(BaseSchema):
    from_route_id: int = Field(gt=0)
    to_route_id: int = Field(gt=0)
    from_stop_id: int = Field(gt=0)
    to_stop_id: int = Field(gt=0)

    walking_distance_m: float | None = Field(default=None, ge=0)
    is_verified: bool = False
    notes: str | None = None

    @model_validator(mode="after")
    def validate_different_routes(self):
        if self.from_route_id == self.to_route_id:
            raise ValueError("A transfer must connect two different routes")
        return self


class TransferUpdate(BaseSchema):
    from_route_id: int | None = Field(default=None, gt=0)
    to_route_id: int | None = Field(default=None, gt=0)
    from_stop_id: int | None = Field(default=None, gt=0)
    to_stop_id: int | None = Field(default=None, gt=0)

    walking_distance_m: float | None = Field(default=None, ge=0)
    is_verified: bool | None = None
    notes: str | None = None


class TransferResponse(BaseSchema):
    id: int
    from_route_id: int
    to_route_id: int
    from_stop_id: int
    to_stop_id: int
    walking_distance_m: float | None
    is_verified: bool
    notes: str | None

# --------------------------------------------------
# JOURNEY SCHEMAS
# --------------------------------------------------

class JourneyPlanRequest(BaseSchema):
    origin_stop_id: int = Field(gt=0)
    destination_stop_id: int = Field(gt=0)
    include_unverified_transfers: bool = False

    @model_validator(mode="after")
    def validate_different_stops(self):
        if self.origin_stop_id == self.destination_stop_id:
            raise ValueError("Origin and destination stops must be different.")
        return self


class JourneyPlanResponse(BaseSchema):
    status: str
    origin_stop_id: int
    destination_stop_id: int
    include_unverified_transfers: bool
    path: dict[str, Any]
    instructions: dict[str, Any]


class CoordinateJourneyPlanRequest(BaseSchema):
    origin_longitude: float = Field(
        ge=-180, le=180, allow_inf_nan=False
    )
    origin_latitude: float = Field(
        ge=-90, le=90, allow_inf_nan=False
    )
    destination_longitude: float = Field(
        ge=-180, le=180, allow_inf_nan=False
    )
    destination_latitude: float = Field(
        ge=-90, le=90, allow_inf_nan=False
    )
    radius_m: float = Field(default=2000, gt=0, le=5000)
    candidate_limit: int = Field(default=10, ge=1, le=50)
    include_unverified_transfers: bool = False

class JourneyCoordinate(BaseSchema):
    longitude: float
    latitude: float


class CoordinateJourneyPlanResponse(BaseSchema):
    status: Literal[
        "success",
        "no_candidates",
        "no_journey_found",
    ]

    message: str | None = None

    origin: JourneyCoordinate | None = None
    destination: JourneyCoordinate | None = None

    include_unverified_transfers: bool | None = None

    ranking_method: str | None = None
    estimation_notes: dict[str, str] | None = None

    total_journeys: int | None = None
    journeys: list[dict[str, Any]] = Field(default_factory=list)

class JourneyObservationCreate(BaseSchema):
    route_id: int = Field(gt=0)
    from_stop_id: int = Field(gt=0)
    to_stop_id: int = Field(gt=0)

    departure_time: datetime

    duration_seconds: int = Field(gt=0)
    wait_seconds: int | None = Field(default=None, ge=0)

    notes: str | None = None

    @field_validator("departure_time")
    @classmethod
    def validate_departure_time(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError(
                "Departure time must include a timezone offset."
            )

        return value.astimezone(timezone.utc)

    @model_validator(mode="after")
    def validate_different_stops(self):
        if self.from_stop_id == self.to_stop_id:
            raise ValueError("Starting and ending stops must be different.")
        return self

# --------------------------------------------------
# FARE SCHEMAS
# --------------------------------------------------

class FareCreate(BaseSchema):
    route_id: int = Field(gt=0)
    amount_tzs: float = Field(gt=0, allow_inf_nan=False)

    effective_from: datetime
    effective_until: datetime | None = None

    @field_validator("effective_from", "effective_until")
    @classmethod
    def validate_timezone_awareness(cls, value):
        if value is not None:
            if value.tzinfo is None or value.utcoffset() is None:
                raise ValueError(
                    "Fare dates must include timezone information."
                )
        return value

    @model_validator(mode="after")
    def validate_effective_period(self):
        if (
            self.effective_until is not None
            and self.effective_until <= self.effective_from
        ):
            raise ValueError(
                "effective_until must be later than effective_from."
            )
        return self


class FareUpdate(BaseSchema):
    amount_tzs: float | None = Field(
        default=None,
        gt=0,
        allow_inf_nan=False,
    )

    effective_from: datetime | None = None
    effective_until: datetime | None = None

    @model_validator(mode="before")
    @classmethod
    def reject_explicit_nulls(cls, values):
        if isinstance(values, dict):
            nulls = [
                field for field in ("amount_tzs", "effective_from")
                if field in values and values[field] is None
            ]
            if nulls:
                raise ValueError(
                    f"These fields may not be null: {', '.join(nulls)}."
                )
        return values

    @field_validator("effective_from", "effective_until")
    @classmethod
    def validate_timezone_awareness(cls, value):
        if value is not None:
            if value.tzinfo is None or value.utcoffset() is None:
                raise ValueError(
                    "Fare dates must include timezone information."
                )
        return value

    @model_validator(mode="after")
    def validate_effective_period(self):
        if (
            self.effective_from is not None
            and self.effective_until is not None
            and self.effective_until <= self.effective_from
        ):
            raise ValueError(
                "effective_until must be later than effective_from."
            )
        return self


class FareResponse(BaseSchema):
    id: int
    route_id: int
    amount_tzs: float
    effective_from: datetime
    effective_until: datetime | None
    is_verified: bool


from pydantic import EmailStr, Field, field_validator
import re


class UserRegister(BaseModel):
    username: str = Field(min_length=3, max_length=50)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)

    @field_validator("username")
    @classmethod
    def validate_username(cls, value: str) -> str:
        value = value.strip().lower()

        if not re.fullmatch(r"[a-z0-9_]+", value):
            raise ValueError(
                "Username may only contain letters, numbers, and underscores."
            )

        return value

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        return value.strip().lower()


class UserLogin(BaseModel):
    email: EmailStr
    password: str

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        return value.strip().lower()


class UserResponse(BaseModel):
    id: int
    username: str
    email: str
    role: str
    is_active: bool

    model_config = ConfigDict(from_attributes=True)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"

class UserRoleUpdate(BaseModel):
    role: str

    @field_validator("role")
    @classmethod
    def validate_role(cls, value: str) -> str:
        allowed_roles = {
            "passenger",
            "field_researcher",
            "operator",
            "admin",
        }

        if value not in allowed_roles:
            raise ValueError("Invalid user role.")

        return value


class UserStatusUpdate(BaseModel):
    is_active: bool

class AuditLogResponse(BaseModel):
    id: int
    actor: str
    action: str
    entity_type: str
    entity_id: int | None = None
    details: dict | None = None
    created_at: datetime


# --------------------------------------------------
# DATA ACQUISITION / VERIFICATION
# --------------------------------------------------

class AcquisitionSubmissionCreate(BaseSchema):
    entity_type: Literal["stop", "route", "transfer"]
    payload: dict[str, Any] = Field(min_length=1)
    status: Literal["draft", "pending"] = "pending"
    source_type: Annotated[str, Field(min_length=1, max_length=50)]
    source_reference: Annotated[str | None, Field(default=None, max_length=255)] = None
    captured_at: datetime | None = None
    notes: str | None = None


class AcquisitionSubmissionResponse(BaseSchema):
    id: int
    entity_type: str
    payload: dict[str, Any]
    source_type: str
    source_reference: str | None
    captured_at: datetime | None
    collector_id: int
    status: str
    notes: str | None
    reviewed_by: int | None
    reviewed_at: datetime | None
    review_notes: str | None
    published_by: int | None
    published_at: datetime | None
    published_entity_id: int | None
    published_entity_type: str | None
    created_at: datetime


class AcquisitionReview(BaseSchema):
    decision: Literal["needs_review", "verified", "rejected"]
    notes: str | None = None


class AcquisitionCorrection(BaseSchema):
    payload: dict[str, Any] = Field(min_length=1)
    notes: str | None = None

    model_config = ConfigDict(from_attributes=True)
