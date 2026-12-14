from __future__ import annotations

import re
from enum import Enum
from typing import Any, Dict, Generic, List, Optional, TypeVar, Union
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

T = TypeVar("T")

# ─── Enums ────────────────────────────────────────────────────────────────────


class Tool(str, Enum):
    WEB = "web"
    HACKERNEWS = "hackernews"
    REDDIT = "reddit"
    WIKIPEDIA = "wikipedia"
    TWITTER = "twitter"
    ARXIV = "arxiv"


class WebTool(str, Enum):
    WEB = "web"
    HACKERNEWS = "hackernews"
    REDDIT = "reddit"
    WIKIPEDIA = "wikipedia"
    ARXIV = "arxiv"


class DateFilter(str, Enum):
    PAST_24_HOURS = "PAST_24_HOURS"
    PAST_2_DAYS = "PAST_2_DAYS"
    PAST_WEEK = "PAST_WEEK"
    PAST_2_WEEKS = "PAST_2_WEEKS"
    PAST_MONTH = "PAST_MONTH"
    PAST_2_MONTHS = "PAST_2_MONTHS"
    PAST_YEAR = "PAST_YEAR"
    PAST_2_YEARS = "PAST_2_YEARS"


class ResultType(str, Enum):
    ONLY_LINKS = "ONLY_LINKS"
    LINKS_WITH_FINAL_SUMMARY = "LINKS_WITH_FINAL_SUMMARY"


class Sort(str, Enum):
    TOP = "Top"
    LATEST = "Latest"


class PeoplePlatform(str, Enum):
    X = "x"
    YOUTUBE = "youtube"
    LINKEDIN = "linkedin"
    TIKTOK = "tiktok"


class PeopleTaskStatus(str, Enum):
    QUEUED = "queued"
    RUNNING = "running"
    PAUSING = "pausing"
    PAUSED = "paused"
    CANCELLING = "cancelling"
    COMPLETED = "completed"
    PARTIAL = "partial"
    FAILED = "failed"
    CANCELLED = "cancelled"
    EXPIRED = "expired"


# Statuses after which a People Search task never changes again.
PEOPLE_TASK_ENDED_STATUSES = frozenset(
    {
        PeopleTaskStatus.COMPLETED.value,
        PeopleTaskStatus.PARTIAL.value,
        PeopleTaskStatus.FAILED.value,
        PeopleTaskStatus.CANCELLED.value,
        PeopleTaskStatus.EXPIRED.value,
    }
)


class PeopleCompletionReason(str, Enum):
    """Why a People Search ended (``PeopleTask.completion_reason``).

    ``COUNT_REACHED``: it found ``count`` profiles. ``ROUNDS_EXHAUSTED``: it ran
    every search it planned and found fewer. ``NO_CANDIDATES``: its searches
    found nobody to check. ``ZERO_QUALIFIED``: it checked the people its
    searches found and none fit. ``CANDIDATE_BUDGET``, ``COST_LIMIT`` and
    ``TIME_LIMIT``: a budget stopped it (see ``PeopleTask.coverage_limited``).
    ``CANCELLED``: it was cancelled. ``FAILED``: an error ended it.
    """

    COUNT_REACHED = "count_reached"
    ROUNDS_EXHAUSTED = "rounds_exhausted"
    NO_CANDIDATES = "no_candidates"
    ZERO_QUALIFIED = "zero_qualified"
    CANDIDATE_BUDGET = "candidate_budget"
    COST_LIMIT = "cost_limit"
    TIME_LIMIT = "time_limit"
    CANCELLED = "cancelled"
    FAILED = "failed"


class PeopleCriterionVerdict(str, Enum):
    """Verdict of one ``PeopleCriterionCheck``."""

    MET = "met"
    NOT_MET = "not_met"
    UNKNOWN = "unknown"


class PeopleEnrichment(str, Enum):
    """``Person.attributes["enrichment"]``: whether the profile was read after search."""

    OK = "ok"
    FAILED = "failed"


class PeopleEnrichmentError(str, Enum):
    """``Person.attributes["enrichment_error"]``: why the profile could not be read."""

    NOT_FOUND = "not_found"
    RATE_LIMITED = "rate_limited"
    TIMEOUT = "timeout"
    UPSTREAM_ERROR = "upstream_error"
    REQUEST_ERROR = "request_error"


class PeopleProfileSort(str, Enum):
    SCORE = "score"
    RECENT = "recent"
    AUDIENCE = "audience"


class PeopleExportFormat(str, Enum):
    CSV = "csv"
    JSONL = "jsonl"


class PeopleChannel(str, Enum):
    """Channels accepted by the ``has`` result filter."""

    EMAIL = "email"
    WEBSITE = "website"
    X = "x"
    LINKEDIN = "linkedin"
    INSTAGRAM = "instagram"
    YOUTUBE = "youtube"
    TIKTOK = "tiktok"


class CompanyTaskType(str, Enum):
    """``type`` filter of ``list_company_tasks``: Company Search or Company Enrich tasks."""

    SEARCH = "search"
    ENRICH = "enrich"


class CompanyRole(str, Enum):
    """Leaders a Company Search or Company Enrich looks for (``roles``).

    The API default is ``CEO``, ``FOUNDER``, ``CTO`` and ``CFO``. A managing
    director (Geschäftsführer) counts as ``CEO`` when ``CEO`` is asked for.
    """

    CEO = "ceo"
    FOUNDER = "founder"
    CTO = "cto"
    CFO = "cfo"
    COO = "coo"
    CMO = "cmo"
    PRESIDENT = "president"
    OWNER = "owner"
    MANAGING_DIRECTOR = "managing_director"


class CompanyRequirement(str, Enum):
    """What every delivered company must have (``CompanySearchFilters.require``).

    ``LINKEDIN`` is the company's LinkedIn page, ``LEADER`` one of the
    request's ``roles``, ``LEADER_EMAIL`` a leader with an email.
    """

    EMAIL = "email"
    PHONE = "phone"
    LINKEDIN = "linkedin"
    LEADER = "leader"
    LEADER_EMAIL = "leader_email"


class CompanyCompletionReason(str, Enum):
    """Why a Company Search or Company Enrich task ended (``CompanyTask.completion_reason``).

    The People Search reasons (see ``PeopleCompletionReason``) plus
    ``ALL_DOMAINS_PROCESSED``: a Company Enrich task, or a Company Search
    whose query names the only companies wanted with their websites, read
    every domain. ``COST_LIMIT``: a search without ``max_cost_usd`` cost more
    than the companies it found pay for, or a search with one spent it.
    """

    COUNT_REACHED = "count_reached"
    ALL_DOMAINS_PROCESSED = "all_domains_processed"
    ROUNDS_EXHAUSTED = "rounds_exhausted"
    NO_CANDIDATES = "no_candidates"
    ZERO_QUALIFIED = "zero_qualified"
    CANDIDATE_BUDGET = "candidate_budget"
    COST_LIMIT = "cost_limit"
    TIME_LIMIT = "time_limit"
    CANCELLED = "cancelled"
    FAILED = "failed"


class CompanyEmailStatus(str, Enum):
    """``CompanyEmailVerification.status``: the result of an email's checks.

    ``RISKY``: a catch-all domain, or no MX record but an A record.
    ``UNKNOWN``: nothing could confirm or refute it.
    """

    VALID = "valid"
    INVALID = "invalid"
    RISKY = "risky"
    UNKNOWN = "unknown"


class MonitorSource(str, Enum):
    """Where a monitor looks (``sources``). The API default is ``WEB`` and ``X``.

    ``INSTAGRAM`` and ``FACEBOOK`` only read watched accounts
    (``options.instagram.accounts``, ``options.facebook.pages``) and need at
    least one. ``META_ADS`` searches the Meta Ad Library by keyword.
    """

    WEB = "web"
    X = "x"
    REDDIT = "reddit"
    YOUTUBE = "youtube"
    THREADS = "threads"
    TIKTOK = "tiktok"
    INSTAGRAM = "instagram"
    FACEBOOK = "facebook"
    META_ADS = "meta_ads"


class MonitorInterval(str, Enum):
    """How often a monitor runs (``interval``). The API default is ``ONE_DAY``."""

    ONE_HOUR = "1h"
    THREE_HOURS = "3h"
    SIX_HOURS = "6h"
    TWELVE_HOURS = "12h"
    ONE_DAY = "1d"
    SEVEN_DAYS = "7d"


class MonitorEvent(str, Enum):
    """Webhook events (``webhook.events``). The API default is ``ITEMS_FOUND`` and ``RUN_FAILED``.

    ``ITEMS_FOUND``: a run kept at least one item. ``RUN_COMPLETED``: every
    completed run. ``RUN_FAILED``: a run failed. Test deliveries from
    ``test_monitor_webhook`` have type ``monitor.test``.
    """

    ITEMS_FOUND = "monitor.items.found"
    RUN_COMPLETED = "monitor.run.completed"
    RUN_FAILED = "monitor.run.failed"


class MonitorStatus(str, Enum):
    """``Monitor.status``. A paused monitor has no scheduled runs; a manual trigger still works."""

    ACTIVE = "active"
    PAUSED = "paused"


class MonitorRunStatus(str, Enum):
    """``MonitorRun.status``."""

    QUEUED = "queued"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


# Statuses after which a monitor run never changes again.
MONITOR_RUN_ENDED_STATUSES = frozenset(
    {
        MonitorRunStatus.COMPLETED.value,
        MonitorRunStatus.FAILED.value,
        MonitorRunStatus.CANCELLED.value,
    }
)


# ─── Twitter / X Models ──────────────────────────────────────────────────────


class Rect(BaseModel):
    model_config = ConfigDict(extra="allow")

    x: int
    y: int
    w: int
    h: int


class MediaSize(BaseModel):
    model_config = ConfigDict(extra="allow")

    w: int
    h: int
    resize: Optional[str] = None


class TwitterScraperEntitiesMediaAdditionalInfo(BaseModel):
    model_config = ConfigDict(extra="allow")

    monetizable: Optional[bool] = None
    source_user: Optional[Dict[str, Any]] = None


class TwitterScraperEntitiesMediaAllowDownloadStatus(BaseModel):
    model_config = ConfigDict(extra="allow")

    allow_download: Optional[bool] = None


class TwitterScraperEntitiesMediaExtAvailability(BaseModel):
    model_config = ConfigDict(extra="allow")

    status: Optional[str] = None


class TwitterScraperEntitiesMediaFeature(BaseModel):
    model_config = ConfigDict(extra="allow")

    faces: Optional[List[Rect]] = None


class TwitterScraperEntitiesMediaFeatures(BaseModel):
    model_config = ConfigDict(extra="allow")

    large: Optional[TwitterScraperEntitiesMediaFeature] = None
    medium: Optional[TwitterScraperEntitiesMediaFeature] = None
    small: Optional[TwitterScraperEntitiesMediaFeature] = None
    orig: Optional[TwitterScraperEntitiesMediaFeature] = None


class TwitterScraperEntitiesMediaOriginalInfo(BaseModel):
    model_config = ConfigDict(extra="allow")

    height: int
    width: int
    focus_rects: Optional[List[Rect]] = None


class TwitterScraperEntitiesMediaSizes(BaseModel):
    model_config = ConfigDict(extra="allow")

    large: Optional[MediaSize] = None
    medium: Optional[MediaSize] = None
    small: Optional[MediaSize] = None
    thumb: Optional[MediaSize] = None


class TwitterScraperEntitiesMediaVideoInfoVariant(BaseModel):
    model_config = ConfigDict(extra="allow")

    content_type: str
    url: str
    bitrate: Optional[int] = None


