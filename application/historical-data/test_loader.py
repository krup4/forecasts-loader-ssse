"""Tests for loader module."""

import asyncio
from datetime import date
from unittest.mock import AsyncMock, MagicMock, patch, call

import pytest

from loader import (
    BATCH_SIZE,
    FIELDS_URL,
    parse_field_definitions,
    parse_stations,
    insert_weather_batch,
    get_load_progress,
    update_load_progress,
    load_weather_data,
)


# ---------------------------------------------------------------------------
# Field definitions matching the real fld378320a2.txt format
# ---------------------------------------------------------------------------
SAMPLE_FIELD_CONTENT = """\
1  1  5,0  Индекс ВМО
2  2  4,0  Год
3  3  2,0  Месяц
4  4  2,0  День
5  5  1,0  Общий признак качества температур
6  6  5,1  Минимальная температура воздуха
7  7  5,1  Средняя температура воздуха
8  8  5,1  Максимальная температура воздуха
9  9  5,1  Количество осадков
"""

# Real fixed-width weather line (taken from wr378320a2.txt)
# Field layout: WMO(5) SP Year(4) SP Month(2) SP Day(2) SP Quality(1) SP MinT(5) SP AvgT(5) SP MaxT(5) SP Precip(5)
SAMPLE_WEATHER_LINE = "20674 1960  1  1 0 -35.1 -31.9 -25.9   0.0"


def make_weather_line(wmo="20674", year=1960, month=1, day=1, quality="0",
                      min_t=-35.1, avg_t=-31.9, max_t=-25.9, precip=0.0):
    """Build a fixed-width weather line matching the real data format."""
    return (
        f"{wmo:>5s} {year:4d} {month:2d} {day:2d} {quality}"
        f" {min_t:5.1f} {avg_t:5.1f} {max_t:5.1f} {precip:5.1f}"
    )


def _create_mock_pool_and_conn(byte_offset=0):
    """Create properly mocked asyncpg pool and connection.

    Returns the same mock connection for every ``pool.acquire()`` call so
    that the test can inspect all SQL executed through a single object.
    """
    mock_conn = MagicMock()
    # fetchrow – used by get_load_progress
    if byte_offset > 0:
        mock_conn.fetchrow = AsyncMock(
            return_value={"byte_offset": byte_offset})
    else:
        mock_conn.fetchrow = AsyncMock(return_value=None)
    mock_conn.execute = AsyncMock()
    mock_conn.executemany = AsyncMock()

    # pool.acquire() → async context manager returning mock_conn
    mock_acquire_ctx = MagicMock()
    mock_acquire_ctx.__aenter__ = AsyncMock(return_value=mock_conn)
    mock_acquire_ctx.__aexit__ = AsyncMock(return_value=None)

    mock_pool = MagicMock()
    mock_pool.acquire = MagicMock(return_value=mock_acquire_ctx)

    # conn.transaction() → async context manager (no-op)
    mock_tx = MagicMock()
    mock_tx.__aenter__ = AsyncMock(return_value=mock_conn)
    mock_tx.__aexit__ = AsyncMock(return_value=None)
    mock_conn.transaction = MagicMock(return_value=mock_tx)

    return mock_pool, mock_conn


def _make_session_mock(data: bytes, byte_offset: int = 0):
    """Create a mock aiohttp session whose ``.get()`` streams *data* in one chunk."""
    mock_response = MagicMock()

    async def _iter_chunked(size=4096):
        yield data

    mock_response.content.iter_chunked = _iter_chunked

    # session.get(url, headers=...) → async context manager
    mock_get_ctx = MagicMock()
    mock_get_ctx.__aenter__ = AsyncMock(return_value=mock_response)
    mock_get_ctx.__aexit__ = AsyncMock(return_value=None)

    mock_session = MagicMock()
    mock_session.get = MagicMock(return_value=mock_get_ctx)
    return mock_session


def _make_session_with_chunked_data(chunks: list[bytes]):
    """Create a mock session that yields *chunks* one by one."""
    mock_response = MagicMock()

    async def _iter_chunked(size=4096):
        for chunk in chunks:
            yield chunk

    mock_response.content.iter_chunked = _iter_chunked

    mock_get_ctx = MagicMock()
    mock_get_ctx.__aenter__ = AsyncMock(return_value=mock_response)
    mock_get_ctx.__aexit__ = AsyncMock(return_value=None)

    mock_session = MagicMock()
    mock_session.get = MagicMock(return_value=mock_get_ctx)
    return mock_session


