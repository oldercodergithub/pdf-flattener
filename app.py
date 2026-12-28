#!/usr/bin/env python3
"""PDF Flattener — desktop app that turns a PDF into an image-only PDF.

Each page is rendered to a picture and the pictures are assembled into a new
PDF, so the result looks identical but its text cannot be selected or copied.
"""

from __future__ import annotations

import sys
import threading
from pathlib import Path

from PySide6.QtCore import Qt, QThread, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QFont, QIcon
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from flatten import (
    FlattenCancelled,
    FlattenResult,
    PasswordRequiredError,
    PdfFlattenError,
    PdfInfo,
    WrongPasswordError,
    default_output_path,
    flatten_pdf,
    inspect_pdf,
)

APP_ID = "com.mahakan.PdfFlattener"
APP_NAME = "PDF Flattener"
ASSETS_DIR = Path(__file__).resolve().parent / "assets"

STYLE = """
QMainWindow, QWidget#central { background: #f4f6fb; }
QLabel#title { font-size: 24px; font-weight: 700; color: #0f172a; }
QLabel#subtitle { font-size: 13px; color: #64748b; }
QFrame#dropZone {
    background: #ffffff;
    border: 2px dashed #94a3b8;
    border-radius: 14px;
}
QFrame#dropZone[dragging="true"] {
    background: #eff6ff;
    border: 2px dashed #2563eb;
}
QFrame#dropZone[loaded="true"] {
    border: 2px solid #93c5fd;
    background: #f8fbff;
}
QLabel#dropTitle { font-size: 16px; font-weight: 600; color: #1e293b; }
QLabel#dropHint { font-size: 12px; color: #64748b; }
QLabel#fileInfo { font-size: 13px; color: #2563eb; font-weight: 600; }
QFrame#card {
    background: #ffffff;
    border: 1px solid #e2e8f0;
    border-radius: 14px;
}
QLabel { color: #1e293b; font-size: 13px; }
QLineEdit, QComboBox, QSpinBox {
    background: #ffffff;
    border: 1px solid #cbd5e1;
    border-radius: 8px;
    padding: 6px 10px;
    min-height: 20px;
    color: #0f172a;
}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus { border: 1px solid #2563eb; }
QPushButton {
    background: #e2e8f0;
    color: #0f172a;
    border: none;
    border-radius: 8px;
    padding: 8px 18px;
    font-weight: 600;
    min-height: 20px;
}
QPushButton:hover { background: #cbd5e1; }
QPushButton:disabled { background: #f1f5f9; color: #94a3b8; }
QPushButton#primary { background: #2563eb; color: #ffffff; }
QPushButton#primary:hover { background: #1d4ed8; }
QPushButton#primary:disabled { background: #bfdbfe; color: #ffffff; }
QProgressBar {
    background: #e2e8f0;
    border: none;
    border-radius: 7px;
    height: 14px;
    text-align: center;
    color: transparent;
}
QProgressBar::chunk { background: #2563eb; border-radius: 7px; }
QLabel#status { font-size: 12px; color: #475569; }
"""


def human_size(num_bytes: int) -> str:
    size = float(num_bytes)
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1024 or unit == "GB":
            return f"{size:.0f} {unit}" if unit == "B" else f"{size:.1f} {unit}"
        size /= 1024
    return f"{num_bytes} B"