class TwitterScraperEntitiesMediaVideoInfo(BaseModel):
    model_config = ConfigDict(extra="allow")

    duration_millis: Optional[int] = None
    aspect_ratio: Optional[List[int]] = None
    variants: Optional[List[TwitterScraperEntitiesMediaVideoInfoVariant]] = None


class TwitterScraperEntitiesMediaResult(BaseModel):
    model_config = ConfigDict(extra="allow")

    media_key: str


class TwitterScraperEntitiesMediaResults(BaseModel):
    model_config = ConfigDict(extra="allow")

    result: Optional[TwitterScraperEntitiesMediaResult] = None


class TwitterScraperEntitiesMedia(BaseModel):
    model_config = ConfigDict(extra="allow")

    display_url: Optional[str] = None
    expanded_url: Optional[str] = None
    id_str: Optional[str] = None
    indices: Optional[List[int]] = None
    media_key: Optional[str] = None
    media_url_https: Optional[str] = None
    type: Optional[str] = None
    url: Optional[str] = None
    additional_media_info: Optional[TwitterScraperEntitiesMediaAdditionalInfo] = None
    ext_media_availability: Optional[TwitterScraperEntitiesMediaExtAvailability] = None
    features: Optional[TwitterScraperEntitiesMediaFeatures] = None
    sizes: Optional[TwitterScraperEntitiesMediaSizes] = None
    original_info: Optional[TwitterScraperEntitiesMediaOriginalInfo] = None
    allow_download_status: Optional[TwitterScraperEntitiesMediaAllowDownloadStatus] = (
        None
    )
    video_info: Optional[TwitterScraperEntitiesMediaVideoInfo] = None
    media_results: Optional[TwitterScraperEntitiesMediaResults] = None


class TwitterScraperEntitiesSymbol(BaseModel):
    model_config = ConfigDict(extra="allow")

    indices: List[int]
    text: str


class TwitterScraperEntitiesUserMention(BaseModel):
    model_config = ConfigDict(extra="allow")

    id_str: str
    name: str
    screen_name: str
    indices: List[int]


class TwitterScraperEntityUrl(BaseModel):
    model_config = ConfigDict(extra="allow")

    display_url: str
    expanded_url: Optional[str] = None
    url: str
    indices: List[int]


class TwitterScraperEntities(BaseModel):
    model_config = ConfigDict(extra="allow")

    hashtags: Optional[List[TwitterScraperEntitiesSymbol]] = None
    media: Optional[List[TwitterScraperEntitiesMedia]] = None
    symbols: Optional[List[TwitterScraperEntitiesSymbol]] = None
    timestamps: Optional[List[Any]] = None
    urls: Optional[List[TwitterScraperEntityUrl]] = None
    user_mentions: Optional[List[TwitterScraperEntitiesUserMention]] = None


class TwitterScraperExtendedEntities(BaseModel):
    model_config = ConfigDict(extra="allow")

    media: Optional[List[TwitterScraperEntitiesMedia]] = None


class TwitterScraperMedia(BaseModel):
    model_config = ConfigDict(extra="allow")

    media_url: str = ""
    type: str = ""


class TwitterScraperUserEntitiesDescription(BaseModel):
    model_config = ConfigDict(extra="allow")

    urls: Optional[List[TwitterScraperEntityUrl]] = None


class TwitterScraperUserEntities(BaseModel):
    model_config = ConfigDict(extra="allow")

    description: Optional[TwitterScraperUserEntitiesDescription] = None
    url: Optional[TwitterScraperUserEntitiesDescription] = None


class TwitterScraperUserProfessionalCategory(BaseModel):
    model_config = ConfigDict(extra="allow")

    id: int
    name: str


class TwitterScraperUserProfessional(BaseModel):
    model_config = ConfigDict(extra="allow")

    professional_type: str
    category: List[TwitterScraperUserProfessionalCategory] = []


class TwitterScraperUser(BaseModel):
    model_config = ConfigDict(extra="allow")

    id: str
    url: Optional[str] = None
    name: Optional[str] = None
    username: str
    created_at: Optional[str] = None
    description: Optional[str] = None
    favourites_count: Optional[int] = None
    followers_count: Optional[int] = None
    followings_count: Optional[int] = None
    listed_count: Optional[int] = None
    media_count: Optional[int] = None
    profile_image_url: Optional[str] = None
    profile_banner_url: Optional[str] = None
    statuses_count: Optional[int] = None
    verified: Optional[bool] = None
    is_blue_verified: Optional[bool] = None
    entities: Optional[TwitterScraperUserEntities] = None
    can_dm: Optional[bool] = None
    can_media_tag: Optional[bool] = None
    location: Optional[str] = None
    pinned_tweet_ids: Optional[List[str]] = None
    professional: Optional[TwitterScraperUserProfessional] = None


class TwitterScraperTweet(BaseModel):
    model_config = ConfigDict(extra="allow")

    user: Optional[TwitterScraperUser] = None
    id: str
    text: str
    reply_count: int
    view_count: Optional[int] = None
    retweet_count: int
    like_count: int
    quote_count: int
    bookmark_count: int
    url: Optional[str] = None
    created_at: str
    media: Optional[List[TwitterScraperMedia]] = None
    is_quote_tweet: Optional[bool] = None
    is_retweet: Optional[bool] = None
    lang: Optional[str] = None
    conversation_id: Optional[str] = None
    in_reply_to_screen_name: Optional[str] = None
    in_reply_to_status_id: Optional[str] = None
    in_reply_to_user_id: Optional[str] = None
    quoted_status_id: Optional[str] = None
    quote: Optional[TwitterScraperTweet] = None
    replies: Optional[List[TwitterScraperTweet]] = None
    display_text_range: Optional[List[int]] = None
    entities: Optional[TwitterScraperEntities] = None
    extended_entities: Optional[TwitterScraperExtendedEntities] = None
    retweet: Optional[TwitterScraperTweet] = None


# ─── Web Search Models ───────────────────────────────────────────────────────


class WebSearchResultItem(BaseModel):
    model_config = ConfigDict(extra="allow")

    title: str
    snippet: str
    link: str


class WebSearchResponse(BaseModel):
    model_config = ConfigDict(extra="allow")

    hacker_news_search_results: Optional[List[WebSearchResultItem]] = None
    reddit_search_results: Optional[List[WebSearchResultItem]] = None
    arxiv_search_results: Optional[List[WebSearchResultItem]] = None
    wikipedia_search_results: Optional[List[WebSearchResultItem]] = None
    search_results: Optional[List[WebSearchResultItem]] = None


class WebSearchResultsResponse(BaseModel):
    model_config = ConfigDict(extra="allow")

    data: List[WebSearchResultItem]




# ─── Response Metadata Models ────────────────────────────────────────────────


class DesearchCostMetadata(BaseModel):
    """Metadata parsed from Desearch response headers.

    ``cost_usd``, ``usage_count``, ``service`` and ``currency`` come from the
    ``X-Desearch-*`` billing headers. ``next_cursor`` is the
    ``x-desearch-next-cursor`` header that the TikTok, Instagram, Facebook,
    YouTube and Reddit list routes send when another page exists; pass it back
    unchanged as ``cursor``. It is ``None`` on the last page and on routes that
    do not paginate.
    """

    model_config = ConfigDict(extra="allow")

    cost_usd: Optional[float] = None
    usage_count: Optional[int] = None
    service: Optional[str] = None
    currency: Optional[str] = None
    next_cursor: Optional[str] = None


class DesearchResponse(BaseModel, Generic[T]):
    model_config = ConfigDict(arbitrary_types_allowed=True)

    data: T
    metadata: DesearchCostMetadata

# ─── AI Search Response Model ────────────────────────────────────────────────


class ResponseData(BaseModel):
    model_config = ConfigDict(extra="allow")

    hacker_news_search: Optional[List[Dict[str, Any]]] = None
    reddit_search: Optional[List[Dict[str, Any]]] = None
    search: Optional[List[Dict[str, Any]]] = None
    tweets: Optional[List[Dict[str, Any]]] = None
    text: Optional[str] = None
    miner_link_scores: Optional[Dict[str, str]] = None
    completion: Optional[str] = None
    cost_usd: Optional[float] = None
    usage_count: Optional[int] = None
    service: Optional[str] = None
    currency: Optional[str] = None


# ─── X Links Search Response ─────────────────────────────────────────────────


class XLinksSearchResponse(BaseModel):
    model_config = ConfigDict(extra="allow")

    miner_tweets: List[TwitterScraperTweet]


# ─── X Retweeters Response ───────────────────────────────────────────────────


class XRetweetersResponse(BaseModel):
    model_config = ConfigDict(extra="allow")

    users: List[TwitterScraperUser]
    next_cursor: Optional[str] = None


# ─── X User Posts Response ────────────────────────────────────────────────────


class XUserPostsResponse(BaseModel):
    model_config = ConfigDict(extra="allow")

    user: TwitterScraperUser
    tweets: List[TwitterScraperTweet]
    next_cursor: Optional[str] = None


# ─── X Trends Models ─────────────────────────────────────────────────────────


class XTrendItem(BaseModel):
    model_config = ConfigDict(extra="allow")

    name: str
    query: Optional[str] = None
    rank: Optional[int] = None


class XTrendsWoeid(BaseModel):
    model_config = ConfigDict(extra="allow")

    name: str
    id: int


class XTrendsResponse(BaseModel):
    model_config = ConfigDict(extra="allow")

    trends: List[XTrendItem]
    woeid: Optional[XTrendsWoeid] = None


# ─── TikTok Models ───────────────────────────────────────────────────────────
#
# Field names match the API's JSON (camelCase). Every field is optional because
# the public provider does not always send it.


class TikTokAuthor(BaseModel):
    model_config = ConfigDict(extra="allow")

    id: Optional[str] = None
    username: Optional[str] = None
    nickname: Optional[str] = None
    avatar: Optional[str] = None
    verified: Optional[bool] = None
    following: Optional[int] = None
    followers: Optional[int] = None
    heart: Optional[int] = None


class TikTokStats(BaseModel):
    model_config = ConfigDict(extra="allow")

    playCount: Optional[int] = None
    digCount: Optional[int] = None
    commentCount: Optional[int] = None
    shareCount: Optional[int] = None
    collectCount: Optional[int] = None


class TikTokMusic(BaseModel):
    model_config = ConfigDict(extra="allow")

    id: Optional[str] = None
    title: Optional[str] = None
    authorName: Optional[str] = None


class TikTokPost(BaseModel):
    """A public TikTok post.

    ``id`` is the TikTok video ID and can be passed to ``tiktok_comments``.
    ``providerId`` is the upstream ID when it differs. ``music`` is ``None`` on
    hashtag and trending results.
    """

    model_config = ConfigDict(extra="allow")

    id: Optional[str] = None
    providerId: Optional[str] = None
    url: Optional[str] = None
    text: Optional[str] = None
    createTime: Optional[str] = None
    author: Optional[TikTokAuthor] = None
    stats: Optional[TikTokStats] = None
    music: Optional[TikTokMusic] = None
    hashtags: List[str] = Field(default_factory=list)
    mentions: List[str] = Field(default_factory=list)
    videoDuration: Optional[int] = None
    videoWidth: Optional[int] = None
    videoHeight: Optional[int] = None
    thumbnailUrl: Optional[str] = None
    mediaUrl: Optional[str] = None


class TikTokComment(BaseModel):
    model_config = ConfigDict(extra="allow")

    id: Optional[str] = None
    videoId: Optional[str] = None
    text: Optional[str] = None
    createTime: Optional[str] = None
    author: Optional[TikTokAuthor] = None
    likes: Optional[int] = None
    replies: List[Dict[str, Any]] = Field(default_factory=list)