def _make_session_with_interruption(chunks_before_error: list[bytes]):
    """Create a mock session that yields chunks then raises an error."""
    mock_response = MagicMock()

    async def _iter_chunked(size=4096):
        for chunk in chunks_before_error:
            yield chunk
        raise ConnectionError("Connection lost")

    mock_response.content.iter_chunked = _iter_chunked

    mock_get_ctx = MagicMock()
    mock_get_ctx.__aenter__ = AsyncMock(return_value=mock_response)
    mock_get_ctx.__aexit__ = AsyncMock(return_value=None)

    mock_session = MagicMock()
    mock_session.get = MagicMock(return_value=mock_get_ctx)
    return mock_session


async def _mock_fetch_url(session, url):
    """Stub for ``loader.fetch_url`` – always returns field definitions."""
    return SAMPLE_FIELD_CONTENT


def _count_inserted(mock_conn) -> int:
    """Count total records inserted via ``executemany`` on *mock_conn*."""
    total = 0
    for c in mock_conn.executemany.call_args_list:
        records = c[0][1]  # positional arg #1 is the records list
        total += len(list(records))
    return total


def _get_progress_updates(mock_conn):
    """Extract all ``update_load_progress`` execute calls from *mock_conn*."""
    updates = []
    for c in mock_conn.execute.call_args_list:
        sql = c[0][0]
        if "load_progress" in sql and len(c[0]) >= 3:
            # args: (sql, source_name, byte_offset) — skip mark_source_loaded calls
            updates.append({"source": c[0][1], "byte_offset": c[0][2]})
    return updates


# ============================================================================
# Pure-function tests (no async, no mocks)
# ============================================================================

class TestParseFieldDefinitions:
    """Tests for parse_field_definitions function."""

    def test_parses_field_definitions(self):
        content = "1  1  5,1  Индекс ВМО\n2  2  4,0  Год\n3  3  2,0  Месяц\n"
        fields = parse_field_definitions(content)
        assert fields["Индекс ВМО"] == 5
        assert fields["Год"] == 4
        assert fields["Месяц"] == 2

    def test_handles_decimal_widths(self):
        content = "1  1  5,1  Температура"
        fields = parse_field_definitions(content)
        assert fields["Температура"] == 5

    def test_handles_empty_content(self):
        fields = parse_field_definitions("")
        assert fields == {}


class TestParseStations:
    """Tests for parse_stations function."""

    def test_parses_stations_with_country(self):
        content = "20674 Диксон                     Россия\n20891 Хатанга                    Россия\n"
        stations = parse_stations(content)
        assert len(stations) == 2
        assert stations[0] == ("20674", "Диксон", "Россия")
        assert stations[1] == ("20891", "Хатанга", "Россия")

    def test_parses_station_without_country(self):
        content = "12345 Станция Москва\n"
        stations = parse_stations(content)
        assert len(stations) == 1
        assert stations[0] == ("12345", "Станция Москва", None)

    def test_handles_empty_lines(self):
        content = "20674 Диксон                     Россия\n\n20891 Хатанга                    Россия\n"
        stations = parse_stations(content)
        assert len(stations) == 2

    def test_parses_multiword_station_name(self):
        content = "21982 Остров Врангеля            Россия\n"
        stations = parse_stations(content)
        assert len(stations) == 1
        assert stations[0] == ("21982", "Остров Врангеля", "Россия")


class TestGetLoadProgress:
    """Tests for get_load_progress function."""

    @pytest.mark.asyncio
    async def test_returns_byte_offset_when_exists(self):
        mock_conn = AsyncMock()
        mock_conn.fetchrow.return_value = {"byte_offset": 12345}
        result = await get_load_progress(mock_conn, "weather_data")
        assert result == 12345
        mock_conn.fetchrow.assert_called_once()

    @pytest.mark.asyncio
    async def test_returns_zero_when_no_record(self):
        mock_conn = AsyncMock()
        mock_conn.fetchrow.return_value = None
        result = await get_load_progress(mock_conn, "weather_data")
        assert result == 0


