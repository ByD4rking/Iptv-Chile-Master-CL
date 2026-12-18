"""Validación estructural estricta de listas M3U remotas antes de auditarlas."""
from __future__ import annotations

import re
from urllib.parse import urlsplit

ALLOWED_STREAM_SCHEMES = {
    "http", "https", "rtsp", "rtmp", "rtp", "udp", "mms", "mmsh", "mmst",
    "ftp", "acestream", "sop", "pvr", "plugin",
}


def normalize_m3u_bytes(data: bytes) -> bytes:
    """Normaliza BOM y saltos; repara solo EXTINF con límite inequívoco."""
    if not data:
        return data
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ValueError("la fuente no contiene UTF-8 válido") from exc
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    repaired = []
    for raw in text.split("\n"):
        line = raw.strip()
        if line.upper().startswith("#EXTINF:") and "," not in line:
            match = re.match(r"^(#EXTINF:.*?\"[^\"]*\")\s*(\S.*)$", line)
            if match and match.group(2).strip():
                line = f"{match.group(1)},{match.group(2).strip()}"
        repaired.append(line)
    while repaired and not repaired[0]:
        repaired.pop(0)
    while repaired and not repaired[-1]:
        repaired.pop()
    if not repaired:
        return b""
    return ("\n".join(repaired) + "\n").encode("utf-8")


def _safe_source_label(source: str) -> str:
    """Evita incluir credenciales o query strings en mensajes de error."""
    try:
        parsed = urlsplit(str(source))
        if parsed.scheme and parsed.netloc:
            return f"{parsed.scheme}://{parsed.hostname or 'host remoto'}"
    except ValueError:
        pass
    return str(source).rsplit("/", 1)[-1][:80] or "fuente"


def validate_m3u_bytes(data: bytes, source: str = "fuente") -> int:
    """Valida cabecera y pares EXTINF/URI; devuelve el número de canales válidos."""
    source_label = _safe_source_label(source)
    if not data or not data.strip():
        raise ValueError(f"{source_label}: respuesta vacía")
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ValueError(f"{source_label}: la fuente no contiene UTF-8 válido") from exc
    lowered = text[:4096].casefold()
    if "<!doctype html" in lowered or "<html" in lowered or "<body" in lowered:
        raise ValueError(f"{source_label}: el servidor devolvió HTML, no una playlist M3U")
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    header = lines[0].upper() if lines else ""
    if not (header == "#EXTM3U" or header.startswith("#EXTM3U ")):
        raise ValueError(f"{source_label}: falta cabecera #EXTM3U al inicio")

    entries = 0
    pending_extinf = False
    for line in lines[1:]:
        if line.upper().startswith("#EXTINF") and not line.upper().startswith("#EXTINF:"):
            raise ValueError(f"{source_label}: etiqueta #EXTINF mal formada")
        if line.upper().startswith("#EXTINF:"):
            if pending_extinf:
                raise ValueError(f"{source_label}: entrada #EXTINF sin URI antes de la siguiente entrada")
            if "," not in line or not line.rsplit(",", 1)[-1].strip():
                raise ValueError(f"{source_label}: línea #EXTINF mal formada o sin nombre")
            duration_field = line.split(",", 1)[0][len("#EXTINF:"):].strip()
            duration = duration_field.split(maxsplit=1)[0] if duration_field else ""
            if not re.fullmatch(r"-?\d+(?:\.\d+)?", duration):
                raise ValueError(f"{source_label}: duración #EXTINF inválida")
            pending_extinf = True
            continue
        if line.startswith("#"):
            continue
        if not pending_extinf:
            raise ValueError(f"{source_label}: contenido suelto no asociado a #EXTINF: {line[:120]}")
        uri = re.match(r"^([a-z][a-z0-9+.-]*)://([^\s]+)$", line, re.I)
        try:
            valid_authority = bool(urlsplit(line).hostname)
        except ValueError:
            valid_authority = False
        if not uri or uri.group(1).casefold() not in ALLOWED_STREAM_SCHEMES or not valid_authority:
            raise ValueError(f"{source_label}: URI de canal inválida")
        entries += 1
        pending_extinf = False
    if pending_extinf:
        raise ValueError(f"{source_label}: última entrada #EXTINF no tiene URI")
    if entries == 0:
        raise ValueError(f"{source_label}: no contiene pares #EXTINF/URI válidos")
    return entries