class TikTokProfile(TikTokAuthor):
    bio: Optional[str] = None
    videoCount: Optional[int] = None
    digCount: Optional[int] = None


# ─── Facebook Models ─────────────────────────────────────────────────────────


class FacebookProfile(BaseModel):
    model_config = ConfigDict(extra="allow")

    id: Optional[str] = None
    username: Optional[str] = None
    name: Optional[str] = None
    url: Optional[str] = None
    avatar: Optional[str] = None
    verified: Optional[bool] = None
    bio: Optional[str] = None
    category: Optional[str] = None
    followers: Optional[int] = None
    likes: Optional[int] = None


class FacebookPostStats(BaseModel):
    model_config = ConfigDict(extra="allow")

    reactionCount: Optional[int] = None
    commentCount: Optional[int] = None
    shareCount: Optional[int] = None
    viewCount: Optional[int] = None


class FacebookMedia(BaseModel):
    model_config = ConfigDict(extra="allow")

    type: Optional[str] = None
    url: Optional[str] = None
    thumbnail: Optional[str] = None
    width: Optional[int] = None
    height: Optional[int] = None


class FacebookPost(BaseModel):
    """A public Facebook post, or a Meta Ad Library record.

    ``facebook_search`` and ``facebook_hashtag`` return Ad Library records,
    which also set the ad fields: ``linkUrl`` (landing page), ``cta``,
    ``headline``, ``linkDescription``, ``endDate``, ``active`` and
    ``platforms``.
    """

    model_config = ConfigDict(extra="allow")

    id: Optional[str] = None
    url: Optional[str] = None
    text: Optional[str] = None
    createTime: Optional[str] = None
    author: Optional[FacebookProfile] = None
    stats: Optional[FacebookPostStats] = None
    media: List[FacebookMedia] = Field(default_factory=list)
    hashtags: List[str] = Field(default_factory=list)
    linkUrl: Optional[str] = None
    cta: Optional[str] = None
    headline: Optional[str] = None
    linkDescription: Optional[str] = None
    endDate: Optional[str] = None
    active: Optional[bool] = None
    platforms: List[str] = Field(default_factory=list)


class FacebookComment(BaseModel):
    model_config = ConfigDict(extra="allow")

    id: Optional[str] = None
    postId: Optional[str] = None
    text: Optional[str] = None
    createTime: Optional[str] = None
    author: Optional[FacebookProfile] = None
    likes: Optional[int] = None
    replies: List[Dict[str, Any]] = Field(default_factory=list)


# ─── Instagram Models ────────────────────────────────────────────────────────


class InstagramProfile(BaseModel):
    """A public Instagram profile.

    ``followers`` and ``postsCount`` are set only when the provider reports an
    exact value.
    """

    model_config = ConfigDict(extra="allow")

    id: Optional[str] = None
    username: Optional[str] = None
    fullName: Optional[str] = None
    biography: Optional[str] = None
    avatar: Optional[str] = None
    verified: Optional[bool] = None
    private: Optional[bool] = None
    followers: Optional[int] = None
    following: Optional[int] = None
    postsCount: Optional[int] = None
    externalUrl: Optional[str] = None
    category: Optional[str] = None


class InstagramStats(BaseModel):
    model_config = ConfigDict(extra="allow")

    likeCount: Optional[int] = None
    commentCount: Optional[int] = None
    viewCount: Optional[int] = None
    playCount: Optional[int] = None


class InstagramMedia(BaseModel):
    """A public Instagram post. ``shortcode`` is what ``instagram_comments`` takes."""

    model_config = ConfigDict(extra="allow")

    id: Optional[str] = None
    shortcode: Optional[str] = None
    url: Optional[str] = None
    caption: Optional[str] = None
    createTime: Optional[str] = None
    mediaType: Optional[str] = None
    mediaUrl: Optional[str] = None
    thumbnailUrl: Optional[str] = None
    author: Optional[InstagramProfile] = None
    stats: Optional[InstagramStats] = None
    hashtags: List[str] = Field(default_factory=list)
    mentions: List[str] = Field(default_factory=list)
    children: List[Dict[str, Any]] = Field(default_factory=list)


class InstagramComment(BaseModel):
    model_config = ConfigDict(extra="allow")

    id: Optional[str] = None
    mediaId: Optional[str] = None
    text: Optional[str] = None
    createTime: Optional[str] = None
    author: Optional[InstagramProfile] = None
    likes: Optional[int] = None
    replies: List[Dict[str, Any]] = Field(default_factory=list)


class InstagramSearchResult(BaseModel):
    """One ``instagram_search`` result. ``type`` is ``profile``, ``hashtag`` or ``media``."""

    model_config = ConfigDict(extra="allow")

    id: Optional[str] = None
    type: str
    username: Optional[str] = None
    title: Optional[str] = None
    url: Optional[str] = None
    avatar: Optional[str] = None
    followers: Optional[int] = None
    mediaCount: Optional[int] = None


# ─── YouTube Models ──────────────────────────────────────────────────────────


class YouTubeChannelRef(BaseModel):
    """The channel a video belongs to, as shown next to it."""

    model_config = ConfigDict(extra="allow")

    id: Optional[str] = None
    title: Optional[str] = None
    handle: Optional[str] = None
    url: Optional[str] = None
    thumbnail: Optional[str] = None
    subscriberCountText: Optional[str] = None


class YouTubeItem(BaseModel):
    """A ``youtube_search`` or ``youtube_channel_videos`` entry.

    ``type`` is ``video``, ``short``, ``live``, ``channel`` or ``playlist``,
    and the fields set depend on it: ``handle``, ``subscriberCountText`` and
    ``videoCountText`` are for channels, ``videoCount`` for playlists. Lists
    only show a relative date (``publishedText``); ``publishedAt`` is derived
    from it.
    """

    model_config = ConfigDict(extra="allow")

    id: Optional[str] = None
    type: Optional[str] = None
    url: Optional[str] = None
    title: Optional[str] = None
    description: Optional[str] = None
    thumbnail: Optional[str] = None
    handle: Optional[str] = None
    channel: Optional[YouTubeChannelRef] = None
    views: Optional[int] = None
    likes: Optional[int] = None
    comments: Optional[int] = None
    publishedAt: Optional[str] = None
    publishedText: Optional[str] = None
    durationSeconds: Optional[int] = None
    durationText: Optional[str] = None
    badges: Optional[List[str]] = None
    subscriberCountText: Optional[str] = None
    videoCountText: Optional[str] = None
    videoCount: Optional[int] = None


class YouTubeChapter(BaseModel):
    model_config = ConfigDict(extra="allow")

    title: Optional[str] = None
    startSeconds: Optional[int] = None
    startText: Optional[str] = None


class YouTubeCaptionLanguage(BaseModel):
    model_config = ConfigDict(extra="allow")

    languageCode: Optional[str] = None
    name: Optional[str] = None
    autoGenerated: Optional[bool] = None


class YouTubeVideo(BaseModel):
    """A public YouTube video or Short.

    ``captionLanguages`` lists the caption tracks; pass a ``languageCode`` to
    ``youtube_transcript``.
    """

    model_config = ConfigDict(extra="allow")

    id: Optional[str] = None
    type: Optional[str] = None
    url: Optional[str] = None
    title: Optional[str] = None
    description: Optional[str] = None
    thumbnail: Optional[str] = None
    channel: Optional[YouTubeChannelRef] = None
    views: Optional[int] = None
    likes: Optional[int] = None
    comments: Optional[int] = None
    publishedAt: Optional[str] = None
    durationSeconds: Optional[int] = None
    genre: Optional[str] = None
    keywords: List[str] = Field(default_factory=list)
    chapters: List[YouTubeChapter] = Field(default_factory=list)
    captionLanguages: Optional[List[YouTubeCaptionLanguage]] = None
    isPaidPromotion: Optional[bool] = None
    isMadeWithAI: Optional[bool] = None


class YouTubeTranscriptSegment(BaseModel):
    model_config = ConfigDict(extra="allow")

    text: Optional[str] = None
    startMs: Optional[int] = None
    endMs: Optional[int] = None
    startText: Optional[str] = None


class YouTubeTranscript(BaseModel):
    """Captions of a video: ``text`` is the whole transcript, ``segments`` the timed lines."""

    model_config = ConfigDict(extra="allow")

    videoId: Optional[str] = None
    type: Optional[str] = None
    url: Optional[str] = None
    language: Optional[str] = None
    text: Optional[str] = None
    segments: List[YouTubeTranscriptSegment] = Field(default_factory=list)


class YouTubeCommentAuthor(BaseModel):
    model_config = ConfigDict(extra="allow")

    name: Optional[str] = None
    channelId: Optional[str] = None
    url: Optional[str] = None
    avatar: Optional[str] = None
    verified: Optional[bool] = None
    isCreator: Optional[bool] = None


class YouTubeComment(BaseModel):
    """A top-level YouTube comment. ``publishedAt`` is derived from ``publishedText``."""

    model_config = ConfigDict(extra="allow")

    id: Optional[str] = None
    videoId: Optional[str] = None
    text: Optional[str] = None
    publishedAt: Optional[str] = None
    publishedText: Optional[str] = None
    author: Optional[YouTubeCommentAuthor] = None
    likes: Optional[int] = None
    replyCount: Optional[int] = None


class YouTubeChannel(BaseModel):
    """A public YouTube channel. ``email`` is set only when the channel lists one."""

    model_config = ConfigDict(extra="allow")

    id: Optional[str] = None
    url: Optional[str] = None
    handle: Optional[str] = None
    name: Optional[str] = None
    description: Optional[str] = None
    avatar: Optional[str] = None
    subscribers: Optional[int] = None
    subscriberCountText: Optional[str] = None
    videoCountText: Optional[str] = None
    viewCountText: Optional[str] = None
    joinedText: Optional[str] = None
    country: Optional[str] = None
    tags: Optional[List[str]] = None
    links: Optional[List[str]] = None
    email: Optional[str] = None
    twitter: Optional[str] = None
    instagram: Optional[str] = None


# ─── Reddit Models ───────────────────────────────────────────────────────────


class RedditPost(BaseModel):
    """A public Reddit post.

    ``id`` (``1q6pxwn``) is what ``reddit_post_by_id`` and ``reddit_comments``
    take; ``name`` is the fullname (``t3_`` + id). ``url`` is the Reddit
    permalink and ``linkUrl`` the outbound link of a link post.
    """

    model_config = ConfigDict(extra="allow")

    id: Optional[str] = None
    name: Optional[str] = None
    title: Optional[str] = None
    text: Optional[str] = None
    author: Optional[str] = None
    subreddit: Optional[str] = None
    url: Optional[str] = None
    linkUrl: Optional[str] = None
    score: Optional[int] = None
    upvotes: Optional[int] = None
    upvoteRatio: Optional[float] = None
    commentCount: Optional[int] = None
    createdAt: Optional[str] = None
    flair: Optional[str] = None
    isVideo: Optional[bool] = None
    over18: Optional[bool] = None
    locked: Optional[bool] = None
    archived: Optional[bool] = None
    subredditSubscribers: Optional[int] = None


class RedditComment(BaseModel):
    """A Reddit comment with the replies Reddit loaded alongside it.

    ``depth`` is 0 for a top-level comment and ``parentId`` the fullname of
    the parent post (``t3_``) or comment (``t1_``). ``hasMoreReplies`` is true
    when Reddit has more replies than ``replies`` holds.
    """

    model_config = ConfigDict(extra="allow")

    id: Optional[str] = None
    name: Optional[str] = None
    postId: Optional[str] = None
    parentId: Optional[str] = None
    author: Optional[str] = None
    text: Optional[str] = None
    score: Optional[int] = None
    createdAt: Optional[str] = None
    url: Optional[str] = None
    depth: Optional[int] = None
    replies: List[RedditComment] = Field(default_factory=list)
    hasMoreReplies: Optional[bool] = None


