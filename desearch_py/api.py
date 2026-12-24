from __future__ import annotations

import asyncio
import codecs
import json
import logging
import math
import warnings
from typing import (
    Any,
    AsyncGenerator,
    AsyncIterator,
    Dict,
    List,
    NamedTuple,
    Optional,
    Tuple,
    Type,
    Union,
    cast,
)
from urllib.parse import quote
from uuid import UUID

import aiohttp
from pydantic import BaseModel, ValidationError

from .models import (
    Company,
    CompanyEnrichRequest,
    CompanyResultsPage,
    CompanySearchFilters,
    CompanySearchRequest,
    CompanyTask,
    CompanyTaskList,
    CompanyTaskType,
    DesearchCostMetadata,
    DesearchResponse,
    FacebookComment,
    FacebookPost,
    FacebookProfile,
    InstagramComment,
    InstagramMedia,
    InstagramProfile,
    InstagramSearchResult,
    NetworkStatsEvent,
    NetworkStatsHistoryResponse,
    NetworkStatsResponse,
    RedditComment,
    RedditPost,
    RedditSubreddit,
    SearchApiMode,
    SearchApiResponse,
    TikTokComment,
    TikTokPost,
    TikTokProfile,
    ThreadsPost,
    ThreadsPostDetail,
    ThreadsProfile,
    ThreadsUser,
    YouTubeChannel,
    YouTubeComment,
    YouTubeItem,
    YouTubeTranscript,
    YouTubeVideo,
    LinkedInProfileSearchFilters,
    LinkedInProfileSearchRequest,
    Monitor,
    MonitorCreateRequest,
    MonitorDeleted,
    MonitorEstimate,
    MonitorEstimateRequest,
    MonitorInterval,
    MonitorItem,
    MonitorItemList,
    MonitorList,
    MonitorOptions,
    MonitorRun,
    MonitorRunList,
    MonitorRunWithItems,
    MonitorSource,
    MonitorStatus,
    MonitorUpdateRequest,
    MonitorWebhookConfig,
    MonitorWebhookSecret,
    MonitorWebhookTest,
    PeopleExportFormat,
    PeoplePlatform,
    PeopleProfileSort,
    PeopleProfilesPage,
    PeopleResultFilters,
    PeopleResultsPage,
    PeopleTask,
    PeopleTaskList,
    PeopleTaskStatus,
    Person,
    ResponseData,
    TikTokCreatorSearchFilters,
    TikTokCreatorSearchRequest,
    WebSearchResponse,
    XLinksSearchResponse,
    XProfileSearchFilters,
    XProfileSearchRequest,
    TwitterScraperTweet,
    WebSearchResultsResponse,
    XRetweetersResponse,
    XUserPostsResponse,
    XTrendsResponse,
    YouTubeCreatorSearchFilters,
    YouTubeCreatorSearchRequest,
    _enum_value,
)

logger = logging.getLogger(__name__)

BASE_URL = "https://api.desearch.ai"


class DesearchAPIError(Exception):
    """HTTP error returned by the Desearch API.

    ``status`` is the HTTP status code and ``body`` is the response body.
    Request headers, including the API key, are never stored on this error.
    """

    def __init__(self, status: int, message: str = "", body: str = "") -> None:
        self.status = status
        self.message = message
        self.body = body
        super().__init__(status, message, body)

    def __str__(self) -> str:
        text = f"{self.status}, message={self.message!r}"
        if self.body:
            text += f", body={self.body!r}"
        return text

    def __repr__(self) -> str:
        return (
            f"{type(self).__name__}(status={self.status!r}, "
            f"message={self.message!r}, body={self.body!r})"
        )


class PeopleTaskConflictError(DesearchAPIError):
    """HTTP 409 from a People Search pause, resume or cancel call.

    The task is not in a state that allows the action. ``detail`` is the API's
    explanation and ``task`` is the task's current state from the response
    body (``None`` when the body could not be parsed).
    """

    def __init__(
        self,
        status: int,
        message: str = "",
        body: str = "",
        detail: str = "",
        task: Optional[PeopleTask] = None,
    ) -> None:
        super().__init__(status=status, message=message, body=body)
        self.detail = detail
        self.task = task


class PeopleTaskTimeoutError(TimeoutError):
    """Raised by ``wait_for_people_task`` when a task has not ended in time.

    ``task`` is the last state read. The search keeps running on the server;
    call ``cancel_people_task`` if you no longer need it.
    """

    def __init__(self, task: PeopleTask, timeout: float) -> None:
        self.task = task
        self.timeout = timeout
        super().__init__(
            f"People Search task {task.task_id} is still {task.status} "
            f"after {timeout:g} seconds"
        )


class CompanyTaskConflictError(DesearchAPIError):
    """HTTP 409 from a Company Search or Company Enrich pause, resume or cancel call.

    The task is not in a state that allows the action. ``detail`` is the API's
    explanation and ``task`` is the task's current state from the response
    body (``None`` when the body could not be parsed).
    """

    def __init__(
        self,
        status: int,
        message: str = "",
        body: str = "",
        detail: str = "",
        task: Optional[CompanyTask] = None,
    ) -> None:
        super().__init__(status=status, message=message, body=body)
        self.detail = detail
        self.task = task


class CompanyTaskTimeoutError(TimeoutError):
    """Raised by ``wait_for_company_task`` when a task has not ended in time.

    ``task`` is the last state read. The task keeps running on the server;
    call ``cancel_company_task`` if you no longer need it.
    """

    def __init__(self, task: CompanyTask, timeout: float) -> None:
        self.task = task
        self.timeout = timeout
        product = (
            "Company Enrich"
            if task.search_type == "company_enrich"
            else "Company Search"
        )
        super().__init__(
            f"{product} task {task.task_id} is still {task.status} "
            f"after {timeout:g} seconds"
        )


class MonitorRunTimeoutError(TimeoutError):
    """Raised by ``wait_for_monitor_run`` when a run has not ended in time.

    ``run`` is the last state read. The run keeps going on the server.
    """

    def __init__(self, run: MonitorRun, timeout: float) -> None:
        self.run = run
        self.timeout = timeout
        super().__init__(
            f"Monitor run {run.run_id} is still {run.status} after {timeout:g} seconds"
        )


PeopleFiltersInput = Union[PeopleResultFilters, Dict[str, Any]]
MonitorSourcesInput = List[Union[MonitorSource, str]]
MonitorOptionsInput = Union[MonitorOptions, Dict[str, Any]]
MonitorWebhookInput = Union[MonitorWebhookConfig, Dict[str, Any]]


def _raise_without_chain(exc: BaseException) -> None:
    """Raise ``exc`` with no ``__cause__`` and no ``__context__``.

    Call this only after the ``except`` block has finished. Raising inside the
    handler, even with ``from None``, still stores the original error on
    ``__context__``.
    """
    exc.__cause__ = None
    exc.__context__ = None
    exc.__suppress_context__ = True
    raise exc


def _encode_query_params(params: Any) -> Any:
    """Return query params in a form aiohttp accepts.

    yarl raises ``TypeError`` for ``bool`` values, so booleans become the
    strings ``"true"`` and ``"false"``. ``None`` values are dropped. A dict
    stays a dict and a sequence of ``(key, value)`` pairs stays a list; any
    other value (such as a pre-encoded string) is returned unchanged.
    """
    if isinstance(params, dict):
        pairs = params.items()
    elif isinstance(params, (list, tuple)):
        pairs = params
    else:
        return params
    encoded = []
    for key, value in pairs:
        if value is None:
            continue
        if isinstance(value, bool):
            value = "true" if value else "false"
        encoded.append((key, value))
    return dict(encoded) if isinstance(params, dict) else encoded


def _path_segment(value: Union[str, int]) -> str:
    """Percent-encode one path parameter, ``/`` included.

    Routes such as ``/desearch/instagram/media/{id}`` accept a URL or an id
    that contains ``/``. Encoding it as ``%2F`` keeps it one path segment on
    the wire; the API decodes it back before matching the route.
    """
    return quote(str(value), safe="")


class _ServerSentEvent(NamedTuple):
    event: str
    data: str
    id: Optional[str]


class _ServerSentEventDecoder:
    """Incremental decoder for a ``text/event-stream`` body.

    Feed it raw bytes in chunks of any size; it returns each complete event.
    It follows the WHATWG event-stream rules: lines end with CRLF, LF or CR
    (also when a chunk splits a CRLF), a leading BOM is dropped, lines that
    start with ``:`` are comments, ``data`` lines are joined with ``\\n``, a
    blank line dispatches the event, an event with no ``data`` is dropped, the
    last ``id`` carries over to later events, and ``retry`` and unknown fields
    are ignored. An event the stream ends in the middle of is discarded.
    """

    def __init__(self) -> None:
        self._decoder = codecs.getincrementaldecoder("utf-8")(errors="replace")
        self._pending = ""
        self._started = False
        self._event = ""
        self._data: List[str] = []
        self._last_event_id: Optional[str] = None

    def feed(self, chunk: bytes) -> List[_ServerSentEvent]:
        return self._feed_text(self._decoder.decode(chunk))

    def close(self) -> List[_ServerSentEvent]:
        """Flush at end of stream. Only a line that ended in a final CR is left."""
        events = self._feed_text(self._decoder.decode(b"", final=True))
        if self._pending.endswith("\r"):
            event = self._process_line(self._pending[:-1])
            self._pending = ""
            if event is not None:
                events.append(event)
        return events

    def _feed_text(self, text: str) -> List[_ServerSentEvent]:
        if not self._started and text:
            self._started = True
            if text.startswith("﻿"):
                text = text[1:]
        text = self._pending + text
        events: List[_ServerSentEvent] = []
        start = 0
        index = 0
        length = len(text)
        while index < length:
            char = text[index]
            if char not in "\r\n":
                index += 1
                continue
            if char == "\r" and index + 1 == length:
                # A CR at the end of the chunk may be the first half of CRLF.
                break
            line = text[start:index]
            if char == "\r" and text[index + 1] == "\n":
                index += 1
            index += 1
            start = index
            event = self._process_line(line)
            if event is not None:
                events.append(event)
        self._pending = text[start:]
        return events

    def _process_line(self, line: str) -> Optional[_ServerSentEvent]:
        if not line:
            return self._dispatch()
        if line.startswith(":"):
            return None
        field, colon, value = line.partition(":")
        if colon and value.startswith(" "):
            value = value[1:]
        if field == "event":
            self._event = value
        elif field == "data":
            self._data.append(value)
        elif field == "id":
            if "\0" not in value:
                self._last_event_id = value
        return None

    def _dispatch(self) -> Optional[_ServerSentEvent]:
        event_type = self._event or "message"
        data = self._data
        self._event = ""
        self._data = []
        if not data:
            return None
        return _ServerSentEvent(
            event=event_type, data="\n".join(data), id=self._last_event_id
        )