class TestUpdateLoadProgress:
    """Tests for update_load_progress function."""

    @pytest.mark.asyncio
    async def test_updates_byte_offset(self):
        mock_conn = AsyncMock()
        await update_load_progress(mock_conn, "weather_data", 50000)
        mock_conn.execute.assert_called_once()
        call_args = mock_conn.execute.call_args[0]
        assert "load_progress" in call_args[0]
        assert call_args[1] == "weather_data"
        assert call_args[2] == 50000


class TestInsertWeatherBatch:
    """Tests for insert_weather_batch function."""

    @pytest.mark.asyncio
    async def test_inserts_batch_records(self):
        mock_conn = AsyncMock()
        batch = [
            ("12345", 2020, 1, 15, "Y", 0.0),
            ("67890", 2020, 1, 16, "Y", -2.0),
        ]
        await insert_weather_batch(mock_conn, batch)
        mock_conn.executemany.assert_called_once()

    @pytest.mark.asyncio
    async def test_handles_null_values(self):
        mock_conn = AsyncMock()
        batch = [("12345", 2020, 1, 15, "Y", None)]
        await insert_weather_batch(mock_conn, batch)
        mock_conn.executemany.assert_called_once()


# ============================================================================
# load_weather_data – normal flow
# ============================================================================

class TestLoadWeatherDataNormalFlow:
    """Tests for load_weather_data in normal (no-error) scenarios."""

    @pytest.mark.asyncio
    async def test_processes_all_records_when_less_than_batch(self):
        """Records fewer than BATCH_SIZE are flushed at end-of-stream."""
        n = 100
        mock_pool, mock_conn = _create_mock_pool_and_conn()
        lines = [SAMPLE_WEATHER_LINE] * n
        data = ("\n".join(lines) + "\n").encode("utf-8")
        mock_session = _make_session_mock(data)

        with patch("loader.fetch_url", side_effect=_mock_fetch_url):
            await load_weather_data(mock_pool, mock_session)

        total = _count_inserted(mock_conn)
        assert total == n, f"Expected {n} records inserted, got {total}"

    @pytest.mark.asyncio
    async def test_processes_exact_batch_size(self):
        """Exactly BATCH_SIZE records trigger one full-batch commit."""
        mock_pool, mock_conn = _create_mock_pool_and_conn()
        lines = [SAMPLE_WEATHER_LINE] * BATCH_SIZE
        data = ("\n".join(lines) + "\n").encode("utf-8")
        mock_session = _make_session_mock(data)

        with patch("loader.fetch_url", side_effect=_mock_fetch_url):
            await load_weather_data(mock_pool, mock_session)

        total = _count_inserted(mock_conn)
        assert total == BATCH_SIZE

    @pytest.mark.asyncio
    async def test_partial_batch_at_end_is_saved(self):
        """Records beyond the last full batch are flushed at end-of-stream."""
        extra = 100
        n = BATCH_SIZE + extra
        mock_pool, mock_conn = _create_mock_pool_and_conn()
        lines = [SAMPLE_WEATHER_LINE] * n
        data = ("\n".join(lines) + "\n").encode("utf-8")
        mock_session = _make_session_mock(data)

        with patch("loader.fetch_url", side_effect=_mock_fetch_url):
            await load_weather_data(mock_pool, mock_session)

        total = _count_inserted(mock_conn)
        assert total == n, f"Expected {n} records, got {total}"

    @pytest.mark.asyncio
    async def test_multiple_batches_all_saved(self):
        """Two full batches + partial tail are all persisted."""
        extra = 500
        n = BATCH_SIZE * 2 + extra
        mock_pool, mock_conn = _create_mock_pool_and_conn()
        lines = [SAMPLE_WEATHER_LINE] * n
        data = ("\n".join(lines) + "\n").encode("utf-8")
        mock_session = _make_session_mock(data)

        with patch("loader.fetch_url", side_effect=_mock_fetch_url):
            await load_weather_data(mock_pool, mock_session)

        total = _count_inserted(mock_conn)
        assert total == n


# ============================================================================
# load_weather_data – progress tracking
# ============================================================================

