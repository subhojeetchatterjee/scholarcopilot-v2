from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, field_validator, model_validator


DEGREE_OPTIONS = frozenset(
    {
        "B.A.",
        "B.Arch.",
        "B.Com.",
        "B.Des.",
        "B.E. / B.Tech.",
        "B.Sc.",
        "BBA",
        "BCA",
        "B.Pharm.",
        "LL.B.",
        "MBBS",
        "Diploma",
        "M.A.",
        "M.Arch.",
        "M.Com.",
        "M.Des.",
        "M.E. / M.Tech.",
        "M.Sc.",
        "MBA",
        "MCA",
        "M.Pharm.",
        "LL.M.",
        "MD / MS",
        "PhD",
        "Other",
    }
)
FIELD_OPTIONS = frozenset(
    {
        "Agriculture",
        "Architecture and Planning",
        "Arts and Humanities",
        "Biological Sciences",
        "Business and Management",
        "Commerce and Finance",
        "Computer Science and IT",
        "Design",
        "Economics",
        "Education",
        "Engineering",
        "Environmental Sciences",
        "Law",
        "Mathematics",
        "Mathematics and Statistics",
        "Medicine and Health Sciences",
        "Natural Sciences",
        "Nursing",
        "Pharmacy",
        "Physical Sciences",
        "Social Sciences",
        "Other",
    }
)
INDIA_STATES_AND_TERRITORIES = frozenset(
    {
        "Andhra Pradesh",
        "Arunachal Pradesh",
        "Assam",
        "Bihar",
        "Chhattisgarh",
        "Goa",
        "Gujarat",
        "Haryana",
        "Himachal Pradesh",
        "Jharkhand",
        "Karnataka",
        "Kerala",
        "Madhya Pradesh",
        "Maharashtra",
        "Manipur",
        "Meghalaya",
        "Mizoram",
        "Nagaland",
        "Odisha",
        "Punjab",
        "Rajasthan",
        "Sikkim",
        "Tamil Nadu",
        "Telangana",
        "Tripura",
        "Uttar Pradesh",
        "Uttarakhand",
        "West Bengal",
        "Andaman and Nicobar Islands",
        "Chandigarh",
        "Dadra and Nagar Haveli and Daman and Diu",
        "Delhi",
        "Jammu and Kashmir",
        "Ladakh",
        "Lakshadweep",
        "Puducherry",
    }
)


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class StudentProfile(StrictModel):
    degree: str = Field(min_length=2, max_length=100)
    major: str = Field(min_length=2, max_length=100)
    institution: str = Field(min_length=2, max_length=160)
    year_of_study: int = Field(ge=1, le=10)
    country: Literal["India"] = "India"
    state_or_region: str | None = Field(default=None, max_length=100)
    gender: str | None = Field(default=None, max_length=40)
    annual_family_income: float | None = Field(default=None, ge=0)

    @field_validator("degree")
    @classmethod
    def validate_degree(cls, value: str) -> str:
        if value not in DEGREE_OPTIONS:
            raise ValueError("Select a supported degree option.")
        return value

    @field_validator("major")
    @classmethod
    def validate_major(cls, value: str) -> str:
        if value not in FIELD_OPTIONS:
            raise ValueError("Select a supported field of study.")
        return value

    @field_validator("state_or_region")
    @classmethod
    def validate_state_or_region(cls, value: str | None) -> str | None:
        if value is not None and value not in INDIA_STATES_AND_TERRITORIES:
            raise ValueError("Select a supported Indian state or territory.")
        return value


class AuditedScholarship(StrictModel):
    title: str = Field(min_length=2)
    provider: str = Field(min_length=2)
    description: str = Field(min_length=10)
    url: HttpUrl
    deadline: str | None = None
    amount: str | None = None
    eligibility: list[str]
    fee_requested: bool
    fee_evidence: str | None = None

    @model_validator(mode="after")
    def check_fee_consistency(self):
        """Require evidence when a fee is flagged; tolerate extra notes otherwise."""
        if self.fee_requested and not self.fee_evidence:
            raise ValueError("fee_evidence is required when fee_requested is True")
        return self


class AuditOutput(StrictModel):
    scholarships: list[AuditedScholarship]
    rejected_count: int = Field(ge=0)
    warnings: list[str]


class ScholarshipMatch(AuditedScholarship):
    match_score: int = Field(ge=0, le=100)
    match_reason: str = Field(min_length=10)


class MatchOutput(StrictModel):
    matches: list[ScholarshipMatch]
    summary: str = Field(min_length=1)


class ScanResult(StrictModel):
    matches: list[ScholarshipMatch]
    searched_count: int = Field(ge=0)
    rejected_count: int = Field(ge=0)
    warnings: list[str]
    summary: str
