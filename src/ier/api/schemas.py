"""Pydantic response models. Research labels only: no order, side, quantity or price fields."""
from __future__ import annotations

from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

SIGNAL_LABEL = "research signal — not an order or investment advice"


class AgentNodeOut(BaseModel):
    id: int
    tier: int
    name: str
    status: str = Field(description=(
        "running | failed | degraded (a descendant failed) | blocked (queued, waiting for an "
        "unfinished parent job) | queued | completed | idle"))
    current_task: str | None
    last_run: datetime | None
    cost_today: float
    children: list["AgentNodeOut"]


class TreeOut(BaseModel):
    last_event_id: int   # resume the stream with Last-Event-ID: <this>
    tree: AgentNodeOut


class SummaryOut(BaseModel):
    queue_depth: int
    compute_tokens_today: int
    compute_model_seconds_today: float
    failures_today: int
    last_event_id: int


class MinutePoint(BaseModel):
    t: datetime
    started: int
    completed: int
    failed: int


class HourPoint(BaseModel):
    t: datetime
    tokens: int
    model_seconds: float


class RecentFailure(BaseModel):
    event_id: int
    agent_id: int
    created_at: datetime | None
    error: str | None


class MetricsOut(BaseModel):
    """Chart data for the fleet dashboard. Series are dense (zero-filled), oldest first."""
    events_by_minute: list[MinutePoint]   # last 60 minutes
    tokens_by_hour: list[HourPoint]       # last 24 hours
    jobs_by_status: dict[str, int]        # queued | running | done | failed
    recent_failures: list[RecentFailure]  # newest first, at most 10
    last_event_id: int


class AgentCost(BaseModel):
    cost_today: float
    event_cost_total: float
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int
    model_seconds: float


class LastOutput(BaseModel):
    event_id: int
    created_at: datetime | None
    payload: Any


class LastError(BaseModel):
    event_id: int
    created_at: datetime | None
    message: str | None
    payload: Any


class AgentDetail(BaseModel):
    id: int
    tier: int
    tier_name: str
    role: str
    name: str
    parent_id: int | None
    scope_sector: str | None
    isin: str | None
    status: str
    current_task: str | None
    last_run: datetime | None
    rerunnable: bool
    cost: AgentCost
    last_output: LastOutput | None
    last_error: LastError | None


class EventOut(BaseModel):
    id: int
    agent_id: int
    kind: str
    payload: Any
    cost: float
    created_at: datetime | None


class EventsOut(BaseModel):
    events: list[EventOut]


class RerunOut(BaseModel):
    job_id: int
    agent_id: int
    already_queued: bool
    event_id: int | None


class Freshness(BaseModel):
    as_of: date | None
    age_days: int | None
    stale: bool


class FactOut(BaseModel):
    id: int
    metric: str
    value: float
    unit: str | None
    period: str
    as_of: date | None
    conflict: bool


class SourceOut(BaseModel):
    id: int
    url: str
    type: str
    tier: int
    publish_date: date | None
    fetched_at: datetime | None


class EvidenceOut(BaseModel):
    claim_type: str
    claim_ref: str | None
    fact: FactOut | None
    chunk_id: int | None
    source: SourceOut | None


class FindingsOut(BaseModel):
    scorecard_id: int
    long_term_score: float | None
    short_term_score: float | None
    confidence: str | None
    sub_scores: Any
    benefits: Any
    risks: Any
    red_flags: Any


class RuleInputs(BaseModel):
    rules_version: str | None
    scorecard_run_date: date | None
    scorecard_inputs: dict[str, Any]
    latest_run_inputs: Any


class RunHistoryItem(BaseModel):
    run_log_id: int
    run_id: str | None
    role: str | None
    model_version: str | None
    status: str | None
    created_at: datetime | None
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int
    model_seconds: float


class AnalystOut(BaseModel):
    agent_id: int
    role: str
    name: str
    isin: str | None
    findings: FindingsOut | None
    confidence: str | None
    rules_version: str | None
    freshness: Freshness
    evidence: list[EvidenceOut]
    run_history: list[RunHistoryItem]
    rule_inputs: RuleInputs


