"""Identify an uploaded audio file from its bytes (never its filename or the
client's Content-Type header) and read its duration from container metadata.

Pure Python, no ffmpeg: the backend image is python:3.11-slim and the files
we accept are tiny (<= 1 MiB), so walking the container structure in memory
is cheap. Anything we can't positively identify AND measure is rejected —
an upload whose duration we can't verify can't be held to the 15 s limit.

Supported containers and how duration is found:
  wav   RIFF fmt byte-rate + data chunk size (exact)
  ogg   last page's granule position / codec sample rate (Opus or Vorbis)
  m4a   moov/mvhd duration / timescale (ISO BMFF; rejects video tracks)
  mp3   sum of MPEG audio frame durations (Layer III), ID3v2 skipped
  webm  Segment/Info/Duration if present, otherwise the latest block
        timestamp in the clusters (browser MediaRecorder output never
        writes Duration and uses unknown-size Segment/Cluster elements)
"""
from __future__ import annotations

import struct
from dataclasses import dataclass

MIME_BY_FORMAT = {
    "wav": "audio/wav",
    "ogg": "audio/ogg",
    "m4a": "audio/mp4",
    "mp3": "audio/mpeg",
    "webm": "audio/webm",
}


class AudioProbeError(ValueError):
    """The bytes aren't a supported, audio-only file whose duration we can read."""


class UnsupportedAudio(AudioProbeError):
    """Not one of the accepted audio containers at all (or it carries video)."""


@dataclass(frozen=True)
class AudioInfo:
    format: str  # key of MIME_BY_FORMAT; also the stored file extension
    mime: str
    duration_s: float


def probe(data: bytes) -> AudioInfo:
    fmt = sniff(data)
    if fmt is None:
        raise UnsupportedAudio("not a supported audio file (webm/ogg/m4a/mp3/wav)")
    duration = {
        "wav": _wav_duration,
        "ogg": _ogg_duration,
        "m4a": _mp4_duration,
        "mp3": _mp3_duration,
        "webm": _webm_duration,
    }[fmt](data)
    if duration is None or duration < 0:
        raise AudioProbeError(f"could not read the duration of this {fmt} file")
    if duration == 0:
        raise AudioProbeError("recording is empty")
    return AudioInfo(format=fmt, mime=MIME_BY_FORMAT[fmt], duration_s=duration)


def sniff(data: bytes) -> str | None:
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WAVE":
        return "wav"
    if data[:4] == b"OggS":
        return "ogg"
    if len(data) >= 8 and data[4:8] == b"ftyp":
        return "m4a"
    if data[:4] == b"\x1a\x45\xdf\xa3":
        return "webm" if _ebml_doctype(data) == "webm" else None
    if data[:3] == b"ID3" or _mp3_frame_at(data, 0) is not None:
        return "mp3"
    return None


# --- WAV -------------------------------------------------------------------


def _wav_duration(data: bytes) -> float | None:
    pos = 12
    byte_rate = None
    while pos + 8 <= len(data):
        cid = data[pos:pos + 4]
        size = struct.unpack_from("<I", data, pos + 4)[0]
        body = pos + 8
        if cid == b"fmt " and size >= 16 and body + 16 <= len(data):
            byte_rate = struct.unpack_from("<I", data, body + 8)[0]
        elif cid == b"data":
            if not byte_rate:
                return None
            # Streaming writers may leave the size as 0/0xFFFFFFFF; never
            # trust a size bigger than the bytes we actually have.
            available = len(data) - body
            data_size = available if size in (0, 0xFFFFFFFF) else min(size, available)
            return data_size / byte_rate
        pos = body + size + (size & 1)
    return None


# --- Ogg (Opus / Vorbis) ---------------------------------------------------


