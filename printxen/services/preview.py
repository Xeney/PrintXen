"""Image preparation and thermal preview rendering."""
from __future__ import annotations

import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageEnhance, ImageOps
from timiniprint.devices import PrinterDevice
from timiniprint.printing.document_renderer import DocumentRenderer, RenderDocument, RenderedPage
from timiniprint.printing.paper import resolve_paper
from timiniprint.printing.settings import ImageMode, PrintSettings
from timiniprint.protocol.runtime import RuntimePrintCapabilities
from timiniprint.raster import PixelFormat, RasterBuffer

from ..config import AppConfig

IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp"}
PDF_EXTENSIONS = {".pdf"}
TEXT_EXTENSIONS = {".txt"}
SUPPORTED_EXTENSIONS = IMAGE_EXTENSIONS | PDF_EXTENSIONS | TEXT_EXTENSIONS
SUPPORTED_FILTER = "*.png *.jpg *.jpeg *.webp *.bmp *.gif *.pdf *.txt"


def _pypdfium2_available() -> bool:
    try:
        import pypdfium2  # noqa: F401
    except Exception:
        return False
    return True


def pdf_support_available() -> bool:
    """True when PDF rendering is available on this platform.

    Desktop builds use ``pypdfium2`` (bundled with ``timini-print``).  Android
    builds ship without it and render pages through the native ``pdfx`` bridge
    of the ``printxen-ble`` Flet extension instead.
    """
    if _pypdfium2_available():
        return True
    try:
        from .mobile_ble import mobile_pdf_available
    except Exception:
        return False
    return mobile_pdf_available()


def get_pdf_renderer():
    """Return the platform PDF renderer for ``timiniprint`` (or ``None``).

    Windows/macOS/Linux keep the fast ``pypdfium2`` renderer; Android falls
    back to the mobile bridge renderer when ``pypdfium2`` cannot be imported.
    """
    if _pypdfium2_available():
        from timiniprint.rendering.converters.pdf import Pypdfium2PdfRenderer

        return Pypdfium2PdfRenderer()
    try:
        from .mobile_ble import mobile_pdf_renderer
    except Exception:
        return None
    return mobile_pdf_renderer()


def file_kind(path: str | Path) -> str | None:
    suffix = Path(path).suffix.lower()
    if suffix in IMAGE_EXTENSIONS:
        return "image"
    if suffix in PDF_EXTENSIONS:
        return "pdf"
    if suffix in TEXT_EXTENSIONS:
        return "text"
    return None


@dataclass(frozen=True)
class ImageAdjustments:
    brightness: int = 0
    contrast: int = 0
    sharpness: int = 0
    gamma: int = 0
    black_point: int = 0
    white_point: int = 0
    invert: bool = False
    autocontrast: bool = False

    @classmethod
    def from_config(cls, config: AppConfig) -> ImageAdjustments:
        return cls(
            brightness=config.brightness,
            contrast=config.contrast,
            sharpness=config.sharpness,
            gamma=config.gamma,
            black_point=config.black_point,
            white_point=config.white_point,
            invert=config.invert,
            autocontrast=config.autocontrast,
        )

    @property
    def is_neutral(self) -> bool:
        return (
            self.brightness == 0
            and self.contrast == 0
            and self.sharpness == 0
            and self.gamma == 0
            and self.black_point == 0
            and self.white_point == 0
            and not self.invert
            and not self.autocontrast
        )


def print_settings_from_config(
    config: AppConfig,
    *,
    image_mode: ImageMode | None = None,
    paper_preset_key: str | None = None,
) -> PrintSettings:
    mode = image_mode
    if mode is None:
        try:
            mode = ImageMode(config.image_mode)
        except ValueError:
            mode = ImageMode.ATKINSON
    return PrintSettings(
        image_mode=mode,
        rotate_90_clockwise=config.rotate_90,
        blackening=config.blackening,
        feed_padding=config.feed_padding,
        trim_side_margins=config.trim_side_margins,
        trim_top_bottom_margins=config.trim_top_bottom_margins,
        pdf_pages=config.pdf_pages.strip() or None,
        page_gap_mm=config.pdf_gap_mm,
        paper_preset_key=paper_preset_key,
        text_columns=config.text_columns or None,
        text_wrap=config.text_wrap,
    )


def apply_image_adjustments(source_path: str | Path, adjustments: ImageAdjustments, output_path: Path) -> None:
    with Image.open(source_path) as source:
        image = ImageOps.exif_transpose(source)
        image.load()

    # Keep very large photos responsive without affecting thermal print detail.
    max_side = 2600
    if max(image.size) > max_side:
        scale = max_side / float(max(image.size))
        image = image.resize(
            (max(1, round(image.width * scale)), max(1, round(image.height * scale))),
            Image.Resampling.LANCZOS,
        )

    if image.mode in ("RGBA", "LA") or (image.mode == "P" and "transparency" in image.info):
        rgba = image.convert("RGBA")
        background = Image.new("RGBA", rgba.size, (255, 255, 255, 255))
        background.alpha_composite(rgba)
        image = background.convert("RGB")
    elif image.mode != "RGB":
        image = image.convert("RGB")

    if adjustments.autocontrast:
        image = ImageOps.autocontrast(image, cutoff=1)
    if adjustments.brightness:
        image = ImageEnhance.Brightness(image).enhance(1.0 + adjustments.brightness / 100.0)
    if adjustments.contrast:
        image = ImageEnhance.Contrast(image).enhance(1.0 + adjustments.contrast / 100.0)
    if adjustments.gamma:
        # Positive values lift midtones, negative values deepen them.
        gamma = 2.0 ** (adjustments.gamma / 50.0)
        gamma_lut = [
            max(0, min(255, round(((value / 255.0) ** (1.0 / gamma)) * 255.0)))
            for value in range(256)
        ]
        image = image.point(gamma_lut * 3)
    if adjustments.black_point or adjustments.white_point:
        low = min(254.0, max(0.0, adjustments.black_point * 2.55))
        high = max(low + 1.0, min(255.0, 255.0 - adjustments.white_point * 2.55))
        scale = 255.0 / (high - low)
        levels_lut = [
            max(0, min(255, round((value - low) * scale)))
            for value in range(256)
        ]
        image = image.point(levels_lut * 3)
    if adjustments.sharpness:
        image = ImageEnhance.Sharpness(image).enhance(1.0 + adjustments.sharpness / 40.0)
    if adjustments.invert:
        image = ImageOps.invert(image)
    image.save(output_path, format="PNG", optimize=False)


