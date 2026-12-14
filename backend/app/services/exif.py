from dataclasses import dataclass
from datetime import datetime, timezone
import io
from typing import Any

from PIL import ExifTags, Image, ImageOps


@dataclass(frozen=True, slots=True)
class ImageExifResult:
    latitude: float | None
    longitude: float | None
    captured_at: datetime | None
    perceptual_hash: str | None
    exif_metadata: dict[str, Any]


def _rational_to_float(val: Any) -> float:
    if isinstance(val, (int, float)):
        return float(val)
    if isinstance(val, tuple) and len(val) == 2 and val[1]:
        return float(val[0]) / float(val[1])
    # Pillow IFDRational supports float() directly
    return float(val)


def _dms_to_decimal(dms: Any, ref: str | None) -> float | None:
    try:
        degrees = _rational_to_float(dms[0])
        minutes = _rational_to_float(dms[1])
        seconds = _rational_to_float(dms[2])
        decimal = degrees + (minutes / 60.0) + (seconds / 3600.0)
        if ref and ref.upper() in ("S", "W"):
            decimal = -decimal
        return round(decimal, 6)
    except Exception:
        return None


def _compute_dhash(img: Image.Image) -> str:
    """Compute a 64-bit difference hash (16 hex chars) for duplicate-media detection."""
    gray = ImageOps.exif_transpose(img).convert("L").resize(
        (9, 8), Image.Resampling.LANCZOS
    )
    get_pixels = getattr(gray, "get_flattened_data", gray.getdata)
    pixels = list(get_pixels())
    bits = 0
    for row in range(8):
        row_start = row * 9
        for col in range(8):
            if pixels[row_start + col] > pixels[row_start + col + 1]:
                bits = (bits << 1) | 1
            else:
                bits = bits << 1
    return f"{bits:016x}"


def extract_image_metadata(data: bytes) -> ImageExifResult:
    """Inspect image bytes using Pillow to extract EXIF GPS, timestamp, and perceptual dHash."""
    try:
        with Image.open(io.BytesIO(data)) as img:
            phash = _compute_dhash(img)
            exif = img.getexif()
            metadata: dict[str, Any] = {
                "format": img.format,
                "width": img.width,
                "height": img.height,
            }

            lat: float | None = None
            lon: float | None = None
            captured_at: datetime | None = None

            if exif:
                for tag_id, value in exif.items():
                    tag_name = ExifTags.TAGS.get(tag_id, str(tag_id))
                    if tag_name in ("Make", "Model", "Software", "DateTime", "DateTimeOriginal"):
                        metadata[tag_name] = str(value)

                # Extract DateTimeOriginal from main EXIF or ExifIFD
                dt_str = metadata.get("DateTimeOriginal") or metadata.get("DateTime")
                try:
                    exif_ifd = exif.get_ifd(ExifTags.IFD.Exif)
                    if exif_ifd:
                        for sub_id, sub_val in exif_ifd.items():
                            sub_name = ExifTags.TAGS.get(sub_id, str(sub_id))
                            if sub_name == "DateTimeOriginal":
                                dt_str = str(sub_val)
                                metadata["DateTimeOriginal"] = dt_str
                except Exception:
                    pass

                if dt_str:
                    for fmt in ("%Y:%m:%d %H:%M:%S", "%Y-%m-%d %H:%M:%S"):
                        try:
                            captured_at = datetime.strptime(dt_str.strip(), fmt).replace(
                                tzinfo=timezone.utc
                            )
                            break
                        except ValueError:
                            continue

                # Extract GPSInfo IFD
                try:
                    gps_ifd = exif.get_ifd(ExifTags.IFD.GPSInfo)
                    if gps_ifd:
                        gps_named = {
                            ExifTags.GPSTAGS.get(k, str(k)): v
                            for k, v in gps_ifd.items()
                        }
                        if "GPSLatitude" in gps_named and "GPSLongitude" in gps_named:
                            lat_ref = str(gps_named.get("GPSLatitudeRef", "N"))
                            lon_ref = str(gps_named.get("GPSLongitudeRef", "E"))
                            lat = _dms_to_decimal(gps_named["GPSLatitude"], lat_ref)
                            lon = _dms_to_decimal(gps_named["GPSLongitude"], lon_ref)
                            metadata["gps_extracted"] = lat is not None and lon is not None
                except Exception:
                    pass

            return ImageExifResult(
                latitude=lat,
                longitude=lon,
                captured_at=captured_at,
                perceptual_hash=phash,
                exif_metadata=metadata,
            )
    except Exception as exc:
        raise ValueError(f"Uploaded file is not a valid image: {exc}") from exc