def _ogg_duration(data: bytes) -> float | None:
    # First page carries the codec identification header.
    if len(data) < 27 or data[4] != 0:
        return None
    nsegs = data[26]
    payload = 27 + nsegs
    head = data[payload:payload + 32]
    if head.startswith(b"OpusHead") and len(head) >= 12:
        rate = 48000  # Opus granule positions are always at 48 kHz
        pre_skip = struct.unpack_from("<H", head, 10)[0]
    elif head.startswith(b"\x01vorbis") and len(head) >= 16:
        rate = struct.unpack_from("<I", head, 12)[0]
        pre_skip = 0
    else:
        return None
    if not rate:
        return None

    # Last page with a real granule position (-1 means "no packet ends here").
    end = len(data)
    while True:
        idx = data.rfind(b"OggS", 0, end)
        if idx < 0 or idx + 14 > len(data):
            return None
        granule = struct.unpack_from("<q", data, idx + 6)[0]
        if data[idx + 4] == 0 and granule >= 0:
            return max(granule - pre_skip, 0) / rate
        end = idx


# --- MP4 / M4A -------------------------------------------------------------


def _mp4_boxes(data: bytes, start: int, end: int):
    pos = start
    while pos + 8 <= end:
        size, btype = struct.unpack_from(">I4s", data, pos)
        header = 8
        if size == 1:
            if pos + 16 > end:
                return
            size = struct.unpack_from(">Q", data, pos + 8)[0]
            header = 16
        elif size == 0:
            size = end - pos
        if size < header:
            return
        yield btype, pos + header, min(pos + size, end)
        pos += size


def _mp4_duration(data: bytes) -> float | None:
    moov = next(((s, e) for t, s, e in _mp4_boxes(data, 0, len(data)) if t == b"moov"), None)
    if moov is None:
        return None
    duration = None
    has_audio = False
    for btype, s, e in _mp4_boxes(data, *moov):
        if btype == b"mvhd" and e - s >= 20:
            version = data[s]
            if version == 1 and e - s >= 32:
                timescale, dur = struct.unpack_from(">IQ", data, s + 20)
            else:
                timescale, dur = struct.unpack_from(">II", data, s + 12)
            # Fragmented MP4 (e.g. newer Chrome MediaRecorder "audio/mp4")
            # writes 0 here and spreads timing across moof boxes; treat it
            # as unknown rather than as a 0 s clip that dodges the limit.
            if timescale and dur:
                duration = dur / timescale
        elif btype == b"trak":
            handler = _mp4_trak_handler(data, s, e)
            if handler == b"vide":
                raise UnsupportedAudio("file contains video; upload audio only")
            if handler == b"soun":
                has_audio = True
    return duration if has_audio else None


def _mp4_trak_handler(data: bytes, start: int, end: int) -> bytes | None:
    for btype, s, e in _mp4_boxes(data, start, end):
        if btype == b"mdia":
            for t2, s2, e2 in _mp4_boxes(data, s, e):
                if t2 == b"hdlr" and e2 - s2 >= 12:
                    return data[s2 + 8:s2 + 12]
    return None


# --- MP3 -------------------------------------------------------------------

_MP3_BITRATES_V1_L3 = [0, 32, 40, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320, 0]
_MP3_BITRATES_V2_L3 = [0, 8, 16, 24, 32, 40, 48, 56, 64, 80, 96, 112, 128, 144, 160, 0]
_MP3_SAMPLE_RATES = {3: [44100, 48000, 32000], 2: [22050, 24000, 16000], 0: [11025, 12000, 8000]}