class DropZone(QFrame):
    """A dashed area that accepts a PDF by click or drag-and-drop."""

    clicked = Signal()
    fileDropped = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("dropZone")
        self.setAcceptDrops(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setMinimumHeight(126)
        self.setProperty("dragging", False)
        self.setProperty("loaded", False)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(4)

        self.icon_label = QLabel("📄")
        self.icon_label.setAlignment(Qt.AlignCenter)
        self.icon_label.setStyleSheet("font-size: 34px;")
        self.title_label = QLabel("Drop a PDF here, or click to choose a file")
        self.title_label.setObjectName("dropTitle")
        self.title_label.setAlignment(Qt.AlignCenter)
        self.info_label = QLabel("Every page becomes an image — text can no longer be selected")
        self.info_label.setObjectName("dropHint")
        self.info_label.setAlignment(Qt.AlignCenter)
        self.info_label.setWordWrap(True)

        layout.addStretch(1)
        layout.addWidget(self.icon_label)
        layout.addWidget(self.title_label)
        layout.addWidget(self.info_label)
        layout.addStretch(1)

    # --- visual state -------------------------------------------------
    def _refresh_style(self) -> None:
        self.style().unpolish(self)
        self.style().polish(self)
        self.update()

    def set_dragging(self, value: bool) -> None:
        self.setProperty("dragging", value)
        self._refresh_style()

    def show_file(self, path: Path, info: PdfInfo) -> None:
        self.setProperty("loaded", True)
        self._refresh_style()
        self.icon_label.setText("✅")
        self.title_label.setText(path.name)
        pages = f"{info.page_count} page{'s' if info.page_count != 1 else ''}"
        size = human_size(path.stat().st_size)
        self.info_label.setText(f"{pages} · {size} · ready to flatten")

    def clear_file(self) -> None:
        self.setProperty("loaded", False)
        self._refresh_style()
        self.icon_label.setText("📄")
        self.title_label.setText("Drop a PDF here, or click to choose a file")
        self.info_label.setText("Every page becomes an image — text can no longer be selected")

    # --- events -------------------------------------------------------
    def mouseReleaseEvent(self, event) -> None:  # noqa: N802 (Qt naming)
        if event.button() == Qt.LeftButton and self.rect().contains(event.position().toPoint()):
            self.clicked.emit()
        super().mouseReleaseEvent(event)

    def _first_pdf(self, mime) -> str | None:
        if not mime.hasUrls():
            return None
        for url in mime.urls():
            if url.isLocalFile() and url.toLocalFile().lower().endswith(".pdf"):
                return url.toLocalFile()
        return None

    def dragEnterEvent(self, event) -> None:  # noqa: N802
        if self._first_pdf(event.mimeData()):
            event.acceptProposedAction()
            self.set_dragging(True)
        else:
            event.ignore()

    def dragLeaveEvent(self, event) -> None:  # noqa: N802
        self.set_dragging(False)
        super().dragLeaveEvent(event)

    def dropEvent(self, event) -> None:  # noqa: N802
        self.set_dragging(False)
        path = self._first_pdf(event.mimeData())
        if path:
            event.acceptProposedAction()
            self.fileDropped.emit(path)


class FlattenWorker(QThread):
    """Runs the rasterization off the UI thread."""

    progress = Signal(int, int)
    succeeded = Signal(object)
    failed = Signal(str)
    cancelled = Signal()

    def __init__(
        self,
        input_path: Path,
        output_path: Path,
        dpi: int,
        quality: int,
        password: str | None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._input_path = input_path
        self._output_path = output_path
        self._dpi = dpi
        self._quality = quality
        self._password = password
        self._cancel = threading.Event()

    def cancel(self) -> None:
        self._cancel.set()

    def run(self) -> None:
        try:
            result = flatten_pdf(
                self._input_path,
                self._output_path,
                dpi=self._dpi,
                jpg_quality=self._quality,
                password=self._password,
                progress_cb=lambda done, total: self.progress.emit(done, total),
                cancel_cb=self._cancel.is_set,
            )
        except FlattenCancelled:
            self.cancelled.emit()
        except PdfFlattenError as exc:
            self.failed.emit(str(exc))
        except Exception as exc:  # pragma: no cover - safety net
            self.failed.emit(f"Unexpected error: {exc}")
        else:
            self.succeeded.emit(result)


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle(APP_NAME)
        self.setMinimumSize(560, 520)
        self.resize(600, 560)

        icon_path = ASSETS_DIR / "icon.png"
        if icon_path.is_file():
            self.setWindowIcon(QIcon(str(icon_path)))

        self._input_path: Path | None = None
        self._password: str | None = None
        self._info: PdfInfo | None = None
        self._worker: FlattenWorker | None = None
        self._last_result: FlattenResult | None = None

        self._build_ui()
        self._update_controls()

    # ------------------------------------------------------------------ UI
    def _build_ui(self) -> None:
        central = QWidget()
        central.setObjectName("central")
        self.setCentralWidget(central)

        root = QVBoxLayout(central)
        root.setContentsMargins(24, 22, 24, 22)
        root.setSpacing(14)

        title = QLabel(APP_NAME)
        title.setObjectName("title")
        subtitle = QLabel("Create a copy of your PDF where every page is an image — text is not selectable or searchable.")
        subtitle.setObjectName("subtitle")
        subtitle.setWordWrap(True)
        root.addWidget(title)
        root.addWidget(subtitle)

        self.drop_zone = DropZone()
        self.drop_zone.clicked.connect(self._choose_input)
        self.drop_zone.fileDropped.connect(self._set_input)
        root.addWidget(self.drop_zone)

        card = QFrame()
        card.setObjectName("card")
        form = QFormLayout(card)
        form.setContentsMargins(18, 16, 18, 16)
        form.setHorizontalSpacing(14)
        form.setVerticalSpacing(12)
        form.setLabelAlignment(Qt.AlignLeft | Qt.AlignVCenter)

        self.dpi_combo = QComboBox()
        for dpi in (150, 200, 300, 400):
            self.dpi_combo.addItem(f"{dpi} DPI", dpi)
        self.dpi_combo.setCurrentIndex(1)  # 200 DPI
        self.dpi_combo.setToolTip("Higher DPI = sharper pages and larger files.")
        form.addRow("Image quality", self.dpi_combo)

        self.quality_spin = QSpinBox()
        self.quality_spin.setRange(40, 100)
        self.quality_spin.setValue(90)
        self.quality_spin.setSuffix(" %")
        self.quality_spin.setToolTip("JPEG quality of the page images. 90 is a good balance.")
        form.addRow("JPEG quality", self.quality_spin)

        output_row = QHBoxLayout()
        output_row.setSpacing(8)
        self.output_edit = QLineEdit()
        self.output_edit.setPlaceholderText("Choose a PDF file first…")
        self.output_edit.textEdited.connect(self._on_output_edited)
        self.browse_button = QPushButton("Browse…")
        self.browse_button.clicked.connect(self._choose_output)
        output_row.addWidget(self.output_edit, 1)
        output_row.addWidget(self.browse_button)
        form.addRow("Save as", output_row)

        root.addWidget(card)

        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        root.addWidget(self.progress_bar)

        self.status_label = QLabel("Choose a PDF to begin.")
        self.status_label.setObjectName("status")
        self.status_label.setWordWrap(True)
        root.addWidget(self.status_label)

        buttons = QHBoxLayout()
        buttons.setSpacing(8)
        self.convert_button = QPushButton("Flatten PDF")
        self.convert_button.setObjectName("primary")
        self.convert_button.clicked.connect(self._start_conversion)
        self.cancel_button = QPushButton("Cancel")
        self.cancel_button.clicked.connect(self._cancel_conversion)
        self.open_pdf_button = QPushButton("Open PDF")
        self.open_pdf_button.clicked.connect(self._open_output_pdf)
        self.open_folder_button = QPushButton("Open Folder")
        self.open_folder_button.clicked.connect(self._open_output_folder)
        buttons.addWidget(self.convert_button)
        buttons.addWidget(self.cancel_button)
        buttons.addStretch(1)
        buttons.addWidget(self.open_pdf_button)
        buttons.addWidget(self.open_folder_button)
        root.addLayout(buttons)

    # ------------------------------------------------------------- helpers
    @property
    def _busy(self) -> bool:
        return self._worker is not None and self._worker.isRunning()

    def _update_controls(self) -> None:
        busy = self._busy
        has_input = self._input_path is not None
        has_result = self._last_result is not None and self._last_result.output_path.is_file()

        self.drop_zone.setEnabled(not busy)
        self.dpi_combo.setEnabled(not busy)
        self.quality_spin.setEnabled(not busy)
        self.output_edit.setEnabled(not busy and has_input)
        self.browse_button.setEnabled(not busy and has_input)
        self.convert_button.setEnabled(not busy and has_input)
        self.cancel_button.setEnabled(busy)
        self.open_pdf_button.setEnabled(not busy and has_result)
        self.open_folder_button.setEnabled(not busy and has_result)
        if not busy and not has_result:
            self.progress_bar.setValue(0)

    def _set_status(self, text: str) -> None:
        self.status_label.setText(text)

    def _reset_result(self) -> None:
        self._last_result = None

    # -------------------------------------------------------- file choice
    def _choose_input(self) -> None:
        if self._busy:
            return
        start_dir = str(self._input_path.parent) if self._input_path else str(Path.home())
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Choose a PDF",
            start_dir,
            "PDF files (*.pdf);;All files (*)",
        )
        if path:
            self._set_input(path)

    def _set_input(self, path_str: str) -> None:
        if self._busy:
            return
        path = Path(path_str)
        if path.suffix.lower() != ".pdf":
            QMessageBox.warning(self, APP_NAME, "Please choose a PDF file (.pdf).")
            return
        if not path.is_file():
            QMessageBox.warning(self, APP_NAME, f"File not found:\n{path}")
            return

        password: str | None = None
        info: PdfInfo | None = None
        for _attempt in range(4):
            try:
                info = inspect_pdf(path, password)
                break
            except PasswordRequiredError:
                text, ok = QInputDialog.getText(
                    self,
                    "Password required",
                    f"“{path.name}” is password protected.\nEnter the password:",
                    QLineEdit.Password,
                )
                if not ok:
                    return
                password = text
            except WrongPasswordError:
                QMessageBox.warning(self, APP_NAME, "Incorrect password. Please try again.")
            except PdfFlattenError as exc:
                QMessageBox.critical(self, APP_NAME, str(exc))
                return
        if info is None:
            QMessageBox.warning(self, APP_NAME, "Could not unlock this PDF. Giving up.")
            return
        if info.page_count == 0:
            QMessageBox.warning(self, APP_NAME, "This PDF has no pages.")
            return

        self._input_path = path
        self._password = password
        self._info = info
        self._reset_result()
        self.drop_zone.show_file(path, info)
        self.output_edit.setText(str(default_output_path(path)))
        self._set_status(
            f"{info.page_count} page{'s' if info.page_count != 1 else ''} ready. "
            "Choose the quality and press “Flatten PDF”."
        )
        self._update_controls()

    def _on_output_edited(self) -> None:
        self._reset_result()
        self._update_controls()

    def _choose_output(self) -> None:
        if self._busy or self._input_path is None:
            return
        current = self.output_edit.text().strip() or str(default_output_path(self._input_path))
        path, _ = QFileDialog.getSaveFileName(
            self,
            "Save flattened PDF as",
            current,
            "PDF files (*.pdf)",
        )
        if not path:
            return
        if not path.lower().endswith(".pdf"):
            path += ".pdf"
        self.output_edit.setText(path)
        self._reset_result()
        self._update_controls()

    # ---------------------------------------------------------- conversion
    def _start_conversion(self) -> None:
        if self._busy or self._input_path is None:
            return
        output_text = self.output_edit.text().strip()
        if not output_text:
            QMessageBox.warning(self, APP_NAME, "Please choose where to save the flattened PDF.")
            return
        output = Path(output_text).expanduser()
        if output.suffix.lower() != ".pdf":
            output = output.with_name(output.name + ".pdf")
        if output.resolve() == self._input_path.resolve():
            QMessageBox.warning(
                self, APP_NAME, "The output file must be different from the original PDF."
            )
            return
        if not output.parent.is_dir():
            QMessageBox.warning(self, APP_NAME, f"The output folder does not exist:\n{output.parent}")
            return
        if output.exists():
            answer = QMessageBox.question(
                self,
                APP_NAME,
                f"“{output.name}” already exists. Replace it?",
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No,
            )
            if answer != QMessageBox.Yes:
                return

        self.output_edit.setText(str(output))
        self._reset_result()
        self.progress_bar.setValue(0)
        self._set_status("Starting…")

        total = self._info.page_count if self._info else 0
        self._worker = FlattenWorker(
            self._input_path,
            output,
            int(self.dpi_combo.currentData()),
            int(self.quality_spin.value()),
            self._password,
            self,
        )
        self._worker.progress.connect(self._on_progress)
        self._worker.succeeded.connect(self._on_success)
        self._worker.failed.connect(self._on_failure)
        self._worker.cancelled.connect(self._on_cancelled)
        self._worker.finished.connect(self._on_worker_finished)
        self._worker.start()
        self._update_controls()
        self.cancel_button.setEnabled(True)
        self._set_status(f"Rendering page 1 of {total}…" if total else "Rendering…")

    def _cancel_conversion(self) -> None:
        if self._worker is not None and self._worker.isRunning():
            self._worker.cancel()
            self.cancel_button.setEnabled(False)
            self._set_status("Cancelling…")

    def _on_progress(self, done: int, total: int) -> None:
        if total <= 0:
            return
        percent = int(done * 100 / total)
        self.progress_bar.setValue(min(percent, 100))
        if done < total:
            self._set_status(f"Rendering page {done + 1} of {total}…")
        else:
            self._set_status("Finishing PDF and checking that no text remains…")

    def _on_success(self, result: FlattenResult) -> None:
        self._last_result = result
        self.progress_bar.setValue(100)
        self._set_status(
            f"Done — {result.page_count} page{'s' if result.page_count != 1 else ''} converted. "
            f"Saved to {result.output_path} ({human_size(result.output_bytes)})."
        )
        # Let the worker finish cleaning up, then tell the user with a pop-up.
        QTimer.singleShot(0, lambda: self._show_success_dialog(result))

    def _show_success_dialog(self, result: FlattenResult) -> None:
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Information)
        box.setWindowTitle(APP_NAME)
        box.setText("Done — your PDF is ready")
        pages = f"{result.page_count} page{'s' if result.page_count != 1 else ''}"
        box.setInformativeText(
            f"{result.output_path.name}\n{pages} · {human_size(result.output_bytes)}\n"
            "Every page is now an image, so the text can no longer be selected."
        )
        box.setDetailedText(f"Saved to: {result.output_path}")
        open_pdf_button = box.addButton("Open PDF", QMessageBox.AcceptRole)
        open_folder_button = box.addButton("Open Folder", QMessageBox.ActionRole)
        close_button = box.addButton("Close", QMessageBox.RejectRole)
        box.setDefaultButton(open_pdf_button)
        box.setEscapeButton(close_button)

        self.raise_()
        self.activateWindow()
        box.exec()
        clicked = box.clickedButton()
        if clicked is open_pdf_button:
            self._open_output_pdf()
        elif clicked is open_folder_button:
            self._open_output_folder()

    def _on_failure(self, message: str) -> None:
        self.progress_bar.setValue(0)
        self._set_status("Conversion failed.")
        QMessageBox.critical(self, APP_NAME, f"Could not flatten the PDF:\n\n{message}")

    def _on_cancelled(self) -> None:
        self.progress_bar.setValue(0)
        self._set_status("Conversion cancelled. No file was written.")

    def _on_worker_finished(self) -> None:
        worker = self._worker
        self._worker = None
        if worker is not None:
            worker.deleteLater()
        self._update_controls()

    # --------------------------------------------------------------- open
    def _open_output_pdf(self) -> None:
        if self._last_result and self._last_result.output_path.is_file():
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(self._last_result.output_path)))

    def _open_output_folder(self) -> None:
        if self._last_result:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(self._last_result.output_path.parent)))

    # ------------------------------------------------------------ closing
    def closeEvent(self, event) -> None:  # noqa: N802
        if self._worker is not None and self._worker.isRunning():
            self._worker.cancel()
            self._worker.wait(5000)
        super().closeEvent(event)


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setOrganizationName("mahakan")
    app.setDesktopFileName(APP_ID)
    app.setStyle("Fusion")
    app.setFont(QFont("Sans", 10))
    app.setStyleSheet(STYLE)

    icon_path = ASSETS_DIR / "icon.png"
    if icon_path.is_file():
        app.setWindowIcon(QIcon(str(icon_path)))

    window = MainWindow()
    window.show()

    # Optional: open a PDF passed on the command line (e.g. from the launcher)
    if len(sys.argv) > 1 and Path(sys.argv[1]).is_file():
        window._set_input(sys.argv[1])

    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
