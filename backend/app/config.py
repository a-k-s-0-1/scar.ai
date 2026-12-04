"""Configuration management using pydantic-settings."""

import json
from functools import lru_cache

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# Shipped default key. Development tolerates it (and a missing header) so a fresh
# clone runs without setup; any other environment refuses to start with it.
# ``verify_service_key`` still accepts this key in development.
DEV_DEFAULT_API_KEY = "dev_api_key_jev_ikf_2026"


class Settings(BaseSettings):
    """Application settings loaded from environment variables and .env file."""

    model_config = SettingsConfigDict(
        env_file=(".env", "backend/.env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # API Security
    API_KEY: str = Field(
        default=DEV_DEFAULT_API_KEY,
        description="API Key for X-API-Key header verification",
    )
    ENVIRONMENT: str = Field(
        default="development",
        description="Runtime environment: development, staging, production",
    )
    LOG_LEVEL: str = Field(default="INFO", description="Logging level")

    # Search API
    TAVILY_API_KEY: str = Field(default="", description="Tavily Search API key")

    # LLM Router Resilience
    LLM_MAX_CONCURRENT_CALLS: int = Field(
        default=2,
        ge=1,
        le=16,
        description="Shared ceiling on simultaneous LLM calls across sessions",
    )
    LLM_RETRY_ATTEMPTS: int = Field(
        default=3,
        ge=1,
        le=6,
        description="Attempts per LLM task when providers report rate limits",
    )

    # Per-session LLM budget. A runaway loop is expensive on free tiers, so each
    # session gets its own call ceiling, concurrency slot and context allowance
    # on top of the global gate.
    LLM_MAX_CALLS_PER_SESSION: int = Field(
        default=150,
        ge=1,
        le=5000,
        description="Hard ceiling on LLM calls one session may spend",
    )
    LLM_MAX_CONCURRENT_CALLS_PER_SESSION: int = Field(
        default=1,
        ge=1,
        le=8,
        description="Simultaneous LLM calls allowed for a single session",
    )
    LLM_CONTEXT_CHAR_BUDGET: int = Field(
        default=600_000,
        ge=10_000,
        description="Approximate prompt+completion characters one session may send",
    )

    # Adaptive routing (V2 2.5). The task picks the starting tier; these knobs decide
    # when a session may pay for the expensive one and how long a provider that just
    # failed is skipped before it is tried again.
    LLM_FAST_TIER_ENABLED: bool = Field(
        default=True,
        description="Offer the small, cheap fast tier first for classification tasks",
    )
    LLM_BUDGET_PRESSURE_THRESHOLD: float = Field(
        default=0.8,
        ge=0.1,
        le=1.0,
        description="Fraction of the call or context budget at which routing conserves",
    )
    LLM_PROVIDER_COOLDOWN_SECONDS: int = Field(
        default=60,
        ge=0,
        le=3600,
        description="How long a tier that just failed is skipped; doubles on repeat",
    )
    LLM_PROVIDER_COOLDOWN_MAX_SECONDS: int = Field(
        default=600,
        ge=0,
        le=7200,
        description="Ceiling for the doubling provider cooldown",
    )
    LLM_COMPLEXITY_CHAR_HINT: int = Field(
        default=4000,
        ge=100,
        description="Prompt size at which extraction escalates to the deep tier",
    )

    # HTTP request budgets per API key (in-process sliding window).
    HTTP_RATE_LIMIT_ENABLED: bool = Field(
        default=True, description="Enable request rate limiting on research endpoints"
    )
    HTTP_RATE_LIMIT_STARTS_PER_MINUTE: int = Field(
        default=6,
        ge=1,
        description="New research sessions a single key may start per minute",
    )
    HTTP_RATE_LIMIT_REQUESTS_PER_MINUTE: int = Field(
        default=120,
        ge=1,
        description="Read/stop requests a single key may make per minute",
    )

    # LLM Router Settings
    GEMINI_API_KEY: str = Field(
        default="", description="Google AI Studio Gemini API key (Tier 2/3)"
    )
    GROQ_API_KEY: str = Field(
        default="", description="Groq API key (Tier 3 reasoning & reports)"
    )
    GEMINI_MODEL: str = Field(
        default="gemini-3.8-flash",
        description="Gemini model for the bulk tier; swap it when a model is capacity-limited",
    )
    GROQ_MODEL: str = Field(
        default="openai/gpt-oss-120b",
        description="Groq model for the deep tier",
    )
    GROQ_FAST_MODEL: str = Field(
        default="llama-3.1-8b-instant",
        description="Groq model for the fast tier (must differ from GROQ_MODEL)",
    )

    # Long-term memory (V2 2.1). Cross-session knowledge is what lets a later run
    # start from what earlier runs learned instead of from nothing.
    MEMORY_ENABLED: bool = Field(
        default=True, description="Persist and recall knowledge across sessions"
    )
    MEMORY_MAX_ITEMS: int = Field(
        default=2000,
        ge=10,
        le=100_000,
        description="Cap on stored memory items; the lowest-weight ones are forgotten first",
    )
    MEMORY_RECALL_LIMIT: int = Field(
        default=8, ge=1, le=50, description="Items recalled per query"
    )
    MEMORY_HALF_LIFE_DAYS: int = Field(
        default=180,
        ge=1,
        description="Half-life of a memory item's weight while it is never reused",
    )
    MEMORY_MIN_WEIGHT: float = Field(
        default=0.05,
        ge=0.0,
        le=1.0,
        description="Weight below which an unused item is forgotten",
    )
    MEMORY_EMBEDDINGS_ENABLED: bool = Field(
        default=True,
        description="Use remote embeddings for semantic recall; lexical scoring is the fallback",
    )
    GEMINI_EMBEDDING_MODEL: str = Field(
        default="gemini-embedding-001",
        description="Gemini embedding model used for memory recall",
    )

    # Offline learning (V2 2.3 – 2.9). JEV remains the production decision maker
    # throughout V2; these flags only govern data collection and whether the learned
    # policy is *asked* what it would have done (never executed).
    RL_TRAJECTORY_ENABLED: bool = Field(
        default=True,
        description="Persist one state/action/reward/next-state transition per iteration",
    )
    RL_SHADOW_ENABLED: bool = Field(
        default=True,
        description="Record what the offline policy would have done, without executing it",
    )
    RL_POLICY_MIN_SAMPLES: int = Field(
        default=10,
        ge=1,
        description="Transitions below which the offline policy defers to JEV",
    )
    RL_POLICY_SHRINKAGE: float = Field(
        default=2.0,
        ge=0.0,
        le=100.0,
        description="Bayesian pseudo-count pulling context estimates toward the global mean",
    )
    RL_DATASET_MAX_TRANSITIONS: int = Field(
        default=5000,
        ge=10,
        le=200_000,
        description="Ceiling on transitions loaded into one offline dataset",
    )
    #: Self-learning: every completed run is folded into the owner's policy and the
    #: shared global policy, so the next run starts from what this one learnt.
    RL_ONLINE_TRAINING: bool = Field(
        default=True,
        description="Incrementally train the user and global policies after each run",
    )
    #: ``shadow`` records the learned recommendation and never acts on it. ``hybrid``
    #: lets the learned policy choose, but only for executable actions and only when
    #: the chosen cell has enough support; JEV keeps timeout, budget, plateau and
    #: contradiction rules.
    RL_DECISION_MODE: str = Field(
        default="hybrid",
        pattern="^(shadow|hybrid)$",
        description="Whether a confident learned policy may choose the next action",
    )
    RL_POLICY_SUPPORT_THRESHOLD: int = Field(
        default=3,
        ge=1,
        description="Matching transitions a learned action needs before it may decide",
    )
    RL_POLICY_HISTORY: int = Field(
        default=10,
        ge=2,
        le=200,
        description="Policy versions kept per scope; older ones are pruned",
    )

    # HTTP request budget for the auth endpoints, which are the only ones a
    # caller can hit without a credential.
    HTTP_RATE_LIMIT_AUTH_PER_MINUTE: int = Field(
        default=10, ge=1, description="Auth requests a single client IP may make"
    )
    #: ``X-Forwarded-For`` is trivially spoofable when the API is reachable
    #: directly, so it is only trusted behind a proxy that overwrites it.
    #: Otherwise every client could rotate the header and dodge the auth limit.
    TRUST_FORWARDED_FOR: bool = Field(
        default=False,
        description="Derive the client IP from X-Forwarded-For (trusted proxy only)",
    )

    # Accounts and sessions (subscription.md §6)
    AUTH_SESSION_TTL_DAYS: int = Field(
        default=30, ge=1, description="How long a login token stays valid"
    )
    AUTH_PASSWORD_MIN_LENGTH: int = Field(
        default=8, ge=6, le=128, description="Shortest accepted signup password"
    )
    STARTER_PACK_BASIC: int = Field(
        default=3, ge=0, description="Basic credits granted once at signup"
    )
    STARTER_PACK_STANDARD: int = Field(
        default=1, ge=0, description="Standard credits granted once at signup"
    )
    STARTER_PACK_DEEP: int = Field(
        default=1, ge=0, description="Deep credits granted once at signup"
    )

    # Payments (subscription.md §7.6). ``disabled`` hides buying, ``dev`` is the
    # simulator a fresh clone can use, ``razorpay`` is the live gateway.
    PAYMENT_PROVIDER: str = Field(
        default="dev", description="disabled, dev or razorpay"
    )
    RAZORPAY_KEY_ID: str = Field(default="", description="Razorpay key id")
    RAZORPAY_KEY_SECRET: str = Field(
        default="", description="Razorpay key secret used to verify signatures"
    )
    RAZORPAY_WEBHOOK_SECRET: str = Field(
        default="", description="Razorpay webhook signing secret"
    )
    RAZORPAY_API_URL: str = Field(
        default="https://api.razorpay.com", description="Razorpay API base URL"
    )
    PAYMENT_CURRENCY: str = Field(default="INR", description="Checkout currency")
    PAYMENT_TIMEOUT_SECONDS: float = Field(
        default=10.0, ge=1.0, le=60.0, description="Payment provider HTTP timeout"
    )

    # Unit prices keep every package valuation in one place; they are stored and
    # charged in paise so no float ever touches money.
    CREDIT_UNIT_PRICE_PAISE_BASIC: int = Field(default=80, ge=1)
    CREDIT_UNIT_PRICE_PAISE_STANDARD: int = Field(default=200, ge=1)
    CREDIT_UNIT_PRICE_PAISE_DEEP: int = Field(default=400, ge=1)

    # Database & Cache
    DATABASE_URL: str = Field(
        default="sqlite+aiosqlite:///./research_agent.db",
        description="Async database connection string",
    )
    REDIS_URL: str = Field(
        default="redis://localhost:6379", description="Redis connection string"
    )

    # CORS
    CORS_ORIGINS: list[str] | str = Field(
        default=["http://localhost:3000", "http://127.0.0.1:3000"],
        description="Allowed CORS origins",
    )

    @model_validator(mode="after")
    def validate_service_key(self) -> "Settings":
        """Refuse to start a non-development deployment with the shipped key.

        ``verify_service_key`` lets development accept a missing header so a fresh
        clone runs with no setup. That tolerance is only safe when the operator
        chose it: outside development, an empty or default key would silently grant
        the service identity (which sees every session) to any anonymous caller.

        The environment name is normalised here too, so ``PRODUCTION`` cannot slip
        past the ``== "development"`` checks as a non-development value with the
        default key still accepted elsewhere.
        """
        self.ENVIRONMENT = self.ENVIRONMENT.strip().lower()
        if self.ENVIRONMENT != "development" and (
            not self.API_KEY.strip() or self.API_KEY == DEV_DEFAULT_API_KEY
        ):
            raise ValueError(
                "API_KEY must be set to a non-default value when "
                f"ENVIRONMENT is '{self.ENVIRONMENT}'."
            )
        return self

    @model_validator(mode="after")
    def validate_payment_configuration(self) -> "Settings":
        """Refuse a payment configuration the code cannot honour.

        ``dev`` exists so a fresh clone can exercise buying without Razorpay
        credentials. Allowing it outside development would put a simulator in
        front of real users, and missing Razorpay keys would fail every checkout
        at the provider instead of at startup.
        """
        provider = self.PAYMENT_PROVIDER.strip().lower()
        if provider not in {"disabled", "dev", "razorpay"}:
            raise ValueError(
                "PAYMENT_PROVIDER must be one of: disabled, dev, razorpay "
                f"(got '{self.PAYMENT_PROVIDER}')."
            )
        if provider == "dev" and self.ENVIRONMENT != "development":
            raise ValueError(
                "PAYMENT_PROVIDER=dev is only allowed when ENVIRONMENT=development."
            )
        if provider == "razorpay" and not (
            self.RAZORPAY_KEY_ID and self.RAZORPAY_KEY_SECRET
        ):
            raise ValueError(
                "PAYMENT_PROVIDER=razorpay requires RAZORPAY_KEY_ID and "
                "RAZORPAY_KEY_SECRET."
            )
        self.PAYMENT_PROVIDER = provider
        return self

    @model_validator(mode="after")
    def validate_groq_tiers_distinct(self) -> "Settings":
        """Keep the fast and deep Groq tiers on different models.

        Both tiers share one key, and each tier's health and fallback is tracked by
        tier. Pointing both at one model makes the "fast" tier a duplicate of the
        deep tier, so the fallback ladder would retry the same model for no gain.
        """
        if self.GROQ_FAST_MODEL.strip() == self.GROQ_MODEL.strip():
            raise ValueError(
                "GROQ_FAST_MODEL and GROQ_MODEL must name different models "
                f"(both are '{self.GROQ_MODEL}')."
            )
        return self

    @field_validator("CORS_ORIGINS", mode="before")
    @classmethod
    def parse_cors_origins(cls, v: str | list[str]) -> list[str]:
        """Accept a JSON list, a comma-separated string, or an already-parsed list."""
        if isinstance(v, list):
            return [str(item) for item in v]
        try:
            parsed = json.loads(v)
        except json.JSONDecodeError:
            return [s.strip() for s in v.split(",") if s.strip()]
        if isinstance(parsed, list):
            return [str(item) for item in parsed]
        return [s.strip() for s in v.split(",") if s.strip()]


@lru_cache
def get_settings() -> Settings:
    """Return cached Settings instance."""
    return Settings()
