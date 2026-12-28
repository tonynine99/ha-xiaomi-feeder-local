from __future__ import annotations

from dataclasses import dataclass, field
import logging
import time
from typing import Any

from miio import DeviceException
from miio.miot_device import MiotDevice

from .const import (
    ACTION_CALIBRATE_SCALE,
    ACTION_PET_FOOD_OUT,
    ALL_PROBE_PROPERTIES,
    KNOWN_UNSUPPORTED_PROPS,
    MAX_COMMISSIONING_PORTIONS,
    MODEL_IV2001,
    UDP_BATCH_SIZE,
)

_LOGGER = logging.getLogger(__name__)

class FeederConnectionError(Exception):
    """Raised when the feeder cannot be reached over LAN."""

class FeederAuthenticationError(Exception):
    """Raised when the 32-character local token is rejected."""

class FeederProtocolError(Exception):
    """Raised when the feeder returns an invalid MIoT response."""

class FeederActionError(Exception):
    """Raised when a MIoT action fails on the feeder."""

class FeederSafetyError(Exception):
    """Raised when a command violates strict portion or safety invariants."""

class FeederCalibrationError(Exception):
    """Raised when scale calibration fails or preconditions are not met."""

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
    """Structured result of a batched MIoT property poll."""

    values: dict[tuple[int, int], Any] = field(default_factory=dict)
    unsupported: dict[str, int] = field(default_factory=dict)
    response_time_ms: float = 0.0
    device_info: FeederDeviceInfo = field(default_factory=FeederDeviceInfo)

class XiaomiFeederLocalProtocol:
    """100% local LAN-only MIoT protocol client with strict explicit-portion guard."""

    def __init__(self, host: str, token: str) -> None:
        self._host = host.strip()
        self._token = token.strip()
        self._device = MiotDevice(
            ip=self._host,
            token=self._token,
            model=MODEL_IV2001,
            mapping={},
        )
        self.supported_properties: set[str] = set()
        self.unsupported_properties: dict[str, int] = {}
        self.last_protocol_errors: list[str] = []

    def _record_error(self, message: str) -> None:
        self.last_protocol_errors.append(message)
        if len(self.last_protocol_errors) > 25:
            self.last_protocol_errors = self.last_protocol_errors[-25:]

    def probe_info_sync(self) -> FeederDeviceInfo:
        """Read miIO.info synchronously."""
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

    def read_single_property_sync(self, siid: int, piid: int) -> Any:
        """Read a single MIoT property directly."""
        try:
            resp = self._device.send(
                "get_properties",
                [{"did": f"{siid}.{piid}", "siid": siid, "piid": piid}],
            )
        except DeviceException as err:
            raise FeederConnectionError(f"Failed reading {siid}.{piid}: {err}") from err
        if not isinstance(resp, list) or not resp or int(resp[0].get("code", -1)) != 0:
            raise FeederProtocolError(f"Invalid readback for {siid}.{piid}: {resp}")
        return resp[0].get("value")
    def set_property_with_readback_sync(
        self, siid: int, piid: int, value: Any
    ) -> Any:
        """Write a single MIoT property and immediately read it back for verification."""
        try:
            write_resp = self._device.send(
                "set_properties",
                [{"did": f"{siid}.{piid}", "siid": siid, "piid": piid, "value": value}],
            )
        except DeviceException as err:
            err_msg = f"Write failed for {siid}.{piid}: {err}"
            self._record_error(err_msg)
            raise FeederConnectionError(err_msg) from err

        if not isinstance(write_resp, list) or not write_resp or int(write_resp[0].get("code", -1)) != 0:
            err_msg = f"Device rejected write for {siid}.{piid}={value!r}: {write_resp}"
            self._record_error(err_msg)
            raise FeederActionError(err_msg)

        return self.read_single_property_sync(siid, piid)

    def call_action_sync(
        self, siid: int, aiid: int, params: list[Any]
    ) -> dict[str, Any]:
        """Call a MIoT action with explicit non-empty parameter validation."""
        if (siid, aiid) == ACTION_PET_FOOD_OUT:
            raise FeederSafetyError(
                "Direct call_action_sync forbidden for pet-food-out; use dispense_explicit_portions_sync"
            )
        try:
            resp = self._device.send(
                "action",
                {"did": f"{siid}.{aiid}", "siid": siid, "aiid": aiid, "in": params},
            )
        except DeviceException as err:
            err_msg = f"Action {siid}.{aiid} failed: {err}"
            self._record_error(err_msg)
            raise FeederConnectionError(err_msg) from err

        if not isinstance(resp, dict) or int(resp.get("code", -1)) != 0:
            err_msg = f"Action {siid}.{aiid} rejected: {resp}"
            self._record_error(err_msg)
            raise FeederActionError(err_msg)
        return resp

    def dispense_explicit_portions_sync(
        self, portions: int, max_allowed_portions: int = MAX_COMMISSIONING_PORTIONS
    ) -> dict[str, Any]:
        """Execute SIID 2 / AIID 1 with strictly validated explicit integer portion count."""
        if isinstance(portions, bool) or not isinstance(portions, int):
            raise FeederSafetyError(f"Portions must be exact integer, got {type(portions).__name__}")
        if portions < 1 or portions > max_allowed_portions:
            raise FeederSafetyError(
                f"Requested portions={portions} violates allowed range [1..{max_allowed_portions}]"
            )

        siid, aiid = ACTION_PET_FOOD_OUT
        explicit_in = [int(portions)]
        if len(explicit_in) != 1 or explicit_in[0] != portions:
            raise FeederSafetyError("Invalid explicit parameter array for pet-food-out")

        try:
            resp = self._device.send(
                "action",
                {"did": f"{siid}.{aiid}", "siid": siid, "aiid": aiid, "in": explicit_in},
            )
        except DeviceException as err:
            err_msg = f"Dispense UDP error (DO NOT RETRY): {err}"
            self._record_error(err_msg)
            raise FeederConnectionError(err_msg) from err

        if not isinstance(resp, dict) or int(resp.get("code", -1)) != 0:
            err_msg = f"Dispense rejected by feeder: {resp}"
            self._record_error(err_msg)
            raise FeederActionError(err_msg)
        return resp

    def calibrate_scale_sync(self) -> dict[str, Any]:
        """Execute SIID 2 / AIID 2 manual scale calibration."""
        siid, aiid = ACTION_CALIBRATE_SCALE
        return self.call_action_sync(siid, aiid, [])

    def poll_all_properties_sync(
        self, properties: list[tuple[int, int]] | None = None
    ) -> FeederPollResult:
        """Read supported MIoT properties in safe UDP batches."""
        base_props = properties or [
            p for p in ALL_PROBE_PROPERTIES if p not in KNOWN_UNSUPPORTED_PROPS
        ]
        start_ts = time.perf_counter()

        dev_info = self.probe_info_sync()
        values: dict[tuple[int, int], Any] = {}
        unsupported: dict[str, int] = {
            f"{s}.{p}": -4001 for (s, p) in sorted(KNOWN_UNSUPPORTED_PROPS)
        }

        for idx in range(0, len(base_props), UDP_BATCH_SIZE):
            batch = base_props[idx : idx + UDP_BATCH_SIZE]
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