class SignalOut(BaseModel):
    isin: str
    name: str
    sector: str | None
    industry: str | None
    rating: str
    reasons: list[str]
    confidence: str | None
    rules_version: str
    as_of: date
    age_days: int | None
    stale: bool
    label: str = SIGNAL_LABEL


class StockItem(BaseModel):
    isin: str
    name: str
    nse_code: str | None
    bse_code: str | None
    sector: str | None
    industry: str | None
    cap_class: str | None = None
    # Price-based algorithm composites (no filings or LLM); None until prices have been scored.
    price_long_score: float | None = None
    price_short_score: float | None = None
    last_close: float | None = None
    chg_1d_pct: float | None = None
    chg_1m_pct: float | None = None
    long_term_score: float | None
    short_term_score: float | None
    confidence: str | None
    rules_version: str | None
    as_of: date | None
    age_days: int | None
    stale: bool
    rating: str | None
    label: str = SIGNAL_LABEL


class WatchlistItemOut(StockItem):
    added_at: datetime
    previous_rating: str | None = None
    change: Literal["improved", "worsened", "unchanged"] = "unchanged"


class WatchlistOut(BaseModel):
    items: list[WatchlistItemOut]


class Credentials(BaseModel):
    email: str
    password: str


class SignupIn(Credentials):
    accepted_terms: bool = False


class UserOut(BaseModel):
    id: int
    email: str
    whatsapp_number: str | None = None
    digest_opt_in: bool = False
    email_digest_opt_in: bool = False
    role: Literal["customer", "admin"] = "customer"


class WhatsAppSettings(BaseModel):
    number: str = ""
    opt_in: bool = False


class SessionOut(BaseModel):
    token: str
    user: UserOut


class OkOut(BaseModel):
    ok: bool = True


class WatchingOut(BaseModel):
    isin: str
    watching: bool


class StockDetail(StockItem):
    agent_id: int | None
    sub_scores: Any = None
    benefits: Any = None
    risks: Any = None
    red_flags: Any = None
    signal: SignalOut | None


class _ListMeta(BaseModel):
    count: int
    stale_threshold_days: int
    stale_threshold_status: str  # "PLACEHOLDER" until the threshold is reviewed


class HistoryPoint(BaseModel):
    run_date: date
    long_term_score: float | None
    short_term_score: float | None
    confidence: str | None
    rating: str | None


class HistoryOut(_ListMeta):
    isin: str
    items: list[HistoryPoint]
    label: str = SIGNAL_LABEL


class CorporateLinkOut(BaseModel):
    relation: str
    related_name: str
    ownership_pct: float | None
    note: str | None
    source_url: str | None


class CorporateEventOut(BaseModel):
    kind: str
    status: str
    title: str
    event_date: date | None
    source_url: str | None


class CorporateOut(BaseModel):
    isin: str
    status: str
    links: list[CorporateLinkOut]
    events: list[CorporateEventOut]


class MarketEventOut(BaseModel):
    isin: str
    name: str
    sector: str | None
    kind: str
    status: str
    title: str
    event_date: date | None
    source_url: str | None


class MarketEventsOut(BaseModel):
    items: list[MarketEventOut]


class Driver(BaseModel):
    metric: str
    sub_score: str
    horizon: str
    value: float
    benchmark: float
    benchmark_source: str
    comparison: str
    score: float
    weight: float
    effect: float  # points added to (or taken from) the horizon score, relative to a neutral 50


class MissingDriver(BaseModel):
    metric: str


class SubScoreChange(BaseModel):
    name: str
    previous: float
    current: float
    delta: float


class DriverChanges(BaseModel):
    run_date: date
    previous_run_date: date
    long_delta: float | None
    short_delta: float | None
    sub_scores: list[SubScoreChange]


class DriversOut(BaseModel):
    isin: str
    rules_version: str
    long_term: float | None
    short_term: float | None
    drivers: list[Driver]
    missing: list[MissingDriver]
    notes: list[str]
    changes: DriverChanges | None
    label: str = SIGNAL_LABEL


class IndexPoint(BaseModel):
    day: date
    value: float