class TestLoadWeatherDataProgressTracking:
    """Tests for progress tracking in load_weather_data."""

    @pytest.mark.asyncio
    async def test_progress_updated_after_full_batch(self):
        """Progress is saved after every BATCH_SIZE-record commit."""
        n = BATCH_SIZE + 100
        mock_pool, mock_conn = _create_mock_pool_and_conn()
        lines = [SAMPLE_WEATHER_LINE] * n
        data = ("\n".join(lines) + "\n").encode("utf-8")
        mock_session = _make_session_mock(data)

        with patch("loader.fetch_url", side_effect=_mock_fetch_url):
            await load_weather_data(mock_pool, mock_session)

        updates = _get_progress_updates(mock_conn)
        # At least 2 updates: one after the full batch, one for the tail
        assert len(updates) >= 2, (
            f"Expected ≥2 progress updates, got {len(updates)}: {updates}"
        )

    @pytest.mark.asyncio
    async def test_progress_byte_offset_increases(self):
        """Each successive progress update has a strictly larger byte offset."""
        n = BATCH_SIZE * 2 + 500
        mock_pool, mock_conn = _create_mock_pool_and_conn()
        lines = [SAMPLE_WEATHER_LINE] * n
        data = ("\n".join(lines) + "\n").encode("utf-8")
        mock_session = _make_session_mock(data)

        with patch("loader.fetch_url", side_effect=_mock_fetch_url):
            await load_weather_data(mock_pool, mock_session)

        updates = _get_progress_updates(mock_conn)
        offsets = [u["byte_offset"] for u in updates]
        assert len(offsets) >= 3, f"Expected ≥3 updates, got {offsets}"
        for i in range(1, len(offsets)):
            assert offsets[i] > offsets[i - 1], (
                f"Byte offset did not increase: {offsets}"
            )

    @pytest.mark.asyncio
    async def test_final_progress_equals_total_bytes(self):
        """After full load the saved offset covers the entire file."""
        n = 200
        mock_pool, mock_conn = _create_mock_pool_and_conn()
        lines = [SAMPLE_WEATHER_LINE] * n
        data = ("\n".join(lines) + "\n").encode("utf-8")
        mock_session = _make_session_mock(data)

        with patch("loader.fetch_url", side_effect=_mock_fetch_url):
            await load_weather_data(mock_pool, mock_session)

        updates = _get_progress_updates(mock_conn)
        assert len(updates) >= 1
        last_offset = updates[-1]["byte_offset"]
        # The offset should equal the total byte length of data (all lines
        # have a trailing newline so every byte is accounted for).
        assert last_offset == len(data), (
            f"Final offset {last_offset} != data length {len(data)}"
        )

    @pytest.mark.asyncio
    async def test_progress_saved_atomically_with_batch(self):
        """Each transaction call pairs an insert_weather_batch with update_load_progress.

        The code wraps ``insert_weather_batch`` and ``update_load_progress`` in the
        same ``conn.transaction()`` block, so they commit together.
        """
        n = BATCH_SIZE + 50
        mock_pool, mock_conn = _create_mock_pool_and_conn()
        lines = [SAMPLE_WEATHER_LINE] * n
        data = ("\n".join(lines) + "\n").encode("utf-8")
        mock_session = _make_session_mock(data)

        with patch("loader.fetch_url", side_effect=_mock_fetch_url):
            await load_weather_data(mock_pool, mock_session)

        # transaction() should have been entered at least twice (full batch + tail)
        tx_enter_count = mock_conn.transaction.call_count
        assert tx_enter_count >= 2, (
            f"Expected ≥2 transaction blocks, got {tx_enter_count}"
        )


# ============================================================================
# load_weather_data – resume from checkpoint
# ============================================================================