def _mp3_frame_at(data: bytes, pos: int) -> tuple[int, float] | None:
    """(frame_length_bytes, frame_duration_s) for a Layer III frame header at pos."""
    if pos + 4 > len(data):
        return None
    b1, b2, b3 = data[pos + 1], data[pos + 2], data[pos + 3]
    if data[pos] != 0xFF or (b1 & 0xE0) != 0xE0:
        return None
    version = (b1 >> 3) & 0x3  # 3 = MPEG1, 2 = MPEG2, 0 = MPEG2.5
    layer = (b1 >> 1) & 0x3  # 1 = Layer III
    if version == 1 or layer != 1:
        return None
    br_idx = (b2 >> 4) & 0xF
    sr_idx = (b2 >> 2) & 0x3
    if sr_idx == 3:
        return None
    bitrate = (_MP3_BITRATES_V1_L3 if version == 3 else _MP3_BITRATES_V2_L3)[br_idx] * 1000
    if not bitrate:
        return None
    sample_rate = _MP3_SAMPLE_RATES[version][sr_idx]
    padding = (b2 >> 1) & 0x1
    samples = 1152 if version == 3 else 576
    length = (samples // 8) * bitrate // sample_rate + padding
    return length, samples / sample_rate


def _mp3_duration(data: bytes) -> float | None:
    pos = 0
    if data[:3] == b"ID3" and len(data) >= 10:
        size = (data[6] << 21) | (data[7] << 14) | (data[8] << 7) | data[9]
        pos = 10 + size + (10 if data[5] & 0x10 else 0)
    total = 0.0
    frames = 0
    while pos < len(data):
        frame = _mp3_frame_at(data, pos)
        if frame is None:
            break  # trailing ID3v1 tag / junk ends the stream
        length, seconds = frame
        total += seconds
        frames += 1
        pos += length
    return total if frames else None


# --- WebM (EBML / Matroska) ------------------------------------------------

_ID_SEGMENT = 0x18538067
_ID_INFO = 0x1549A966
_ID_TIMECODE_SCALE = 0x2AD7B1
_ID_DURATION = 0x4489
_ID_TRACKS = 0x1654AE6B
_ID_TRACK_ENTRY = 0xAE
_ID_TRACK_TYPE = 0x83
_ID_CLUSTER = 0x1F43B675
_ID_CLUSTER_TIMECODE = 0xE7
_ID_SIMPLE_BLOCK = 0xA3
_ID_BLOCK_GROUP = 0xA0
_ID_BLOCK = 0xA1
_ID_DOCTYPE = 0x4282
# Children a Cluster may contain; any other ID ends an unknown-size Cluster.
_CLUSTER_CHILDREN = {_ID_CLUSTER_TIMECODE, _ID_SIMPLE_BLOCK, _ID_BLOCK_GROUP, 0xA7, 0xAB, 0x5854}


def _ebml_id(data: bytes, pos: int) -> tuple[int, int] | None:
    if pos >= len(data):
        return None
    first = data[pos]
    for length in range(1, 5):
        if first & (0x80 >> (length - 1)):
            if pos + length > len(data):
                return None
            return int.from_bytes(data[pos:pos + length], "big"), length
    return None


def _ebml_size(data: bytes, pos: int) -> tuple[int | None, int] | None:
    """(size or None if 'unknown', bytes consumed)."""
    if pos >= len(data):
        return None
    first = data[pos]
    for length in range(1, 9):
        if first & (0x80 >> (length - 1)):
            if pos + length > len(data):
                return None
            value = first & ((0x80 >> (length - 1)) - 1)
            for b in data[pos + 1:pos + length]:
                value = (value << 8) | b
            if value == (1 << (7 * length)) - 1:
                return None, length
            return value, length
    return None


def _ebml_elements(data: bytes, start: int, end: int):
    """Yields (id, data_start, data_end, unknown_size). data_end is clamped."""
    pos = start
    while pos < end:
        eid = _ebml_id(data, pos)
        if eid is None:
            return
        size = _ebml_size(data, pos + eid[1])
        if size is None:
            return
        body = pos + eid[1] + size[1]
        unknown = size[0] is None
        stop = end if unknown else min(body + size[0], end)
        yield eid[0], body, stop, unknown
        pos = stop


def _ebml_uint(data: bytes, s: int, e: int) -> int:
    return int.from_bytes(data[s:e], "big") if e > s else 0


def _ebml_doctype(data: bytes) -> str | None:
    for eid, s, e, _ in _ebml_elements(data, 0, len(data)):
        if eid == 0x1A45DFA3:
            for cid, cs, ce, _ in _ebml_elements(data, s, e):
                if cid == _ID_DOCTYPE:
                    return data[cs:ce].decode("ascii", "replace")
            return None
    return None


def _webm_duration(data: bytes) -> float | None:
    segment = next(((s, e) for i, s, e, _ in _ebml_elements(data, 0, len(data)) if i == _ID_SEGMENT), None)
    if segment is None:
        return None
    timecode_scale = 1_000_000  # ns per tick, Matroska default
    declared = None
    has_audio = False
    max_tick = None

    pos, end = segment
    while pos < end:
        eid = _ebml_id(data, pos)
        size = _ebml_size(data, pos + eid[1]) if eid else None
        if eid is None or size is None:
            break
        body = pos + eid[1] + size[1]
        unknown = size[0] is None
        stop = end if unknown else min(body + size[0], end)

        if eid[0] == _ID_INFO:
            for cid, cs, ce, _ in _ebml_elements(data, body, stop):
                if cid == _ID_TIMECODE_SCALE:
                    timecode_scale = _ebml_uint(data, cs, ce) or timecode_scale
                elif cid == _ID_DURATION and ce - cs in (4, 8):
                    declared = struct.unpack(">f" if ce - cs == 4 else ">d", data[cs:ce])[0]
        elif eid[0] == _ID_TRACKS:
            for cid, cs, ce, _ in _ebml_elements(data, body, stop):
                if cid != _ID_TRACK_ENTRY:
                    continue
                for tid, ts, te, _ in _ebml_elements(data, cs, ce):
                    if tid == _ID_TRACK_TYPE:
                        track_type = _ebml_uint(data, ts, te)
                        if track_type == 1:
                            raise UnsupportedAudio("file contains video; upload audio only")
                        if track_type == 2:
                            has_audio = True
        elif eid[0] == _ID_CLUSTER:
            stop, cluster_max = _webm_cluster(data, body, stop, unknown)
            if cluster_max is not None and (max_tick is None or cluster_max > max_tick):
                max_tick = cluster_max
        pos = stop

    if not has_audio:
        return None
    if declared is not None and declared > 0:
        return declared * timecode_scale / 1e9
    if max_tick is not None:
        return max_tick * timecode_scale / 1e9
    return None


def _webm_cluster(data: bytes, start: int, end: int, unknown: bool) -> tuple[int, int | None]:
    """Walks one Cluster. Returns (position after it, max absolute block tick)."""
    cluster_tc = 0
    rel_ticks: list[int] = []
    pos = start
    while pos < end:
        eid = _ebml_id(data, pos)
        size = _ebml_size(data, pos + eid[1]) if eid else None
        if eid is None or size is None:
            return end, _max_tick(cluster_tc, rel_ticks)
        if unknown and eid[0] not in _CLUSTER_CHILDREN:
            return pos, _max_tick(cluster_tc, rel_ticks)  # next top-level element
        body = pos + eid[1] + size[1]
        stop = end if size[0] is None else min(body + size[0], end)
        if eid[0] == _ID_CLUSTER_TIMECODE:
            cluster_tc = _ebml_uint(data, body, stop)
        elif eid[0] == _ID_SIMPLE_BLOCK:
            tick = _block_rel_tick(data, body, stop)
            if tick is not None:
                rel_ticks.append(tick)
        elif eid[0] == _ID_BLOCK_GROUP:
            for cid, cs, ce, _ in _ebml_elements(data, body, stop):
                if cid == _ID_BLOCK:
                    tick = _block_rel_tick(data, cs, ce)
                    if tick is not None:
                        rel_ticks.append(tick)
        pos = stop
    return end, _max_tick(cluster_tc, rel_ticks)


def _max_tick(cluster_tc: int, rel_ticks: list[int]) -> int | None:
    return cluster_tc + max(rel_ticks) if rel_ticks else None


def _block_rel_tick(data: bytes, start: int, end: int) -> int | None:
    track = _ebml_size(data, start)  # track number is a size-style vint
    if track is None or start + track[1] + 2 > end:
        return None
    return struct.unpack_from(">h", data, start + track[1])[0]