class Desearch:
    """Async Python SDK client for the Desearch API."""

    def __init__(self, api_key: str, base_url: str = BASE_URL) -> None:
        """
        Initialize the Desearch client.

        Args:
            api_key (str): Your Desearch API key.
            base_url (str): Base URL for the API. Defaults to the production endpoint.
        """
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.client: Optional[aiohttp.ClientSession] = None

    async def _ensure_session(self) -> aiohttp.ClientSession:
        if self.client is None or self.client.closed:
            self.client = aiohttp.ClientSession(
                headers={
                    "Authorization": self.api_key,
                    "Accept-Encoding": "gzip, deflate",
                }
            )
        return self.client

    async def __aenter__(self) -> Desearch:
        await self._ensure_session()
        return self

    async def __aexit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> None:
        await self.close()

    async def close(self) -> None:
        """Close the underlying HTTP session."""
        if self.client and not self.client.closed:
            await self.client.close()

    @staticmethod
    def _parse_float(value: Optional[str]) -> Optional[float]:
        if value is None:
            return None
        try:
            parsed = float(value)
        except (TypeError, ValueError):
            return None
        if not math.isfinite(parsed):
            return None
        return parsed

    @staticmethod
    def _parse_int(value: Optional[str]) -> Optional[int]:
        if value is None:
            return None
        try:
            return int(value)
        except (TypeError, ValueError):
            return None

    @classmethod
    def _extract_cost_metadata(cls, headers: Any) -> DesearchCostMetadata:
        """Parse optional Desearch per-request metadata from response headers.

        Covers the cost headers and the social-list ``x-desearch-next-cursor``
        header. The cursor is opaque and is kept exactly as sent; an empty
        value means no next page.
        """
        return DesearchCostMetadata(
            cost_usd=cls._parse_float(headers.get("X-Desearch-Cost-Usd")),
            usage_count=cls._parse_int(headers.get("X-Desearch-Usage-Count")),
            service=headers.get("X-Desearch-Service"),
            currency=headers.get("X-Desearch-Currency"),
            next_cursor=headers.get("x-desearch-next-cursor") or None,
        )

    @staticmethod
    def _split_response(
        result: Any, include_metadata: bool
    ) -> Tuple[Any, Optional[DesearchCostMetadata]]:
        if include_metadata and isinstance(result, DesearchResponse):
            return result.data, result.metadata
        return result, None

    @staticmethod
    def _with_metadata(
        data: Any,
        metadata: Optional[DesearchCostMetadata],
        include_metadata: bool,
    ) -> Any:
        if include_metadata:
            return DesearchResponse(
                data=data, metadata=metadata or DesearchCostMetadata()
            )
        return data

    def _redact(self, value: Optional[str]) -> str:
        text = "" if value is None else str(value)
        secret = self.api_key
        if not secret or not text:
            return text
        return text.replace(secret, "[REDACTED]")

    def _make_api_error(
        self,
        status: int,
        message: Optional[str],
        body: Optional[str],
        method: str,
        url: str,
    ) -> DesearchAPIError:
        safe_message = self._redact(message)
        safe_body = self._redact(body)
        logger.error(
            "HTTP error %s for %s %s: %s",
            status,
            method,
            self._redact(url),
            safe_message,
        )
        return DesearchAPIError(status=status, message=safe_message, body=safe_body)

    async def _read_error_body(self, response: Any) -> str:
        reader = getattr(response, "text", None)
        if reader is None:
            return ""
        try:
            body = await reader()
        except Exception:
            return ""
        if body is None:
            return ""
        return body if isinstance(body, str) else str(body)

    async def _raise_if_http_error(self, response: Any, method: str, url: str) -> None:
        """Raise ``DesearchAPIError`` for HTTP statuses >= 400.

        Responses without ``status`` (test doubles) fall back to
        ``raise_for_status()``. A real aiohttp response always has ``status``,
        so this path reads the body and never builds ``ClientResponseError``.
        """
        status = getattr(response, "status", None)
        if status is None:
            response.raise_for_status()
            return
        if int(status) < 400:
            return
        body = await self._read_error_body(response)
        reason = getattr(response, "reason", "") or ""
        _raise_without_chain(
            self._make_api_error(int(status), str(reason), body, method, url)
        )

    def _api_error_from_client_response(
        self, exc: aiohttp.ClientResponseError, method: str, url: str
    ) -> DesearchAPIError:
        # ``repr(exc)`` includes request headers. Copy only status and reason.
        status = int(getattr(exc, "status", 0) or 0)
        message = getattr(exc, "message", "") or ""
        return self._make_api_error(status, str(message), "", method, url)

    async def _exchange(
        self,
        method: str,
        url: str,
        *,
        as_text: bool = False,
        **kwargs: Any,
    ) -> Tuple[Any, DesearchCostMetadata]:
        """Perform one request. HTTP failures raise ``DesearchAPIError`` with no chain."""
        if "params" in kwargs:
            kwargs["params"] = _encode_query_params(kwargs["params"])
        client = await self._ensure_session()
        http_error: Optional[DesearchAPIError] = None
        try:
            async with client.request(
                method, url, timeout=aiohttp.ClientTimeout(total=120), **kwargs
            ) as response:
                await self._raise_if_http_error(response, method, url)
                metadata = self._extract_cost_metadata(response.headers)
                if as_text:
                    data = await response.text()
                else:
                    data = await response.json()
                return data, metadata
        except aiohttp.ClientResponseError as exc:
            # Raised only when a response has no status and raise_for_status()
            # built a ClientResponseError. Drop it so the key in its request
            # headers cannot survive on __cause__ or __context__.
            http_error = self._api_error_from_client_response(exc, method, url)
        except aiohttp.ClientError as exc:
            logger.error(
                "Client error for %s %s: %s",
                method,
                self._redact(url),
                self._redact(str(exc)),
            )
            raise
        if http_error is None:
            http_error = DesearchAPIError(
                status=0, message="HTTP request failed", body=""
            )
        _raise_without_chain(http_error)

    async def _handle_request(
        self,
        method: str,
        url: str,
        *,
        include_metadata: bool = False,
        **kwargs: Any,
    ) -> Any:
        """
        Send an HTTP request and return the parsed JSON response.

        Args:
            method (str): HTTP method (GET, POST, etc.).
            url (str): Full request URL.
            include_metadata (bool): When true, wrap data with parsed response metadata.
            **kwargs: Additional arguments passed to the request.

        Returns:
            Any: Parsed JSON response, or DesearchResponse when metadata is requested.

        Raises:
            DesearchAPIError: On HTTP error responses. The API key is not included.
            aiohttp.ClientError: On connection-level errors.
        """
        data, metadata = await self._exchange(method, url, **kwargs)
        return self._with_metadata(data, metadata, include_metadata)

    async def _handle_text_request(
        self,
        path: str,
        *,
        params: Dict[str, Any],
        include_metadata: bool = False,
    ) -> Union[str, DesearchResponse[str]]:
        """Send a GET request for an endpoint that returns text or HTML.

        Raises:
            DesearchAPIError: On HTTP error responses. The API key is not included.
            aiohttp.ClientError: On connection-level errors.
        """
        request_url = f"{self.base_url}{path}"
        data, metadata = await self._exchange(
            "GET", request_url, as_text=True, params=params
        )
        return self._with_metadata(data, metadata, include_metadata)

    async def ai_search(
        self,
        prompt: str,
        tools: List[str],
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
        date_filter: Optional[str] = None,
        result_type: Optional[str] = "LINKS_WITH_FINAL_SUMMARY",
        system_message: Optional[str] = None,
        scoring_system_message: Optional[str] = None,
        include_domains: Optional[List[str]] = None,
        exclude_domains: Optional[List[str]] = None,
        count: Optional[int] = None,
        *,
        include_metadata: bool = False,
    ) -> Union[
        ResponseData,
        Dict[str, Any],
        DesearchResponse[Union[ResponseData, Dict[str, Any]]],
    ]:
        """
        AI Search: X posts and web (from our index) with an optional AI summary; for web-only search use :meth:`search_api`.

        Args:
            prompt (str): Search query prompt.
            tools (List[str]): List of tools to search with (e.g. web, twitter, reddit).
            start_date (Optional[str]): Start date in UTC (YYYY-MM-DDTHH:MM:SSZ).
            end_date (Optional[str]): End date in UTC (YYYY-MM-DDTHH:MM:SSZ).
            date_filter (Optional[str]): Deprecated relative window; the API translates it to start_date/end_date. Prefer start_date/end_date.
            result_type (Optional[str]): Result type (ONLY_LINKS or LINKS_WITH_FINAL_SUMMARY).
            system_message (Optional[str]): System message for the search.
            scoring_system_message (Optional[str]): System message for scoring the response.
            include_domains (Optional[List[str]]): Restrict Web Search results to these domains.
            exclude_domains (Optional[List[str]]): Drop Web Search results from these domains.
            count (Optional[int]): Number of results to return per source (10-200).

        Returns:
            Union[ResponseData, Dict[str, Any]]: Search results.
        """
        url = f"{self.base_url}/desearch/ai/search"
        payload = {
            k: v
            for k, v in {
                "prompt": prompt,
                "tools": tools,
                "start_date": start_date,
                "end_date": end_date,
                "date_filter": date_filter,
                "streaming": False,
                "result_type": result_type,
                "system_message": system_message,
                "scoring_system_message": scoring_system_message,
                "include_domains": include_domains,
                "exclude_domains": exclude_domains,
                "count": count,
            }.items()
            if v is not None
        }

        result = await self._handle_request(
            "POST", url, json=payload, include_metadata=include_metadata
        )
        data, metadata = self._split_response(result, include_metadata)
        parsed_data = data
        if isinstance(data, dict):
            try:
                parsed_data = ResponseData(**data)
            except Exception:
                parsed_data = data
        return self._with_metadata(parsed_data, metadata, include_metadata)

    async def ai_web_links_search(
        self,
        prompt: str,
        tools: List[str],
        count: Optional[int] = None,
        *,
        include_metadata: bool = False,
    ) -> Union[WebSearchResponse, DesearchResponse[WebSearchResponse]]:
        """
        Deprecated: use :meth:`search_api` (``POST /search``). Search for raw links across web sources using AI.

        Args:
            prompt (str): Search query prompt.
            tools (List[str]): List of web tools to search with.
            count (Optional[int]): Number of results to return per source (10-200).

        Returns:
            WebSearchResponse: Structured link results from selected platforms.
        """
        warnings.warn(
            "ai_web_links_search is deprecated; use search_api (POST /search).",
            DeprecationWarning,
            stacklevel=2,
        )
        url = f"{self.base_url}/desearch/ai/search/links/web"
        payload = {
            k: v
            for k, v in {
                "prompt": prompt,
                "tools": tools,
                "count": count,
            }.items()
            if v is not None
        }
        result = await self._handle_request(
            "POST", url, json=payload, include_metadata=include_metadata
        )
        data, metadata = self._split_response(result, include_metadata)
        return self._with_metadata(
            WebSearchResponse(**data), metadata, include_metadata
        )

    async def ai_x_links_search(
        self,
        prompt: str,
        count: Optional[int] = None,
        *,
        include_metadata: bool = False,
    ) -> Union[XLinksSearchResponse, DesearchResponse[XLinksSearchResponse]]:
        """
        Search for X (Twitter) post links matching a prompt using AI.

        Args:
            prompt (str): Search query prompt.
            count (Optional[int]): Number of results to return (10-200).

        Returns:
            XLinksSearchResponse: Tweet objects matching the search.
        """
        url = f"{self.base_url}/desearch/ai/search/links/twitter"
        payload = {
            k: v
            for k, v in {
                "prompt": prompt,
                "count": count,
            }.items()
            if v is not None
        }
        result = await self._handle_request(
            "POST", url, json=payload, include_metadata=include_metadata
        )
        data, metadata = self._split_response(result, include_metadata)
        return self._with_metadata(
            XLinksSearchResponse(**data), metadata, include_metadata
        )

    async def x_search(
        self,
        query: str,
        sort: Optional[str] = "Top",
        user: Optional[str] = None,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
        lang: Optional[str] = None,
        verified: Optional[bool] = None,
        blue_verified: Optional[bool] = None,
        is_quote: Optional[bool] = None,
        is_video: Optional[bool] = None,
        is_image: Optional[bool] = None,
        min_retweets: Optional[Union[int, str]] = None,
        min_replies: Optional[Union[int, str]] = None,
        min_likes: Optional[Union[int, str]] = None,
        count: Optional[int] = 20,
        *,
        include_metadata: bool = False,
    ) -> Union[
        List[TwitterScraperTweet],
        Dict[str, Any],
        DesearchResponse[Union[List[TwitterScraperTweet], Dict[str, Any]]],
    ]:
        """
        Search X (Twitter) with extensive filtering options.

        Args:
            query (str): Advanced search query.
            sort (Optional[str]): Sort by 'Top' or 'Latest'.
            user (Optional[str]): User to search for.
            start_date (Optional[str]): Start date in UTC (YYYY-MM-DD).
            end_date (Optional[str]): End date in UTC (YYYY-MM-DD).
            lang (Optional[str]): Language code (e.g. en, es, fr).
            verified (Optional[bool]): Filter for verified users.
            blue_verified (Optional[bool]): Filter for blue checkmark verified users.
            is_quote (Optional[bool]): Include only tweets with quotes.
            is_video (Optional[bool]): Include only tweets with videos.
            is_image (Optional[bool]): Include only tweets with images.
            min_retweets (Optional[Union[int, str]]): Minimum number of retweets.
            min_replies (Optional[Union[int, str]]): Minimum number of replies.
            min_likes (Optional[Union[int, str]]): Minimum number of likes.
            count (Optional[int]): Number of tweets to retrieve (1-100).

        Returns:
            Union[List[TwitterScraperTweet], Dict[str, Any]]: List of tweets or raw dict.
        """
        url = f"{self.base_url}/twitter"
        params = {
            k: v
            for k, v in {
                "query": query,
                "sort": sort,
                "user": user,
                "start_date": start_date,
                "end_date": end_date,
                "lang": lang,
                "verified": verified,
                "blue_verified": blue_verified,
                "is_quote": is_quote,
                "is_video": is_video,
                "is_image": is_image,
                "min_retweets": min_retweets,
                "min_replies": min_replies,
                "min_likes": min_likes,
                "count": count,
            }.items()
            if v is not None
        }
        result = await self._handle_request(
            "GET", url, params=params, include_metadata=include_metadata
        )
        data, metadata = self._split_response(result, include_metadata)
        parsed_data = data
        if isinstance(data, list):
            parsed_data = [TwitterScraperTweet(**item) for item in data]
        return self._with_metadata(parsed_data, metadata, include_metadata)

    async def x_posts_by_urls(
        self,
        urls: List[str],
        *,
        include_metadata: bool = False,
    ) -> Union[List[TwitterScraperTweet], DesearchResponse[List[TwitterScraperTweet]]]:
        """
        Fetch full post data for a list of X (Twitter) post URLs.

        Args:
            urls (List[str]): List of tweet URLs to retrieve.

        Returns:
            List[TwitterScraperTweet]: List of tweet details.
        """
        url = f"{self.base_url}/twitter/urls"
        params: List[tuple] = [("urls", u) for u in urls]
        data, metadata = await self._exchange("GET", url, params=params)
        parsed_data = [TwitterScraperTweet(**item) for item in data]
        return self._with_metadata(parsed_data, metadata, include_metadata)

    async def x_post_by_id(
        self,
        id: str,
        *,
        include_metadata: bool = False,
    ) -> Union[TwitterScraperTweet, DesearchResponse[TwitterScraperTweet]]:
        """
        Fetch a single X (Twitter) post by its unique ID.

        Args:
            id (str): The unique ID of the post.

        Returns:
            TwitterScraperTweet: The post details.
        """
        url = f"{self.base_url}/twitter/post"
        params = {"id": id}
        result = await self._handle_request(
            "GET", url, params=params, include_metadata=include_metadata
        )
        data, metadata = self._split_response(result, include_metadata)
        return self._with_metadata(
            TwitterScraperTweet(**data), metadata, include_metadata
        )

    async def x_posts_by_user(
        self,
        user: str,
        query: Optional[str] = None,
        count: Optional[int] = None,
        *,
        include_metadata: bool = False,
    ) -> Union[
        List[TwitterScraperTweet],
        Dict[str, Any],
        DesearchResponse[Union[List[TwitterScraperTweet], Dict[str, Any]]],
    ]:
        """
        Search X (Twitter) posts by a specific user with optional keyword filtering.

        Args:
            user (str): User to search for.
            query (Optional[str]): Advanced search query.
            count (Optional[int]): Number of tweets to retrieve (1-100).

        Returns:
            Union[List[TwitterScraperTweet], Dict[str, Any]]: List of tweets or raw dict.
        """
        url = f"{self.base_url}/twitter/post/user"
        params = {
            k: v
            for k, v in {
                "user": user,
                "query": query,
                "count": count,
            }.items()
            if v is not None
        }
        result = await self._handle_request(
            "GET", url, params=params, include_metadata=include_metadata
        )
        data, metadata = self._split_response(result, include_metadata)
        parsed_data = data
        if isinstance(data, list):
            parsed_data = [TwitterScraperTweet(**item) for item in data]
        return self._with_metadata(parsed_data, metadata, include_metadata)

    async def x_post_retweeters(
        self,
        id: str,
        cursor: Optional[str] = None,
        *,
        include_metadata: bool = False,
    ) -> Union[XRetweetersResponse, DesearchResponse[XRetweetersResponse]]:
        """
        Retrieve the list of users who retweeted a specific post.

        Args:
            id (str): The ID of the post to get retweeters for.
            cursor (Optional[str]): Cursor for pagination.

        Returns:
            XRetweetersResponse: List of retweeter users with pagination cursor.
        """
        url = f"{self.base_url}/twitter/post/retweeters"
        params = {
            k: v
            for k, v in {
                "id": id,
                "cursor": cursor,
            }.items()
            if v is not None
        }
        result = await self._handle_request(
            "GET", url, params=params, include_metadata=include_metadata
        )
        data, metadata = self._split_response(result, include_metadata)
        return self._with_metadata(
            XRetweetersResponse(**data), metadata, include_metadata
        )

    async def x_user_posts(
        self,
        username: str,
        cursor: Optional[str] = None,
        *,
        include_metadata: bool = False,
    ) -> Union[XUserPostsResponse, DesearchResponse[XUserPostsResponse]]:
        """
        Retrieve a user's timeline posts by their username.

        Args:
            username (str): Username to fetch posts for.
            cursor (Optional[str]): Cursor for pagination.

        Returns:
            XUserPostsResponse: User info, tweets, and pagination cursor.
        """
        url = f"{self.base_url}/twitter/user/posts"
        params = {
            k: v
            for k, v in {
                "username": username,
                "cursor": cursor,
            }.items()
            if v is not None
        }
        result = await self._handle_request(
            "GET", url, params=params, include_metadata=include_metadata
        )
        data, metadata = self._split_response(result, include_metadata)
        return self._with_metadata(
            XUserPostsResponse(**data), metadata, include_metadata
        )

    async def x_user_replies(
        self,
        user: str,
        count: Optional[int] = None,
        query: Optional[str] = None,
        *,
        include_metadata: bool = False,
    ) -> Union[
        List[TwitterScraperTweet],
        Dict[str, Any],
        DesearchResponse[Union[List[TwitterScraperTweet], Dict[str, Any]]],
    ]:
        """
        Fetch tweets and replies posted by a specific user.

        Args:
            user (str): The username of the user to search for.
            count (Optional[int]): The number of tweets to fetch (1-100).
            query (Optional[str]): Advanced search query.

        Returns:
            Union[List[TwitterScraperTweet], Dict[str, Any]]: List of tweets or raw dict.
        """
        url = f"{self.base_url}/twitter/replies"
        params = {
            k: v
            for k, v in {
                "user": user,
                "count": count,
                "query": query,
            }.items()
            if v is not None
        }
        result = await self._handle_request(
            "GET", url, params=params, include_metadata=include_metadata
        )
        data, metadata = self._split_response(result, include_metadata)
        parsed_data = data
        if isinstance(data, list):
            parsed_data = [TwitterScraperTweet(**item) for item in data]
        return self._with_metadata(parsed_data, metadata, include_metadata)

    async def x_post_replies(
        self,
        post_id: str,
        count: Optional[int] = None,
        query: Optional[str] = None,
        *,
        include_metadata: bool = False,
    ) -> Union[
        List[TwitterScraperTweet],
        Dict[str, Any],
        DesearchResponse[Union[List[TwitterScraperTweet], Dict[str, Any]]],
    ]:
        """
        Fetch replies to a specific X (Twitter) post by its post ID.

        Args:
            post_id (str): The ID of the post to search for.
            count (Optional[int]): The number of tweets to fetch (1-100).
            query (Optional[str]): Advanced search query.

        Returns:
            Union[List[TwitterScraperTweet], Dict[str, Any]]: List of tweets or raw dict.
        """
        url = f"{self.base_url}/twitter/replies/post"
        params = {
            k: v
            for k, v in {
                "post_id": post_id,
                "count": count,
                "query": query,
            }.items()
            if v is not None
        }
        result = await self._handle_request(
            "GET", url, params=params, include_metadata=include_metadata
        )
        data, metadata = self._split_response(result, include_metadata)
        parsed_data = data
        if isinstance(data, list):
            parsed_data = [TwitterScraperTweet(**item) for item in data]
        return self._with_metadata(parsed_data, metadata, include_metadata)

    async def x_trends(
        self,
        woeid: int,
        count: Optional[int] = None,
        *,
        include_metadata: bool = False,
    ) -> Union[XTrendsResponse, DesearchResponse[XTrendsResponse]]:
        """
        Retrieve trending topics on X for a given location using its WOEID.

        Args:
            woeid (int): The WOEID of the location (e.g. 23424977 for United States).
            count (Optional[int]): The number of trends to return (30-100).

        Returns:
            XTrendsResponse: List of trending topics and location info.
        """
        url = f"{self.base_url}/twitter/trends"
        params = {
            k: v
            for k, v in {
                "woeid": woeid,
                "count": count,
            }.items()
            if v is not None
        }
        result = await self._handle_request(
            "GET", url, params=params, include_metadata=include_metadata
        )
        data, metadata = self._split_response(result, include_metadata)
        return self._with_metadata(XTrendsResponse(**data), metadata, include_metadata)

    async def web_search(
        self,
        query: str,
        start: Optional[int] = 0,
        *,
        include_metadata: bool = False,
    ) -> Union[WebSearchResultsResponse, DesearchResponse[WebSearchResultsResponse]]:
        """
        SERP web search returning paginated web search results.

        Args:
            query (str): The search query string.
            start (Optional[int]): Number of results to skip for pagination.

        Returns:
            WebSearchResultsResponse: Paginated web search results.
        """
        url = f"{self.base_url}/web"
        params = {
            k: v
            for k, v in {
                "query": query,
                "start": start,
            }.items()
            if v is not None
        }
        result = await self._handle_request(
            "GET", url, params=params, include_metadata=include_metadata
        )
        data, metadata = self._split_response(result, include_metadata)
        return self._with_metadata(
            WebSearchResultsResponse(**data), metadata, include_metadata
        )

    async def extract(
        self,
        url: str,
        format: Optional[str] = "text",
        js: bool = False,
        wait: Optional[int] = None,
        full_page: bool = False,
        *,
        include_metadata: bool = False,
    ) -> Union[str, DesearchResponse[str]]:
        """Extract a URL through the canonical ``GET /web/extract`` endpoint.

        Args:
            url (str): Public URL to extract content from.
            format (Optional[str]): Output format: ``text`` (default),
                ``markdown`` or ``html``.
            js (bool): Render JavaScript before extraction.
            wait (Optional[int]): Extra post-load wait in milliseconds when
                JavaScript rendering is enabled.
            full_page (bool): Only with ``format="text"``: return all visible
                text of the page instead of its main content.

        Returns:
            str: The extracted content, optionally wrapped with response metadata.
        """
        params = {
            k: v
            for k, v in {
                "url": url,
                "format": format,
                "js": "true" if js else "false",
                "wait": wait,
                "full_page": "true" if full_page else None,
            }.items()
            if v is not None
        }
        return await self._handle_text_request(
            "/web/extract", params=params, include_metadata=include_metadata
        )

    async def web_crawl(
        self,
        url: str,
        format: Optional[str] = "text",
        *,
        include_metadata: bool = False,
    ) -> Union[str, DesearchResponse[str]]:
        """
        Crawl a URL through the deprecated ``GET /web/crawl`` compatibility route.

        Use :meth:`extract` for new integrations. This method remains fully
        functional for existing clients during the migration.

        Args:
            url (str): URL to crawl.
            format (Optional[str]): Format of content ('html' or 'text').
                Defaults to 'text'.

        Returns:
            str: The crawled content.
        """
        params = {
            k: v
            for k, v in {
                "url": url,
                "format": format,
            }.items()
            if v is not None
        }
        return await self._handle_text_request(
            "/web/crawl", params=params, include_metadata=include_metadata
        )

    # ─── Search API ──────────────────────────────────────────────────────────

    async def search_api(
        self,
        query: str,
        mode: Optional[Union[SearchApiMode, str]] = None,
        count: Optional[int] = None,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
        highlights: Optional[bool] = None,
        page_text: Optional[bool] = None,
        include_domains: Optional[List[str]] = None,
        exclude_domains: Optional[List[str]] = None,
        summary: Optional[bool] = None,
        *,
        include_metadata: bool = False,
    ) -> Union[SearchApiResponse, DesearchResponse[SearchApiResponse]]:
        """Search the web (our index) via ``POST /search``, optionally with a short answer citing the results; unset arguments are not sent."""
        url = f"{self.base_url}/search"
        payload = {
            k: v
            for k, v in {
                "query": query,
                "mode": _enum_value(mode),
                "count": count,
                "start_date": start_date,
                "end_date": end_date,
                "highlights": highlights,
                "page_text": page_text,
                "include_domains": include_domains,
                "exclude_domains": exclude_domains,
                "summary": summary,
            }.items()
            if v is not None
        }
        return await self._request_object(
            "POST",
            url,
            SearchApiResponse,
            include_metadata=include_metadata,
            json=payload,
        )

    # ─── TikTok ──────────────────────────────────────────────────────────────
    #
    # List methods return one page. With ``include_metadata=True`` the
    # response metadata has ``next_cursor`` when another page exists; pass it
    # back unchanged as ``cursor`` with the same target to read that page.

    async def _request_list(
        self,
        method: str,
        url: str,
        model: Type[BaseModel],
        *,
        include_metadata: bool,
        **kwargs: Any,
    ) -> Any:
        """Send a request whose body is a JSON array of ``model`` items.

        A list body is parsed item by item; any other body (a dict) is
        returned unchanged, like ``x_search``.
        """
        result = await self._handle_request(
            method, url, include_metadata=include_metadata, **kwargs
        )
        data, metadata = self._split_response(result, include_metadata)
        parsed_data = data
        if isinstance(data, list):
            parsed_data = [model.model_validate(item) for item in data]
        return self._with_metadata(parsed_data, metadata, include_metadata)

    async def _request_object(
        self,
        method: str,
        url: str,
        model: Type[BaseModel],
        *,
        include_metadata: bool,
        **kwargs: Any,
    ) -> Any:
        """Send a request whose body is one JSON object, parsed as ``model``."""
        result = await self._handle_request(
            method, url, include_metadata=include_metadata, **kwargs
        )
        data, metadata = self._split_response(result, include_metadata)
        return self._with_metadata(
            model.model_validate(data), metadata, include_metadata
        )

    async def tiktok_search(
        self,
        query: str,
        count: Optional[int] = None,
        cursor: Optional[str] = None,
        sort: Optional[str] = None,
        *,
        include_metadata: bool = False,
    ) -> Union[
        List[TikTokPost],
        Dict[str, Any],
        DesearchResponse[Union[List[TikTokPost], Dict[str, Any]]],
    ]:
        """
        Search public TikTok posts by keyword.

        Each post ``id`` is the TikTok video ID and can be passed to
        :meth:`tiktok_comments`.

        Args:
            query (str): Keyword or phrase to search on TikTok.
            count (Optional[int]): Maximum number of posts (1-100; the API default is 10).
                The provider page may be smaller.
            cursor (Optional[str]): ``next_cursor`` from the previous page's metadata,
                sent back unchanged with the same ``query`` and ``sort``. Omit it for the first page.
            sort (Optional[str]): Sort option, when the provider supports it.

        Returns:
            Union[List[TikTokPost], Dict[str, Any]]: One page of posts, or the raw body when it is not a list.
        """
        url = f"{self.base_url}/desearch/tiktok/search"
        payload = {
            k: v
            for k, v in {
                "query": query,
                "count": count,
                "cursor": cursor,
                "sort": sort,
            }.items()
            if v is not None
        }
        return await self._request_list(
            "POST", url, TikTokPost, include_metadata=include_metadata, json=payload
        )

    async def tiktok_post_by_id(
        self,
        id: str,
        *,
        include_metadata: bool = False,
    ) -> Union[TikTokPost, DesearchResponse[TikTokPost]]:
        """
        Fetch a public TikTok post by its video ID.

        Args:
            id (str): TikTok video/post ID.

        Returns:
            TikTokPost: The post.
        """
        url = f"{self.base_url}/desearch/tiktok/post/{_path_segment(id)}"
        return await self._request_object(
            "GET", url, TikTokPost, include_metadata=include_metadata
        )

    async def tiktok_profile(
        self,
        username: str,
        *,
        include_metadata: bool = False,
    ) -> Union[TikTokProfile, DesearchResponse[TikTokProfile]]:
        """
        Fetch a public TikTok profile by username.

        Args:
            username (str): TikTok username, without ``@``.

        Returns:
            TikTokProfile: The profile.
        """
        url = f"{self.base_url}/desearch/tiktok/profile/{_path_segment(username)}"
        return await self._request_object(
            "GET", url, TikTokProfile, include_metadata=include_metadata
        )

    async def tiktok_profile_posts(
        self,
        username: str,
        count: Optional[int] = None,
        cursor: Optional[str] = None,
        *,
        include_metadata: bool = False,
    ) -> Union[
        List[TikTokPost],
        Dict[str, Any],
        DesearchResponse[Union[List[TikTokPost], Dict[str, Any]]],
    ]:
        """
        Fetch public posts by a TikTok user.

        Args:
            username (str): TikTok username, without ``@``.
            count (Optional[int]): Maximum number of posts (1-100; the API default is 20).
                The provider page may be smaller.
            cursor (Optional[str]): ``next_cursor`` from the previous page's metadata,
                sent back unchanged for the same ``username``. Omit it for the first page.

        Returns:
            Union[List[TikTokPost], Dict[str, Any]]: One page of posts, or the raw body when it is not a list.
        """
        url = (
            f"{self.base_url}/desearch/tiktok/profile/{_path_segment(username)}/posts"
        )
        params = {
            k: v for k, v in {"count": count, "cursor": cursor}.items() if v is not None
        }
        return await self._request_list(
            "GET", url, TikTokPost, include_metadata=include_metadata, params=params
        )

    async def tiktok_comments(
        self,
        video_id: str,
        count: Optional[int] = None,
        cursor: Optional[str] = None,
        *,
        include_metadata: bool = False,
    ) -> Union[
        List[TikTokComment],
        Dict[str, Any],
        DesearchResponse[Union[List[TikTokComment], Dict[str, Any]]],
    ]:
        """
        Fetch public comments on a TikTok video.

        Args:
            video_id (str): TikTok video/post ID (``TikTokPost.id``).
            count (Optional[int]): Maximum number of comments (1-100; the API default is 20).
                The provider page may be smaller.
            cursor (Optional[str]): ``next_cursor`` from the previous page's metadata,
                sent back unchanged for the same ``video_id``. Omit it for the first page.

        Returns:
            Union[List[TikTokComment], Dict[str, Any]]: One page of comments, or the raw body when it is not a list.
        """
        url = f"{self.base_url}/desearch/tiktok/comments/{_path_segment(video_id)}"
        params = {
            k: v for k, v in {"count": count, "cursor": cursor}.items() if v is not None
        }
        return await self._request_list(
            "GET", url, TikTokComment, include_metadata=include_metadata, params=params
        )

    async def tiktok_hashtag(
        self,
        tag: str,
        count: Optional[int] = None,
        cursor: Optional[str] = None,
        *,
        include_metadata: bool = False,
    ) -> Union[
        List[TikTokPost],
        Dict[str, Any],
        DesearchResponse[Union[List[TikTokPost], Dict[str, Any]]],
    ]:
        """
        Fetch public TikTok posts for a hashtag.

        Args:
            tag (str): Hashtag, without ``#``.
            count (Optional[int]): Maximum number of posts (1-100; the API default is 20).
                The provider page may be smaller.
            cursor (Optional[str]): ``next_cursor`` from the previous page's metadata,
                sent back unchanged for the same ``tag``. Omit it for the first page.

        Returns:
            Union[List[TikTokPost], Dict[str, Any]]: One page of posts, or the raw body when it is not a list.
        """
        url = f"{self.base_url}/desearch/tiktok/hashtag/{_path_segment(tag)}"
        params = {
            k: v for k, v in {"count": count, "cursor": cursor}.items() if v is not None
        }
        return await self._request_list(
            "GET", url, TikTokPost, include_metadata=include_metadata, params=params
        )

    async def tiktok_trending(
        self,
        region: Optional[str] = None,
        count: Optional[int] = None,
        *,
        include_metadata: bool = False,
    ) -> Union[
        List[TikTokPost],
        Dict[str, Any],
        DesearchResponse[Union[List[TikTokPost], Dict[str, Any]]],
    ]:
        """
        Fetch trending TikTok posts for a region. This route does not paginate.

        Args:
            region (Optional[str]): Two-letter region code (the API default is ``US``).
            count (Optional[int]): Maximum number of posts (1-100; the API default is 20).
                The provider page may be smaller.

        Returns:
            Union[List[TikTokPost], Dict[str, Any]]: Trending posts, or the raw body when it is not a list.
        """
        url = f"{self.base_url}/desearch/tiktok/trending"
        params = {
            k: v for k, v in {"region": region, "count": count}.items() if v is not None
        }
        return await self._request_list(
            "GET", url, TikTokPost, include_metadata=include_metadata, params=params
        )

    # ─── Facebook ────────────────────────────────────────────────────────────

    async def facebook_search(
        self,
        query: str,
        count: Optional[int] = None,
        cursor: Optional[str] = None,
        sort: Optional[str] = None,
        *,
        include_metadata: bool = False,
    ) -> Union[
        List[FacebookPost],
        Dict[str, Any],
        DesearchResponse[Union[List[FacebookPost], Dict[str, Any]]],
    ]:
        """
        Search public Meta Ad Library records by keyword.

        Organic Facebook post search is not available; results are ads, with
        the ad fields of :class:`FacebookPost` set.

        Args:
            query (str): Ad Library keyword, phrase, or hashtag.
            count (Optional[int]): Maximum number of records (1-100; the API default is 10).
                The provider page may be smaller.
            cursor (Optional[str]): ``next_cursor`` from the previous page's metadata,
                sent back unchanged with the same ``query`` and ``sort``. Omit it for the first page.
            sort (Optional[str]): ``impressions`` (the API default: most seen first) or
                ``recent`` (Meta's monthly relevance grouping, which puts recently started
                ads first).

        Returns:
            Union[List[FacebookPost], Dict[str, Any]]: One page of records, or the raw body when it is not a list.
        """
        url = f"{self.base_url}/desearch/facebook/search"
        payload = {
            k: v
            for k, v in {
                "query": query,
                "count": count,
                "cursor": cursor,
                "sort": sort,
            }.items()
            if v is not None
        }
        return await self._request_list(
            "POST", url, FacebookPost, include_metadata=include_metadata, json=payload
        )

    async def facebook_post_by_id(
        self,
        id: str,
        *,
        include_metadata: bool = False,
    ) -> Union[FacebookPost, DesearchResponse[FacebookPost]]:
        """
        Fetch a public Facebook post or media item by ID.

        Args:
            id (str): Facebook public post/media ID.

        Returns:
            FacebookPost: The post.
        """
        url = f"{self.base_url}/desearch/facebook/post/{_path_segment(id)}"
        return await self._request_object(
            "GET", url, FacebookPost, include_metadata=include_metadata
        )

    async def facebook_profile(
        self,
        profile_id: str,
        *,
        include_metadata: bool = False,
    ) -> Union[FacebookProfile, DesearchResponse[FacebookProfile]]:
        """
        Fetch a public Facebook profile or page.

        Args:
            profile_id (str): Profile/page ID, username, or public vanity handle.

        Returns:
            FacebookProfile: The profile or page.
        """
        url = f"{self.base_url}/desearch/facebook/profile/{_path_segment(profile_id)}"
        return await self._request_object(
            "GET", url, FacebookProfile, include_metadata=include_metadata
        )

    async def facebook_profile_posts(
        self,
        profile_id: str,
        count: Optional[int] = None,
        cursor: Optional[str] = None,
        *,
        include_metadata: bool = False,
    ) -> Union[
        List[FacebookPost],
        Dict[str, Any],
        DesearchResponse[Union[List[FacebookPost], Dict[str, Any]]],
    ]:
        """
        Fetch public posts from a Facebook profile or page.

        Args:
            profile_id (str): Profile/page ID or public handle.
            count (Optional[int]): Maximum number of posts (1-100; the API default is 20).
                The provider page may be smaller.
            cursor (Optional[str]): ``next_cursor`` from the previous page's metadata,
                sent back unchanged for the same ``profile_id``. Omit it for the first page.

        Returns:
            Union[List[FacebookPost], Dict[str, Any]]: One page of posts, or the raw body when it is not a list.
        """
        url = (
            f"{self.base_url}/desearch/facebook/profile/"
            f"{_path_segment(profile_id)}/posts"
        )
        params = {
            k: v for k, v in {"count": count, "cursor": cursor}.items() if v is not None
        }
        return await self._request_list(
            "GET", url, FacebookPost, include_metadata=include_metadata, params=params
        )

    async def facebook_comments(
        self,
        post_id: str,
        count: Optional[int] = None,
        cursor: Optional[str] = None,
        *,
        include_metadata: bool = False,
    ) -> Union[
        List[FacebookComment],
        Dict[str, Any],
        DesearchResponse[Union[List[FacebookComment], Dict[str, Any]]],
    ]:
        """
        Fetch public comments on a Facebook post or media item.

        The provider returns about 10 comments per page whatever ``count`` is;
        follow ``next_cursor`` for more.

        Args:
            post_id (str): Facebook public post/media ID.
            count (Optional[int]): Maximum number of comments (1-100; the API default is 20).
            cursor (Optional[str]): ``next_cursor`` from the previous page's metadata,
                sent back unchanged for the same ``post_id``. Omit it for the first page.

        Returns:
            Union[List[FacebookComment], Dict[str, Any]]: One page of comments, or the raw body when it is not a list.
        """
        url = f"{self.base_url}/desearch/facebook/comments/{_path_segment(post_id)}"
        params = {
            k: v for k, v in {"count": count, "cursor": cursor}.items() if v is not None
        }
        return await self._request_list(
            "GET",
            url,
            FacebookComment,
            include_metadata=include_metadata,
            params=params,
        )

    async def facebook_hashtag(
        self,
        tag: str,
        count: Optional[int] = None,
        cursor: Optional[str] = None,
        *,
        include_metadata: bool = False,
    ) -> Union[
        List[FacebookPost],
        Dict[str, Any],
        DesearchResponse[Union[List[FacebookPost], Dict[str, Any]]],
    ]:
        """
        Fetch public Meta Ad Library records for a keyword or hashtag.

        Args:
            tag (str): Hashtag or keyword, without ``#``.
            count (Optional[int]): Maximum number of records (1-100; the API default is 20).
                The provider page may be smaller.
            cursor (Optional[str]): ``next_cursor`` from the previous page's metadata,
                sent back unchanged for the same ``tag``. Omit it for the first page.

        Returns:
            Union[List[FacebookPost], Dict[str, Any]]: One page of records, or the raw body when it is not a list.
        """
        url = f"{self.base_url}/desearch/facebook/hashtag/{_path_segment(tag)}"
        params = {
            k: v for k, v in {"count": count, "cursor": cursor}.items() if v is not None
        }
        return await self._request_list(
            "GET", url, FacebookPost, include_metadata=include_metadata, params=params
        )

    # ─── Instagram ───────────────────────────────────────────────────────────

    async def instagram_search(
        self,
        query: str,
        count: Optional[int] = None,
        *,
        include_metadata: bool = False,
    ) -> Union[
        List[InstagramSearchResult],
        Dict[str, Any],
        DesearchResponse[Union[List[InstagramSearchResult], Dict[str, Any]]],
    ]:
        """
        Search public Instagram profiles by keyword.

        Returns one page and does not paginate (the API rejects a ``cursor``
        here, so this method takes none). Use :meth:`instagram_hashtag` to
        find media.

        Args:
            query (str): Keyword, username, or phrase.
            count (Optional[int]): Maximum number of results (1-100; the API default is 10).
                The provider page may be smaller.

        Returns:
            Union[List[InstagramSearchResult], Dict[str, Any]]: Results, or the raw body when it is not a list.
        """
        url = f"{self.base_url}/desearch/instagram/search"
        payload = {
            k: v for k, v in {"query": query, "count": count}.items() if v is not None
        }
        return await self._request_list(
            "POST",
            url,
            InstagramSearchResult,
            include_metadata=include_metadata,
            json=payload,
        )

    async def instagram_media(
        self,
        id: str,
        *,
        include_metadata: bool = False,
    ) -> Union[InstagramMedia, DesearchResponse[InstagramMedia]]:
        """
        Fetch a public Instagram post by shortcode, ID, or URL.

        Args:
            id (str): Media shortcode (e.g. ``DY79rTVS6OK``), media ID, or public post URL.

        Returns:
            InstagramMedia: The post.
        """
        url = f"{self.base_url}/desearch/instagram/media/{_path_segment(id)}"
        return await self._request_object(
            "GET", url, InstagramMedia, include_metadata=include_metadata
        )

    async def instagram_profile(
        self,
        username: str,
        *,
        include_metadata: bool = False,
    ) -> Union[InstagramProfile, DesearchResponse[InstagramProfile]]:
        """
        Fetch a public Instagram profile by username.

        Args:
            username (str): Instagram username, without ``@``.

        Returns:
            InstagramProfile: The profile.
        """
        url = f"{self.base_url}/desearch/instagram/profile/{_path_segment(username)}"
        return await self._request_object(
            "GET", url, InstagramProfile, include_metadata=include_metadata
        )

    async def instagram_profile_posts(
        self,
        username: str,
        count: Optional[int] = None,
        cursor: Optional[str] = None,
        *,
        include_metadata: bool = False,
    ) -> Union[
        List[InstagramMedia],
        Dict[str, Any],
        DesearchResponse[Union[List[InstagramMedia], Dict[str, Any]]],
    ]:
        """
        Fetch public posts by an Instagram user.

        Args:
            username (str): Instagram username, without ``@``.
            count (Optional[int]): Maximum number of posts (1-100; the API default is 20).
                The provider page may be smaller (about 12).
            cursor (Optional[str]): ``next_cursor`` from the previous page's metadata,
                sent back unchanged for the same ``username``. Omit it for the first page.

        Returns:
            Union[List[InstagramMedia], Dict[str, Any]]: One page of posts, or the raw body when it is not a list.
        """
        url = (
            f"{self.base_url}/desearch/instagram/profile/"
            f"{_path_segment(username)}/posts"
        )
        params = {
            k: v for k, v in {"count": count, "cursor": cursor}.items() if v is not None
        }
        return await self._request_list(
            "GET", url, InstagramMedia, include_metadata=include_metadata, params=params
        )

    async def instagram_comments(
        self,
        shortcode: str,
        count: Optional[int] = None,
        cursor: Optional[str] = None,
        *,
        include_metadata: bool = False,
    ) -> Union[
        List[InstagramComment],
        Dict[str, Any],
        DesearchResponse[Union[List[InstagramComment], Dict[str, Any]]],
    ]:
        """
        Fetch public comments on an Instagram post.

        Args:
            shortcode (str): The post shortcode, the code in the post URL (``DeuOR-CjKE9`` in
                ``https://www.instagram.com/p/DeuOR-CjKE9/``). Numeric media IDs return 404.
            count (Optional[int]): Maximum number of comments (1-100; the API default is 20).
                The provider page may be smaller.
            cursor (Optional[str]): ``next_cursor`` from the previous page's metadata,
                sent back unchanged for the same ``shortcode``. Omit it for the first page.

        Returns:
            Union[List[InstagramComment], Dict[str, Any]]: One page of comments, or the raw body when it is not a list.
        """
        url = f"{self.base_url}/desearch/instagram/comments/{_path_segment(shortcode)}"
        params = {
            k: v for k, v in {"count": count, "cursor": cursor}.items() if v is not None
        }
        return await self._request_list(
            "GET",
            url,
            InstagramComment,
            include_metadata=include_metadata,
            params=params,
        )

    async def instagram_hashtag(
        self,
        tag: str,
        count: Optional[int] = None,
        cursor: Optional[str] = None,
        *,
        include_metadata: bool = False,
    ) -> Union[
        List[InstagramMedia],
        Dict[str, Any],
        DesearchResponse[Union[List[InstagramMedia], Dict[str, Any]]],
    ]:
        """
        Fetch public Instagram posts for a hashtag.

        Args:
            tag (str): Hashtag, without ``#``.
            count (Optional[int]): Maximum number of posts (1-100; the API default is 20).
                The provider page may be smaller.
            cursor (Optional[str]): ``next_cursor`` from the previous page's metadata,
                sent back unchanged for the same ``tag``. Omit it for the first page.

        Returns:
            Union[List[InstagramMedia], Dict[str, Any]]: One page of posts, or the raw body when it is not a list.
        """
        url = f"{self.base_url}/desearch/instagram/hashtag/{_path_segment(tag)}"
        params = {
            k: v for k, v in {"count": count, "cursor": cursor}.items() if v is not None
        }
        return await self._request_list(
            "GET", url, InstagramMedia, include_metadata=include_metadata, params=params
        )

    # ─── YouTube ─────────────────────────────────────────────────────────────
    #
    # Each call is billed as one request, including an empty page. A 422 is not
    # charged. A 5xx is never charged. A 404 is not charged unless the data
    # source already charged for the read; ``provider_unavailable`` is never
    # charged. An unknown YouTube channel is a 404 billed one request, or two
    # on ``youtube_channel_videos``, where a channel with no videos is also
    # billed two. List methods return one page and take no ``count``: the page
    # size is whatever YouTube or Reddit returns.

    async def youtube_search(
        self,
        query: str,
        type: Optional[str] = None,
        upload_date: Optional[str] = None,
        sort_by: Optional[str] = None,
        duration: Optional[str] = None,
        cursor: Optional[str] = None,
        *,
        include_metadata: bool = False,
    ) -> Union[
        List[YouTubeItem],
        Dict[str, Any],
        DesearchResponse[Union[List[YouTubeItem], Dict[str, Any]]],
    ]:
        """
        Search public YouTube videos, Shorts, live streams, channels and playlists.

        Each result has a ``type``; a video ``id`` can be passed to
        :meth:`youtube_video`, :meth:`youtube_transcript` and
        :meth:`youtube_comments`.

        Args:
            query (str): Keyword or phrase (1-500 characters). Use ``intitle:"…"``
                for stricter title matching.
            type (Optional[str]): ``videos``, ``shorts``, ``channels`` or ``playlists``.
                Omit for mixed results.
            upload_date (Optional[str]): ``today``, ``this_week``, ``this_month`` or ``this_year``.
            sort_by (Optional[str]): ``relevance`` or ``popular``.
            duration (Optional[str]): ``under_3_min``, ``between_3_and_20_min`` or
                ``over_20_min``. Applies to videos, not Shorts.
            cursor (Optional[str]): ``next_cursor`` from the previous page's metadata,
                sent back unchanged with the same ``query`` and filters. Omit it for the first page.

        Returns:
            Union[List[YouTubeItem], Dict[str, Any]]: One page of results, or the raw body when it is not a list.
        """
        url = f"{self.base_url}/desearch/youtube/search"
        payload = {
            k: v
            for k, v in {
                "query": query,
                "type": type,
                "upload_date": upload_date,
                "sort_by": sort_by,
                "duration": duration,
                "cursor": cursor,
            }.items()
            if v is not None
        }
        return await self._request_list(
            "POST", url, YouTubeItem, include_metadata=include_metadata, json=payload
        )

    async def youtube_video(
        self,
        id: str,
        *,
        include_metadata: bool = False,
    ) -> Union[YouTubeVideo, DesearchResponse[YouTubeVideo]]:
        """
        Fetch a public YouTube video or Short: title, description, channel,
        views, likes, comments, chapters and caption languages.

        Args:
            id (str): Video or Short ID (e.g. ``dQw4w9WgXcQ``) or its full URL.

        Returns:
            YouTubeVideo: The video.
        """
        url = f"{self.base_url}/desearch/youtube/video/{_path_segment(id)}"
        return await self._request_object(
            "GET", url, YouTubeVideo, include_metadata=include_metadata
        )

    async def youtube_transcript(
        self,
        video_id: str,
        language: Optional[str] = None,
        *,
        include_metadata: bool = False,
    ) -> Union[YouTubeTranscript, DesearchResponse[YouTubeTranscript]]:
        """
        Fetch the public captions of a YouTube video or Short as plain text and
        timed segments.

        A video without captions raises :class:`DesearchAPIError` with status
        404, which is not charged unless the data source already charged for
        the read.

        Args:
            video_id (str): Video or Short ID or its full URL.
            language (Optional[str]): Caption language code such as ``en`` or ``es``
                (a ``languageCode`` from ``YouTubeVideo.captionLanguages``). Omit for
                YouTube's default track.

        Returns:
            YouTubeTranscript: The transcript.
        """
        url = f"{self.base_url}/desearch/youtube/transcript/{_path_segment(video_id)}"
        params = {k: v for k, v in {"language": language}.items() if v is not None}
        return await self._request_object(
            "GET",
            url,
            YouTubeTranscript,
            include_metadata=include_metadata,
            params=params,
        )

    async def youtube_comments(
        self,
        video_id: str,
        order: Optional[str] = None,
        cursor: Optional[str] = None,
        *,
        include_metadata: bool = False,
    ) -> Union[
        List[YouTubeComment],
        Dict[str, Any],
        DesearchResponse[Union[List[YouTubeComment], Dict[str, Any]]],
    ]:
        """
        Fetch public top-level comments on a YouTube video.

        Args:
            video_id (str): Video or Short ID or its full URL.
            order (Optional[str]): ``top`` or ``newest``.
            cursor (Optional[str]): ``next_cursor`` from the previous page's metadata,
                sent back unchanged for the same ``video_id``. Omit it for the first page.

        Returns:
            Union[List[YouTubeComment], Dict[str, Any]]: One page of comments, or the raw body when it is not a list.
        """
        url = f"{self.base_url}/desearch/youtube/comments/{_path_segment(video_id)}"
        params = {
            k: v for k, v in {"order": order, "cursor": cursor}.items() if v is not None
        }
        return await self._request_list(
            "GET", url, YouTubeComment, include_metadata=include_metadata, params=params
        )

    async def youtube_channel(
        self,
        handle: str,
        *,
        include_metadata: bool = False,
    ) -> Union[YouTubeChannel, DesearchResponse[YouTubeChannel]]:
        """
        Fetch a public YouTube channel: subscribers, description, country and links.

        Args:
            handle (str): Channel handle, with or without ``@``, or channel ID (``UC…``).

        Returns:
            YouTubeChannel: The channel.
        """
        url = f"{self.base_url}/desearch/youtube/channel/{_path_segment(handle)}"
        return await self._request_object(
            "GET", url, YouTubeChannel, include_metadata=include_metadata
        )

    async def youtube_channel_videos(
        self,
        handle: str,
        sort: Optional[str] = None,
        cursor: Optional[str] = None,
        *,
        include_metadata: bool = False,
    ) -> Union[
        List[YouTubeItem],
        Dict[str, Any],
        DesearchResponse[Union[List[YouTubeItem], Dict[str, Any]]],
    ]:
        """
        Fetch the public videos a YouTube channel uploaded.

        Args:
            handle (str): Channel handle, with or without ``@``, or channel ID (``UC…``).
            sort (Optional[str]): ``latest`` (the API default) or ``popular``.
            cursor (Optional[str]): ``next_cursor`` from the previous page's metadata,
                sent back unchanged with the same ``handle`` and ``sort``. Omit it for the first page.

        Returns:
            Union[List[YouTubeItem], Dict[str, Any]]: One page of videos, or the raw body when it is not a list.
        """
        url = (
            f"{self.base_url}/desearch/youtube/channel/"
            f"{_path_segment(handle)}/videos"
        )
        params = {
            k: v for k, v in {"sort": sort, "cursor": cursor}.items() if v is not None
        }
        return await self._request_list(
            "GET", url, YouTubeItem, include_metadata=include_metadata, params=params
        )

    # ─── Reddit ──────────────────────────────────────────────────────────────

    async def reddit_search(
        self,
        query: str,
        sort: Optional[str] = None,
        timeframe: Optional[str] = None,
        cursor: Optional[str] = None,
        *,
        include_metadata: bool = False,
    ) -> Union[
        List[RedditPost],
        Dict[str, Any],
        DesearchResponse[Union[List[RedditPost], Dict[str, Any]]],
    ]:
        """
        Search public Reddit posts across all subreddits.

        Args:
            query (str): Keyword or phrase (1-500 characters).
            sort (Optional[str]): ``relevance``, ``new``, ``top`` or ``comment_count``.
            timeframe (Optional[str]): ``all``, ``day``, ``week``, ``month`` or ``year``.
            cursor (Optional[str]): ``next_cursor`` from the previous page's metadata,
                sent back unchanged with the same ``query`` and filters. Omit it for the first page.

        Returns:
            Union[List[RedditPost], Dict[str, Any]]: One page of posts, or the raw body when it is not a list.
        """
        url = f"{self.base_url}/desearch/reddit/search"
        payload = {
            k: v
            for k, v in {
                "query": query,
                "sort": sort,
                "timeframe": timeframe,
                "cursor": cursor,
            }.items()
            if v is not None
        }
        return await self._request_list(
            "POST", url, RedditPost, include_metadata=include_metadata, json=payload
        )

    async def reddit_subreddit(
        self,
        name: str,
        *,
        include_metadata: bool = False,
    ) -> Union[RedditSubreddit, DesearchResponse[RedditSubreddit]]:
        """
        Fetch a public subreddit: description, rules, weekly active users and contributions.

        Args:
            name (str): Subreddit name without ``r/``. It is case-sensitive
                (``AskReddit``, not ``askreddit``).

        Returns:
            RedditSubreddit: The subreddit.
        """
        url = f"{self.base_url}/desearch/reddit/subreddit/{_path_segment(name)}"
        return await self._request_object(
            "GET", url, RedditSubreddit, include_metadata=include_metadata
        )

    async def reddit_subreddit_posts(
        self,
        name: str,
        sort: Optional[str] = None,
        timeframe: Optional[str] = None,
        cursor: Optional[str] = None,
        *,
        include_metadata: bool = False,
    ) -> Union[
        List[RedditPost],
        Dict[str, Any],
        DesearchResponse[Union[List[RedditPost], Dict[str, Any]]],
    ]:
        """
        Fetch public posts of a subreddit.

        Args:
            name (str): Subreddit name without ``r/`` (case-sensitive).
            sort (Optional[str]): ``best``, ``hot``, ``new``, ``top`` or ``rising``.
            timeframe (Optional[str]): ``all``, ``day``, ``week``, ``month`` or ``year``.
                Used with ``sort="top"`` and ignored with another sort; without a
                sort it means ``top``.
            cursor (Optional[str]): ``next_cursor`` from the previous page's metadata,
                sent back unchanged with the same ``name`` and filters. Omit it for the first page.

        Returns:
            Union[List[RedditPost], Dict[str, Any]]: One page of posts, or the raw body when it is not a list.
        """
        url = (
            f"{self.base_url}/desearch/reddit/subreddit/"
            f"{_path_segment(name)}/posts"
        )
        params = {
            k: v
            for k, v in {
                "sort": sort,
                "timeframe": timeframe,
                "cursor": cursor,
            }.items()
            if v is not None
        }
        return await self._request_list(
            "GET", url, RedditPost, include_metadata=include_metadata, params=params
        )

    async def reddit_post_by_id(
        self,
        id: str,
        *,
        include_metadata: bool = False,
    ) -> Union[RedditPost, DesearchResponse[RedditPost]]:
        """
        Fetch a public Reddit post, without its comments.

        Args:
            id (str): Post ID (e.g. ``1q6pxwn``, with or without ``t3_``) or its full URL.

        Returns:
            RedditPost: The post.
        """
        url = f"{self.base_url}/desearch/reddit/post/{_path_segment(id)}"
        return await self._request_object(
            "GET", url, RedditPost, include_metadata=include_metadata
        )

    async def reddit_comments(
        self,
        post_id: str,
        cursor: Optional[str] = None,
        *,
        include_metadata: bool = False,
    ) -> Union[
        List[RedditComment],
        Dict[str, Any],
        DesearchResponse[Union[List[RedditComment], Dict[str, Any]]],
    ]:
        """
        Fetch public comments on a Reddit post as a tree: top-level comments
        with the replies Reddit loaded alongside them.

        Args:
            post_id (str): Post ID (with or without ``t3_``) or its full URL.
            cursor (Optional[str]): ``next_cursor`` from the previous page's metadata,
                sent back unchanged for the same ``post_id``. Omit it for the first page.

        Returns:
            Union[List[RedditComment], Dict[str, Any]]: One page of comments, or the raw body when it is not a list.
        """
        url = f"{self.base_url}/desearch/reddit/comments/{_path_segment(post_id)}"
        params = {k: v for k, v in {"cursor": cursor}.items() if v is not None}
        return await self._request_list(
            "GET", url, RedditComment, include_metadata=include_metadata, params=params
        )

    # ─── Threads ─────────────────────────────────────────────────────────────
    #
    # Threads routes return one page and never a cursor.

    async def threads_search(
        self,
        query: str,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
        *,
        include_metadata: bool = False,
    ) -> Union[
        List[ThreadsPost],
        Dict[str, Any],
        DesearchResponse[Union[List[ThreadsPost], Dict[str, Any]]],
    ]:
        """
        Search public Threads posts. One page of results; there are no further pages.

        Args:
            query (str): Keyword or phrase (1-500 characters).
            start_date (Optional[str]): Only posts on or after this date (YYYY-MM-DD).
            end_date (Optional[str]): Only posts on or before this date (YYYY-MM-DD).

        Returns:
            Union[List[ThreadsPost], Dict[str, Any]]: Posts, or the raw body when it is not a list.
        """
        url = f"{self.base_url}/desearch/threads/search"
        payload = {
            k: v
            for k, v in {
                "query": query,
                "start_date": start_date,
                "end_date": end_date,
            }.items()
            if v is not None
        }
        return await self._request_list(
            "POST", url, ThreadsPost, include_metadata=include_metadata, json=payload
        )

    async def threads_search_users(
        self,
        query: str,
        *,
        include_metadata: bool = False,
    ) -> Union[
        List[ThreadsUser],
        Dict[str, Any],
        DesearchResponse[Union[List[ThreadsUser], Dict[str, Any]]],
    ]:
        """
        Search public Threads accounts by username or name.

        Args:
            query (str): Username or name (1-100 characters).

        Returns:
            Union[List[ThreadsUser], Dict[str, Any]]: Accounts, or the raw body when it is not a list.
        """
        url = f"{self.base_url}/desearch/threads/search/users"
        return await self._request_list(
            "POST",
            url,
            ThreadsUser,
            include_metadata=include_metadata,
            json={"query": query},
        )

    async def threads_profile(
        self,
        username: str,
        *,
        include_metadata: bool = False,
    ) -> Union[ThreadsProfile, DesearchResponse[ThreadsProfile]]:
        """
        Fetch a public Threads profile: bio, followers, verification and links.

        Args:
            username (str): Threads username, without ``@``.

        Returns:
            ThreadsProfile: The profile.
        """
        url = f"{self.base_url}/desearch/threads/profile/{_path_segment(username)}"
        return await self._request_object(
            "GET", url, ThreadsProfile, include_metadata=include_metadata
        )

    async def threads_profile_posts(
        self,
        username: str,
        *,
        include_metadata: bool = False,
    ) -> Union[
        List[ThreadsPost],
        Dict[str, Any],
        DesearchResponse[Union[List[ThreadsPost], Dict[str, Any]]],
    ]:
        """
        Fetch a Threads account's latest public posts. Threads shows only the
        latest 20-30 posts publicly, so there are no further pages.

        Args:
            username (str): Threads username, without ``@``.

        Returns:
            Union[List[ThreadsPost], Dict[str, Any]]: Posts, or the raw body when it is not a list.
        """
        url = (
            f"{self.base_url}/desearch/threads/profile/"
            f"{_path_segment(username)}/posts"
        )
        return await self._request_list(
            "GET", url, ThreadsPost, include_metadata=include_metadata
        )

    async def threads_post_by_id(
        self,
        id: str,
        *,
        include_metadata: bool = False,
    ) -> Union[ThreadsPostDetail, DesearchResponse[ThreadsPostDetail]]:
        """
        Fetch a public Threads post with its public replies and the author's
        continuation posts in the same thread.

        Args:
            id (str): Post URL (e.g. ``https://www.threads.com/@zuck/post/DK-BydcJHkF``)
                or shortcode (``DK-BydcJHkF``).

        Returns:
            ThreadsPostDetail: The post, its ``comments`` and ``threadItems``.
        """
        url = f"{self.base_url}/desearch/threads/post/{_path_segment(id)}"
        return await self._request_object(
            "GET", url, ThreadsPostDetail, include_metadata=include_metadata
        )

    # ─── Network Stats ───────────────────────────────────────────────────────
    #
    # Public routes: the API does not check the API key and does not charge.

    async def network_stats(
        self,
        *,
        include_metadata: bool = False,
    ) -> Union[NetworkStatsResponse, DesearchResponse[NetworkStatsResponse]]:
        """
        Get the latest public Desearch network counters and their per-second growth rates.

        No API key is required and the call is free. The counters are an
        estimate (see ``telemetry_kind`` and ``methodology``).

        Returns:
            NetworkStatsResponse: The current counters.
        """
        url = f"{self.base_url}/network/stats"
        return await self._request_object(
            "GET", url, NetworkStatsResponse, include_metadata=include_metadata
        )

    async def network_stats_history(
        self,
        *,
        include_metadata: bool = False,
    ) -> Union[
        NetworkStatsHistoryResponse, DesearchResponse[NetworkStatsHistoryResponse]
    ]:
        """
        Get a one-second timeline of the network counters for the latest 20 minutes.

        Use it to fill a recent-activity buffer before following
        :meth:`stream_network_stats`. No API key is required and the call is free.

        Returns:
            NetworkStatsHistoryResponse: The window and one point per second.
        """
        url = f"{self.base_url}/network/stats/history"
        return await self._request_object(
            "GET", url, NetworkStatsHistoryResponse, include_metadata=include_metadata
        )

    async def stream_network_stats(
        self,
        *,
        last_event_id: Optional[Union[int, str]] = None,
    ) -> AsyncGenerator[NetworkStatsEvent, None]:
        """
        Follow the live network counters: one ``stats`` Server-Sent Event per second.

        An async generator that runs until you stop reading or the server
        closes the stream; it does not reconnect on its own. To resume, call
        it again with ``last_event_id`` set to the last ``event.id`` you
        received, and the API replays what you missed (up to 20 minutes).
        Wrap it in ``contextlib.aclosing`` to close the connection as soon as
        you break out of the loop. No API key is required and the stream is free.

        The 120 second request timeout of the other methods does not apply.
        The stream fails with a timeout error when no data arrives for 60
        seconds.

        Args:
            last_event_id (Optional[Union[int, str]]): Sent as the ``Last-Event-ID`` header.

        Yields:
            NetworkStatsEvent: Each ``stats`` event, with ``data`` parsed as
            ``NetworkStatsResponse``. Events of other types and ``stats`` events whose
            data cannot be parsed are skipped (the latter with a warning log).

        Raises:
            DesearchAPIError: On an HTTP error response. The API key is not included.
            aiohttp.ClientError: On connection-level errors, including the read timeout.
        """
        method = "GET"
        url = f"{self.base_url}/network/stats/stream"
        headers = {"Accept": "text/event-stream", "Cache-Control": "no-cache"}
        if last_event_id is not None:
            headers["Last-Event-ID"] = str(last_event_id)
        client = await self._ensure_session()
        http_error: Optional[DesearchAPIError] = None
        try:
            async with client.request(
                method,
                url,
                headers=headers,
                timeout=aiohttp.ClientTimeout(
                    total=None, sock_connect=30, sock_read=60
                ),
            ) as response:
                await self._raise_if_http_error(response, method, url)
                decoder = _ServerSentEventDecoder()
                async for chunk in response.content.iter_any():
                    for message in decoder.feed(chunk):
                        event = self._network_stats_event(message)
                        if event is not None:
                            yield event
                for message in decoder.close():
                    event = self._network_stats_event(message)
                    if event is not None:
                        yield event
                return
        except aiohttp.ClientResponseError as exc:
            # Same as _exchange: drop the aiohttp error, whose request headers
            # hold the API key.
            http_error = self._api_error_from_client_response(exc, method, url)
        except aiohttp.ClientError as exc:
            logger.error(
                "Client error for %s %s: %s",
                method,
                self._redact(url),
                self._redact(str(exc)),
            )
            raise
        if http_error is None:
            http_error = DesearchAPIError(
                status=0, message="HTTP request failed", body=""
            )
        _raise_without_chain(http_error)

    @staticmethod
    def _network_stats_event(message: _ServerSentEvent) -> Optional[NetworkStatsEvent]:
        if message.event != "stats":
            return None
        try:
            stats = NetworkStatsResponse.model_validate_json(message.data)
        except ValidationError:
            logger.warning(
                "Skipping network stats event %s: data is not a stats snapshot",
                message.id,
            )
            return None
        return NetworkStatsEvent(id=message.id, event=message.event, data=stats)

    # ─── People Search ───────────────────────────────────────────────────────

    @staticmethod
    def _people_task_path(task_id: Union[str, UUID], suffix: str = "") -> str:
        return f"/desearch/people/tasks/{quote(str(task_id), safe='')}{suffix}"

    @staticmethod
    def _people_filter_params(
        filters: Optional[PeopleFiltersInput], **overrides: Any
    ) -> Dict[str, Union[str, int]]:
        """Merge a filters object (or dict) with keyword filters into query params.

        Keyword values win over the same field in ``filters``.
        """
        values: Dict[str, Any] = {}
        if isinstance(filters, PeopleResultFilters):
            values = filters.model_dump(exclude_none=True)
        elif filters is not None:
            values = {k: v for k, v in dict(filters).items() if v is not None}
        values.update({k: v for k, v in overrides.items() if v is not None})
        return PeopleResultFilters(**values).to_params()

    async def _create_people_search(
        self,
        platform: str,
        request: BaseModel,
        idempotency_key: Optional[str],
        include_metadata: bool,
    ) -> Union[PeopleTask, DesearchResponse[PeopleTask]]:
        url = f"{self.base_url}/desearch/people/search/{platform}"
        kwargs: Dict[str, Any] = {
            "json": request.model_dump(exclude_none=True, mode="json")
        }
        if idempotency_key:
            kwargs["headers"] = {"Idempotency-Key": str(idempotency_key)}
        result = await self._handle_request(
            "POST", url, include_metadata=include_metadata, **kwargs
        )
        data, metadata = self._split_response(result, include_metadata)
        return self._with_metadata(PeopleTask(**data), metadata, include_metadata)

    async def x_profile_search(
        self,
        query: str,
        count: Optional[int] = None,
        min_score: Optional[int] = None,
        exclude: Optional[List[str]] = None,
        filters: Optional[Union[XProfileSearchFilters, Dict[str, Any]]] = None,
        metadata: Optional[Dict[str, str]] = None,
        *,
        idempotency_key: Optional[str] = None,
        include_metadata: bool = False,
    ) -> Union[PeopleTask, DesearchResponse[PeopleTask]]:
        """
        Start an X Profile Search: X accounts that match what they post and how they describe themselves.

        The search runs in the background and this returns its task at once.
        Wait with :meth:`wait_for_people_task`, then read people with
        :meth:`iter_people_results` or :meth:`export_people_results`.

        Billing: ``count`` profiles are reserved at the route price. When the
        search ends you pay only for the profiles it delivered (a per-search
        minimum applies when it finds anyone; a search that finds nobody is
        free). See https://console.desearch.ai/pricing.

        Args:
            query (str): Who you are looking for, in plain language (3-1000 characters).
            count (Optional[int]): How many qualified profiles to find (5-200; the API default is 25).
            min_score (Optional[int]): Only return profiles with at least this fit score (0-100).
            exclude (Optional[List[str]]): Handles to leave out, e.g. people you already contacted.
            filters (Optional[Union[XProfileSearchFilters, Dict[str, Any]]]): ``min_followers``,
                ``max_followers``, ``verified_only``, ``countries``, ``keywords``, ``exclude_keywords``.
            metadata (Optional[Dict[str, str]]): Your own labels for this search, e.g.
                ``{"campaign": "q4-outbound"}``. At most 10 keys; keys are 1-40 characters of
                a-z, 0-9, ``_``, ``.`` or ``-``; values are strings of at most 200 characters.
                Returned as ``task.metadata`` and usable as a :meth:`list_people_tasks` filter.
                Never used by the search itself.
            idempotency_key (Optional[str]): Sent as the ``Idempotency-Key`` header. Reusing a key
                returns the earlier task (HTTP 200) and is not charged again.

        Returns:
            PeopleTask: The created task.
        """
        request = XProfileSearchRequest.model_validate(
            {
                "query": query,
                "count": count,
                "min_score": min_score,
                "exclude": exclude,
                "filters": filters,
                "metadata": metadata,
            }
        )
        return await self._create_people_search(
            "x", request, idempotency_key, include_metadata
        )

    async def youtube_creator_search(
        self,
        query: str,
        count: Optional[int] = None,
        min_score: Optional[int] = None,
        exclude: Optional[List[str]] = None,
        filters: Optional[Union[YouTubeCreatorSearchFilters, Dict[str, Any]]] = None,
        metadata: Optional[Dict[str, str]] = None,
        *,
        idempotency_key: Optional[str] = None,
        include_metadata: bool = False,
    ) -> Union[PeopleTask, DesearchResponse[PeopleTask]]:
        """
        Start a YouTube Creator Search: creators that match what their videos are about.

        Runs in the background and is billed like :meth:`x_profile_search`
        (per creator delivered).

        Args:
            query (str): Which creators you are looking for, in plain language (3-1000 characters).
            count (Optional[int]): How many qualified creators to find (5-200; the API default is 25).
            min_score (Optional[int]): Only return creators with at least this fit score (0-100).
            exclude (Optional[List[str]]): Handles to leave out.
            filters (Optional[Union[YouTubeCreatorSearchFilters, Dict[str, Any]]]): ``min_subscribers``,
                ``max_subscribers``, ``countries``, ``require_contact``, ``keywords``, ``exclude_keywords``.
            metadata (Optional[Dict[str, str]]): Your own labels for this search, e.g.
                ``{"campaign": "q4-outbound"}``. At most 10 keys; keys are 1-40 characters of
                a-z, 0-9, ``_``, ``.`` or ``-``; values are strings of at most 200 characters.
                Returned as ``task.metadata`` and usable as a :meth:`list_people_tasks` filter.
                Never used by the search itself.
            idempotency_key (Optional[str]): Sent as the ``Idempotency-Key`` header. Reusing a key
                returns the earlier task (HTTP 200) and is not charged again.

        Returns:
            PeopleTask: The created task.
        """
        request = YouTubeCreatorSearchRequest.model_validate(
            {
                "query": query,
                "count": count,
                "min_score": min_score,
                "exclude": exclude,
                "filters": filters,
                "metadata": metadata,
            }
        )
        return await self._create_people_search(
            "youtube", request, idempotency_key, include_metadata
        )

    async def linkedin_profile_search(
        self,
        query: str,
        count: Optional[int] = None,
        min_score: Optional[int] = None,
        exclude: Optional[List[str]] = None,
        filters: Optional[Union[LinkedInProfileSearchFilters, Dict[str, Any]]] = None,
        metadata: Optional[Dict[str, str]] = None,
        *,
        idempotency_key: Optional[str] = None,
        include_metadata: bool = False,
    ) -> Union[PeopleTask, DesearchResponse[PeopleTask]]:
        """
        Start a LinkedIn Profile Search: members that match what they post and their role.

        Runs in the background and is billed like :meth:`x_profile_search`
        (per profile delivered).

        Args:
            query (str): Who you are looking for, in plain language (3-1000 characters).
            count (Optional[int]): How many qualified profiles to find (5-200; the API default is 25).
            min_score (Optional[int]): Only return profiles with at least this fit score (0-100).
            exclude (Optional[List[str]]): Handles to leave out.
            filters (Optional[Union[LinkedInProfileSearchFilters, Dict[str, Any]]]): ``min_followers``,
                ``max_followers``, ``countries``, ``keywords``, ``exclude_keywords``.
            metadata (Optional[Dict[str, str]]): Your own labels for this search, e.g.
                ``{"campaign": "q4-outbound"}``. At most 10 keys; keys are 1-40 characters of
                a-z, 0-9, ``_``, ``.`` or ``-``; values are strings of at most 200 characters.
                Returned as ``task.metadata`` and usable as a :meth:`list_people_tasks` filter.
                Never used by the search itself.
            idempotency_key (Optional[str]): Sent as the ``Idempotency-Key`` header. Reusing a key
                returns the earlier task (HTTP 200) and is not charged again.

        Returns:
            PeopleTask: The created task.
        """
        request = LinkedInProfileSearchRequest.model_validate(
            {
                "query": query,
                "count": count,
                "min_score": min_score,
                "exclude": exclude,
                "filters": filters,
                "metadata": metadata,
            }
        )
        return await self._create_people_search(
            "linkedin", request, idempotency_key, include_metadata
        )

    async def tiktok_creator_search(
        self,
        query: str,
        count: Optional[int] = None,
        min_score: Optional[int] = None,
        exclude: Optional[List[str]] = None,
        filters: Optional[Union[TikTokCreatorSearchFilters, Dict[str, Any]]] = None,
        metadata: Optional[Dict[str, str]] = None,
        *,
        idempotency_key: Optional[str] = None,
        include_metadata: bool = False,
    ) -> Union[PeopleTask, DesearchResponse[PeopleTask]]:
        """
        Start a TikTok Creator Search: creators that match what their videos are about.

        Runs in the background and is billed like :meth:`x_profile_search`
        (per creator delivered).

        Args:
            query (str): Which creators you are looking for, in plain language (3-1000 characters).
            count (Optional[int]): How many qualified creators to find (5-200; the API default is 25).
            min_score (Optional[int]): Only return creators with at least this fit score (0-100).
            exclude (Optional[List[str]]): Handles to leave out.
            filters (Optional[Union[TikTokCreatorSearchFilters, Dict[str, Any]]]): ``min_followers``,
                ``max_followers``, ``require_contact``, ``keywords``, ``exclude_keywords``.
            metadata (Optional[Dict[str, str]]): Your own labels for this search, e.g.
                ``{"campaign": "q4-outbound"}``. At most 10 keys; keys are 1-40 characters of
                a-z, 0-9, ``_``, ``.`` or ``-``; values are strings of at most 200 characters.
                Returned as ``task.metadata`` and usable as a :meth:`list_people_tasks` filter.
                Never used by the search itself.
            idempotency_key (Optional[str]): Sent as the ``Idempotency-Key`` header. Reusing a key
                returns the earlier task (HTTP 200) and is not charged again.

        Returns:
            PeopleTask: The created task.
        """
        request = TikTokCreatorSearchRequest.model_validate(
            {
                "query": query,
                "count": count,
                "min_score": min_score,
                "exclude": exclude,
                "filters": filters,
                "metadata": metadata,
            }
        )
        return await self._create_people_search(
            "tiktok", request, idempotency_key, include_metadata
        )

    async def list_people_tasks(
        self,
        platform: Optional[Union[PeoplePlatform, str]] = None,
        status: Optional[
            Union[PeopleTaskStatus, str, List[Union[PeopleTaskStatus, str]]]
        ] = None,
        limit: Optional[int] = None,
        cursor: Optional[str] = None,
        metadata: Optional[Dict[str, str]] = None,
        *,
        include_metadata: bool = False,
    ) -> Union[PeopleTaskList, DesearchResponse[PeopleTaskList]]:
        """
        List your company's People Search tasks, newest first. Free.

        Args:
            platform (Optional[Union[PeoplePlatform, str]]): x, youtube, linkedin or tiktok.
            status (Optional[Union[PeopleTaskStatus, str, List]]): One status, a list, or a
                comma-separated string (e.g. ``"running,paused"``).
            limit (Optional[int]): Page size (1-100; the API default is 20).
            cursor (Optional[str]): ``next_cursor`` from the previous page.
            metadata (Optional[Dict[str, str]]): Only tasks whose ``metadata`` has all of these
                key/value pairs (exact match, at most 3). Each pair is sent as a
                ``metadata.<key>=<value>`` query parameter. Keep the same filter when you page
                with ``cursor``.

        Returns:
            PeopleTaskList: Tasks and the cursor for the next page (``None`` on the last page).
        """
        url = f"{self.base_url}/desearch/people/tasks"
        if isinstance(status, (list, tuple)):
            status = ",".join(str(_enum_value(s)) for s in status)
        params = {
            k: v
            for k, v in {
                "platform": _enum_value(platform),
                "status": _enum_value(status),
                "limit": limit,
                "cursor": cursor,
            }.items()
            if v is not None
        }
        for key, value in (metadata or {}).items():
            params[f"metadata.{key}"] = str(value)
        result = await self._handle_request(
            "GET", url, params=params, include_metadata=include_metadata
        )
        data, cost_metadata = self._split_response(result, include_metadata)
        return self._with_metadata(
            PeopleTaskList(**data), cost_metadata, include_metadata
        )

    async def get_people_task(
        self,
        task_id: Union[str, UUID],
        *,
        include_metadata: bool = False,
    ) -> Union[PeopleTask, DesearchResponse[PeopleTask]]:
        """
        Get the status, progress and cost of one People Search task. Free.

        Args:
            task_id (Union[str, UUID]): The task ID returned when the search was created.

        Returns:
            PeopleTask: The task.
        """
        url = f"{self.base_url}{self._people_task_path(task_id)}"
        result = await self._handle_request(
            "GET", url, include_metadata=include_metadata
        )
        data, metadata = self._split_response(result, include_metadata)
        return self._with_metadata(PeopleTask(**data), metadata, include_metadata)

    async def get_people_results(
        self,
        task_id: Union[str, UUID],
        cursor: Optional[str] = None,
        limit: Optional[int] = None,
        *,
        include_metadata: bool = False,
    ) -> Union[PeopleResultsPage, DesearchResponse[PeopleResultsPage]]:
        """
        Read one page of qualified people found so far, in the order they were found. Free.

        Results arrive while the search is still running. Keep ``next_cursor``
        and call again to get only new people. The API returns 410 once the
        results have expired (30 days after the search ended).

        Args:
            task_id (Union[str, UUID]): The task ID.
            cursor (Optional[str]): ``next_cursor`` from the previous page.
            limit (Optional[int]): Page size (1-500; the API default is 100).

        Returns:
            PeopleResultsPage: People, the next cursor and whether more are available now.
        """
        url = f"{self.base_url}{self._people_task_path(task_id, '/results')}"
        params = {
            k: v
            for k, v in {
                "cursor": cursor,
                "limit": limit,
            }.items()
            if v is not None
        }
        result = await self._handle_request(
            "GET", url, params=params, include_metadata=include_metadata
        )
        data, metadata = self._split_response(result, include_metadata)
        return self._with_metadata(
            PeopleResultsPage(**data), metadata, include_metadata
        )

    @staticmethod
    def _people_conflict_error(exc: DesearchAPIError) -> PeopleTaskConflictError:
        detail = ""
        task: Optional[PeopleTask] = None
        try:
            body = json.loads(exc.body) if exc.body else None
        except ValueError:
            body = None
        if isinstance(body, dict):
            detail = str(body.get("detail") or "")
            raw_task = body.get("task")
            if isinstance(raw_task, dict):
                try:
                    task = PeopleTask(**raw_task)
                except ValidationError:
                    task = None
        return PeopleTaskConflictError(
            status=exc.status,
            message=exc.message,
            body=exc.body,
            detail=detail,
            task=task,
        )

    async def _control_people_task(
        self,
        task_id: Union[str, UUID],
        action: str,
        include_metadata: bool,
    ) -> Union[PeopleTask, DesearchResponse[PeopleTask]]:
        url = f"{self.base_url}{self._people_task_path(task_id, '/' + action)}"
        result: Any = None
        conflict: Optional[PeopleTaskConflictError] = None
        try:
            result = await self._handle_request(
                "POST", url, include_metadata=include_metadata
            )
        except DesearchAPIError as exc:
            if exc.status != 409:
                raise
            conflict = self._people_conflict_error(exc)
        if conflict is not None:
            _raise_without_chain(conflict)
        data, metadata = self._split_response(result, include_metadata)
        return self._with_metadata(PeopleTask(**data), metadata, include_metadata)

    async def pause_people_task(
        self,
        task_id: Union[str, UUID],
        *,
        include_metadata: bool = False,
    ) -> Union[PeopleTask, DesearchResponse[PeopleTask]]:
        """
        Pause a People Search task. Free.

        A queued search pauses at once; a running one finishes its current
        batch first (status ``pausing``, then ``paused``). A search paused for
        more than 7 days is cancelled.

        Args:
            task_id (Union[str, UUID]): The task ID.

        Returns:
            PeopleTask: The task after the request.

        Raises:
            PeopleTaskConflictError: HTTP 409, the task cannot be paused. ``task`` holds its state.
        """
        return await self._control_people_task(task_id, "pause", include_metadata)

    async def resume_people_task(
        self,
        task_id: Union[str, UUID],
        *,
        include_metadata: bool = False,
    ) -> Union[PeopleTask, DesearchResponse[PeopleTask]]:
        """
        Resume a paused People Search task from where it stopped. Not charged again.

        Args:
            task_id (Union[str, UUID]): The task ID.

        Returns:
            PeopleTask: The task after the request.

        Raises:
            PeopleTaskConflictError: HTTP 409, the task is not paused. ``task`` holds its state.
        """
        return await self._control_people_task(task_id, "resume", include_metadata)

    async def cancel_people_task(
        self,
        task_id: Union[str, UUID],
        *,
        include_metadata: bool = False,
    ) -> Union[PeopleTask, DesearchResponse[PeopleTask]]:
        """
        Cancel a People Search task. Free.

        You pay only for the people it delivered (a search cancelled before it
        starts costs nothing); the rest of the reservation is returned. People
        found so far stay available for 30 days.

        Args:
            task_id (Union[str, UUID]): The task ID.

        Returns:
            PeopleTask: The task after the request.

        Raises:
            PeopleTaskConflictError: HTTP 409, the task has already ended. ``task`` holds its state.
        """
        return await self._control_people_task(task_id, "cancel", include_metadata)

    async def export_people_results(
        self,
        task_id: Union[str, UUID],
        format: Union[PeopleExportFormat, str] = "csv",
        filters: Optional[PeopleFiltersInput] = None,
        *,
        has: Optional[Union[str, List[str]]] = None,
        min_audience: Optional[int] = None,
        max_audience: Optional[int] = None,
        min_score: Optional[int] = None,
        location: Optional[str] = None,
        verified: Optional[bool] = None,
        include_metadata: bool = False,
    ) -> Union[str, DesearchResponse[str]]:
        """
        Download every person a task found so far as CSV or JSON Lines. Free.

        Filters can be passed as a ``PeopleResultFilters`` object (or dict),
        as keyword arguments, or both; keyword arguments win.

        Args:
            task_id (Union[str, UUID]): The task ID.
            format (Union[PeopleExportFormat, str]): ``csv`` (default) or ``jsonl``.
            filters (Optional[Union[PeopleResultFilters, Dict[str, Any]]]): Result filters.
            has (Optional[Union[str, List[str]]]): Channels every person must have:
                email, website, x, linkedin, instagram, youtube, tiktok.
            min_audience (Optional[int]): Minimum followers (subscribers on YouTube).
            max_audience (Optional[int]): Maximum followers (subscribers on YouTube).
            min_score (Optional[int]): Minimum fit score (0-100).
            location (Optional[str]): Text in the location, e.g. ``"united states"``.
            verified (Optional[bool]): ``True`` keeps only verified accounts (X, TikTok).

        Returns:
            str: The file contents.
        """
        params: Dict[str, Any] = {"format": _enum_value(format)}
        params.update(
            self._people_filter_params(
                filters,
                has=has,
                min_audience=min_audience,
                max_audience=max_audience,
                min_score=min_score,
                location=location,
                verified=verified,
            )
        )
        return await self._handle_text_request(
            self._people_task_path(task_id, "/export"),
            params=params,
            include_metadata=include_metadata,
        )

    async def list_people_profiles(
        self,
        platform: Union[PeoplePlatform, str],
        q: Optional[str] = None,
        sort: Optional[Union[PeopleProfileSort, str]] = None,
        limit: Optional[int] = None,
        cursor: Optional[str] = None,
        filters: Optional[PeopleFiltersInput] = None,
        *,
        has: Optional[Union[str, List[str]]] = None,
        min_audience: Optional[int] = None,
        max_audience: Optional[int] = None,
        min_score: Optional[int] = None,
        location: Optional[str] = None,
        verified: Optional[bool] = None,
        include_metadata: bool = False,
    ) -> Union[PeopleProfilesPage, DesearchResponse[PeopleProfilesPage]]:
        """
        List everyone your searches on one platform found, one entry per person. Free.

        Each profile is the person's best-scoring result, with the search that
        found them in ``found_by``. Searches whose results expired are left out.
        Filters work as in :meth:`export_people_results`.

        Args:
            platform (Union[PeoplePlatform, str]): x, youtube, linkedin or tiktok.
            q (Optional[str]): Text in the name, handle, bio or location.
            sort (Optional[Union[PeopleProfileSort, str]]): ``score`` (API default), ``recent`` or ``audience``.
            limit (Optional[int]): Page size (1-200; the API default is 50).
            cursor (Optional[str]): ``next_cursor`` from the previous page.
            filters (Optional[Union[PeopleResultFilters, Dict[str, Any]]]): Result filters.
            has, min_audience, max_audience, min_score, location, verified: Result filters
                as keyword arguments (see :meth:`export_people_results`).

        Returns:
            PeopleProfilesPage: Profiles, the total that match, and the next cursor.
        """
        url = f"{self.base_url}/desearch/people/profiles"
        params: Dict[str, Any] = {
            k: v
            for k, v in {
                "platform": _enum_value(platform),
                "q": q,
                "sort": _enum_value(sort),
                "limit": limit,
                "cursor": cursor,
            }.items()
            if v is not None
        }
        params.update(
            self._people_filter_params(
                filters,
                has=has,
                min_audience=min_audience,
                max_audience=max_audience,
                min_score=min_score,
                location=location,
                verified=verified,
            )
        )
        result = await self._handle_request(
            "GET", url, params=params, include_metadata=include_metadata
        )
        data, metadata = self._split_response(result, include_metadata)
        return self._with_metadata(
            PeopleProfilesPage(**data), metadata, include_metadata
        )

    async def export_people_profiles(
        self,
        platform: Union[PeoplePlatform, str],
        format: Union[PeopleExportFormat, str] = "csv",
        q: Optional[str] = None,
        sort: Optional[Union[PeopleProfileSort, str]] = None,
        filters: Optional[PeopleFiltersInput] = None,
        *,
        has: Optional[Union[str, List[str]]] = None,
        min_audience: Optional[int] = None,
        max_audience: Optional[int] = None,
        min_score: Optional[int] = None,
        location: Optional[str] = None,
        verified: Optional[bool] = None,
        include_metadata: bool = False,
    ) -> Union[str, DesearchResponse[str]]:
        """
        Download what :meth:`list_people_profiles` lists, as CSV or JSON Lines. Free.

        The API exports up to 10,000 people.

        Args:
            platform (Union[PeoplePlatform, str]): x, youtube, linkedin or tiktok.
            format (Union[PeopleExportFormat, str]): ``csv`` (default) or ``jsonl``.
            q (Optional[str]): Text in the name, handle, bio or location.
            sort (Optional[Union[PeopleProfileSort, str]]): ``score``, ``recent`` or ``audience``.
            filters (Optional[Union[PeopleResultFilters, Dict[str, Any]]]): Result filters.
            has, min_audience, max_audience, min_score, location, verified: Result filters
                as keyword arguments (see :meth:`export_people_results`).

        Returns:
            str: The file contents.
        """
        params: Dict[str, Any] = {
            k: v
            for k, v in {
                "platform": _enum_value(platform),
                "format": _enum_value(format),
                "q": q,
                "sort": _enum_value(sort),
            }.items()
            if v is not None
        }
        params.update(
            self._people_filter_params(
                filters,
                has=has,
                min_audience=min_audience,
                max_audience=max_audience,
                min_score=min_score,
                location=location,
                verified=verified,
            )
        )
        return await self._handle_text_request(
            "/desearch/people/profiles/export",
            params=params,
            include_metadata=include_metadata,
        )

    async def wait_for_people_task(
        self,
        task_id: Union[str, UUID],
        *,
        poll_interval: float = 5.0,
        timeout: Optional[float] = 600.0,
    ) -> PeopleTask:
        """
        Poll a People Search task until it ends (completed, partial, failed, cancelled or expired).

        Polling is free. A paused task stays paused until it is resumed (the
        API cancels it after 7 days), so waiting on one runs until ``timeout``.

        Args:
            task_id (Union[str, UUID]): The task ID.
            poll_interval (float): Seconds between polls. Defaults to 5.
            timeout (Optional[float]): Seconds to wait before raising
                ``PeopleTaskTimeoutError``. ``None`` waits without a limit. Defaults to 600.

        Returns:
            PeopleTask: The ended task.

        Raises:
            PeopleTaskTimeoutError: The task had not ended in time. The search keeps running.
        """
        loop = asyncio.get_running_loop()
        started = loop.time()
        while True:
            task = cast(PeopleTask, await self.get_people_task(task_id))
            if task.is_finished:
                return task
            delay = poll_interval
            if timeout is not None:
                remaining = timeout - (loop.time() - started)
                if remaining <= 0:
                    raise PeopleTaskTimeoutError(task, timeout)
                delay = min(poll_interval, remaining)
            await asyncio.sleep(delay)

    async def iter_people_results(
        self,
        task_id: Union[str, UUID],
        *,
        cursor: Optional[str] = None,
        page_size: int = 100,
    ) -> AsyncIterator[Person]:
        """
        Yield every person a task has found so far, following ``next_cursor`` page by page. Free.

        Stops when the API reports no more results available now. Call
        :meth:`wait_for_people_task` first to read a finished search in full.

        Args:
            task_id (Union[str, UUID]): The task ID.
            cursor (Optional[str]): Start after this cursor instead of the beginning.
            page_size (int): People per request (1-500). Defaults to 100.

        Yields:
            Person: Each qualified person, in the order found.
        """
        while True:
            page = cast(
                PeopleResultsPage,
                await self.get_people_results(task_id, cursor=cursor, limit=page_size),
            )
            for person in page.results:
                yield person
            cursor = page.next_cursor
            if not page.has_more or not page.results:
                return

    # ─── Company Search ──────────────────────────────────────────────────────

    @staticmethod
    def _company_task_path(task_id: Union[str, UUID], suffix: str = "") -> str:
        return f"/desearch/companies/tasks/{quote(str(task_id), safe='')}{suffix}"

    async def _create_company_task(
        self,
        route: str,
        request: BaseModel,
        idempotency_key: Optional[str],
        include_metadata: bool,
    ) -> Union[CompanyTask, DesearchResponse[CompanyTask]]:
        url = f"{self.base_url}/desearch/companies/{route}"
        kwargs: Dict[str, Any] = {
            "json": request.model_dump(exclude_none=True, mode="json")
        }
        if idempotency_key:
            kwargs["headers"] = {"Idempotency-Key": str(idempotency_key)}
        result = await self._handle_request(
            "POST", url, include_metadata=include_metadata, **kwargs
        )
        data, metadata = self._split_response(result, include_metadata)
        return self._with_metadata(CompanyTask(**data), metadata, include_metadata)

    async def company_search(
        self,
        query: str,
        count: Optional[int] = None,
        min_score: Optional[int] = None,
        exclude: Optional[List[str]] = None,
        roles: Optional[List[str]] = None,
        infer_emails: Optional[bool] = None,
        verify_emails: Optional[bool] = None,
        filters: Optional[Union[CompanySearchFilters, Dict[str, Any]]] = None,
        metadata: Optional[Dict[str, str]] = None,
        *,
        max_cost_usd: Optional[float] = None,
        continue_from: Optional[Union[str, UUID]] = None,
        idempotency_key: Optional[str] = None,
        include_metadata: bool = False,
    ) -> Union[CompanyTask, DesearchResponse[CompanyTask]]:
        """
        Start a Company Search: companies found on the web from a description, with their public contact data.

        The search looks for the companies' websites, reads each homepage and
        scores how well the company fits, then reads its contact, about, team
        and imprint pages for emails, phones and social profiles, finds its
        leaders (``roles``) with their LinkedIn profiles, infers their emails
        from the company's address pattern and checks every email. Every
        contact keeps the page it came from (``source_url``).

        The task runs in the background and this returns it at once. A company
        is published as soon as the stages the request needs have run (its
        homepage; with ``filters.require``, the stage that can show what you
        require), with ``enrichment.status`` ``partial``; the later stages fill
        it in. Wait with :meth:`wait_for_company_task`, then read companies
        with :meth:`iter_company_results` or :meth:`export_company_results`.

        Billing: ``count`` companies are reserved at the route price. When the
        task ends you pay only for the companies it delivered, with a minimum
        of 1 when it delivers any; a company left out by ``min_score`` or
        ``filters.require`` is not billed, and a task that delivers none is
        free. Such a search stops once it costs more than the companies it
        found pay for (``completion_reason`` ``cost_limit``, with
        ``coverage_limited``). See https://desearch.ai/pricing.

        With ``max_cost_usd`` the whole budget is reserved instead, and the
        search keeps going until it delivers ``count`` or spends the budget.
        Its search effort (``progress["effort_units"]``) is billed where the
        companies it delivered do not cover it, up to the budget, also when it
        finds few companies or none; the unused budget is returned. To look
        for more companies after a search ended, start a new one with the same
        query and filters, the ``count`` still wanted and
        ``continue_from=<its task_id>``.

        A query that names the only companies wanted with their websites
        ("Restrict this search to Acme (acme.com.au) and Beta (beta.co.uk).
        Return only those.") checks only those domains and ends with
        ``completion_reason`` ``all_domains_processed``. Naming them without
        their websites leaves the search unrestricted, with the task warning
        ``scope_not_applied``.

        Args:
            query (str): The companies you are looking for, in plain language: what they do,
                where, how far along (3-1000 characters).
            count (Optional[int]): How many companies to deliver (5-200; the API default is 25).
            min_score (Optional[int]): Only deliver companies with at least this fit score (0-100).
            exclude (Optional[List[str]]): Companies to leave out, as domains or URLs (up to 1000),
                e.g. ones you already contacted.
            roles (Optional[List[Union[CompanyRole, str]]]): The leaders to look for: ``ceo``,
                ``founder``, ``cto``, ``cfo``, ``coo``, ``cmo``, ``president``, ``owner``,
                ``managing_director``. The API default is ceo, founder, cto and cfo.
            infer_emails (Optional[bool]): Guess leaders' emails from the company's address
                pattern (the API default is true). Inferred emails have ``source`` ``inferred``
                and a ``confidence``.
            verify_emails (Optional[bool]): Check every email: syntax, mail server (MX) and, for
                inferred ones, a web search (the API default is true). Turn off to finish
                sooner without ``verification``.
            filters (Optional[Union[CompanySearchFilters, Dict[str, Any]]]): ``countries``
                (ISO codes or names, up to 20) and ``require`` (``email``, ``phone``,
                ``linkedin``, ``leader``, ``leader_email``).
            metadata (Optional[Dict[str, str]]): Your own labels for this task, e.g.
                ``{"campaign": "q4"}``. At most 10 keys; keys are 1-40 characters of
                a-z, 0-9, ``_``, ``.`` or ``-``; values are strings of at most 200 characters.
                Returned as ``task.metadata`` and usable as a :meth:`list_company_tasks` filter.
                Never used by the task itself.
            max_cost_usd (Optional[float]): Your search budget in USD (above 0, at most 100), at
                least what ``count`` reserves at the route price (HTTP 422 below that). It is
                charged for search effort even when the search finds few companies or none, so
                set it only to spend up to that amount. Sent only when given.
            continue_from (Optional[Union[str, UUID]]): The ``task_id`` of an ended Company Search
                of yours. This search leaves out every company that one delivered, held for review
                (``progress["review"]``) or excluded, so it only finds new ones. HTTP 409 while
                that task is running or paused, 404 if it is not your Company Search. Sent only
                when given.
            idempotency_key (Optional[str]): Sent as the ``Idempotency-Key`` header. Reusing a key
                returns the earlier task (HTTP 200) and is not charged again.

        Returns:
            CompanyTask: The created task.
        """
        request = CompanySearchRequest.model_validate(
            {
                "query": query,
                "count": count,
                "min_score": min_score,
                "exclude": exclude,
                "roles": roles,
                "infer_emails": infer_emails,
                "verify_emails": verify_emails,
                "filters": filters,
                "metadata": metadata,
                "max_cost_usd": max_cost_usd,
                "continue_from": continue_from,
            }
        )
        return await self._create_company_task(
            "search", request, idempotency_key, include_metadata
        )

    async def company_enrich(
        self,
        domains: List[str],
        roles: Optional[List[str]] = None,
        infer_emails: Optional[bool] = None,
        verify_emails: Optional[bool] = None,
        metadata: Optional[Dict[str, str]] = None,
        *,
        idempotency_key: Optional[str] = None,
        include_metadata: bool = False,
    ) -> Union[CompanyTask, DesearchResponse[CompanyTask]]:
        """
        Start a Company Enrich: the same public contact data for companies you already know, by domain.

        The API reduces each domain or URL to its host without ``www.``,
        lowercases and deduplicates them; the task's ``count`` is the number
        left. You get one company per domain, with the same fields as
        :meth:`company_search` but no fit score (``score`` is ``None``). A
        company is published once its homepage has been read and the later
        stages fill it in.

        Billing: one company is reserved per domain sent, at the route price.
        When the task ends you pay only for the companies it delivered, with a
        minimum of 1; the rest of the reservation, including duplicate
        domains, is returned. A task that delivers none is free. See
        https://desearch.ai/pricing.

        Args:
            domains (List[str]): 1-200 company domains or URLs, e.g. ``acme.com`` or
                ``https://www.acme.com/about``.
            roles (Optional[List[Union[CompanyRole, str]]]): The leaders to look for, as in
                :meth:`company_search`.
            infer_emails (Optional[bool]): Guess leaders' emails from the company's address
                pattern (the API default is true).
            verify_emails (Optional[bool]): Check every email (the API default is true).
            metadata (Optional[Dict[str, str]]): Your own labels for this task, as in
                :meth:`company_search`.
            idempotency_key (Optional[str]): Sent as the ``Idempotency-Key`` header. Reusing a key
                returns the earlier task (HTTP 200) and is not charged again.

        Returns:
            CompanyTask: The created task.
        """
        request = CompanyEnrichRequest.model_validate(
            {
                "domains": domains,
                "roles": roles,
                "infer_emails": infer_emails,
                "verify_emails": verify_emails,
                "metadata": metadata,
            }
        )
        return await self._create_company_task(
            "enrich", request, idempotency_key, include_metadata
        )

    async def list_company_tasks(
        self,
        type: Optional[Union[CompanyTaskType, str]] = None,
        status: Optional[
            Union[PeopleTaskStatus, str, List[Union[PeopleTaskStatus, str]]]
        ] = None,
        limit: Optional[int] = None,
        cursor: Optional[str] = None,
        metadata: Optional[Dict[str, str]] = None,
        *,
        include_metadata: bool = False,
    ) -> Union[CompanyTaskList, DesearchResponse[CompanyTaskList]]:
        """
        List your company's Company Search and Company Enrich tasks, newest first. Free.

        People Search tasks are not listed here.

        Args:
            type (Optional[Union[CompanyTaskType, str]]): ``search`` or ``enrich``.
            status (Optional[Union[PeopleTaskStatus, str, List]]): One status, a list, or a
                comma-separated string (e.g. ``"running,paused"``).
            limit (Optional[int]): Page size (1-100; the API default is 20).
            cursor (Optional[str]): ``next_cursor`` from the previous page.
            metadata (Optional[Dict[str, str]]): Only tasks whose ``metadata`` has all of these
                key/value pairs (exact match, at most 3). Each pair is sent as a
                ``metadata.<key>=<value>`` query parameter. Keep the same filter when you page
                with ``cursor``.

        Returns:
            CompanyTaskList: Tasks and the cursor for the next page (``None`` on the last page).
        """
        url = f"{self.base_url}/desearch/companies/tasks"
        if isinstance(status, (list, tuple)):
            status = ",".join(str(_enum_value(s)) for s in status)
        params = {
            k: v
            for k, v in {
                "type": _enum_value(type),
                "status": _enum_value(status),
                "limit": limit,
                "cursor": cursor,
            }.items()
            if v is not None
        }
        for key, value in (metadata or {}).items():
            params[f"metadata.{key}"] = str(value)
        result = await self._handle_request(
            "GET", url, params=params, include_metadata=include_metadata
        )
        data, cost_metadata = self._split_response(result, include_metadata)
        return self._with_metadata(
            CompanyTaskList(**data), cost_metadata, include_metadata
        )

    async def get_company_task(
        self,
        task_id: Union[str, UUID],
        *,
        include_metadata: bool = False,
    ) -> Union[CompanyTask, DesearchResponse[CompanyTask]]:
        """
        Get the status, progress and cost of one Company Search or Company Enrich task. Free.

        ``stage`` is ``enriching`` once every company is published and only
        later stages of some of them are left. A People Search task ID is a
        404 here.

        Args:
            task_id (Union[str, UUID]): The task ID returned when the task was created.

        Returns:
            CompanyTask: The task.
        """
        url = f"{self.base_url}{self._company_task_path(task_id)}"
        result = await self._handle_request(
            "GET", url, include_metadata=include_metadata
        )
        data, metadata = self._split_response(result, include_metadata)
        return self._with_metadata(CompanyTask(**data), metadata, include_metadata)

    async def get_company_results(
        self,
        task_id: Union[str, UUID],
        cursor: Optional[str] = None,
        limit: Optional[int] = None,
        *,
        include_metadata: bool = False,
    ) -> Union[CompanyResultsPage, DesearchResponse[CompanyResultsPage]]:
        """
        Read one page of companies delivered so far, in the order they were found. Free.

        Companies arrive while the task is still running and are filled in
        place by the later stages (``enrichment.status`` ``partial``, then
        ``complete``). Keep ``next_cursor`` and call again to get only new
        companies, or call without ``cursor`` to read every company in its
        latest version. The API returns 410 once the results have expired (30
        days after the task ended).

        Args:
            task_id (Union[str, UUID]): The task ID.
            cursor (Optional[str]): ``next_cursor`` from the previous page.
            limit (Optional[int]): Page size (1-500; the API default is 100).

        Returns:
            CompanyResultsPage: Companies, the next cursor and whether more are available now.
        """
        url = f"{self.base_url}{self._company_task_path(task_id, '/results')}"
        params = {
            k: v
            for k, v in {
                "cursor": cursor,
                "limit": limit,
            }.items()
            if v is not None
        }
        result = await self._handle_request(
            "GET", url, params=params, include_metadata=include_metadata
        )
        data, metadata = self._split_response(result, include_metadata)
        return self._with_metadata(
            CompanyResultsPage(**data), metadata, include_metadata
        )

    @staticmethod
    def _company_conflict_error(exc: DesearchAPIError) -> CompanyTaskConflictError:
        detail = ""
        task: Optional[CompanyTask] = None
        try:
            body = json.loads(exc.body) if exc.body else None
        except ValueError:
            body = None
        if isinstance(body, dict):
            detail = str(body.get("detail") or "")
            raw_task = body.get("task")
            if isinstance(raw_task, dict):
                try:
                    task = CompanyTask(**raw_task)
                except ValidationError:
                    task = None
        return CompanyTaskConflictError(
            status=exc.status,
            message=exc.message,
            body=exc.body,
            detail=detail,
            task=task,
        )

    async def _control_company_task(
        self,
        task_id: Union[str, UUID],
        action: str,
        include_metadata: bool,
    ) -> Union[CompanyTask, DesearchResponse[CompanyTask]]:
        url = f"{self.base_url}{self._company_task_path(task_id, '/' + action)}"
        result: Any = None
        conflict: Optional[CompanyTaskConflictError] = None
        try:
            result = await self._handle_request(
                "POST", url, include_metadata=include_metadata
            )
        except DesearchAPIError as exc:
            if exc.status != 409:
                raise
            conflict = self._company_conflict_error(exc)
        if conflict is not None:
            _raise_without_chain(conflict)
        data, metadata = self._split_response(result, include_metadata)
        return self._with_metadata(CompanyTask(**data), metadata, include_metadata)

    async def pause_company_task(
        self,
        task_id: Union[str, UUID],
        *,
        include_metadata: bool = False,
    ) -> Union[CompanyTask, DesearchResponse[CompanyTask]]:
        """
        Pause a Company Search or Company Enrich task. Free.

        A queued task pauses at once; a running one finishes its current batch
        first (status ``pausing``, then ``paused``). Companies delivered so far
        stay available. A task paused for more than 7 days is cancelled.

        Args:
            task_id (Union[str, UUID]): The task ID.

        Returns:
            CompanyTask: The task after the request.

        Raises:
            CompanyTaskConflictError: HTTP 409, the task cannot be paused. ``task`` holds its state.
        """
        return await self._control_company_task(task_id, "pause", include_metadata)

    async def resume_company_task(
        self,
        task_id: Union[str, UUID],
        *,
        include_metadata: bool = False,
    ) -> Union[CompanyTask, DesearchResponse[CompanyTask]]:
        """
        Resume a paused Company Search or Company Enrich task from where it stopped. Not charged again.

        Args:
            task_id (Union[str, UUID]): The task ID.

        Returns:
            CompanyTask: The task after the request.

        Raises:
            CompanyTaskConflictError: HTTP 409, the task is not paused. ``task`` holds its state.
        """
        return await self._control_company_task(task_id, "resume", include_metadata)

    async def cancel_company_task(
        self,
        task_id: Union[str, UUID],
        *,
        include_metadata: bool = False,
    ) -> Union[CompanyTask, DesearchResponse[CompanyTask]]:
        """
        Cancel a Company Search or Company Enrich task. Free.

        You pay only for the companies it delivered (a task cancelled before
        it starts costs nothing); the rest of the reservation is returned.
        Companies delivered so far stay available for 30 days.

        Args:
            task_id (Union[str, UUID]): The task ID.

        Returns:
            CompanyTask: The task after the request.

        Raises:
            CompanyTaskConflictError: HTTP 409, the task has already ended. ``task`` holds its state.
        """
        return await self._control_company_task(task_id, "cancel", include_metadata)

    async def export_company_results(
        self,
        task_id: Union[str, UUID],
        format: Union[PeopleExportFormat, str] = "csv",
        *,
        include_metadata: bool = False,
    ) -> Union[str, DesearchResponse[str]]:
        """
        Download every company a task delivered so far as CSV or JSON Lines. Free.

        CSV has one row per company: its domain, name, fit score, location,
        primary email, emails, phones and social profiles, then the CEO (or
        managing director), founder, CTO and CFO with their title, email,
        email status and LinkedIn profile, and ``fully_verified``,
        ``unverified_criteria`` and ``enrichment_status``. JSON Lines has one
        company per line with every field. Fields the later stages have not
        filled in yet are empty.

        Args:
            task_id (Union[str, UUID]): The task ID.
            format (Union[PeopleExportFormat, str]): ``csv`` (default) or ``jsonl``.

        Returns:
            str: The file contents.
        """
        return await self._handle_text_request(
            self._company_task_path(task_id, "/export"),
            params={"format": _enum_value(format)},
            include_metadata=include_metadata,
        )

    async def wait_for_company_task(
        self,
        task_id: Union[str, UUID],
        *,
        poll_interval: float = 5.0,
        timeout: Optional[float] = 600.0,
    ) -> CompanyTask:
        """
        Poll a Company Search or Company Enrich task until it ends (completed, partial, failed, cancelled or expired).

        Polling is free. While companies it already published are still being
        filled in, the task is running with ``stage`` ``enriching``. A paused
        task stays paused until it is resumed (the API cancels it after 7
        days), so waiting on one runs until ``timeout``.

        Args:
            task_id (Union[str, UUID]): The task ID.
            poll_interval (float): Seconds between polls. Defaults to 5.
            timeout (Optional[float]): Seconds to wait before raising
                ``CompanyTaskTimeoutError``. ``None`` waits without a limit. Defaults to 600.

        Returns:
            CompanyTask: The ended task.

        Raises:
            CompanyTaskTimeoutError: The task had not ended in time. It keeps running.
        """
        loop = asyncio.get_running_loop()
        started = loop.time()
        while True:
            task = cast(CompanyTask, await self.get_company_task(task_id))
            if task.is_finished:
                return task
            delay = poll_interval
            if timeout is not None:
                remaining = timeout - (loop.time() - started)
                if remaining <= 0:
                    raise CompanyTaskTimeoutError(task, timeout)
                delay = min(poll_interval, remaining)
            await asyncio.sleep(delay)

    async def iter_company_results(
        self,
        task_id: Union[str, UUID],
        *,
        cursor: Optional[str] = None,
        page_size: int = 100,
    ) -> AsyncIterator[Company]:
        """
        Yield every company a task has delivered so far, following ``next_cursor`` page by page. Free.

        Stops when the API reports no more companies available now. Each
        company is yielded as it was when its page was read: while the task
        runs, later stages keep filling in companies already yielded. Call
        :meth:`wait_for_company_task` first to read a finished task in full, or
        iterate again without ``cursor`` to get the latest version of each.

        Args:
            task_id (Union[str, UUID]): The task ID.
            cursor (Optional[str]): Start after this cursor instead of the beginning.
            page_size (int): Companies per request (1-500). Defaults to 100.

        Yields:
            Company: Each delivered company, in the order found.
        """
        while True:
            page = cast(
                CompanyResultsPage,
                await self.get_company_results(
                    task_id, cursor=cursor, limit=page_size
                ),
            )
            for company in page.results:
                yield company
            cursor = page.next_cursor
            if not page.has_more or not page.results:
                return


    # ─── Monitors ────────────────────────────────────────────────────────────

    @staticmethod
    def _monitor_path(monitor_id: Union[str, UUID], suffix: str = "") -> str:
        return f"/desearch/monitors/{quote(str(monitor_id), safe='')}{suffix}"

    async def _monitor_call(
        self,
        method: str,
        path: str,
        model: Type[BaseModel],
        include_metadata: bool,
        **kwargs: Any,
    ) -> Any:
        url = f"{self.base_url}{path}"
        result = await self._handle_request(
            method, url, include_metadata=include_metadata, **kwargs
        )
        data, metadata = self._split_response(result, include_metadata)
        return self._with_metadata(
            model.model_validate(data), metadata, include_metadata
        )

    async def create_monitor(
        self,
        query: str,
        name: Optional[str] = None,
        criteria: Optional[List[str]] = None,
        sources: Optional[MonitorSourcesInput] = None,
        interval: Optional[Union[MonitorInterval, str]] = None,
        options: Optional[MonitorOptionsInput] = None,
        min_score: Optional[int] = None,
        summary: Optional[bool] = None,
        webhook: Optional[MonitorWebhookInput] = None,
        metadata: Optional[Dict[str, str]] = None,
        run_now: Optional[bool] = None,
        *,
        monthly_limit_usd: Optional[float] = None,
        include_metadata: bool = False,
    ) -> Union[Monitor, DesearchResponse[Monitor]]:
        """
        Create a monitor: a search that runs on a schedule and returns only what is new. Free.

        Each run searches the monitor's ``sources`` inside a time window that
        starts where the previous run ended, drops everything the monitor has
        already seen, screens the rest with an AI classifier against ``query``
        and ``criteria`` and keeps the items that score at least ``min_score``.
        Kept items are readable with :meth:`list_monitor_items` and are sent to
        ``webhook``.

        Billing: creating, reading and changing monitors is free. Each run pays
        its searches at their list price (TikTok, Instagram, Facebook and Meta
        ads per read: one per watched account, hashtag, page, keyword search or
        Ad Library page, whatever the number of posts), AI screening per item
        screened and, with ``summary``, the summary's LLM usage plus 50%. A run's
        ``max_run_cost_usd`` is held on the balance while it runs. See
        https://desearch.ai/pricing.

        Args:
            query (str): What to watch, in plain words (3-500 characters). Each source is
                searched with it.
            name (Optional[str]): A label for the console and webhooks (at most 120 characters).
            criteria (Optional[List[str]]): Up to 5 conditions an item must meet to be kept
                (each at most 300 characters).
            sources (Optional[List[Union[MonitorSource, str]]]): Any of ``web``, ``x``,
                ``reddit``, ``youtube``, ``threads``, ``tiktok``, ``instagram``, ``facebook``,
                ``meta_ads``. The API default is web and x.
            interval (Optional[Union[MonitorInterval, str]]): ``1h``, ``3h``, ``6h``, ``12h``,
                ``1d`` (the API default) or ``7d``.
            options (Optional[Union[MonitorOptions, Dict[str, Any]]]): Per source:
                ``web.count`` (10, 15 or 20), ``x.count`` (1-100), ``x.lang``, ``x.min_likes``,
                ``tiktok.count`` and ``meta_ads.count`` (10, 20 or 30), up to 10 watched
                accounts per source (``x.accounts``, ``reddit.subreddits``,
                ``youtube.channels``, ``tiktok.accounts``, ``threads.accounts``) and up to 10
                watched hashtags on TikTok and Instagram (``tiktok.hashtags``,
                ``instagram.hashtags``), read instead of searching. ``instagram`` and
                ``facebook`` only read watched feeds and need at least one in
                ``instagram.accounts`` or ``instagram.hashtags``, or ``facebook.pages``.
            min_score (Optional[int]): Relevance (0-100) an item needs to be kept (the API
                default is 60).
            summary (Optional[bool]): Write a short digest of the items each run keeps.
            webhook (Optional[Union[MonitorWebhookConfig, Dict[str, Any]]]): ``url`` (HTTPS on
                a public address) and ``events`` (see ``MonitorEvent``).
            metadata (Optional[Dict[str, str]]): Your labels (at most 20 keys), echoed in webhooks.
            run_now (Optional[bool]): Queue the first run at once (the API default is true).
            monthly_limit_usd (Optional[float]): The most the monitor may spend in a calendar
                month (UTC), 1 to 10,000 USD with at most 2 decimals. A run that could take the
                month's spend past it does not start, and the monitor pauses
                (``paused_reason`` ``monthly_limit``) until the 1st. No limit by default.

        Returns:
            Monitor: The monitor. With a webhook, ``webhook_secret`` holds its signing secret;
            it is not returned again.

        Raises:
            DesearchAPIError: 402 when the balance cannot hold one run (also with
                ``run_now=False``), 409 when the account already has 25 monitors, 422 when a
                value is invalid, including ``instagram`` without watched accounts or
                hashtags, ``facebook`` without watched pages, and a ``monthly_limit_usd``
                below what one run can cost (``error_code`` ``monthly_limit_below_run``).
        """
        request = MonitorCreateRequest.model_validate(
            {
                "query": query,
                "name": name,
                "criteria": criteria,
                "sources": sources,
                "interval": interval,
                "options": options,
                "min_score": min_score,
                "summary": summary,
                "webhook": webhook,
                "metadata": metadata,
                "run_now": run_now,
                "monthly_limit_usd": monthly_limit_usd,
            }
        )
        return await self._monitor_call(
            "POST",
            "/desearch/monitors",
            Monitor,
            include_metadata,
            json=request.model_dump(exclude_none=True, mode="json"),
        )

    async def estimate_monitor(
        self,
        sources: Optional[MonitorSourcesInput] = None,
        options: Optional[MonitorOptionsInput] = None,
        summary: Optional[bool] = None,
        interval: Optional[Union[MonitorInterval, str]] = None,
        *,
        include_metadata: bool = False,
    ) -> Union[MonitorEstimate, DesearchResponse[MonitorEstimate]]:
        """
        The most one run of a monitor with these settings can cost, and the most a month of runs can cost. Free.

        Args:
            sources (Optional[List[Union[MonitorSource, str]]]): As in :meth:`create_monitor`.
            options (Optional[Union[MonitorOptions, Dict[str, Any]]]): As in :meth:`create_monitor`.
                Unlike create, ``instagram`` and ``facebook`` without watched accounts or
                hashtags are priced as one account instead of refused.
            summary (Optional[bool]): Whether runs write a summary.
            interval (Optional[Union[MonitorInterval, str]]): How often it runs.

        Returns:
            MonitorEstimate: ``max_run_cost_usd``, ``runs_per_month``, ``max_monthly_cost_usd``
            and ``breakdown``.
        """
        request = MonitorEstimateRequest.model_validate(
            {
                "sources": sources,
                "options": options,
                "summary": summary,
                "interval": interval,
            }
        )
        return await self._monitor_call(
            "POST",
            "/desearch/monitors/estimate",
            MonitorEstimate,
            include_metadata,
            json=request.model_dump(exclude_none=True, mode="json"),
        )

    async def list_monitors(
        self,
        status: Optional[
            Union[MonitorStatus, str, List[Union[MonitorStatus, str]]]
        ] = None,
        limit: Optional[int] = None,
        cursor: Optional[str] = None,
        *,
        owner_key_id: Optional[Union[str, UUID]] = None,
        include_metadata: bool = False,
    ) -> Union[MonitorList, DesearchResponse[MonitorList]]:
        """
        List your monitors, newest first. Free.

        Args:
            status (Optional[Union[MonitorStatus, str, List]]): ``active``, ``paused``, a list,
                or a comma-separated string.
            limit (Optional[int]): Page size (1-100; the API default is 20).
            cursor (Optional[str]): ``next_cursor`` from the previous page.
            owner_key_id (Optional[Union[str, UUID]]): Only monitors owned by this isolated API
                key. Needs an account-wide API key (403 otherwise); pass it again on each page.

        Returns:
            MonitorList: Monitors and the cursor for the next page (``None`` on the last page).
        """
        if isinstance(status, (list, tuple)):
            status = ",".join(str(_enum_value(s)) for s in status)
        params = {
            k: v
            for k, v in {
                "status": _enum_value(status),
                "limit": limit,
                "cursor": cursor,
                "owner_key_id": str(owner_key_id) if owner_key_id is not None else None,
            }.items()
            if v is not None
        }
        return await self._monitor_call(
            "GET", "/desearch/monitors", MonitorList, include_metadata, params=params
        )

    async def get_monitor(
        self,
        monitor_id: Union[str, UUID],
        *,
        include_metadata: bool = False,
    ) -> Union[Monitor, DesearchResponse[Monitor]]:
        """
        Get a monitor's settings, status, last run and totals. Free.

        Args:
            monitor_id (Union[str, UUID]): The ``monitor_id`` returned by :meth:`create_monitor`.

        Returns:
            Monitor: The monitor.
        """
        return await self._monitor_call(
            "GET", self._monitor_path(monitor_id), Monitor, include_metadata
        )

    async def update_monitor(
        self,
        monitor_id: Union[str, UUID],
        *,
        query: Optional[str] = None,
        name: Optional[str] = None,
        criteria: Optional[List[str]] = None,
        sources: Optional[MonitorSourcesInput] = None,
        interval: Optional[Union[MonitorInterval, str]] = None,
        options: Optional[MonitorOptionsInput] = None,
        min_score: Optional[int] = None,
        summary: Optional[bool] = None,
        status: Optional[Union[MonitorStatus, str]] = None,
        webhook: Optional[MonitorWebhookInput] = None,
        metadata: Optional[Dict[str, str]] = None,
        monthly_limit_usd: Optional[float] = None,
        remove_webhook: bool = False,
        remove_monthly_limit: bool = False,
        include_metadata: bool = False,
    ) -> Union[Monitor, DesearchResponse[Monitor]]:
        """
        Change a monitor's settings. Free.

        Only the arguments you pass are sent. ``status="paused"`` stops
        scheduled runs (a manual :meth:`trigger_monitor` still works);
        ``status="active"`` resumes them, also after a pause for credits or a
        failing webhook. ``options`` and ``webhook`` replace the current value
        as a whole (a ``webhook`` without ``events`` gets the default events),
        so read the monitor first to change one part of them. A new webhook URL
        gets a new signing secret, returned as ``webhook_secret``. The monitor
        as changed (``sources`` and ``options`` from this call, else its
        current ones) must still watch at least one account or hashtag for
        ``instagram`` and one page for ``facebook``; the API returns 422
        otherwise.

        Args:
            monitor_id (Union[str, UUID]): The monitor.
            query, name, criteria, sources, interval, options, min_score, summary, webhook,
                metadata: As in :meth:`create_monitor`.
            status (Optional[Union[MonitorStatus, str]]): ``active`` or ``paused``.
            monthly_limit_usd (Optional[float]): As in :meth:`create_monitor`. Raising it starts a
                monitor paused at its limit again; lowering it under this month's spend pauses
                the monitor until the 1st.
            remove_webhook (bool): Remove the monitor's webhook (sends ``webhook: null``).
            remove_monthly_limit (bool): Remove the monthly limit (sends
                ``monthly_limit_usd: null``).

        Returns:
            Monitor: The monitor after the change.
        """
        if remove_webhook and webhook is not None:
            raise ValueError("Pass either webhook or remove_webhook=True, not both")
        if remove_monthly_limit and monthly_limit_usd is not None:
            raise ValueError(
                "Pass either monthly_limit_usd or remove_monthly_limit=True, not both"
            )
        request = MonitorUpdateRequest.model_validate(
            {
                "query": query,
                "name": name,
                "criteria": criteria,
                "sources": sources,
                "interval": interval,
                "options": options,
                "min_score": min_score,
                "summary": summary,
                "status": status,
                "webhook": webhook,
                "metadata": metadata,
                "monthly_limit_usd": monthly_limit_usd,
            }
        )
        body = request.model_dump(exclude_none=True, mode="json")
        if remove_webhook:
            body["webhook"] = None
        if remove_monthly_limit:
            body["monthly_limit_usd"] = None
        return await self._monitor_call(
            "PATCH", self._monitor_path(monitor_id), Monitor, include_metadata, json=body
        )

    async def pause_monitor(
        self,
        monitor_id: Union[str, UUID],
        *,
        include_metadata: bool = False,
    ) -> Union[Monitor, DesearchResponse[Monitor]]:
        """
        Pause a monitor's scheduled runs (``update_monitor(status="paused")``). Free.

        Items and runs stay readable, and :meth:`trigger_monitor` still works.

        Args:
            monitor_id (Union[str, UUID]): The monitor.

        Returns:
            Monitor: The monitor, ``status`` ``paused`` and ``paused_reason`` ``user``.
        """
        return await self.update_monitor(
            monitor_id, status=MonitorStatus.PAUSED, include_metadata=include_metadata
        )

    async def resume_monitor(
        self,
        monitor_id: Union[str, UUID],
        *,
        include_metadata: bool = False,
    ) -> Union[Monitor, DesearchResponse[Monitor]]:
        """
        Resume a paused monitor's scheduled runs (``update_monitor(status="active")``). Free.

        Also resumes a monitor paused for ``insufficient_credits`` or
        ``webhook_failing``.

        Args:
            monitor_id (Union[str, UUID]): The monitor.

        Returns:
            Monitor: The monitor, ``status`` ``active``.
        """
        return await self.update_monitor(
            monitor_id, status=MonitorStatus.ACTIVE, include_metadata=include_metadata
        )

    async def delete_monitor(
        self,
        monitor_id: Union[str, UUID],
        *,
        include_metadata: bool = False,
    ) -> Union[MonitorDeleted, DesearchResponse[MonitorDeleted]]:
        """
        Delete a monitor with its runs and items. Free.

        Args:
            monitor_id (Union[str, UUID]): The monitor.

        Returns:
            MonitorDeleted: ``monitor_id`` and ``deleted`` (true).
        """
        return await self._monitor_call(
            "DELETE", self._monitor_path(monitor_id), MonitorDeleted, include_metadata
        )

    async def trigger_monitor(
        self,
        monitor_id: Union[str, UUID],
        *,
        include_metadata: bool = False,
    ) -> Union[MonitorRun, DesearchResponse[MonitorRun]]:
        """
        Queue a run now, whatever the schedule and also when the monitor is paused.

        The run searches from where the last completed run ended and is billed
        like a scheduled run. Wait for it with :meth:`wait_for_monitor_run`.

        Args:
            monitor_id (Union[str, UUID]): The monitor.

        Returns:
            MonitorRun: The queued run.

        Raises:
            DesearchAPIError: 402 when the balance cannot hold one run, 409 when a run is
                already queued or running, or when the run could pass the monthly limit
                (``error_code`` ``monthly_limit_reached``).
        """
        return await self._monitor_call(
            "POST",
            self._monitor_path(monitor_id, "/trigger"),
            MonitorRun,
            include_metadata,
        )

    async def list_monitor_runs(
        self,
        monitor_id: Union[str, UUID],
        limit: Optional[int] = None,
        cursor: Optional[str] = None,
        *,
        include_metadata: bool = False,
    ) -> Union[MonitorRunList, DesearchResponse[MonitorRunList]]:
        """
        List a monitor's runs, newest first, with what each source returned and the cost. Free.

        Args:
            monitor_id (Union[str, UUID]): The monitor.
            limit (Optional[int]): Page size (1-100; the API default is 20).
            cursor (Optional[str]): ``next_cursor`` from the previous page.

        Returns:
            MonitorRunList: Runs and the cursor for the next page (``None`` on the last page).
        """
        params = {
            k: v for k, v in {"limit": limit, "cursor": cursor}.items() if v is not None
        }
        return await self._monitor_call(
            "GET",
            self._monitor_path(monitor_id, "/runs"),
            MonitorRunList,
            include_metadata,
            params=params,
        )

    async def get_monitor_run(
        self,
        monitor_id: Union[str, UUID],
        run_id: Union[str, UUID],
        *,
        include_metadata: bool = False,
    ) -> Union[MonitorRunWithItems, DesearchResponse[MonitorRunWithItems]]:
        """
        Get one run with the items it kept, most relevant first. Free.

        Args:
            monitor_id (Union[str, UUID]): The monitor.
            run_id (Union[str, UUID]): A ``run_id`` from the monitor's runs.

        Returns:
            MonitorRunWithItems: The run and its ``items``.

        Raises:
            DesearchAPIError: 404 for an unknown run, 410 when the content of a private
                monitor's run was purged.
        """
        path = self._monitor_path(
            monitor_id, f"/runs/{quote(str(run_id), safe='')}"
        )
        return await self._monitor_call(
            "GET", path, MonitorRunWithItems, include_metadata
        )

    async def list_monitor_items(
        self,
        monitor_id: Union[str, UUID],
        limit: Optional[int] = None,
        cursor: Optional[str] = None,
        source: Optional[Union[MonitorSource, str]] = None,
        *,
        include_metadata: bool = False,
    ) -> Union[MonitorItemList, DesearchResponse[MonitorItemList]]:
        """
        List everything a monitor kept, newest first. Free.

        Args:
            monitor_id (Union[str, UUID]): The monitor.
            limit (Optional[int]): Page size (1-200; the API default is 50).
            cursor (Optional[str]): ``next_cursor`` from the previous page.
            source (Optional[Union[MonitorSource, str]]): Only items from this source, any
                ``MonitorSource`` value (``meta_ads`` for Meta ads); another value is a 400.

        Returns:
            MonitorItemList: Items and the cursor for the next page (``None`` on the last page).
        """
        params = {
            k: v
            for k, v in {
                "limit": limit,
                "cursor": cursor,
                "source": _enum_value(source),
            }.items()
            if v is not None
        }
        return await self._monitor_call(
            "GET",
            self._monitor_path(monitor_id, "/items"),
            MonitorItemList,
            include_metadata,
            params=params,
        )

    async def test_monitor_webhook(
        self,
        monitor_id: Union[str, UUID],
        *,
        include_metadata: bool = False,
    ) -> Union[MonitorWebhookTest, DesearchResponse[MonitorWebhookTest]]:
        """
        Send a signed ``monitor.test`` event with one sample item to the monitor's webhook. Free.

        Args:
            monitor_id (Union[str, UUID]): The monitor.

        Returns:
            MonitorWebhookTest: ``delivered`` (a 2xx), ``status_code``, ``error`` and
            ``duration_ms``.

        Raises:
            DesearchAPIError: 400 when the monitor has no webhook.
        """
        return await self._monitor_call(
            "POST",
            self._monitor_path(monitor_id, "/webhook/test"),
            MonitorWebhookTest,
            include_metadata,
        )

    async def rotate_monitor_webhook_secret(
        self,
        monitor_id: Union[str, UUID],
        *,
        include_metadata: bool = False,
    ) -> Union[MonitorWebhookSecret, DesearchResponse[MonitorWebhookSecret]]:
        """
        Replace the monitor's webhook signing secret. Free.

        Deliveries from now on are signed with the new secret, which is
        returned only here.

        Args:
            monitor_id (Union[str, UUID]): The monitor.

        Returns:
            MonitorWebhookSecret: ``webhook_secret``.

        Raises:
            DesearchAPIError: 400 when the monitor has no webhook.
        """
        return await self._monitor_call(
            "POST",
            self._monitor_path(monitor_id, "/webhook/rotate-secret"),
            MonitorWebhookSecret,
            include_metadata,
        )

    async def wait_for_monitor_run(
        self,
        monitor_id: Union[str, UUID],
        run_id: Union[str, UUID],
        *,
        poll_interval: float = 5.0,
        timeout: Optional[float] = 600.0,
    ) -> MonitorRunWithItems:
        """
        Poll a run until it ends (completed, failed or cancelled). Polling is free.

        Args:
            monitor_id (Union[str, UUID]): The monitor.
            run_id (Union[str, UUID]): The run, e.g. ``trigger_monitor(...).run_id``.
            poll_interval (float): Seconds between polls. Defaults to 5.
            timeout (Optional[float]): Seconds to wait before raising
                ``MonitorRunTimeoutError``. ``None`` waits without a limit. Defaults to 600.

        Returns:
            MonitorRunWithItems: The ended run with the items it kept.

        Raises:
            MonitorRunTimeoutError: The run had not ended in time. It keeps going.
        """
        loop = asyncio.get_running_loop()
        started = loop.time()
        while True:
            run = cast(
                MonitorRunWithItems, await self.get_monitor_run(monitor_id, run_id)
            )
            if run.is_finished:
                return run
            delay = poll_interval
            if timeout is not None:
                remaining = timeout - (loop.time() - started)
                if remaining <= 0:
                    raise MonitorRunTimeoutError(run, timeout)
                delay = min(poll_interval, remaining)
            await asyncio.sleep(delay)

    async def iter_monitor_items(
        self,
        monitor_id: Union[str, UUID],
        *,
        source: Optional[Union[MonitorSource, str]] = None,
        cursor: Optional[str] = None,
        page_size: int = 50,
    ) -> AsyncIterator[MonitorItem]:
        """
        Yield every item a monitor kept, newest first, following ``next_cursor`` page by page. Free.

        Args:
            monitor_id (Union[str, UUID]): The monitor.
            source (Optional[Union[MonitorSource, str]]): Only items from this source, any
                ``MonitorSource`` value (``meta_ads`` for Meta ads); another value is a 400.
            cursor (Optional[str]): Start after this cursor instead of the newest item.
            page_size (int): Items per request (1-200). Defaults to 50.

        Yields:
            MonitorItem: Each kept item, newest first.
        """
        while True:
            page = cast(
                MonitorItemList,
                await self.list_monitor_items(
                    monitor_id, limit=page_size, cursor=cursor, source=source
                ),
            )
            for item in page.items:
                yield item
            cursor = page.next_cursor
            if not cursor or not page.items:
                return
