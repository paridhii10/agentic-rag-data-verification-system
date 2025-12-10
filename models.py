# This file defines our database schema.


import enum
from typing import Optional
from sqlmodel import Field, SQLModel, create_engine, Session, Relationship


# 1. Define the SpecStatus Enum
class SpecStatus(str, enum.Enum):
    PENDING = "Pending"
    VERIFIED = "Verified"
    NEEDS_REVIEW = "Needs_Review"
    FLAGGED_NOT_FOUND = "Flagged_Not_Found"
    FLAGGED_ERROR = "Flagged_Error"


# 2. Table 1: Variants (The Products)
class Variants(SQLModel, table=True):
    variant_id: Optional[int] = Field(default=None, primary_key=True)
    model_name: str = Field(index=True)
    variant_name: str
    
    spec_jobs: list["SpecJob"] = Relationship(back_populates="variant")


# 3. Table 2: SpecJob (The "To-Do List")
class SpecJob(SQLModel, table=True):
    spec_job_id: Optional[int] = Field(default=None, primary_key=True)
    spec_name: str = Field(index=True)
    
    spec_status: SpecStatus = Field(default=SpecStatus.PENDING, index=True)
    spec_final_value: Optional[str] = Field(default=None)
    
    variant_id: int = Field(foreign_key="variants.variant_id")
    variant: Variants = Relationship(back_populates="spec_jobs")
    
    evidence: list["Evidence"] = Relationship(back_populates="spec_job")
    

# 4. Table 3: Evidence (The Findings)
class Evidence(SQLModel, table=True):
    evidence_id: Optional[int] = Field(default=None, primary_key=True)
    source_url: str
    extracted_value_json: str
    context_text: Optional[str] = Field(default=None) # The snippet of text used by LLM
    confidence_score: Optional[float] = Field(default=0.0) # LLM confidence
    cleaned_html_snapshot: Optional[str] = Field(default=None)
    
    spec_job_id: int = Field(foreign_key="specjob.spec_job_id")
    spec_job: SpecJob = Relationship(back_populates="evidence")


# 5. NEW Table 4: DomainCache (Our Playwright Cache)
class DomainCache(SQLModel, table=True):
    """
    Stores whether a domain requires a JS-enabled scraper (Playwright).
    """
    domain_id: Optional[int] = Field(default=None, primary_key=True)
    # We will index this for fast lookups
    domain_name: str = Field(unique=True, index=True) 
    requires_js: bool = Field(default=False)