, line)
            if match and match.group(2).strip():
                line = f"{match.group(1)},{match.group(2).strip()}"
        repaired.append(line)
    while repaired and not repaired[0]:
        repaired.pop(0)
    while repaired and not repaired[-1]:
        repaired.pop()
    if not repaired:
        return b""
    return ("\n".join(repaired) + "\n").encode("utf-8")


def _safe_source_label(source: str) -> str:
    """Evita incluir credenciales o query strings en mensajes de error."""
    try:
        parsed = urlsplit(str(source))
        if parsed.scheme and parsed.netloc:
            return f"{parsed.scheme}://{parsed.hostname or 'host remoto'}"
    except ValueError:
        pass
    return str(source).rsplit("/", 1)[-1][:80] or "fuente"


def validate_m3u_bytes(data: bytes, source: str = "fuente") -> int:
    """Valida cabecera y pares EXTINF/URI; devuelve el número de canales válidos."""
    source_label = _safe_source_label(source)
    if not data or not data.strip():
        raise ValueError(f"{source_label}: respuesta vacía")
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ValueError(f"{source_label}: la fuente no contiene UTF-8 válido") from exc
    lowered = text[:4096].casefold()
    if "<!doctype html" in lowered or "<html" in lowered or "<body" in lowered:
        raise ValueError(f"{source_label}: el servidor devolvió HTML, no una playlist M3U")
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    header = lines[0].upper() if lines else ""
    if not (header == "#EXTM3U" or header.startswith("#EXTM3U ")):
        raise ValueError(f"{source_label}: falta cabecera #EXTM3U al inicio")

    entries = 0
    pending_extinf = False
    for line in lines[1:]:
        if line.upper().startswith("#EXTINF") and not line.upper().startswith("#EXTINF:"):
            raise ValueError(f"{source_label}: etiqueta #EXTINF mal formada")
        if line.upper().startswith("#EXTINF:"):
            if pending_extinf:
                raise ValueError(f"{source_label}: entrada #EXTINF sin URI antes de la siguiente entrada")
            if "," not in line or not line.rsplit(",", 1)[-1].strip():
                raise ValueError(f"{source_label}: línea #EXTINF mal formada o sin nombre")
            duration_field = line.split(",", 1)[0][len("#EXTINF:"):].strip()
            duration = duration_field.split(maxsplit=1)[0] if duration_field else ""
            if not re.fullmatch(r"-?\d+(?:\.\d+)?", duration):
                raise ValueError(f"{source_label}: duración #EXTINF inválida")
            pending_extinf = True
            continue
        if line.startswith("#"):
            continue
        if not pending_extinf:
            raise ValueError(f"{source_label}: contenido suelto no asociado a #EXTINF: {line[:120]}")
        uri = re.match(r"^([a-z][a-z0-9+.-]*)://([^\s]+)$", line, re.I)
        try:
            valid_authority = bool(urlsplit(line).hostname)
        except ValueError:
            valid_authority = False
        if not uri or uri.group(1).casefold() not in ALLOWED_STREAM_SCHEMES or not valid_authority:
            raise ValueError(f"{source_label}: URI de canal inválida")
        entries += 1
        pending_extinf = False
    if pending_extinf:
        raise ValueError(f"{source_label}: última entrada #EXTINF no tiene URI")
    if entries == 0:
        raise ValueError(f"{source_label}: no contiene pares #EXTINF/URI válidos")
    return entries
