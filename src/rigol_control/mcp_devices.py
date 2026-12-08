"""Resolve the device center's saved records without probing a VISA bus."""
from __future__ import annotations

import re
import unicodedata

from .models import DeviceKind, DeviceRecord


def normalized(text: str) -> str:
    return unicodedata.normalize("NFKC", text).strip().casefold()


class DeviceDirectory:
    def __init__(self, repository, manager):
        self.repository = repository
        self.manager = manager

    def describe(self, record: DeviceRecord) -> dict:
        info = self.manager.info(record)
        parts = [field.strip() for field in info.identity.split(",")]
        scpi = record.kind in (DeviceKind.DG4000, DeviceKind.SIGLENT_SSG, DeviceKind.GENERIC_SCPI)
        model = parts[1] if scpi and len(parts) >= 3 else None
        serial = parts[2] if scpi and len(parts) >= 3 else None
        if record.kind is DeviceKind.VAUNIX_LMS:
            vaunix = re.match(r"Vaunix (.+?) · SN (\d+) · DLL ", info.identity)
            if vaunix:
                model, serial = vaunix.groups()
        source = "identity" if serial else None
        if scpi and not serial:
            fields = record.resource.split("::")
            if (len(fields) >= 5 and re.fullmatch(r"USB\d*", fields[0], re.IGNORECASE)
                    and fields[-1].upper() in {"INSTR", "RAW"} and fields[3].strip()):
                serial, source = fields[3].strip(), "resource"
        return {
            "id": record.id, "name": record.name, "kind": record.kind.value,
            "resource": record.resource, "connected": info.connected,
            "identity": info.identity or None,
            "model": model, "serial": serial, "serial_source": source,
        }

    @staticmethod
    def _family(query):
        # Saved DG records carry the DG4000 family even before a USB connection
        # supplies a model. Never route a write on the strength of a model.
        if re.fullmatch(r"(?:rigol\s+)?dg4\d{3}(?:-virtual)?", query):
            return DeviceKind.DG4000
        if re.fullmatch(r"(?:siglent\s+)?ssg\d{4}[a-z0-9-]*", query):
            return DeviceKind.SIGLENT_SSG
        if re.fullmatch(r"(?:vaunix\s+)?(?:lms|blx)-[a-z0-9-]+", query):
            return DeviceKind.VAUNIX_LMS
        return next((kind for kind in DeviceKind if query in
                     (normalized(kind.value), normalized(kind.label))), None)

    def search(self, query: str = "", *, records=None) -> list[dict]:
        key = normalized(query)
        family = self._family(key)
        result = []
        for record in self.repository.list() if records is None else records:
            row = self.describe(record)
            fields = (record.name, record.id, record.resource, record.kind.label,
                      record.kind.value, row["identity"] or "")
            model = normalized(row["model"] or "")
            if (not key or any(key in normalized(value) for value in fields)
                    or (family is record.kind and (not model or key.split()[-1] == model))):
                result.append(row)
        return result

    def resolve(self, reference: str, records) -> DeviceRecord:
        key = normalized(reference)
        prefix, sep, rest = key.partition(":")
        if sep and prefix in {"id", "name", "resource"}:
            matches = [r for r in records if normalized(getattr(r, prefix)) == rest.strip()]
        elif self._family(key) is not None:
            matches = []
        else:
            matches = [r for r in records if key in
                       (normalized(r.id), normalized(r.name), normalized(r.resource))]
        if len(matches) == 1:
            return matches[0]
        candidates = ([self.describe(r) for r in matches] if matches else
                      self.search(rest if sep and prefix in {"id", "name", "resource"} else key,
                                  records=records))
        details = "\n".join(f"{r['name']} | id:{r['id']} | {r['resource']}"
                            for r in candidates)
        raise ValueError(f"设备选择“{reference}”需要唯一的自定义名称或设备 ID。"
                         f"请从 list_devices 核对后使用 id:<ID>。\n{details or '无匹配设备'}")
