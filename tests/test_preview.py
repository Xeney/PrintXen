from io import BytesIO
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw
from timiniprint.devices import PrinterCatalog
from timiniprint.printing.document_renderer import DocumentRenderer, RenderDocument
from timiniprint.printing.settings import ImageMode
from timiniprint.raster import PixelFormat

from printxen.config import AppConfig
from printxen.services.preview import (
    ImageAdjustments,
    PreviewRequest,
    apply_image_adjustments,
    file_kind,
    prepared_input,
    print_settings_from_config,
    render_preview,
)


def _sample_photo(tmp_path: Path) -> Path:
    image = Image.new("RGB", (480, 640), "white")
    draw = ImageDraw.Draw(image)
    for y in range(640):
        draw.line([(0, y), (480, y)], fill=(30 + y // 4, 60 + y // 5, 200 - y // 6))
    draw.ellipse((140, 140, 340, 340), fill=(255, 220, 80))
    draw.rectangle((40, 430, 440, 600), fill=(18, 26, 45))
    path = tmp_path / "photo.png"
    image.save(path)
    return path


def test_file_kind():
    assert file_kind("a.PNG") == "image"
    assert file_kind("a.webp") == "image"
    assert file_kind("a.pdf") == "pdf"
    assert file_kind("a.txt") == "text"
    assert file_kind("a.exe") is None


def test_prepared_input_neutral_uses_original(tmp_path):
    photo = _sample_photo(tmp_path)
    with prepared_input(photo, ImageAdjustments()) as path:
        assert Path(path) == photo


def test_prepared_input_applies_adjustments(tmp_path):
    photo = _sample_photo(tmp_path)
    adjustments = ImageAdjustments(brightness=20, contrast=10, sharpness=30, invert=True)
    with prepared_input(photo, adjustments) as path:
        assert Path(path) != photo
        edited = Image.open(path)
        assert edited.size == (480, 640)
        original = Image.open(photo)
        assert edited.getpixel((240, 500)) != original.getpixel((240, 500))


def test_render_preview_returns_thermal_and_color_images(tmp_path):
    photo = _sample_photo(tmp_path)
    catalog = PrinterCatalog.load()
    device = catalog.device_from_model("gt01")
    config = AppConfig(image_mode="atkinson", blackening=3)
    settings = print_settings_from_config(config)
    request = PreviewRequest(
        path=str(photo),
        page_index=0,
        device=device,
        settings=settings,
        adjustments=ImageAdjustments(contrast=10),
    )
    result = render_preview(request)
    assert result.kind == "image"
    assert result.page_count == 1
    assert result.raster_width > 0
    assert result.raster_height > 0
    thermal = Image.open(BytesIO(result.thermal_png))
    source = Image.open(BytesIO(result.source_png))
    assert thermal.width == result.thermal_width
    assert thermal.height == result.thermal_height
    assert source.mode in ("RGB", "RGBA")
    thermal_pixels = thermal.convert("L").tobytes()
    # Thermal preview must contain both black and white dots.
    values = set(thermal_pixels)
    assert any(value < 40 for value in values)
    assert any(value > 200 for value in values)


def test_adjustments_gamma_and_levels_change_pixels(tmp_path):
    photo = _sample_photo(tmp_path)
    base = Image.open(photo).convert("RGB")
    output = tmp_path / "edited.png"
    apply_image_adjustments(
        photo,
        ImageAdjustments(gamma=40, black_point=20, white_point=15),
        output,
    )
    edited = Image.open(output).convert("RGB")
    assert edited.size == base.size
    assert ImageChops.difference(base, edited).getbbox() is not None
    # Neutral adjustments are a no-op flag for prepared_input.
    assert ImageAdjustments().is_neutral
    assert not ImageAdjustments(gamma=1).is_neutral
    assert not ImageAdjustments(black_point=1).is_neutral
    assert not ImageAdjustments(white_point=1).is_neutral


def test_preview_is_rebuilt_from_exact_print_raster(tmp_path):
    photo = _sample_photo(tmp_path)
    catalog = PrinterCatalog.load()
    device = catalog.device_from_model("gt01")
    config = AppConfig(image_mode="atkinson")
    settings = print_settings_from_config(config)
    result = render_preview(PreviewRequest(path=str(photo), page_index=0, device=device, settings=settings))
    preview_image = Image.open(BytesIO(result.thermal_png)).convert("L")

    renderer = DocumentRenderer()
    document = RenderDocument(str(photo))
    plan = renderer.plan_document(document, device, settings)
    rendered = renderer.print_page(plan, plan.pages[0], device, settings)
    pipeline = rendered.image_pipeline
    raster = rendered.raster_set.rasters[pipeline.default_format]
    assert raster.pixel_format is PixelFormat.BW1
    expected = Image.frombytes(
        "L",
        (raster.width, raster.height),
        bytes(0 if pixel else 255 for pixel in raster.pixels),
    )
    assert preview_image.size == expected.size
    assert ImageChops.difference(preview_image, expected).getbbox() is None


def test_grayscale_preview_matches_library_preview_for_gray_device(tmp_path):
    photo = _sample_photo(tmp_path)
    catalog = PrinterCatalog.load()
    device = catalog.device_from_model("v5x")
    for mode in ("grayscale", "atkinson"):
        config = AppConfig(image_mode=mode)
        settings = print_settings_from_config(config)
        result = render_preview(
            PreviewRequest(path=str(photo), page_index=0, device=device, settings=settings)
        )
        renderer = DocumentRenderer()
        document = RenderDocument(str(photo))
        plan = renderer.plan_document(document, device, settings)
        library_preview = renderer.preview_page(plan, plan.pages[0], device, settings)
        actual = Image.open(BytesIO(result.thermal_png)).convert("L")
        expected = Image.open(BytesIO(library_preview.png)).convert("L")
        assert actual.size == expected.size
        assert ImageChops.difference(actual, expected).getbbox() is None


def test_rotation_and_mode_affect_preview(tmp_path):
    photo = _sample_photo(tmp_path)
    catalog = PrinterCatalog.load()
    device = catalog.device_from_model("gt01")
    config = AppConfig(image_mode="threshold", rotate_90=True)
    settings = print_settings_from_config(config)
    assert settings.image_mode is ImageMode.THRESHOLD
    result = render_preview(
        PreviewRequest(
            path=str(photo),
            page_index=0,
            device=device,
            settings=settings,
        )
    )
    # 480x640 rotated 90° becomes a wider raster: width follows the printer paper,
    # so the thermal output should be shorter than the unrotated image.
    assert result.raster_width == 384
    assert result.raster_height < 384