class MarketIndexOut(BaseModel):
    cap: str
    series: str
    note: str
    points: list[IndexPoint]


class StocksOut(_ListMeta):
    items: list[StockItem]


class SignalsOut(_ListMeta):
    items: list[SignalOut]
    label: str = SIGNAL_LABEL


class SectorItem(BaseModel):
    sector: str
    industries: list[str]
    stock_count: int
    scored_count: int
    avg_long_term_score: float | None
    avg_short_term_score: float | None
    confidence: str | None            # weakest confidence among the sector's stocks
    confidence_counts: dict[str, int]
    signal_counts: dict[str, int]
    rules_version: str | None         # latest; all distinct versions in rules_versions
    rules_versions: list[str]
    as_of: date | None                # OLDEST latest-scorecard date among scored stocks
    age_days: int | None
    stale: bool
    label: str = SIGNAL_LABEL


class SectorsOut(_ListMeta):
    items: list[SectorItem]
    label: str = SIGNAL_LABEL


class SourceOut(BaseModel):
    id: str
    segment: str
    name: str
    kind: str
    terms: str | None = None
    refresh_minutes: int = 0
    status: str
    detail: str | None = None
    last_checked_at: datetime | None = None
    last_ok_at: datetime | None = None
    count: int | None = None
    latest: Any = None


class SegmentOut(BaseModel):
    id: str
    name: str
    note: str | None = None
    connected: int
    total: int
    sources: list[SourceOut]


class SourcesOut(BaseModel):
    segments: list[SegmentOut]
    connected: int
    total: int
    affects_score: bool
    note: str


# --- algorithm library -------------------------------------------------------------------

class AlgoInfo(BaseModel):
    id: str
    name: str
    family: str
    horizon: str
    min_history: int
    description: str
    band: list[float] | None = Field(None, description="PLACEHOLDER: value that scores 0, value that scores 100")
    has_chart: bool


class AlgoCatalogue(BaseModel):
    items: list[AlgoInfo]
    count: int
    blend_weight: float
    max_blend_weight: float
    notes: list[str] = []
    macro_sectors: list[str] = []


class AlgoCompositeOut(BaseModel):
    long: float | None
    short: float | None
    confidence: float
    agreement: float | None
    n_available: int
    n_total: int


class AlgoScoreOut(BaseModel):
    algo_id: str
    name: str
    family: str
    horizon: str
    score: float | None
    value: float | None
    reason: str
    as_of: date


class AlgoPair(BaseModel):
    long: float | None
    short: float | None


class AlgoBlendOut(AlgoPair):
    weight: float | None


class StockAlgosOut(BaseModel):
    isin: str
    as_of: date | None
    age_days: int | None
    stale: bool
    composite: AlgoCompositeOut | None
    rules: AlgoPair
    with_algorithms: AlgoBlendOut
    items: list[AlgoScoreOut]
    label: str = SIGNAL_LABEL


class SectorAlgoItem(BaseModel):
    isin: str
    name: str
    as_of: date | None
    composite: AlgoCompositeOut | None
    family_scores: dict[str, float | None]


class SectorAlgosOut(BaseModel):
    macro_sector: str
    items: list[SectorAlgoItem]
    count: int
    label: str = SIGNAL_LABEL


class UniverseItem(BaseModel):
    isin: str
    name: str
    macro_sector: str | None
    score: float | None
    value: float | None
    reason: str
    as_of: date


class UniverseOut(BaseModel):
    algo: AlgoInfo
    items: list[UniverseItem]
    count: int
    label: str = SIGNAL_LABEL


class ChartOut(BaseModel):
    dates: list[str]
    panels: list[dict[str, Any]]
    markers: list[dict[str, Any]]
    caption: str
    as_of: str | None = None


class EmailDigestSettings(BaseModel):
    opt_in: bool


class BrokerIn(BaseModel):
    api_key: str
    api_secret: str


class BrokerSessionIn(BaseModel):
    redirect: str


class BrokerOut(BaseModel):
    vault_ready: bool
    linked: bool
    api_key_hint: str | None = None
    session_active: bool = False
    session_expires: datetime | None = None
    login_url: str | None = None