class TestLoadWeatherDataResume:
    """Tests for resuming load_weather_data from a checkpoint."""

    @pytest.mark.asyncio
    async def test_resume_sends_range_header(self):
        """When progress exists, the HTTP request includes a Range header."""
        checkpoint = 5000
        mock_pool, mock_conn = _create_mock_pool_and_conn(
            byte_offset=checkpoint)
        lines = [SAMPLE_WEATHER_LINE] * 10
        data = ("\n".join(lines) + "\n").encode("utf-8")
        mock_session = _make_session_mock(data)

        with patch("loader.fetch_url", side_effect=_mock_fetch_url):
            await load_weather_data(mock_pool, mock_session)

        mock_session.get.assert_called_once()
        call_args = mock_session.get.call_args
        headers = call_args[1].get("headers") or call_args[0][1] if len(
            call_args[0]) > 1 else call_args[1].get("headers", {})
        assert headers.get("Range") == f"bytes={checkpoint}-", (
            f"Expected Range header bytes={checkpoint}-, got {headers}"
        )

    @pytest.mark.asyncio
    async def test_resume_does_not_skip_first_line(self):
        """No lines are skipped on resume — saved offset is always at a line boundary."""
        checkpoint = 5000
        mock_pool, mock_conn = _create_mock_pool_and_conn(
            byte_offset=checkpoint)

        line_a = make_weather_line(wmo="11111")
        line_b = make_weather_line(wmo="22222")
        data = (line_a + "\n" + line_b + "\n").encode("utf-8")
        mock_session = _make_session_mock(data)

        with patch("loader.fetch_url", side_effect=_mock_fetch_url):
            await load_weather_data(mock_pool, mock_session)

        # Both lines should be inserted (offset is at a line boundary)
        total = _count_inserted(mock_conn)
        assert total == 2

        # Verify both records are present
        records = list(mock_conn.executemany.call_args_list[0][0][1])
        assert records[0][0] == "11111"
        assert records[1][0] == "22222"

    @pytest.mark.asyncio
    async def test_fresh_start_does_not_skip_first_line(self):
        """On first load (offset=0) no lines are skipped."""
        mock_pool, mock_conn = _create_mock_pool_and_conn(byte_offset=0)
        lines = [SAMPLE_WEATHER_LINE] * 5
        data = ("\n".join(lines) + "\n").encode("utf-8")
        mock_session = _make_session_mock(data)

        with patch("loader.fetch_url", side_effect=_mock_fetch_url):
            await load_weather_data(mock_pool, mock_session)

        total = _count_inserted(mock_conn)
        assert total == 5

    @pytest.mark.asyncio
    async def test_no_range_header_on_fresh_start(self):
        """On first load the HTTP request has no Range header."""
        mock_pool, mock_conn = _create_mock_pool_and_conn(byte_offset=0)
        data = (SAMPLE_WEATHER_LINE + "\n").encode("utf-8")
        mock_session = _make_session_mock(data)

        with patch("loader.fetch_url", side_effect=_mock_fetch_url):
            await load_weather_data(mock_pool, mock_session)

        call_kwargs = mock_session.get.call_args[1]
        headers = call_kwargs.get("headers", {})
        assert "Range" not in headers


# ============================================================================
# load_weather_data – interruption scenarios
# ============================================================================