class RedditSubreddit(BaseModel):
    model_config = ConfigDict(extra="allow")

    id: Optional[str] = None
    name: Optional[str] = None
    url: Optional[str] = None
    description: Optional[str] = None
    rules: Optional[str] = None
    weeklyActiveUsers: Optional[int] = None
    weeklyContributions: Optional[int] = None
    icon: Optional[str] = None
    header: Optional[str] = None
    createdAt: Optional[str] = None
    advertiserCategory: Optional[str] = None
    submitText: Optional[str] = None


# ─── Threads Models ──────────────────────────────────────────────────────────


class ThreadsUser(BaseModel):
    model_config = ConfigDict(extra="allow")

    id: Optional[str] = None
    username: Optional[str] = None
    fullName: Optional[str] = None
    avatar: Optional[str] = None
    verified: Optional[bool] = None


class ThreadsPost(BaseModel):
    """A public Threads post. ``code`` is the shortcode ``threads_post_by_id`` takes.

    ``replies`` is the reply count; ``threads_post_by_id`` returns the replies
    themselves in ``ThreadsPostDetail.comments``.
    """

    model_config = ConfigDict(extra="allow")

    id: Optional[str] = None
    code: Optional[str] = None
    url: Optional[str] = None
    text: Optional[str] = None
    createdAt: Optional[str] = None
    author: Optional[ThreadsUser] = None
    likes: Optional[int] = None
    replies: Optional[int] = None
    reposts: Optional[int] = None
    quotes: Optional[int] = None
    reshares: Optional[int] = None
    views: Optional[int] = None
    images: Optional[List[str]] = None
    videos: Optional[List[str]] = None


class ThreadsPostDetail(ThreadsPost):
    """A Threads post with the public replies (``comments``) and the author's
    continuation posts in the same thread (``threadItems``)."""

    comments: List[ThreadsPost] = Field(default_factory=list)
    threadItems: List[ThreadsPost] = Field(default_factory=list)


class ThreadsProfile(BaseModel):
    model_config = ConfigDict(extra="allow")

    id: Optional[str] = None
    username: Optional[str] = None
    url: Optional[str] = None
    fullName: Optional[str] = None
    bio: Optional[str] = None
    avatar: Optional[str] = None
    followers: Optional[int] = None
    verified: Optional[bool] = None
    isPrivate: Optional[bool] = None
    isThreadsOnly: Optional[bool] = None
    links: Optional[List[str]] = None


# ─── Search API Models (POST /search) ────────────────────────────────────────


class SearchApiMode(str, Enum):
    """``fast`` returns results sooner; ``balanced`` (the API default) favors relevance."""

    FAST = "fast"
    BALANCED = "balanced"


class SearchApiResult(BaseModel):
    """One ranked page.

    ``highlights`` holds the passage that best matches the query (omitted when
    the request sets ``highlights=False``). ``page_text`` is the full page text,
    returned only when the request sets ``page_text=True``.
    """

    model_config = ConfigDict(extra="allow")

    url: str
    title: str
    published_date: Optional[str] = None
    highlights: Optional[List[str]] = None
    page_text: Optional[str] = None


class SearchApiCitation(BaseModel):
    """A page cited in the summary; ``[index]`` in ``SearchApiSummary.text`` refers to it."""

    model_config = ConfigDict(extra="allow")

    index: int
    url: str
    title: str


class SearchApiSummary(BaseModel):
    """Short answer written from the results; every cited page is also in ``results``."""

    model_config = ConfigDict(extra="allow")

    text: str
    citations: List[SearchApiCitation] = Field(default_factory=list)


class SearchApiMeta(BaseModel):
    """Server latency in milliseconds and notices such as ``Summary unavailable.``"""

    model_config = ConfigDict(extra="allow")

    latency_ms: Optional[int] = None
    notices: List[str] = Field(default_factory=list)


class SearchApiResponse(BaseModel):
    model_config = ConfigDict(extra="allow")

    results: List[SearchApiResult]
    summary: Optional[SearchApiSummary] = None
    meta: Optional[SearchApiMeta] = None
    cost_usd: Optional[float] = None
    usage_count: Optional[int] = None
    service: Optional[str] = None
    currency: Optional[str] = None


# ─── Network Stats Models ────────────────────────────────────────────────────
#
# Public counters for the Desearch network. ``telemetry_kind`` and
# ``methodology`` say how they were produced (today ``estimated`` and
# ``fixed_rate_projection``). Timestamps are ISO 8601 strings.


class NetworkStatsRates(BaseModel):
    model_config = ConfigDict(extra="allow")

    total_searchable_pages: int
    searches_completed_today: int
    urls_crawled_today: int


class NetworkStatsResponse(BaseModel):
    model_config = ConfigDict(extra="allow")

    total_searchable_pages: int
    searches_completed_today: int
    urls_crawled_today: int
    rates_per_second: NetworkStatsRates
    started_at: str
    updated_at: str
    telemetry_kind: str = "estimated"
    methodology: str = "fixed_rate_projection"


class NetworkStatsHistoryPoint(BaseModel):
    model_config = ConfigDict(extra="allow")

    total_searchable_pages: int
    searches_completed_today: int
    urls_crawled_today: int
    observed_at: str
    telemetry_kind: str = "estimated"
    methodology: str = "fixed_rate_projection"


class NetworkStatsHistoryResponse(BaseModel):
    model_config = ConfigDict(extra="allow")

    window_seconds: int
    interval_seconds: int
    window_started_at: str
    window_ended_at: str
    points: List[NetworkStatsHistoryPoint]


class NetworkStatsEvent(BaseModel):
    """One Server-Sent Event from ``stream_network_stats``.

    ``id`` is the SSE event id (a unix timestamp in seconds). Pass the last one
    you received as ``last_event_id`` when you reconnect to replay what you
    missed (up to 20 minutes). ``event`` is the SSE event name (``stats``) and
    ``data`` holds the same snapshot ``network_stats`` returns.
    """

    model_config = ConfigDict(extra="allow")

    id: Optional[str] = None
    event: str = "stats"
    data: NetworkStatsResponse


# ─── People Search Request Models ────────────────────────────────────────────
#
# Bodies for POST /desearch/people/search/{x,youtube,linkedin,tiktok}. The API
# validates ranges (count 5-200, min_score 0-100, query 3-1000 characters) and
# returns 422 when a value is out of range or a filter is not supported. It also
# validates ``metadata``: at most 10 keys, keys of 1-40 characters from a-z, 0-9,
# '_', '.' and '-', and string values of at most 200 characters.


class XProfileSearchFilters(BaseModel):
    model_config = ConfigDict(extra="allow")

    min_followers: Optional[int] = None
    max_followers: Optional[int] = None
    verified_only: Optional[bool] = None
    countries: Optional[List[str]] = None
    keywords: Optional[List[str]] = None
    exclude_keywords: Optional[List[str]] = None


class YouTubeCreatorSearchFilters(BaseModel):
    model_config = ConfigDict(extra="allow")

    min_subscribers: Optional[int] = None
    max_subscribers: Optional[int] = None
    countries: Optional[List[str]] = None
    require_contact: Optional[bool] = None
    keywords: Optional[List[str]] = None
    exclude_keywords: Optional[List[str]] = None


class LinkedInProfileSearchFilters(BaseModel):
    model_config = ConfigDict(extra="allow")

    min_followers: Optional[int] = None
    max_followers: Optional[int] = None
    countries: Optional[List[str]] = None
    keywords: Optional[List[str]] = None
    exclude_keywords: Optional[List[str]] = None


class TikTokCreatorSearchFilters(BaseModel):
    model_config = ConfigDict(extra="allow")

    min_followers: Optional[int] = None
    max_followers: Optional[int] = None
    require_contact: Optional[bool] = None
    keywords: Optional[List[str]] = None
    exclude_keywords: Optional[List[str]] = None


class _PeopleSearchRequest(BaseModel):
    model_config = ConfigDict(extra="allow")

    query: str
    count: Optional[int] = None
    min_score: Optional[int] = None
    exclude: Optional[List[str]] = None
    metadata: Optional[Dict[str, str]] = None


class XProfileSearchRequest(_PeopleSearchRequest):
    filters: Optional[XProfileSearchFilters] = None


class YouTubeCreatorSearchRequest(_PeopleSearchRequest):
    filters: Optional[YouTubeCreatorSearchFilters] = None


class LinkedInProfileSearchRequest(_PeopleSearchRequest):
    filters: Optional[LinkedInProfileSearchFilters] = None


class TikTokCreatorSearchRequest(_PeopleSearchRequest):
    filters: Optional[TikTokCreatorSearchFilters] = None


def _enum_value(value: Any) -> Any:
    return value.value if isinstance(value, Enum) else value


class PeopleResultFilters(BaseModel):
    """Result filters for task exports, the profiles library and its export.

    ``has`` lists channels every person must have (see ``PeopleChannel``). It
    accepts a list or a comma-separated string and is sent comma-separated.
    ``min_audience``/``max_audience`` compare followers (subscribers on
    YouTube). ``verified=True`` keeps only verified accounts (X, TikTok); the
    API ignores ``verified=False``.
    """

    model_config = ConfigDict(extra="allow")

    has: Optional[List[str]] = None
    min_audience: Optional[int] = None
    max_audience: Optional[int] = None
    min_score: Optional[int] = None
    location: Optional[str] = None
    verified: Optional[bool] = None

    @field_validator("has", mode="before")
    @classmethod
    def _split_has(cls, value: Any) -> Any:
        if value is None:
            return None
        if isinstance(value, (str, Enum)):
            value = [value]
        channels: List[str] = []
        for item in value:
            text = str(_enum_value(item))
            for part in text.split(","):
                part = part.strip()
                if part and part not in channels:
                    channels.append(part)
        return channels

    def to_params(self) -> Dict[str, Union[str, int]]:
        """Return the filters as API query parameters."""
        params: Dict[str, Union[str, int]] = {}
        for key, value in self.model_dump(exclude_none=True).items():
            value = _enum_value(value)
            if isinstance(value, bool):
                params[key] = "true" if value else "false"
            elif isinstance(value, (list, tuple)):
                if value:
                    params[key] = ",".join(str(_enum_value(item)) for item in value)
            else:
                params[key] = value
        return params


# ─── People Search Response Models ───────────────────────────────────────────


class PeopleTaskLinks(BaseModel):
    model_config = ConfigDict(extra="allow")

    self: Optional[str] = None
    results: Optional[str] = None
    export: Optional[str] = None


class PeopleTaskCreatedBy(BaseModel):
    model_config = ConfigDict(extra="allow")

    user_id: Optional[str] = None
    api_key_id: Optional[str] = None
    via: Optional[str] = None


class PeopleTaskWarning(BaseModel):
    """Something that made part of a search less reliable without failing it.

    ``code`` ``partial_enrichment``: some candidates' profiles could not be
    read after search, so they were scored on what the search returned
    (their results have ``attributes["enrichment"] == "failed"``).
    ``by_reason`` counts failed lookups by reason on LinkedIn and TikTok
    (``not_found``, ``rate_limited``, ``timeout``, ``upstream_error``,
    ``request_error``) and by source on YouTube (``about_page_failed``,
    ``innertube_failed``).
    """

    model_config = ConfigDict(extra="allow")

    code: str
    platform: Optional[str] = None
    attempted: Optional[int] = None
    enriched: Optional[int] = None
    failed: Optional[int] = None
    by_reason: Dict[str, int] = Field(default_factory=dict)
    message: Optional[str] = None