class PortfolioOut(BaseModel):
    """The person's own Zerodha account, shown read-only. Rows are passed through as built."""
    label: str
    as_of: str | datetime | None = None
    holdings: list[dict] = []
    positions: list[dict] = []
    activity: list[dict] = []
    totals: dict = {}


class InvLevel(BaseModel):
    id: str
    label: str
    value: float
    distance_pct: float          # level versus the last close, in percent (negative = below the close)


class InvPrice(BaseModel):
    as_of: str | None
    close: float | None
    levels: list[InvLevel]
    review_level: InvLevel | None
    status: str                  # above | below_all | no_data
    note: str


class InvStrength(BaseModel):
    metric: str
    sub_score: str
    value: float
    benchmark: float
    effect: float
    turns_when: str              # "falls below" or "rises above" the benchmark
    gap: float


class InvFlag(BaseModel):
    metric: str
    rule: str                    # e.g. "above 25"
    threshold: float
    value: float | None
    triggered: bool


class InvalidationOut(BaseModel):
    isin: str
    price: InvPrice
    long_term: list[InvStrength]
    red_flags: list[InvFlag]
    label: str = SIGNAL_LABEL


class PriceReadOut(BaseModel):
    isin: str
    as_of: str | None
    close: float | None
    status: str                          # ok | short_history | no_data
    trend: dict[str, Any] | None
    returns: dict[str, float | None]
    range: dict[str, Any] | None
    drawdown_pct: float | None
    volatility: dict[str, Any] | None
    volume: dict[str, Any] | None
    lines: list[str]
    note: str
    label: str = SIGNAL_LABEL


class PlanPick(BaseModel):
    isin: str
    name: str
    sector: str
    price: float
    shares: int
    amount: float
    weight_pct: float
    long_term_score: float
    confidence: str
    reasons: list[str] = []
    cautions: list[str] = []


class PlanSector(BaseModel):
    sector: str
    candidates: int
    picked: int
    note: str


class ForecastRange(BaseModel):
    days: int
    low_68: float
    high_68: float
    low_95: float
    high_95: float


class ForecastItem(BaseModel):
    isin: str
    name: str
    sector: str | None = None
    rating: str | None = None
    status: str
    close: float | None = None
    daily_move_pct: float | None = None
    trend: str | None = None
    long_term_score: float | None = None
    short_term_score: float | None = None
    recent: list[float] = []
    ranges: list[ForecastRange] = []


class ForecastDay(BaseModel):
    day: int
    low_68: float
    high_68: float
    low_95: float
    high_95: float


class ForecastPoint(BaseModel):
    day: str
    close: float


class ForecastDetail(BaseModel):
    isin: str
    name: str
    sector: str | None = None
    rating: str | None = None
    status: str
    close: float | None = None
    daily_move_pct: float | None = None
    trend: str | None = None
    long_term_score: float | None = None
    short_term_score: float | None = None
    label: str
    history: list[ForecastPoint] = []
    cone: list[ForecastDay] = []
    ranges: list[ForecastRange] = []


class ForecastOut(BaseModel):
    label: str
    items: list[ForecastItem]


class PlanWeek(BaseModel):
    isin: str
    name: str
    status: str
    text: str


class PlanCheckItem(BaseModel):
    id: str
    ok: bool
    text: str


class PlanCheck(BaseModel):
    status: str
    items: list[PlanCheckItem]


class PlanOut(BaseModel):
    label: str
    amount: float
    cash_reserved: float
    investable: float
    invested: float
    cash_left: float
    picks: list[PlanPick]
    sectors: list[PlanSector]
    notes: list[str]
    filters: list[str]
    week: list[PlanWeek] = []
    check: PlanCheck | None = None


class CandleOut(BaseModel):
    day: date
    open: float
    high: float
    low: float
    close: float
    volume: float | None = None


class CandlesOut(BaseModel):
    isin: str
    label: str = SIGNAL_LABEL
    status: Literal["ok", "no_data"]
    as_of: date | None = None
    candles: list[CandleOut]
