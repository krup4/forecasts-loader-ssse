"""Data loader for weather data from S3."""

import asyncio
import re
import time
from datetime import date
from typing import Dict, List, Optional, Tuple

import asyncpg


STATIONS_URL = "https://storage.yandexcloud.net/ds-2607-data/tttr/statlist378320a2.txt"
FIELDS_URL = "https://storage.yandexcloud.net/ds-2607-data/tttr/fld378320a2.txt"
DATA_URL = "https://storage.yandexcloud.net/ds-2607-data/tttr/wr378320a2.txt"
BATCH_SIZE = 5000


def parse_field_definitions(content: str) -> Dict[str, int]:
    """Parse field definitions file to get column widths by name."""
    fields = {}
    for line in content.strip().split("\n"):
        parts = line.split()
        if len(parts) >= 4:
            col_num = int(parts[0])
            width_str = parts[2].replace(',', '.')
            width = int(float(width_str))
            name = " ".join(parts[3:])
            fields[name] = width
    return fields


def parse_stations(content: str) -> List[Tuple[str, str, Optional[str]]]:
    """Parse station list file.

    Each line has the format:
        WMO_INDEX   STATION_NAME   [COUNTRY]
    where station name and country are separated by 2+ spaces.
    Returns list of (wmo_index, name, country) tuples.
    """
    stations = []
    for line in content.strip().split("\n"):
        if line.strip():
            parts = line.split(maxsplit=1)
            if len(parts) == 2:
                name_country = parts[1].strip()
                # Split on 2+ consecutive spaces to separate name from country
                segments = re.split(r'\s{2,}', name_country)
                if len(segments) >= 2:
                    name = segments[0].strip()
                    country = segments[-1].strip()
                else:
                    name = name_country
                    country = None
                stations.append((parts[0], name, country))
    return stations


async def fetch_url(session, url: str) -> str:
    """Fetch URL content using aiohttp."""
    import aiohttp
    async with session.get(url) as response:
        return await response.text()


async def get_load_progress(conn: asyncpg.Connection, source: str) -> int:
    """Get last processed byte offset for a source."""
    row = await conn.fetchrow(
        "SELECT byte_offset FROM load_progress WHERE source_name = $1",
        source
    )
    return row["byte_offset"] if row else 0


async def update_load_progress(conn: asyncpg.Connection, source: str, byte_offset: int) -> None:
    """Update last processed byte offset for a source."""
    await conn.execute("""
        INSERT INTO load_progress (source_name, byte_offset, updated_at)
        VALUES ($1, $2, NOW())
        ON CONFLICT (source_name)
        DO UPDATE SET byte_offset = $2, updated_at = NOW()
    """, source, byte_offset)


async def is_source_loaded(conn: asyncpg.Connection, source: str) -> bool:
    """Check if a source has been fully loaded."""
    row = await conn.fetchrow(
        "SELECT loaded FROM load_progress WHERE source_name = $1",
        source
    )
    return row["loaded"] if row else False


async def mark_source_loaded(conn: asyncpg.Connection, source: str) -> None:
    """Mark a source as fully loaded."""
    await conn.execute("""
        INSERT INTO load_progress (source_name, byte_offset, loaded, updated_at)
        VALUES ($1, 0, TRUE, NOW())
        ON CONFLICT (source_name)
        DO UPDATE SET loaded = TRUE, updated_at = NOW()
    """, source)


async def is_initial_load_complete(conn: asyncpg.Connection) -> bool:
    """Check if both stations and weather_data sources are marked as loaded."""
    stations_loaded = await is_source_loaded(conn, "stations")
    weather_loaded = await is_source_loaded(conn, "weather_data")
    return stations_loaded and weather_loaded


async def load_stations(pool: asyncpg.Pool, session) -> None:
    """Load stations into database."""
    import aiohttp

    print("[LOADER] Loading stations...", flush=True)
    content = await fetch_url(session, STATIONS_URL)
    stations = parse_stations(content)

    async with pool.acquire() as conn:
        # Batch insert all stations at once
        await conn.executemany(
            """
            INSERT INTO stations (wmo_index, name, country)
            VALUES ($1, $2, $3)
            ON CONFLICT (wmo_index) DO NOTHING
            """,
            stations
        )
        # Mark stations as loaded
        await mark_source_loaded(conn, "stations")

    print(f"[LOADER] Stations loaded: {len(stations)}", flush=True)


async def insert_weather_batch(conn: asyncpg.Connection, batch: List) -> None:
    """Insert a batch of weather records using a single query."""
    # Prepare records with date objects
    records = []
    avg_records = []
    for wmo_index, year, month, day, quality, avg_temp, min_temparature, max_temparature, precipitation in batch:
        obs_date = date(year, month, day)
        records.append((wmo_index, obs_date, quality, avg_temp, min_temparature, max_temparature, precipitation))
        avg_records.append((wmo_index, obs_date, avg_temp))

    await conn.executemany("""
        INSERT INTO weather_data (station_id, observation_date, quality_flag, avg_temp, min_temperature, max_temperature, precipitation)
        SELECT s.id, $2, $3, $4, $5, $6, $7
        FROM stations s
        WHERE s.wmo_index = $1
    """, records)
    await conn.executemany("""
        INSERT INTO avg_temperature_by_date (observation_date, wmo_index, name, country, avg_temp)
        SELECT $2, s.wmo_index, s.name, s.country, $3
        FROM stations s
        WHERE s.wmo_index = $1
    """, avg_records)