class PeopleTask(BaseModel):
    """A People Search task. Timestamps are ISO 8601 strings.

    ``cost_usd`` and ``usage_count`` are set on the response of the call that
    created the search (what that call reserved). ``final_cost_usd`` is what
    the search cost once it ended. ``metadata`` is the ``metadata`` sent when
    the search was created (``{}`` when none).

    ``completion_reason`` says why the search ended (a
    ``PeopleCompletionReason`` value; ``None`` while it is queued, running or
    paused). ``coverage_limited`` is true when a budget (``cost_limit``,
    ``candidate_budget`` or ``time_limit``) stopped it before it reached
    ``count``; ``status`` is still ``completed`` then. ``warnings`` lists what
    made part of the search less reliable (``[]`` when nothing did).
    """

    model_config = ConfigDict(extra="allow")

    task_id: str
    search_type: str
    platform: str
    status: str
    stage: Optional[str] = None
    query: str
    count: int
    result_count: int
    metadata: Dict[str, str] = Field(default_factory=dict)
    interpreted: Optional[Dict[str, Any]] = None
    progress: Dict[str, Any] = Field(default_factory=dict)
    errors: List[Any] = Field(default_factory=list)
    completion_reason: Optional[str] = None
    coverage_limited: bool = False
    warnings: List[PeopleTaskWarning] = Field(default_factory=list)
    reserved_cost_usd: float
    final_cost_usd: Optional[float] = None
    refunded_usd: Optional[float] = None
    cost_usd: Optional[float] = None
    usage_count: Optional[int] = None
    created_by: Optional[PeopleTaskCreatedBy] = None
    created_at: str
    started_at: Optional[str] = None
    paused_at: Optional[str] = None
    finished_at: Optional[str] = None
    results_expire_at: Optional[str] = None
    links: Optional[PeopleTaskLinks] = None

    @property
    def is_finished(self) -> bool:
        """True once the task has ended and will not change again."""
        return self.status in PEOPLE_TASK_ENDED_STATUSES


class PeopleTaskList(BaseModel):
    model_config = ConfigDict(extra="allow")

    tasks: List[PeopleTask]
    next_cursor: Optional[str] = None


class PeopleEvidence(BaseModel):
    model_config = ConfigDict(extra="allow")

    type: str
    url: Optional[str] = None
    text: Optional[str] = None
    title: Optional[str] = None
    published_at: Optional[str] = None
    metrics: Optional[Dict[str, Any]] = None


# Fallback for checks without `is_disqualifier`: the worker's keyword rule, which
# also sets the flag. Same rule as the API's CSV `unverified_criteria` column;
# re.ASCII keeps `\b` on ASCII word characters, like JavaScript.
_DISQUALIFIER_CRITERION = re.compile(
    r"\b(disqualif(?:y|ier|iers)|exclude|excluding|not a fit|not qualified)\b",
    re.IGNORECASE | re.ASCII,
)


class PeopleCriterionCheck(BaseModel):
    """One of the search's criteria, checked against the person's own profile and posts.

    ``verdict`` (a ``PeopleCriterionVerdict`` value): ``met`` when a quote
    from the profile or a source shows it, ``not_met`` when the evidence
    contradicts it, ``unknown`` when nothing found shows it either way. For a
    disqualifier (``is_disqualifier``), ``met`` means it applies. ``quote`` and
    ``source_url`` back a ``met`` verdict. ``is_disqualifier`` is ``None`` on
    checks scored before the field existed.
    """

    model_config = ConfigDict(extra="allow")

    criterion: str
    verdict: str
    quote: Optional[str] = None
    source_url: Optional[str] = None
    reason: str = ""
    is_disqualifier: Optional[bool] = None

    @property
    def disqualifier(self) -> bool:
        """True when this criterion is a disqualifier: ``is_disqualifier``
        when the API set it, else the API's keyword rule."""
        if isinstance(self.is_disqualifier, bool):
            return self.is_disqualifier
        return bool(_DISQUALIFIER_CRITERION.search(self.criterion or ""))


def _unverified_checks(
    checks: List[PeopleCriterionCheck],
) -> List[PeopleCriterionCheck]:
    """Checks a result does not confirm: see ``PeopleScore.unverified_criteria``."""
    return [
        check
        for check in checks
        if check.criterion
        and (check.verdict == PeopleCriterionVerdict.MET.value) == check.disqualifier
    ]


class PeopleScore(BaseModel):
    """Fit score and reasons.

    ``criteria_checks`` has one check per criterion. It is information only:
    a qualified result can still have ``unknown`` criteria. ``fully_verified``
    is true when every criterion is ``met`` and no disqualifier
    (``is_disqualifier``) is. Results scored before 2026-10-20 have no checks and
    ``fully_verified`` ``None``.
    """

    model_config = ConfigDict(extra="allow")

    value: Optional[float] = None
    qualified: Optional[bool] = None
    summary: Optional[str] = None
    matched_signals: List[str] = Field(default_factory=list)
    profile_fit: List[str] = Field(default_factory=list)
    buying_triggers: List[str] = Field(default_factory=list)
    evidence: List[str] = Field(default_factory=list)
    reasons: List[str] = Field(default_factory=list)
    concerns: List[str] = Field(default_factory=list)
    criteria_checks: List[PeopleCriterionCheck] = Field(default_factory=list)
    fully_verified: Optional[bool] = None

    @property
    def unverified_criteria(self) -> List[PeopleCriterionCheck]:
        """The checks this result does not confirm: every criterion whose
        verdict is not ``met``, plus every disqualifier that is ``met`` (it
        applies). Their ``criterion`` texts are what the CSV export lists in
        ``unverified_criteria``. A returned check with verdict ``met`` is a
        disqualifier that applies. A check without ``is_disqualifier`` (scored
        before it existed) uses the API's keyword rule. Information only: the
        result still qualified."""
        return _unverified_checks(self.criteria_checks)


class Person(BaseModel):
    """One qualified profile (X, LinkedIn) or creator (YouTube, TikTok).

    ``links`` items look like ``{"type": "website", "url": ...}`` and
    ``contacts`` items like ``{"type": "email", "value": ...}``.
    ``attributes`` holds platform details such as ``verified`` or ``headline``.
    On LinkedIn, TikTok and YouTube it also has ``enrichment`` (``ok`` or
    ``failed``) and, when the profile could not be read, ``enrichment_error``;
    the ``enrichment`` and ``enrichment_error`` properties read them.
    """

    model_config = ConfigDict(extra="allow")

    id: str
    platform: str
    handle: str
    url: Optional[str] = None
    name: Optional[str] = None
    avatar_url: Optional[str] = None
    bio: Optional[str] = None
    location: Optional[str] = None
    metrics: Dict[str, Any] = Field(default_factory=dict)
    attributes: Dict[str, Any] = Field(default_factory=dict)
    links: List[Dict[str, Any]] = Field(default_factory=list)
    contacts: List[Dict[str, Any]] = Field(default_factory=list)
    evidence: List[PeopleEvidence] = Field(default_factory=list)
    score: Optional[PeopleScore] = None

    @property
    def enrichment(self) -> Optional[str]:
        """``ok`` when the profile was read after search, ``failed`` when it
        could not be (a ``PeopleEnrichment`` value), or ``None`` when the
        platform does not report it."""
        value = self.attributes.get("enrichment")
        return value if isinstance(value, str) else None

    @property
    def enrichment_error(self) -> Optional[str]:
        """Why the profile could not be read (a ``PeopleEnrichmentError``
        value) when ``enrichment`` is ``failed``. Fields such as location or
        followers then come from the search hit only or are missing."""
        value = self.attributes.get("enrichment_error")
        return value if isinstance(value, str) else None


class PeopleResultsPage(BaseModel):
    """One page of task results.

    Pass ``next_cursor`` as ``cursor`` on the next call. When ``has_more`` is
    false you have every result found so far; calling again later with the same
    cursor returns only new results.
    """

    model_config = ConfigDict(extra="allow")

    task_id: str
    status: str
    results: List[Person]
    next_cursor: str
    has_more: bool


class PersonFoundBy(BaseModel):
    model_config = ConfigDict(extra="allow")

    task_id: str
    query: str
    found_at: str
    times_found: int


class PeopleProfile(Person):
    """A person from your searches, with the search that found them."""

    found_by: PersonFoundBy


class PeopleProfilesPage(BaseModel):
    model_config = ConfigDict(extra="allow")

    profiles: List[PeopleProfile]
    total: int
    next_cursor: Optional[str] = None


def _enum_values(value: Any) -> Any:
    """A list of enum members or strings as plain values (``None`` stays ``None``)."""
    if isinstance(value, (list, tuple)):
        return [_enum_value(item) for item in value]
    return value


# ─── Company Search Request Models ───────────────────────────────────────────
#
# Bodies for POST /desearch/companies/search and POST /desearch/companies/enrich.
# Both run as People Search tasks. The API validates ranges (query 3-1000
# characters, count 5-200, min_score 0-100, exclude up to 1000 domains, 1-200
# domains, up to 20 countries, max_cost_usd above 0, at most 100 and at least
# what count reserves), the ``roles`` and ``require`` names, and ``metadata``
# with the People Search rules; it returns 422 otherwise.


class CompanySearchFilters(BaseModel):
    """``countries``: where the companies should be, as ISO 3166-1 alpha-2
    codes (``DE``) or country names, up to 20; scoring treats them as a
    location criterion. ``require``: only deliver companies that have all of
    these (see ``CompanyRequirement``): ``email``, ``phone``, ``linkedin``,
    ``leader``, ``leader_email``. A company that does not have them once the
    stage that can show them has run is not delivered and not billed."""

    model_config = ConfigDict(extra="allow")

    countries: Optional[List[str]] = None
    require: Optional[List[str]] = None

    @field_validator("require", mode="before")
    @classmethod
    def _require_values(cls, value: Any) -> Any:
        return _enum_values(value)


class CompanySearchRequest(BaseModel):
    """Find companies from a description and collect their public contact data.

    ``max_cost_usd``: a search budget in USD; the search then keeps going
    until it delivers ``count`` or spends it, and bills its search effort up
    to it. ``continue_from``: the ``task_id`` of an ended Company Search whose
    companies this one leaves out. See ``Desearch.company_search``.
    """

    model_config = ConfigDict(extra="allow")

    query: str
    count: Optional[int] = None
    min_score: Optional[int] = None
    exclude: Optional[List[str]] = None
    roles: Optional[List[str]] = None
    infer_emails: Optional[bool] = None
    verify_emails: Optional[bool] = None
    filters: Optional[CompanySearchFilters] = None
    metadata: Optional[Dict[str, str]] = None
    max_cost_usd: Optional[float] = None
    continue_from: Optional[str] = None

    @field_validator("roles", mode="before")
    @classmethod
    def _roles_values(cls, value: Any) -> Any:
        return _enum_values(value)

    @field_validator("continue_from", mode="before")
    @classmethod
    def _continue_from_text(cls, value: Any) -> Any:
        # A task_id may be passed as a UUID.
        return str(value) if isinstance(value, UUID) else value


class CompanyEnrichRequest(BaseModel):
    """Collect public contact data for companies you already know, by domain."""

    model_config = ConfigDict(extra="allow")

    domains: List[str]
    roles: Optional[List[str]] = None
    infer_emails: Optional[bool] = None
    verify_emails: Optional[bool] = None
    metadata: Optional[Dict[str, str]] = None

    @field_validator("roles", mode="before")
    @classmethod
    def _roles_values(cls, value: Any) -> Any:
        return _enum_values(value)


