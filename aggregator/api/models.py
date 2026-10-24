"""Response models for the Cornell Safecast Aggregator API (they make /docs readable and check what is served).

Every value sits in a block that carries its unit and its time window. Devices are never compared.
Data from Safecast (CC0 1.0), https://safecast.org
"""
from __future__ import annotations

from pydantic import BaseModel, Field

UNIT = "Always cpm (counts per minute): a raw detector count, not a dose and not a health measure."


class Health(BaseModel):
    status: str = Field(description="ok when the bundled data loaded and passed its checks")
    version: str
    data_generated_at: str = Field(description="UTC time the bundled snapshot was made")
    newest_reading_at: str = Field(description="UTC time of the newest reading in the snapshot (freshness only)")
    snapshot_age_hours: float = Field(description="Hours between when the snapshot was made (data_generated_at) and now. "
                                                  "Says how old the FILE is, not how old the readings are.")
    newest_reading_age_hours: float = Field(description="Hours between the newest reading in the snapshot (newest_reading_at) "
                                                        "and now. This is how old the data actually is.")
    device_count: int
    note: str


class Latest(BaseModel):
    captured_at: str = Field(description="UTC time of this device's newest reading")
    value: float | None
    unit: str = Field(description=UNIT)


class OwnHistory(BaseModel):
    window_label: str = Field(description="For example 'last 7 days'")
    window_start: str = Field(description="UTC start of the window of THIS device's own earlier readings")
    window_end: str
    unit: str = Field(description=UNIT)
    n_readings: int = Field(description="How many earlier readings from this device are in the window")
    median_value: float | None = Field(description="Typical (median) value of those readings; null when not reliable")
    percentile_rank: float | None = Field(description="Where the newest reading ranks among THIS device's own earlier readings "
                                                      "(0 to 100); null when there is not enough data. Never compared with other devices.")
    is_reliable: bool = Field(description="false means 'Not enough data here': show those words, not a number")
    covers_full_window: bool = Field(description="false when the device has less data than the window is long")


class DataWindow(BaseModel):
    first_reading: str
    last_reading: str
    n_readings: int


class DeviceCard(BaseModel):
    device_id: int
    site_id: str | None
    site_name: str = Field(description="Hand-written and approximate: always says (approx.)")
    name_is_approximate: bool
    latitude: float | None
    longitude: float | None
    position_fixed: bool = Field(description="false means a moving device, not a station")
    unit: str = Field(description=UNIT)
    latest: Latest
    own_history: list[OwnHistory]
    data_window: DataWindow


class LatestResponse(BaseModel):
    schema_version: int
    generated_at: str
    credit: str
    note: str
    region: str | None = None
    settings: dict | None = None
    devices: list[DeviceCard] = Field(description="Independent cards in device_id order. Not ranked and not comparable with each other.")


class SiteDevice(BaseModel):
    device_id: int
    latitude: float | None
    longitude: float | None
    position_fixed: bool
    unit: str


class Site(BaseModel):
    site_id: str | None
    name: str = Field(description="Approximate place name, always says (approx.)")
    name_is_approximate: bool
    devices: list[SiteDevice]


class SitesResponse(BaseModel):
    generated_at: str
    credit: str
    note: str
    sites: list[Site]
    unnamed_devices: list[SiteDevice] = Field(description="Devices with no hand-written site name")


class HourlyPoint(BaseModel):
    t: str = Field(description="UTC start of the hour")
    n: int = Field(description="Readings in this hour")
    median: float | None = Field(description="Typical (median) value in the series unit; null = not enough data")
    is_reliable: bool
    partial: bool = Field(description="true for the hour that holds the newest reading and is still in progress")


class DailyPoint(BaseModel):
    date: str = Field(description="UTC date")
    n: int
    median: float | None
    min: float | None = Field(description="Lowest reading that day; null = not enough data")
    max: float | None = Field(description="Highest reading that day; null = not enough data")
    is_reliable: bool
    partial: bool


class SeriesBase(BaseModel):
    schema_version: int
    generated_at: str
    credit: str
    note: str
    device_id: int
    site_id: str | None
    site_name: str
    name_is_approximate: bool
    unit: str = Field(description=UNIT)
    window_start: str = Field(description="UTC start of the whole series")
    window_end: str
    min_readings: int = Field(description="Fewer readings than this in a point = not enough data (null values)")


class HourlySeries(SeriesBase):
    points: list[HourlyPoint]


class DailySeries(SeriesBase):
    points: list[DailyPoint]