async def load_weather_data(pool: asyncpg.Pool, session) -> None:
    """Load weather data with streaming and batch processing using byte offsets."""
    import aiohttp

    # Get field definitions
    fields_content = await fetch_url(session, FIELDS_URL)
    field_widths = parse_field_definitions(fields_content)

    # Map field names to column indices (Russian names from fld378320a2.txt)
    field_names = ["Индекс ВМО", "Год", "Месяц", "День", "Общий признак качества температур",
                   "Минимальная температура воздуха", "Средняя температура воздуха",
                   "Максимальная температура воздуха", "Количество осадков"]

    # Calculate column positions
    positions = []
    pos = 0
    for name in field_names:
        width = field_widths.get(name, 5)
        positions.append((pos, pos + width))
        pos += width + 1  # +1 for space separator

    # Get last processed byte offset
    async with pool.acquire() as conn:
        last_byte_offset = await get_load_progress(conn, "weather_data")

    # Stream data from S3 with Range header support
    headers = {}
    if last_byte_offset > 0:
        headers["Range"] = f"bytes={last_byte_offset}-"
        print(f"[LOADER] Resuming from byte {last_byte_offset}", flush=True)

    async with session.get(DATA_URL, headers=headers) as response:
        batch = []
        bytes_processed = last_byte_offset
        buffer = b""
        lines_processed = 0
        last_report_time = time.time()
        start_time = last_report_time

        # Use a single connection with advisory lock for entire load
        async with pool.acquire() as conn:
            # Acquire advisory lock (lock ID 1)
            await conn.execute("SELECT pg_advisory_lock(1)")
            try:
                async for chunk in response.content.iter_chunked(4096):
                    buffer += chunk

                    # Process complete lines from buffer
                    while b'\n' in buffer:
                        line_bytes, buffer = buffer.split(b'\n', 1)
                        # +1 for newline
                        bytes_processed += len(line_bytes) + 1

                        try:
                            line_str = line_bytes.decode('utf-8')
                        except UnicodeDecodeError:
                            continue

                        if not line_str.strip():
                            continue

                        lines_processed += 1

                        # Parse fixed-width fields
                        try:
                            values = []
                            for start, end in positions:
                                values.append(line_str[start:end].strip())

                            wmo_index = values[0]
                            year = int(values[1])
                            month = int(values[2])
                            day = int(values[3])
                            quality = values[4]
                            min_temperature = float(values[5])
                            max_temperature = float(values[7])
                            precipitation = float(values[8])
                            # print(values)
                            avg_temp = float(values[6]) if values[6] else None

                            batch.append((wmo_index, year, month, day, quality, avg_temp, min_temperature, max_temperature, precipitation))

                        except (ValueError, IndexError):
                            continue

                        # Insert batch in transaction
                        if len(batch) >= BATCH_SIZE:
                            async with conn.transaction():
                                await insert_weather_batch(conn, batch)
                                await update_load_progress(conn, "weather_data", bytes_processed)
                            batch = []

                    # Report progress every second
                    current_time = time.time()
                    if current_time - last_report_time >= 1.0:
                        elapsed = current_time - start_time
                        rate = lines_processed / elapsed if elapsed > 0 else 0
                        print(
                            f"[LOADER] Weather data: {lines_processed} lines, {bytes_processed} bytes, {rate:.0f} lines/sec", flush=True)
                        last_report_time = current_time

                # Process remaining buffer
                if buffer:
                    try:
                        line_str = buffer.decode('utf-8')
                        if line_str.strip():
                            values = []
                            for start, end in positions:
                                values.append(line_str[start:end].strip())

                            wmo_index = values[0]
                            year = int(values[1])
                            month = int(values[2])
                            day = int(values[3])
                            quality = values[4]
                            min_temperature = float(values[5])
                            max_temperature = float(values[7])
                            precipitation = float(values[8])
                            avg_temp = float(values[6]) if values[6] else None

                            batch.append((wmo_index, year, month, day, quality, avg_temp, min_temperature, max_temperature, precipitation))
                    except (ValueError, IndexError, UnicodeDecodeError):
                        pass

                # Insert remaining in transaction
                if batch:
                    async with conn.transaction():
                        await insert_weather_batch(conn, batch)
                        await update_load_progress(conn, "weather_data", bytes_processed)

                # Mark weather_data as fully loaded
                await mark_source_loaded(conn, "weather_data")

                elapsed = time.time() - start_time
                rate = lines_processed / elapsed if elapsed > 0 else 0
                print(
                    f"[LOADER] Weather data loading complete: {lines_processed} lines, {bytes_processed} bytes, {rate:.0f} lines/sec", flush=True)
            finally:
                await conn.execute("SELECT pg_advisory_unlock(1)")


async def run_initial_load(pool: asyncpg.Pool) -> None:
    """Run initial data load from S3."""
    import aiohttp

    # Check if initial load was already completed
    async with pool.acquire() as conn:
        if await is_initial_load_complete(conn):
            print("[LOADER] Initial load already complete, skipping.", flush=True)
            return

    async with aiohttp.ClientSession() as session:
        await load_stations(pool, session)
        await load_weather_data(pool, session)