# ─── Company Search Response Models ──────────────────────────────────────────
#
# A company is published as soon as the stages its request needs have run, and
# the later stages fill it in while you read it. Every field the worker writes
# after the first stage is optional, and every model keeps extra fields.


class CompanyTaskWarning(BaseModel):
    """Something that made part of a task less reliable without failing it,
    e.g. ``code`` ``enrichment_time_limit``."""

    model_config = ConfigDict(extra="allow")

    code: str
    message: Optional[str] = None


class CompanyTask(BaseModel):
    """A Company Search or Company Enrich task. Timestamps are ISO 8601 strings.

    ``search_type`` is ``company_search`` or ``company_enrich``, and
    ``platform`` (the task's service) ``company`` or ``company_enrich``.
    ``query`` is the description (Company Search) or a short label of the
    domains such as ``acme.com, beta.io and 3 more`` (Company Enrich).
    ``count`` is the companies asked for (Company Enrich: the domains left
    after deduplication). ``request`` is the normalized request; it keeps
    ``max_cost_usd`` and ``continue_from`` when they were sent, and a
    continued search's ``exclude`` lists the earlier search's companies too.
    ``interpreted["interpretation"]["only_domains"]`` lists the domains a
    query restricted the search to, when it named the only companies wanted
    with their websites.

    ``stage`` is ``planning``, ``searching``, ``processing``, ``enriching``
    (every company is published and only later stages of some are left) or
    ``finalizing``. ``progress`` counts ``candidates_found``,
    ``candidates_processed``, ``qualified``, ``filtered`` (by reason:
    ``unreachable``, ``not_a_company``, ``below_min_score``,
    ``no_<requirement>``), ``enrichment`` (``published``, ``complete``,
    ``pending``, ``failed``) and ``email_checks`` (``checked``, ``valid``,
    ``invalid``, ``risky``, ``unknown``). A search with ``max_cost_usd`` also
    has ``effort_units``: its search effort, in companies at the route price,
    billed where the companies delivered do not cover it.

    ``completion_reason`` says why the task ended (a ``CompanyCompletionReason``
    value; ``None`` while it is queued, running or paused), and
    ``coverage_limited`` is true when a budget stopped it before ``count``.
    ``warnings`` can include ``scope_not_applied``: the query names the only
    companies wanted without their websites, so the search was not restricted.
    ``cost_usd`` and ``usage_count`` are set on the response of the call that
    created the task (what it reserved).
    """

    model_config = ConfigDict(extra="allow")

    task_id: str
    search_type: str
    platform: str
    status: str
    stage: Optional[str] = None
    query: str
    count: int
    result_count: int
    request: Optional[Dict[str, Any]] = None
    metadata: Dict[str, str] = Field(default_factory=dict)
    interpreted: Optional[Dict[str, Any]] = None
    progress: Dict[str, Any] = Field(default_factory=dict)
    errors: List[Any] = Field(default_factory=list)
    completion_reason: Optional[str] = None
    coverage_limited: bool = False
    warnings: List[CompanyTaskWarning] = Field(default_factory=list)
    reserved_cost_usd: float
    final_cost_usd: Optional[float] = None
    refunded_usd: Optional[float] = None
    cost_usd: Optional[float] = None
    usage_count: Optional[int] = None
    created_by: Optional[PeopleTaskCreatedBy] = None
    created_at: str
    started_at: Optional[str] = None
    paused_at: Optional[str] = None
    finished_at: Optional[str] = None
    results_expire_at: Optional[str] = None
    links: Optional[PeopleTaskLinks] = None

    @property
    def is_finished(self) -> bool:
        """True once the task has ended and will not change again."""
        return self.status in PEOPLE_TASK_ENDED_STATUSES


class CompanyTaskList(BaseModel):
    model_config = ConfigDict(extra="allow")

    tasks: List[CompanyTask]
    next_cursor: Optional[str] = None


class CompanyEmailChecks(BaseModel):
    """What an email check found. ``mx``: ``ok``, ``implicit``, ``none``,
    ``error``. ``smtp``: ``accepted``, ``rejected``, ``catch_all``,
    ``unreachable``, ``skipped``. ``web``: ``found``, ``not_found``,
    ``skipped``."""

    model_config = ConfigDict(extra="allow")

    syntax: Optional[bool] = None
    mx: Optional[str] = None
    smtp: Optional[str] = None
    web: Optional[str] = None


class CompanyEmailVerification(BaseModel):
    """``status`` (a ``CompanyEmailStatus`` value): ``valid``, ``invalid``,
    ``risky`` (catch-all domain, or no MX but an A record) or ``unknown``
    (nothing could confirm or refute it)."""

    model_config = ConfigDict(extra="allow")

    status: Optional[str] = None
    checks: Optional[CompanyEmailChecks] = None
    checked_at: Optional[str] = None


class CompanyEmail(BaseModel):
    """An email of the company or of one of its leaders.

    ``type``: ``personal``, ``leadership``, ``sales``, ``general``, ``press``,
    ``support``, ``careers``, ``legal`` or ``other``. ``source``: ``website``,
    ``search``, ``linkedin`` or ``inferred``; ``source_url`` is the page it was
    found on (``None`` when inferred). ``confidence`` and ``pattern`` are set
    on inferred emails only: ``high`` when the pattern (e.g. ``first.last``)
    was learned from this company's own addresses, ``low`` for a common one.
    ``verification`` is ``None`` until the email checks have run (or when
    ``verify_emails`` is false).
    """

    model_config = ConfigDict(extra="allow")

    value: str
    type: Optional[str] = None
    source: Optional[str] = None
    source_url: Optional[str] = None
    on_domain: Optional[bool] = None
    person: Optional[str] = None
    confidence: Optional[str] = None
    pattern: Optional[str] = None
    verification: Optional[CompanyEmailVerification] = None


class CompanyPhone(BaseModel):
    """``value`` is E.164 when the number parses, otherwise the digits as
    written (``raw`` is the number as written on the page). ``type``:
    ``main``, ``sales``, ``support``, ``mobile`` or ``other``."""

    model_config = ConfigDict(extra="allow")

    value: str
    type: Optional[str] = None
    source: Optional[str] = None
    source_url: Optional[str] = None
    raw: Optional[str] = None


class CompanySocial(BaseModel):
    """``type``: ``linkedin``, ``x``, ``facebook``, ``instagram``, ``github``,
    ``youtube``, ``tiktok``, ``crunchbase``, ``discord``, ``telegram`` or
    ``medium``."""

    model_config = ConfigDict(extra="allow")

    type: str
    url: str
    handle: Optional[str] = None
    source: Optional[str] = None
    source_url: Optional[str] = None


class CompanyPage(BaseModel):
    """A page that was read. ``type``: ``home``, ``contact``, ``about``,
    ``team``, ``imprint``, ``legal`` or ``other``."""

    model_config = ConfigDict(extra="allow")

    type: str
    url: str


class CompanyLocation(BaseModel):
    model_config = ConfigDict(extra="allow")

    country: Optional[str] = None
    city: Optional[str] = None
    address: Optional[str] = None


class CompanyPersonEvidence(BaseModel):
    """What shows a leader's role, and where (``source``: ``website``,
    ``linkedin`` or ``search``)."""

    model_config = ConfigDict(extra="allow")

    quote: Optional[str] = None
    source_url: Optional[str] = None
    source: Optional[str] = None


class CompanyPerson(BaseModel):
    """A leader of the company.

    ``roles`` lists which of the request's ``roles`` this person holds.
    ``verified`` is true when a quote on the company's own site or the
    person's current LinkedIn position shows the role.
    """

    model_config = ConfigDict(extra="allow")

    name: str
    title: Optional[str] = None
    roles: List[str] = Field(default_factory=list)
    linkedin_url: Optional[str] = None
    x_url: Optional[str] = None
    github_url: Optional[str] = None
    emails: List[CompanyEmail] = Field(default_factory=list)
    phones: List[CompanyPhone] = Field(default_factory=list)
    evidence: Optional[CompanyPersonEvidence] = None
    verified: Optional[bool] = None


class CompanyPrimaryContact(BaseModel):
    """The person to contact first; ``reason`` says why they were picked."""

    model_config = ConfigDict(extra="allow")

    name: Optional[str] = None
    title: Optional[str] = None
    email: Optional[str] = None
    linkedin_url: Optional[str] = None
    reason: Optional[str] = None


class CompanyContactCoverage(BaseModel):
    """What was found, under the same names as ``CompanySearchFilters.require``."""

    model_config = ConfigDict(extra="allow")

    email: Optional[bool] = None
    phone: Optional[bool] = None
    linkedin: Optional[bool] = None
    leader: Optional[bool] = None
    leader_email: Optional[bool] = None


class CompanyEnrichmentStages(BaseModel):
    """Each stage: ``pending``, ``done``, ``failed`` or ``skipped`` (turned
    off by the request, such as ``infer_emails=False``, nothing to do, or cut
    by the task's time limit, which ``CompanyEnrichment.errors`` then says)."""

    model_config = ConfigDict(extra="allow")

    profile: Optional[str] = None
    contacts: Optional[str] = None
    people: Optional[str] = None
    email_patterns: Optional[str] = None
    email_check: Optional[str] = None


class CompanyEnrichmentError(BaseModel):
    model_config = ConfigDict(extra="allow")

    stage: Optional[str] = None
    message: Optional[str] = None


class CompanyEnrichment(BaseModel):
    """``status`` is ``partial`` while any stage is ``pending``, then ``complete``
    (a stage cut by the task's time limit is ``skipped``)."""

    model_config = ConfigDict(extra="allow")

    status: Optional[str] = None
    stages: Optional[CompanyEnrichmentStages] = None
    errors: List[CompanyEnrichmentError] = Field(default_factory=list)


class CompanyScore(BaseModel):
    """Fit score of a Company Search result (Company Enrich has none).

    ``relevance`` is ``high``, ``medium`` or ``low``. ``criteria_checks`` has
    one ``PeopleCriterionCheck`` per criterion: what the company's own pages
    confirm. It is information only. ``fully_verified`` is true when every
    criterion is ``met`` and no disqualifier (``is_disqualifier``) is.
    """

    model_config = ConfigDict(extra="allow")

    value: Optional[float] = None
    qualified: Optional[bool] = None
    relevance: Optional[str] = None
    summary: Optional[str] = None
    matched_signals: List[str] = Field(default_factory=list)
    reasons: List[str] = Field(default_factory=list)
    concerns: List[str] = Field(default_factory=list)
    criteria_checks: List[PeopleCriterionCheck] = Field(default_factory=list)
    fully_verified: Optional[bool] = None

    @property
    def unverified_criteria(self) -> List[PeopleCriterionCheck]:
        """The checks this company does not confirm, as in
        ``PeopleScore.unverified_criteria``: every criterion whose verdict is
        not ``met``, plus every disqualifier that is ``met``. Their
        ``criterion`` texts are what the CSV export lists in
        ``unverified_criteria``."""
        return _unverified_checks(self.criteria_checks)


class CompanyFoundBy(BaseModel):
    """The search that found the company. ``kind`` says how, e.g. ``direct``
    (a hit on the company's own site)."""

    model_config = ConfigDict(extra="allow")

    query: Optional[str] = None
    url: Optional[str] = None
    title: Optional[str] = None
    kind: Optional[str] = None