@contextmanager
def prepared_input(path: str | Path, adjustments: ImageAdjustments) -> Iterator[str]:
    """Yield a path to the image with adjustments applied, or the original path."""
    source = Path(path)
    if file_kind(source) != "image" or adjustments.is_neutral:
        yield str(source)
        return
    with tempfile.TemporaryDirectory(prefix="printxen_") as temp_dir:
        output = Path(temp_dir) / "edited.png"
        apply_image_adjustments(source, adjustments, output)
        yield str(output)


@dataclass(frozen=True)
class PreviewRequest:
    path: str
    page_index: int
    device: PrinterDevice
    settings: PrintSettings
    adjustments: ImageAdjustments = ImageAdjustments()
    runtime_capabilities: RuntimePrintCapabilities | None = None


@dataclass(frozen=True)
class PreviewResult:
    thermal_png: bytes
    source_png: bytes
    thermal_width: int
    thermal_height: int
    raster_width: int
    raster_height: int
    page_count: int
    page_index: int
    kind: str


def _raster_to_preview_image(raster: RasterBuffer) -> Image.Image:
    """Rebuild the display image from the exact raster sent to the printer."""
    width, height = raster.width, raster.height
    if raster.pixel_format is PixelFormat.BW1:
        # Wire raster stores 1 for a black (heated) dot and 0 for white.
        data = bytes(0 if pixel else 255 for pixel in raster.pixels)
        return Image.frombytes("L", (width, height), data)
    if raster.pixel_format is PixelFormat.GRAY8:
        data = bytes(max(0, min(255, int(pixel))) for pixel in raster.pixels)
        return Image.frombytes("L", (width, height), data)
    if raster.pixel_format is PixelFormat.GRAY4:
        # Encoded values are 15 (black) .. 0 (white); mirror the library's
        # preview scaling so the displayed brightness matches the print job.
        lut = [min(255, (15 - value) * 17) for value in range(16)]
        data = bytes(lut[max(0, min(15, int(pixel)))] for pixel in raster.pixels)
        return Image.frombytes("L", (width, height), data)
    raise ValueError(f"Unsupported raster pixel format: {raster.pixel_format}")


def _thermal_preview_from_print_raster(
    rendered: RenderedPage,
    device: PrinterDevice,
    settings: PrintSettings,
) -> tuple[Image.Image, int, int]:
    pixel_format = rendered.image_pipeline.default_format
    raster = rendered.raster_set.rasters.get(pixel_format)
    if raster is None:
        raster = next(iter(rendered.raster_set.rasters.values()))
    image = _raster_to_preview_image(raster)
    paper = resolve_paper(device, settings)
    origin = paper.left_padding_px or 0
    canvas_width = paper.raster_width_px or max(paper.paper_width_px, origin + raster.width)
    if canvas_width != raster.width or origin:
        canvas = Image.new("L", (canvas_width, image.height), 255)
        canvas.paste(image, (origin, 0))
        image = canvas
    return image, raster.width, raster.height


def _image_png(image: Image.Image) -> bytes:
    from io import BytesIO

    output = BytesIO()
    image.save(output, format="PNG")
    return output.getvalue()


def render_preview(request: PreviewRequest) -> PreviewResult:
    renderer = DocumentRenderer(pdf_renderer=get_pdf_renderer())
    with prepared_input(request.path, request.adjustments) as effective_path:
        document = RenderDocument(effective_path)
        kind = file_kind(request.path) or "image"
        plan = renderer.plan_document(document, request.device, request.settings)
        page_count = plan.page_count
        page_index = max(0, min(request.page_index, page_count - 1))
        rendered = renderer.print_page(
            plan,
            plan.pages[page_index],
            request.device,
            request.settings,
            runtime_capabilities=request.runtime_capabilities,
        )
        thermal_image, raster_width, raster_height = _thermal_preview_from_print_raster(
            rendered,
            request.device,
            request.settings,
        )
        source = renderer.preview_source_page(
            document,
            page_index,
            target_width=512,
        )
        return PreviewResult(
            thermal_png=_image_png(thermal_image),
            source_png=source.png,
            thermal_width=thermal_image.width,
            thermal_height=thermal_image.height,
            raster_width=raster_width,
            raster_height=raster_height,
            page_count=page_count,
            page_index=page_index,
            kind=kind,
        )