class TestLoadWeatherDataInterruption:
    """Tests for load_weather_data behaviour when the stream is interrupted."""

    @pytest.mark.asyncio
    async def test_interruption_after_full_batch_preserves_committed_data(self):
        """If stream breaks after a full batch was committed, that batch is safe.

        The advisory lock is released in the finally block, and the committed
        transaction is durable.
        """
        mock_pool, mock_conn = _create_mock_pool_and_conn()
        line = SAMPLE_WEATHER_LINE

        # First chunk: enough lines for one full batch
        first_chunk_lines = [line] * BATCH_SIZE
        first_chunk = ("\n".join(first_chunk_lines) + "\n").encode("utf-8")

        # Second chunk: 500 more lines, then connection drops
        second_chunk_lines = [line] * 500
        second_chunk = ("\n".join(second_chunk_lines) + "\n").encode("utf-8")

        mock_session = _make_session_with_interruption(
            [first_chunk, second_chunk])

        with patch("loader.fetch_url", side_effect=_mock_fetch_url):
            with pytest.raises(ConnectionError):
                await load_weather_data(mock_pool, mock_session)

        # The first full batch (BATCH_SIZE records) should have been committed
        # before the error. The second partial batch (500 records) may or may
        # not have been committed depending on when the error hit.
        total = _count_inserted(mock_conn)
        assert total >= BATCH_SIZE, (
            f"Expected at least {BATCH_SIZE} committed records, got {total}"
        )

    @pytest.mark.asyncio
    async def test_interruption_mid_batch_loses_uncommitted_records(self):
        """If stream breaks before a batch is full, uncommitted records are lost.

        This documents the current behaviour: records accumulated in the batch
        buffer but not yet committed via ``conn.transaction()`` are discarded.
        """
        mock_pool, mock_conn = _create_mock_pool_and_conn()
        line = SAMPLE_WEATHER_LINE

        # Only 500 lines – not enough for a full batch
        chunk_lines = [line] * 500
        chunk = ("\n".join(chunk_lines) + "\n").encode("utf-8")

        mock_session = _make_session_with_interruption([chunk])

        with patch("loader.fetch_url", side_effect=_mock_fetch_url):
            with pytest.raises(ConnectionError):
                await load_weather_data(mock_pool, mock_session)

        # No batch was ever committed because 500 < BATCH_SIZE
        total = _count_inserted(mock_conn)
        assert total == 0, (
            f"Expected 0 committed records (batch never reached BATCH_SIZE), got {total}"
        )

    @pytest.mark.asyncio
    async def test_interruption_loses_partial_batch_after_full_batches(self):
        """Full batches are safe; the partial tail batch is lost on error.

        Scenario: 1.5× BATCH_SIZE records streamed, then connection error.
        Expected: BATCH_SIZE records saved, 0.5× BATCH_SIZE lost.
        """
        mock_pool, mock_conn = _create_mock_pool_and_conn()
        line = SAMPLE_WEATHER_LINE

        n_total = BATCH_SIZE + BATCH_SIZE // 2
        all_lines = [line] * n_total
        data = ("\n".join(all_lines) + "\n").encode("utf-8")

        mock_session = _make_session_with_interruption([data])

        with patch("loader.fetch_url", side_effect=_mock_fetch_url):
            with pytest.raises(ConnectionError):
                await load_weather_data(mock_pool, mock_session)

        total = _count_inserted(mock_conn)
        lost = n_total - total
        # Exactly one full batch should be committed
        assert total == BATCH_SIZE, (
            f"Expected {BATCH_SIZE} committed records; got {total} ({lost} lost)"
        )

    @pytest.mark.asyncio
    async def test_progress_reflects_only_committed_batches_on_error(self):
        """On interruption, saved progress covers only committed batches."""
        mock_pool, mock_conn = _create_mock_pool_and_conn()
        line = SAMPLE_WEATHER_LINE

        n_total = BATCH_SIZE + 300
        all_lines = [line] * n_total
        data = ("\n".join(all_lines) + "\n").encode("utf-8")

        mock_session = _make_session_with_interruption([data])

        with patch("loader.fetch_url", side_effect=_mock_fetch_url):
            with pytest.raises(ConnectionError):
                await load_weather_data(mock_pool, mock_session)

        updates = _get_progress_updates(mock_conn)
        # Exactly one progress update (for the committed full batch)
        assert len(updates) == 1, (
            f"Expected 1 progress update (for committed batch), got {len(updates)}"
        )
        # The saved offset must be less than the total data length
        assert updates[0]["byte_offset"] < len(data)

    @pytest.mark.asyncio
    async def test_advisory_lock_released_on_error(self):
        """The pg_advisory_unlock is called even when an error occurs."""
        mock_pool, mock_conn = _create_mock_pool_and_conn()

        chunk = (SAMPLE_WEATHER_LINE + "\n").encode("utf-8")
        mock_session = _make_session_with_interruption([chunk])

        with patch("loader.fetch_url", side_effect=_mock_fetch_url):
            with pytest.raises(ConnectionError):
                await load_weather_data(mock_pool, mock_session)

        # Check that advisory lock and unlock were both called
        execute_calls = [c[0][0] for c in mock_conn.execute.call_args_list]
        assert any("pg_advisory_lock" in sql for sql in execute_calls), (
            "Advisory lock was never acquired"
        )
        assert any("pg_advisory_unlock" in sql for sql in execute_calls), (
            "Advisory lock was never released after error"
        )

    @pytest.mark.asyncio
    async def test_resume_after_interrupted_load(self):
        """A second load call after interruption resumes from checkpoint.

        Simulates: first call commits one batch then errors, second call
        resumes from the saved byte offset.
        """
        line = SAMPLE_WEATHER_LINE
        line_bytes = len((line + "\n").encode("utf-8"))

        # --- First call: commits BATCH_SIZE, then stream breaks ---
        mock_pool1, mock_conn1 = _create_mock_pool_and_conn(byte_offset=0)
        n_total = BATCH_SIZE + 500
        all_lines = [line] * n_total
        data = ("\n".join(all_lines) + "\n").encode("utf-8")
        mock_session1 = _make_session_with_interruption([data])

        with patch("loader.fetch_url", side_effect=_mock_fetch_url):
            with pytest.raises(ConnectionError):
                await load_weather_data(mock_pool1, mock_session1)

        updates1 = _get_progress_updates(mock_conn1)
        assert len(updates1) == 1
        saved_offset = updates1[0]["byte_offset"]

        # --- Second call: resumes from checkpoint ---
        mock_pool2, mock_conn2 = _create_mock_pool_and_conn(
            byte_offset=saved_offset)

        # Remaining data: the 500 uncommitted lines
        remaining_lines = [line] * 500
        remaining_data = ("\n".join(remaining_lines) + "\n").encode("utf-8")
        mock_session2 = _make_session_mock(remaining_data)

        with patch("loader.fetch_url", side_effect=_mock_fetch_url):
            await load_weather_data(mock_pool2, mock_session2)

        # Verify it sent the Range header with the saved offset
        call_kwargs = mock_session2.get.call_args[1]
        assert call_kwargs["headers"]["Range"] == f"bytes={saved_offset}-"

        # Should have processed all 500 records (no lines skipped)
        total2 = _count_inserted(mock_conn2)
        assert total2 == 500