class Company(BaseModel):
    """One company (``id`` ``company:<domain>``, ``handle`` its domain).

    Published once the stages its request needs have run; the later stages
    fill it in (``enrichment.status`` is ``partial`` until then). ``emails``
    leaves out system addresses (noreply@, postmaster@ ...) and junk.
    ``primary_email`` is the company's best email: never a ``support``,
    ``legal``, ``careers``, ``press`` or ``other`` address, and an inferred
    one only when it is ``valid``. ``people`` holds the leaders with one of
    the request's ``roles``. ``score`` is ``None`` for Company Enrich.
    """

    model_config = ConfigDict(extra="allow")

    id: str
    platform: str
    handle: str
    domain: str
    url: Optional[str] = None
    name: Optional[str] = None
    description: Optional[str] = None
    logo_url: Optional[str] = None
    location: Optional[CompanyLocation] = None
    industry: Optional[str] = None
    emails: List[CompanyEmail] = Field(default_factory=list)
    phones: List[CompanyPhone] = Field(default_factory=list)
    socials: List[CompanySocial] = Field(default_factory=list)
    pages: List[CompanyPage] = Field(default_factory=list)
    people: List[CompanyPerson] = Field(default_factory=list)
    primary_email: Optional[CompanyEmail] = None
    primary_contact: Optional[CompanyPrimaryContact] = None
    contact_coverage: Optional[CompanyContactCoverage] = None
    enrichment: Optional[CompanyEnrichment] = None
    score: Optional[CompanyScore] = None
    found_by: List[CompanyFoundBy] = Field(default_factory=list)


class CompanyResultsPage(BaseModel):
    """One page of companies.

    Pass ``next_cursor`` as ``cursor`` on the next call to get only companies
    delivered after this page. Companies already delivered are filled in place
    by later stages: read again without ``cursor`` to get their latest version.
    """

    model_config = ConfigDict(extra="allow")

    task_id: str
    status: str
    results: List[Company]
    next_cursor: str
    has_more: bool


# ─── Monitors Request Models ─────────────────────────────────────────────────
#
# Bodies for POST /desearch/monitors, PATCH /desearch/monitors/{monitor_id} and
# POST /desearch/monitors/estimate. The API validates ranges (query 3-500
# characters, at most 5 criteria of 300 characters, min_score 0-100, web.count
# 10/15/20, x.count 1-100, tiktok.count and meta_ads.count 10/20/30, at most 20
# metadata keys of 64 characters with string values of at most 500, at most 10
# watched accounts and 10 hashtags per source with valid names, and at least one
# watched account or hashtag for instagram and one page for facebook on create
# and update) and that the webhook URL is HTTPS on a public address; it returns
# 400 or 422 otherwise.


class MonitorWebOptions(BaseModel):
    """``count``: pages read per run, 10, 15 or 20 (the API default is 10)."""

    model_config = ConfigDict(extra="allow")

    count: Optional[int] = None


class MonitorXOptions(BaseModel):
    """``count``: newest posts read per run, 1-100 (the API default is 20).
    ``lang``: only posts in this language, e.g. ``en``. ``min_likes``: only
    posts with at least this many likes. ``accounts``: up to 10 X usernames
    to watch (``OpenAI``, ``@OpenAI`` or a profile URL); each run then reads
    every account's timeline (20 posts, so ``count`` is not used) instead of
    searching, and ``lang`` and ``min_likes`` filter it. The API returns the
    names cleaned (``OpenAI``)."""

    model_config = ConfigDict(extra="allow")

    count: Optional[int] = None
    lang: Optional[str] = None
    min_likes: Optional[int] = None
    accounts: Optional[List[str]] = None


class MonitorRedditOptions(BaseModel):
    """``subreddits``: up to 10 subreddits to watch (``LocalLLaMA``,
    ``r/LocalLLaMA`` or a URL); each run then reads their newest posts instead
    of searching. The API returns the names cleaned (``LocalLLaMA``)."""

    model_config = ConfigDict(extra="allow")

    subreddits: Optional[List[str]] = None


class MonitorYouTubeOptions(BaseModel):
    """``channels``: up to 10 channels to watch (``@handle``, a ``UC…`` channel
    ID or a channel URL); each run then reads their latest videos instead of
    searching. The API keeps a handle as ``@handle`` and an ID as is."""

    model_config = ConfigDict(extra="allow")

    channels: Optional[List[str]] = None


class MonitorTikTokOptions(BaseModel):
    """``count``: posts read per run, 10, 20 or 30 (the API default is 10; per
    account and per hashtag with ``accounts`` or ``hashtags``). ``accounts``:
    up to 10 TikTok usernames to watch (``openai``, ``@openai`` or a profile
    URL); each run then reads every profile's newest posts instead of
    searching by keyword. The API returns the names cleaned (``openai``).
    ``hashtags``: up to 10 hashtags to watch, in any script (``skincare``,
    ``#სილამაზე`` or a ``https://www.tiktok.com/tag/skincare`` URL); a hashtag
    feed lists posts from any account, so it finds posts outside the watched
    accounts. The API returns them without ``#`` (``skincare``). TikTok search
    has no working date filter and ranks by relevance, so a keyword monitor
    finds a new video only when it reaches TikTok's top results; to follow
    creators or a tag, watch their accounts or the hashtag."""

    model_config = ConfigDict(extra="allow")

    count: Optional[int] = None
    accounts: Optional[List[str]] = None
    hashtags: Optional[List[str]] = None


class MonitorThreadsOptions(BaseModel):
    """``accounts``: up to 10 Threads usernames to watch (``zuck``, ``@zuck``
    or a profile URL); each run then reads every profile's newest posts
    instead of searching. Threads keyword search returns loosely matched
    posts, so watching accounts works better. The API returns the names
    cleaned (``zuck``)."""

    model_config = ConfigDict(extra="allow")

    accounts: Optional[List[str]] = None


class MonitorInstagramOptions(BaseModel):
    """``accounts``: up to 10 Instagram usernames to watch (``openai``,
    ``@openai`` or a profile URL). ``hashtags``: up to 10 hashtags to watch,
    in any script (``skincare``, ``#სილამაზე`` or a
    ``https://www.instagram.com/explore/tags/skincare/`` URL); a hashtag feed
    lists posts from any account, so it finds posts outside the watched
    accounts. Instagram has no keyword search here, so the ``instagram``
    source needs at least one account or hashtag (the API returns 422
    otherwise). Each run reads up to 12 posts per account and per hashtag.
    The API returns the names cleaned (``openai``) and the hashtags without
    ``#`` (``skincare``)."""

    model_config = ConfigDict(extra="allow")

    accounts: Optional[List[str]] = None
    hashtags: Optional[List[str]] = None


class MonitorFacebookOptions(BaseModel):
    """``pages``: 1-10 Facebook pages to watch (``NASA``, a numeric page ID or
    a page URL). Facebook has no keyword search or hashtag feed for posts, so
    the ``facebook`` source needs at least one (the API returns 422
    otherwise); for ads by keyword use ``meta_ads``. Each run reads up to 10 newest posts
    per page. The API returns a page name or numeric ID; ``profile.php?id=…``
    and ``/pages/Name/123…`` URLs become the ID."""

    model_config = ConfigDict(extra="allow")

    pages: Optional[List[str]] = None


class MonitorMetaAdsOptions(BaseModel):
    """``count``: Meta Ad Library results read per run, 10, 20 or 30 (the API
    default is 10). The Ad Library matches keywords, so the monitor's
    ``query`` should be a brand, product or short phrase (``ChatGPT``); a
    sentence finds nothing. It has no date filter: an ad is new the first time
    a run sees it, if it started within the last 30 days."""

    model_config = ConfigDict(extra="allow")

    count: Optional[int] = None


class MonitorOptions(BaseModel):
    """Per-source settings.

    With watched accounts (``x.accounts``, ``reddit.subreddits``,
    ``youtube.channels``, ``tiktok.accounts``, ``threads.accounts``) or
    watched hashtags (``tiktok.hashtags``, ``instagram.hashtags``) a source
    reads those feeds instead of searching. ``instagram`` and ``facebook``
    only read watched feeds (``instagram.accounts`` or
    ``instagram.hashtags``, ``facebook.pages``) and need at least one. The
    ``query`` and ``criteria`` still decide what is kept; ``min_score=0``
    keeps every new post. An account or hashtag that cannot be read is listed
    in the run's ``stats["sources"][<source>]["accounts_failed"]`` or
    ``["hashtags_failed"]``.
    """

    model_config = ConfigDict(extra="allow")

    web: Optional[MonitorWebOptions] = None
    x: Optional[MonitorXOptions] = None
    reddit: Optional[MonitorRedditOptions] = None
    youtube: Optional[MonitorYouTubeOptions] = None
    threads: Optional[MonitorThreadsOptions] = None
    tiktok: Optional[MonitorTikTokOptions] = None
    instagram: Optional[MonitorInstagramOptions] = None
    facebook: Optional[MonitorFacebookOptions] = None
    meta_ads: Optional[MonitorMetaAdsOptions] = None


class MonitorWebhookConfig(BaseModel):
    """Where a monitor sends new items. ``url`` must be HTTPS on a public
    address; redirects are not followed. ``events`` defaults to
    ``monitor.items.found`` and ``monitor.run.failed`` (see ``MonitorEvent``)."""

    model_config = ConfigDict(extra="allow")

    url: str
    events: Optional[List[str]] = None

    @field_validator("events", mode="before")
    @classmethod
    def _events_values(cls, value: Any) -> Any:
        return _enum_values(value)


class MonitorCreateRequest(BaseModel):
    """Create a monitor: a search that runs on a schedule and keeps only what is new."""

    model_config = ConfigDict(extra="allow")

    query: str
    name: Optional[str] = None
    criteria: Optional[List[str]] = None
    sources: Optional[List[str]] = None
    interval: Optional[str] = None
    options: Optional[MonitorOptions] = None
    min_score: Optional[int] = None
    summary: Optional[bool] = None
    webhook: Optional[MonitorWebhookConfig] = None
    metadata: Optional[Dict[str, str]] = None
    run_now: Optional[bool] = None
    monthly_limit_usd: Optional[float] = None

    @field_validator("sources", mode="before")
    @classmethod
    def _sources_values(cls, value: Any) -> Any:
        return _enum_values(value)

    @field_validator("interval", mode="before")
    @classmethod
    def _interval_value(cls, value: Any) -> Any:
        return _enum_value(value)


class MonitorUpdateRequest(BaseModel):
    """Change a monitor. Every field is optional; only the ones set are sent."""

    model_config = ConfigDict(extra="allow")

    query: Optional[str] = None
    name: Optional[str] = None
    criteria: Optional[List[str]] = None
    sources: Optional[List[str]] = None
    interval: Optional[str] = None
    options: Optional[MonitorOptions] = None
    min_score: Optional[int] = None
    summary: Optional[bool] = None
    status: Optional[str] = None
    webhook: Optional[MonitorWebhookConfig] = None
    metadata: Optional[Dict[str, str]] = None
    monthly_limit_usd: Optional[float] = None

    @field_validator("sources", mode="before")
    @classmethod
    def _sources_values(cls, value: Any) -> Any:
        return _enum_values(value)

    @field_validator("interval", "status", mode="before")
    @classmethod
    def _single_values(cls, value: Any) -> Any:
        return _enum_value(value)


class MonitorEstimateRequest(BaseModel):
    """What one run (and a month of runs) of a monitor with these settings can cost at most."""

    model_config = ConfigDict(extra="allow")

    sources: Optional[List[str]] = None
    options: Optional[MonitorOptions] = None
    summary: Optional[bool] = None
    interval: Optional[str] = None

    @field_validator("sources", mode="before")
    @classmethod
    def _sources_values(cls, value: Any) -> Any:
        return _enum_values(value)

    @field_validator("interval", mode="before")
    @classmethod
    def _interval_value(cls, value: Any) -> Any:
        return _enum_value(value)


