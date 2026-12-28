from __future__ import annotations

from dataclasses import dataclass, field
import logging
import time
from typing import Any

from miio import DeviceException
from miio.miot_device import MiotDevice

from .const import ALL_PROBE_PROPERTIES, MODEL_IV2001, UDP_BATCH_SIZE

_LOGGER = logging.getLogger(__name__)


class FeederConnectionError(Exception):
    """Raised when the feeder cannot be reached over LAN."""


class FeederAuthenticationError(Exception):
    """Raised when the 32-character local token is rejected."""


class FeederProtocolError(Exception):
    """Raised when the feeder returns an invalid MIoT response."""


@dataclass
class FeederDeviceInfo:
    """Hardware and firmware metadata retrieved from miIO.info."""

    model: str = MODEL_IV2001
    firmware_version: str | None = None
    protocol_version: str | None = None
    mac_address: str | None = None
    uptime_seconds: int | None = None


@dataclass
class FeederPollResult:
    """Structured result of a batched Read-Only MIoT property poll."""

    values: dict[tuple[int, int], Any] = field(default_factory=dict)
    unsupported: dict[str, int] = field(default_factory=dict)
    response_time_ms: float = 0.0
    device_info: FeederDeviceInfo = field(default_factory=FeederDeviceInfo)


class XiaomiFeederLocalProtocol:
    """100% local LAN-only MIoT protocol client for Xiaomi Smart Pet Food Feeder 2."""

    def __init__(self, host: str, token: str) -> None:
        self._host = host.strip()
        self._token = token.strip()
        self._device = MiotDevice(
            ip=self._host,
            token=self._token,
            model=MODEL_IV2001,
        )
        self.supported_properties: set[str] = set()
        self.unsupported_properties: dict[str, int] = {}
        self.last_protocol_errors: list[str] = []

    def _record_error(self, message: str) -> None:
        self.last_protocol_errors.append(message)
        if len(self.last_protocol_errors) > 25:
            self.last_protocol_errors = self.last_protocol_errors[-25:]

    def probe_info_sync(self) -> FeederDeviceInfo:
        """Read miIO.info synchronously (run via hass.async_add_executor_job)."""
        try:
            info = self._device.info()
        except DeviceException as err:
            msg = str(err).lower()
            if "token" in msg or "checksum" in msg or "decrypt" in msg:
                raise FeederAuthenticationError(f"Invalid local token: {err}") from err
            raise FeederConnectionError(f"Cannot reach feeder at {self._host}: {err}") from err
        except Exception as err:
            raise FeederConnectionError(f"Unexpected LAN error at {self._host}: {err}") from err

        raw = getattr(info, "raw", {}) or {}
        return FeederDeviceInfo(
            model=str(getattr(info, "model", None) or raw.get("model") or MODEL_IV2001),
            firmware_version=str(getattr(info, "firmware_version", None) or raw.get("fw_ver") or "") or None,
            protocol_version=str(raw.get("miio_ver") or "") or None,
            mac_address=str(getattr(info, "mac_address", None) or raw.get("mac") or "") or None,
            uptime_seconds=int(raw["life"]) if isinstance(raw.get("life"), int) else None,
        )
    def poll_all_properties_sync(
        self, properties: list[tuple[int, int]] | None = None
    ) -> FeederPollResult:
        """Read MIoT properties in safe UDP batches without issuing any write/action commands."""
        target_props = properties or ALL_PROBE_PROPERTIES
        start_ts = time.perf_counter()

        dev_info = self.probe_info_sync()
        values: dict[tuple[int, int], Any] = {}
        unsupported: dict[str, int] = {}

        for idx in range(0, len(target_props), UDP_BATCH_SIZE):
            batch = target_props[idx : idx + UDP_BATCH_SIZE]
            payload = [
                {"did": f"{siid}.{piid}", "siid": siid, "piid": piid}
                for siid, piid in batch
            ]
            try:
                raw_resp = self._device.send("get_properties", payload)
            except DeviceException as err:
                err_msg = f"Batch {idx // UDP_BATCH_SIZE} failed: {err}"
                self._record_error(err_msg)
                raise FeederConnectionError(err_msg) from err
            except Exception as err:
                err_msg = f"Protocol error in batch {idx // UDP_BATCH_SIZE}: {err}"
                self._record_error(err_msg)
                raise FeederProtocolError(err_msg) from err

            if not isinstance(raw_resp, list):
                err_msg = f"Unexpected get_properties payload type: {type(raw_resp).__name__}"
                self._record_error(err_msg)
                raise FeederProtocolError(err_msg)

            for item in raw_resp:
                if not isinstance(item, dict):
                    continue
                siid = int(item.get("siid", 0))
                piid = int(item.get("piid", 0))
                code = int(item.get("code", -1))
                key_str = f"{siid}.{piid}"
                if code == 0:
                    values[(siid, piid)] = item.get("value")
                    self.supported_properties.add(key_str)
                    self.unsupported_properties.pop(key_str, None)
                else:
                    unsupported[key_str] = code
                    self.unsupported_properties[key_str] = code

        elapsed_ms = round((time.perf_counter() - start_ts) * 1000.0, 1)
        return FeederPollResult(
            values=values,
            unsupported=unsupported,
            response_time_ms=elapsed_ms,
            device_info=dev_info,
        )

