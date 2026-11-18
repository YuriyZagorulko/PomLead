from enum import StrEnum


class LeadStatus(StrEnum):
    NEW = "new"
    RESEARCHING = "researching"
    QUALIFIED = "qualified"
    CONTACTED = "contacted"
    REPLIED = "replied"
    INTERESTED = "interested"
    NOT_INTERESTED = "not_interested"
    DO_NOT_CONTACT = "do_not_contact"


class EmailStatus(StrEnum):
    UNKNOWN = "unknown"
    PUBLIC = "public"
    PROVIDER_DISCOVERED = "provider_discovered"
    INFERRED = "inferred"
    VERIFIED = "verified"
    VALID = "valid"
    INVALID = "invalid"
    RISKY = "risky"
    BOUNCED = "bounced"
    SUPPRESSED = "suppressed"


class VerificationStatus(StrEnum):
    VALID = "valid"
    INVALID = "invalid"
    ACCEPT_ALL = "accept_all"
    CATCH_ALL = "catch_all"
    RISKY = "risky"
    UNKNOWN = "unknown"
    ERROR = "error"


class NormalizedRole(StrEnum):
    FOUNDER = "founder"
    CO_FOUNDER = "co_founder"
    CEO = "ceo"
    CTO = "cto"
    COO = "coo"
    HEAD_OF_ENGINEERING = "head_of_engineering"
    VP_ENGINEERING = "vp_engineering"
    HEAD_OF_PRODUCT = "head_of_product"
    VP_PRODUCT = "vp_product"
    MANAGING_DIRECTOR = "managing_director"
    CPO = "chief_product_officer"
    OTHER = "other"


DEFAULT_TARGET_ROLES = [
    NormalizedRole.FOUNDER,
    NormalizedRole.CO_FOUNDER,
    NormalizedRole.CEO,
    NormalizedRole.CTO,
    NormalizedRole.COO,
    NormalizedRole.HEAD_OF_ENGINEERING,
    NormalizedRole.VP_ENGINEERING,
    NormalizedRole.HEAD_OF_PRODUCT,
    NormalizedRole.VP_PRODUCT,
    NormalizedRole.MANAGING_DIRECTOR,
    NormalizedRole.CPO,
]


class IntegrationKind(StrEnum):
    OPENAI = "openai"
    SEARCH_API = "search_api"
    HUNTER = "hunter"
    APOLLO = "apollo"
    SNOV = "snov"
    PROSPEO = "prospeo"
    EMAIL_VERIFICATION = "email_verification"
    EMAIL_SENDING = "email_sending"


INTEGRATION_LABELS: dict[IntegrationKind, str] = {
    IntegrationKind.OPENAI: "OpenAI",
    IntegrationKind.SEARCH_API: "Legacy search API (optional)",
    IntegrationKind.HUNTER: "Hunter.io",
    IntegrationKind.APOLLO: "Apollo",
    IntegrationKind.SNOV: "Snov.io",
    IntegrationKind.PROSPEO: "Prospeo",
    IntegrationKind.EMAIL_VERIFICATION: "Email Verification",
    IntegrationKind.EMAIL_SENDING: "Email Sending (SMTP/SES)",
}


class EnrichmentStatus(StrEnum):
    NOT_ENRICHED = "not_enriched"
    IN_PROGRESS = "in_progress"
    PARTIAL = "partially_enriched"
    ENRICHED = "enriched"
    NO_PUBLIC_CONTACTS = "no_public_contacts_found"
    NEEDS_REVIEW = "needs_review"
    FAILED = "failed"


class LinkedInVerificationStatus(StrEnum):
    VERIFIED = "verified"
    LIKELY = "likely"
    UNVERIFIED = "unverified"
    UNAVAILABLE = "unavailable"


class DiscoveryJobStatus(StrEnum):
    PENDING = "pending"
    QUEUED = "queued"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class DiscoverySourceType(StrEnum):
    AGENCY_CASE_STUDY = "agency_case_study"
    AGENCY_PORTFOLIO = "agency_portfolio"
    CUSTOMER_STORIES = "customer_stories"
    COMPANY_DIRECTORY = "company_directory"
    SEARCH_ENGINE = "search_engine"
    MANUAL_URL = "manual_url"


DISCOVERY_SOURCE_LABELS: dict[DiscoverySourceType, str] = {
    DiscoverySourceType.AGENCY_CASE_STUDY: "Agency case studies",
    DiscoverySourceType.AGENCY_PORTFOLIO: "Agency portfolios",
    DiscoverySourceType.CUSTOMER_STORIES: "Customer stories & testimonials",
    DiscoverySourceType.COMPANY_DIRECTORY: "Public company directories",
    DiscoverySourceType.SEARCH_ENGINE: "Search engine results",
    DiscoverySourceType.MANUAL_URL: "Manual seed URLs",
}