# ─── Monitors Response Models ────────────────────────────────────────────────
#
# Timestamps are ISO 8601 strings and amounts are USD. Every model keeps extra
# fields so a newer API does not break older clients.


class MonitorWebhookDelivery(BaseModel):
    """The newest delivery to a monitor's webhook. ``status`` is ``pending``
    (waiting for its first or next attempt at ``next_attempt_at``, with the
    last answer in ``status_code`` and ``error``), ``delivered``, ``failed``
    (every retry used), or ``superseded_purged`` (retired because a private
    run's content was acknowledged). ``event`` is a ``MonitorEvent`` value.
    Test events from :meth:`Desearch.test_monitor_webhook` are not
    deliveries and do not change it."""

    model_config = ConfigDict(extra="allow")

    event: str
    status: str
    attempts: int = 0
    status_code: Optional[int] = None
    error: Optional[str] = None
    created_at: Optional[str] = None
    next_attempt_at: Optional[str] = None
    delivered_at: Optional[str] = None


class MonitorWebhook(BaseModel):
    """A monitor's webhook. ``consecutive_failures`` counts deliveries in a row
    that failed every attempt; at 5 the monitor pauses with ``paused_reason``
    ``webhook_failing``. ``last_delivery`` is the newest delivery, ``None``
    before the first."""

    model_config = ConfigDict(extra="allow")

    url: str
    events: List[str] = Field(default_factory=list)
    consecutive_failures: int = 0
    last_delivery: Optional[MonitorWebhookDelivery] = None


class MonitorLastRun(BaseModel):
    model_config = ConfigDict(extra="allow")

    run_id: str
    status: str
    item_count: int = 0
    cost_usd: Optional[float] = None
    fail_reason: Optional[str] = None
    created_at: Optional[str] = None
    finished_at: Optional[str] = None


class MonitorStats(BaseModel):
    model_config = ConfigDict(extra="allow")

    runs: int = 0
    items: int = 0
    spent_usd: float = 0.0


class Monitor(BaseModel):
    """A monitor. ``status`` is ``active`` or ``paused``; ``paused_reason`` is
    ``None``, ``user``, ``insufficient_credits``, ``webhook_failing``,
    ``monthly_limit`` (starts again by itself on the 1st of next month, UTC,
    shown in ``next_run_at``), ``owner_revoked`` (the key that owns the monitor
    was revoked; it cannot resume) or ``private_provider_unavailable``.
    ``max_run_cost_usd`` is the most one run can cost (held on the balance
    while it runs). ``monthly_limit_usd`` is the most it may spend in a
    calendar month (UTC), ``None`` for no limit; ``spent_this_month_usd`` (what
    this month's runs were billed, with what a run in progress still holds) and
    ``items_this_month`` count this month. ``webhook_secret`` (``whsec_…``) is set only on the
    response of create (with a webhook), of an update that changes the webhook
    URL, and of :meth:`Desearch.rotate_monitor_webhook_secret`; keep it to
    verify deliveries with :func:`desearch_py.verify_webhook_signature`."""

    model_config = ConfigDict(extra="allow")

    monitor_id: str
    name: Optional[str] = None
    query: str
    criteria: List[str] = Field(default_factory=list)
    sources: List[str] = Field(default_factory=list)
    interval: str
    options: Dict[str, Any] = Field(default_factory=dict)
    min_score: int
    summary: bool = False
    status: str
    paused_reason: Optional[str] = None
    webhook: Optional[MonitorWebhook] = None
    metadata: Dict[str, str] = Field(default_factory=dict)
    max_run_cost_usd: float
    monthly_limit_usd: Optional[float] = None
    spent_this_month_usd: Optional[float] = None
    items_this_month: Optional[int] = None
    next_run_at: Optional[str] = None
    last_run: Optional[MonitorLastRun] = None
    stats: MonitorStats = Field(default_factory=MonitorStats)
    created_at: str
    updated_at: str
    webhook_secret: Optional[str] = None


class MonitorList(BaseModel):
    """One page of monitors, newest first. ``next_cursor`` is ``None`` on the last page."""

    model_config = ConfigDict(extra="allow")

    monitors: List[Monitor]
    next_cursor: Optional[str] = None


class MonitorItem(BaseModel):
    """An item a monitor kept. ``score`` (0-100) is the lowest of ``relevant``
    and the criteria; ``signals`` holds ``relevant`` and ``new_info`` (0-1),
    plus ``criteria`` (the lowest answer across the criteria) when the monitor
    has criteria. Meta ads are screened with their own relevance question and
    have no ``new_info``.
    ``data`` holds source fields: X ``likes``, ``reposts``, ``replies``,
    ``views``; Reddit ``subreddit``, ``score``, ``comments``; YouTube
    ``channel``, ``views``, ``thumbnail``; TikTok ``views``, ``likes``,
    ``comments``, ``shares``, ``saves``, ``duration_s``; Threads ``likes``;
    Instagram ``likes``, ``comments``, ``views``, ``media_type``; Facebook
    ``reactions``, ``comments``, ``shares``, ``views``; Meta ads ``page``,
    ``active``, ``cta``, ``link`` (the ad's landing page), ``platforms``,
    ``thumbnail``, with the ad headline as ``title`` and ``url`` the Ad
    Library record; web ``highlights``, ``domain``. TikTok, Instagram and
    Facebook items also have ``post_id`` (the ID
    ``GET /desearch/social/post`` gives the same post; an Instagram
    shortcode), ``type`` (``video``, ``image``, ``carousel``, ``reel``, …),
    ``hashtags``, ``mentions`` (TikTok and Instagram), ``media`` (links to the
    post's videos and pictures) and ``thumbnail``; media and thumbnail links
    expire after a few days. The metrics are the post's when the run found
    it; ``GET /desearch/social/post?url=<link>`` reads them again
    (``author=true`` adds the author's followers). An item read from a
    watched account also has ``account``, the name it was watched as, and one
    read from a watched hashtag has ``hashtag``."""

    model_config = ConfigDict(extra="allow")

    item_id: str
    run_id: Optional[str] = None
    source: str
    url: Optional[str] = None
    title: Optional[str] = None
    text: Optional[str] = None
    author: Optional[Dict[str, Any]] = None
    published_at: Optional[str] = None
    score: Optional[int] = None
    signals: Dict[str, Any] = Field(default_factory=dict)
    found_at: str
    data: Dict[str, Any] = Field(default_factory=dict)


class MonitorRun(BaseModel):
    """One run of a monitor. ``trigger`` is ``schedule`` or ``manual``.
    ``fail_reason`` is ``None``, ``insufficient_credits``,
    ``monthly_limit_reached``, ``all_sources_failed``, ``worker_lost`` or ``internal_error``.
    ``stats.sources`` counts per source what was ``fetched``, ``in_window``,
    ``new`` and ``passed``, with ``accounts_failed`` and ``hashtags_failed``
    listing watched accounts and hashtags that could not be read;
    ``stats.screen`` is ``ai`` (screened by an AI classifier) or ``keyword``
    (the fallback). ``reserved_usd`` is the hold and ``cost_usd`` what the run was
    billed (``None`` until it is billed). ``content_state`` (``active``,
    ``available`` or ``purged``), ``content_expires_at`` and
    ``content_generation`` are set only on runs of a private monitor."""

    model_config = ConfigDict(extra="allow")

    run_id: str
    monitor_id: str
    trigger: str
    status: str
    fail_reason: Optional[str] = None
    window_start: Optional[str] = None
    window_end: Optional[str] = None
    item_count: int = 0
    stats: Dict[str, Any] = Field(default_factory=dict)
    summary: Optional[str] = None
    reserved_usd: Optional[float] = None
    cost_usd: Optional[float] = None
    created_at: str
    started_at: Optional[str] = None
    finished_at: Optional[str] = None
    content_state: Optional[str] = None
    content_expires_at: Optional[str] = None
    content_generation: Optional[str] = None

    @property
    def is_finished(self) -> bool:
        """True once the run has ended (completed, failed or cancelled)."""
        return self.status in MONITOR_RUN_ENDED_STATUSES


class MonitorRunWithItems(MonitorRun):
    """A run with the items it kept, most relevant first."""

    items: List[MonitorItem] = Field(default_factory=list)


class MonitorRunList(BaseModel):
    """One page of runs, newest first. ``next_cursor`` is ``None`` on the last page."""

    model_config = ConfigDict(extra="allow")

    runs: List[MonitorRun]
    next_cursor: Optional[str] = None


class MonitorItemList(BaseModel):
    """One page of items, newest first. ``next_cursor`` is ``None`` on the last page."""

    model_config = ConfigDict(extra="allow")

    items: List[MonitorItem]
    next_cursor: Optional[str] = None


class MonitorEstimate(BaseModel):
    """The most one run can cost, runs per month at the interval, and the most
    a month can cost. ``breakdown`` is the most each part of a run can cost."""

    model_config = ConfigDict(extra="allow")

    max_run_cost_usd: float
    runs_per_month: int
    max_monthly_cost_usd: float
    breakdown: Dict[str, float] = Field(default_factory=dict)


class MonitorDeleted(BaseModel):
    model_config = ConfigDict(extra="allow")

    monitor_id: str
    deleted: bool


class MonitorWebhookTest(BaseModel):
    """What the monitor's webhook answered a signed ``monitor.test`` event.
    ``delivered`` means a 2xx."""

    model_config = ConfigDict(extra="allow")

    delivered: bool
    status_code: Optional[int] = None
    error: Optional[str] = None
    duration_ms: int = 0


class MonitorWebhookSecret(BaseModel):
    """The new signing secret, returned once."""

    model_config = ConfigDict(extra="allow")

    webhook_secret: str


class MonitorWebhookMonitor(BaseModel):
    model_config = ConfigDict(extra="allow")

    monitor_id: str
    name: Optional[str] = None
    metadata: Dict[str, str] = Field(default_factory=dict)


class MonitorWebhookEvent(BaseModel):
    """The JSON body of a webhook delivery. ``type`` is a ``MonitorEvent``
    value or ``monitor.test``; ``run`` is ``None`` on test events. Verify the
    ``Desearch-Signature`` header with :func:`desearch_py.verify_webhook_signature`
    before trusting it."""

    model_config = ConfigDict(extra="allow")

    id: str
    type: str
    created_at: Optional[str] = None
    monitor: MonitorWebhookMonitor
    run: Optional[MonitorRun] = None
    items: List[MonitorItem] = Field(default_factory=list)


# ─── Error Response Models ────────────────────────────────────────────────────


class ValidationError(BaseModel):
    model_config = ConfigDict(extra="allow")

    loc: List[Union[str, int]]
    msg: str
    type: str


class HTTPValidationError(BaseModel):
    model_config = ConfigDict(extra="allow")

    detail: Optional[List[ValidationError]] = None


class UnauthorizedResponse(BaseModel):
    model_config = ConfigDict(extra="allow")

    detail: Dict[str, Union[str, int]]


class TooManyRequestsResponse(BaseModel):
    model_config = ConfigDict(extra="allow")

    detail: Dict[str, Union[str, int]]


class InternalServerErrorResponse(BaseModel):
    model_config = ConfigDict(extra="allow")

    detail: Dict[str, Union[str, int]]


class MovedPermanentlyResponse(BaseModel):
    model_config = ConfigDict(extra="allow")

    detail: Dict[str, Union[str, int]]