# ============================================================================
# load_weather_data – data parsing edge cases
# ============================================================================

class TestLoadWeatherDataParsing:
    """Tests for data parsing within load_weather_data."""

    @pytest.mark.asyncio
    async def test_skips_empty_lines(self):
        """Empty or whitespace-only lines are silently skipped."""
        mock_pool, mock_conn = _create_mock_pool_and_conn()
        data = (SAMPLE_WEATHER_LINE + "\n\n   \n" +
                SAMPLE_WEATHER_LINE + "\n").encode("utf-8")
        mock_session = _make_session_mock(data)

        with patch("loader.fetch_url", side_effect=_mock_fetch_url):
            await load_weather_data(mock_pool, mock_session)

        total = _count_inserted(mock_conn)
        assert total == 2

    @pytest.mark.asyncio
    async def test_skips_malformed_lines(self):
        """Lines that can't be parsed are silently skipped."""
        mock_pool, mock_conn = _create_mock_pool_and_conn()
        bad_line = "this is not weather data at all"
        data = (bad_line + "\n" + SAMPLE_WEATHER_LINE + "\n").encode("utf-8")
        mock_session = _make_session_mock(data)

        with patch("loader.fetch_url", side_effect=_mock_fetch_url):
            await load_weather_data(mock_pool, mock_session)

        total = _count_inserted(mock_conn)
        assert total == 1

    @pytest.mark.asyncio
    async def test_handles_different_stations(self):
        """Lines from different stations are parsed correctly."""
        mock_pool, mock_conn = _create_mock_pool_and_conn()
        line_a = make_weather_line(wmo="11111", year=2020, month=6, day=15,
                                   min_t=10.0, avg_t=15.0, max_t=20.0, precip=1.5)
        line_b = make_weather_line(wmo="22222", year=2021, month=12, day=25,
                                   min_t=-20.0, avg_t=-15.0, max_t=-10.0, precip=5.0)
        data = (line_a + "\n" + line_b + "\n").encode("utf-8")
        mock_session = _make_session_mock(data)

        with patch("loader.fetch_url", side_effect=_mock_fetch_url):
            await load_weather_data(mock_pool, mock_session)

        total = _count_inserted(mock_conn)
        assert total == 2

    @pytest.mark.asyncio
    async def test_handles_data_in_multiple_chunks(self):
        """Correctly reassembles lines split across network chunks."""
        mock_pool, mock_conn = _create_mock_pool_and_conn()
        full_data = (SAMPLE_WEATHER_LINE + "\n" +
                     SAMPLE_WEATHER_LINE + "\n").encode("utf-8")

        # Split in the middle of a line
        mid = len(full_data) // 2
        chunk1 = full_data[:mid]
        chunk2 = full_data[mid:]

        mock_session = _make_session_with_chunked_data([chunk1, chunk2])

        with patch("loader.fetch_url", side_effect=_mock_fetch_url):
            await load_weather_data(mock_pool, mock_session)

        total = _count_inserted(mock_conn)
        assert total == 2
