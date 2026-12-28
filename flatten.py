"""Core logic: rasterize every page of a PDF and rebuild it as an image-only PDF.

The resulting document looks the same as the original but contains only
pictures, so its text is no longer selectable, searchable or copyable.
"""

from __future__ import annotations

import os
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional

import pymupdf


class PdfFlattenError(Exception):
    """Base class for all errors raised by this module."""


class PasswordRequiredError(PdfFlattenError):
    """The PDF is encrypted and no password was supplied."""


class WrongPasswordError(PdfFlattenError):
    """The supplied password does not open the PDF."""


class FlattenCancelled(PdfFlattenError):
    """The user cancelled the conversion."""


@dataclass
class PdfInfo:
    page_count: int
    needs_password: bool
    encrypted: bool


@dataclass
class FlattenResult:
    output_path: Path
    page_count: int
    input_bytes: int
    output_bytes: int


def inspect_pdf(path: str | os.PathLike, password: Optional[str] = None) -> PdfInfo:
    """Return basic information about a PDF without rasterizing it.

    Raises PasswordRequiredError / WrongPasswordError when the file is
    encrypted and the password is missing or incorrect.
    """
    path = Path(path)
    if not path.is_file():
        raise PdfFlattenError(f"File not found: {path}")
    try:
        doc = pymupdf.open(path)
    except Exception as exc:  # pymupdf raises several exception types
        raise PdfFlattenError(f"Could not open the PDF: {exc}") from exc
    try:
        encrypted = bool(doc.is_encrypted)
        needs_password = bool(doc.needs_pass)
        if needs_password:
            if password is None:
                raise PasswordRequiredError("This PDF is password protected.")
            if not doc.authenticate(password):
                raise WrongPasswordError("Incorrect password.")
        return PdfInfo(page_count=doc.page_count, needs_password=needs_password, encrypted=encrypted)
    finally:
        doc.close()


def default_output_path(input_path: str | os.PathLike) -> Path:
    """`report.pdf` -> `report_flat.pdf` in the same folder."""
    input_path = Path(input_path)
    candidate = input_path.with_name(f"{input_path.stem}_flat.pdf")
    counter = 2
    while candidate.exists():
        candidate = input_path.with_name(f"{input_path.stem}_flat_{counter}.pdf")
        counter += 1
    return candidate


def verify_image_only_pdf(path: str | os.PathLike, expected_pages: int) -> None:
    """Re-open the produced PDF and make sure it has no text and the right page count."""
    with pymupdf.open(path) as doc:
        if doc.page_count != expected_pages:
            raise PdfFlattenError(
                f"Verification failed: expected {expected_pages} pages, found {doc.page_count}."
            )
        for index, page in enumerate(doc, start=1):
            if page.get_text("text").strip():
                raise PdfFlattenError(
                    f"Verification failed: page {index} still contains selectable text."
                )


def flatten_pdf(
    input_path: str | os.PathLike,
    output_path: Optional[str | os.PathLike] = None,
    *,
    dpi: int = 200,
    jpg_quality: int = 90,
    password: Optional[str] = None,
    progress_cb: Optional[Callable[[int, int], None]] = None,
    cancel_cb: Optional[Callable[[], bool]] = None,
) -> FlattenResult:
    """Render each page to a JPEG image and write a new image-only PDF.

    Args:
        input_path: source PDF.
        output_path: destination PDF; defaults to `<name>_flat.pdf` next to the source.
        dpi: rasterization resolution (150/200/300 are good choices).
        jpg_quality: JPEG quality 1-100.
        password: password for encrypted PDFs.
        progress_cb: called as progress_cb(done_pages, total_pages) before each page.
        cancel_cb: polled before each page; if it returns True the conversion stops.

    Returns:
        FlattenResult describing the produced file.
    """
    if not 72 <= dpi <= 1200:
        raise PdfFlattenError("DPI must be between 72 and 1200.")
    if not 1 <= jpg_quality <= 100:
        raise PdfFlattenError("JPEG quality must be between 1 and 100.")

    input_path = Path(input_path)
    if not input_path.is_file():
        raise PdfFlattenError(f"File not found: {input_path}")
    if output_path is None:
        output_path = default_output_path(input_path)
    output_path = Path(output_path)
    if output_path.resolve() == input_path.resolve():
        raise PdfFlattenError("The output file must be different from the input file.")
    if not output_path.parent.is_dir():
        raise PdfFlattenError(f"Output folder does not exist: {output_path.parent}")
    input_bytes = input_path.stat().st_size

    try:
        source = pymupdf.open(input_path)
    except Exception as exc:
        raise PdfFlattenError(f"Could not open the PDF: {exc}") from exc

    tmp_path: Optional[Path] = None
    try:
        if source.needs_pass:
            if password is None:
                raise PasswordRequiredError("This PDF is password protected.")
            if not source.authenticate(password):
                raise WrongPasswordError("Incorrect password.")

        total = source.page_count
        if total == 0:
            raise PdfFlattenError("The PDF has no pages.")

        out = pymupdf.open()
        try:
            for index in range(total):
                if cancel_cb is not None and cancel_cb():
                    raise FlattenCancelled("Conversion cancelled.")
                if progress_cb is not None:
                    progress_cb(index, total)

                page = source[index]
                pix = page.get_pixmap(dpi=dpi, colorspace=pymupdf.csRGB, alpha=False)
                jpeg = pix.tobytes("jpg", jpg_quality=jpg_quality)
                del pix

                new_page = out.new_page(width=page.rect.width, height=page.rect.height)
                new_page.insert_image(new_page.rect, stream=jpeg)

            if cancel_cb is not None and cancel_cb():
                raise FlattenCancelled("Conversion cancelled.")
            if progress_cb is not None:
                progress_cb(total, total)

            fd, tmp_name = tempfile.mkstemp(
                prefix=f".{output_path.stem}_", suffix=".pdf.tmp", dir=output_path.parent
            )
            os.close(fd)
            tmp_path = Path(tmp_name)
            out.save(tmp_path, garbage=3, deflate=True)
        finally:
            out.close()
            source.close()

        verify_image_only_pdf(tmp_path, total)
        os.replace(tmp_path, output_path)
        tmp_path = None
    except PdfFlattenError:
        raise
    except Exception as exc:
        raise PdfFlattenError(f"Could not flatten the PDF: {exc}") from exc
    finally:
        if tmp_path is not None:
            try:
                tmp_path.unlink(missing_ok=True)
            except OSError:
                pass

    return FlattenResult(
        output_path=output_path,
        page_count=total,
        input_bytes=input_bytes,
        output_bytes=output_path.stat().st_size,
    )
