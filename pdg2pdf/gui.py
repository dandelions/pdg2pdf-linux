from __future__ import annotations

import sys
import threading
import unicodedata
from pathlib import Path

APP_ID = "pdg2pdf-linux"
APP_NAME = "PDG 转 PDF"


def _display_text(value: str) -> str:
    return unicodedata.normalize("NFC", str(value))

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gdk, GLib, Gtk

from .converter import ArchivePasswordError, ArchivePasswordRequired, convert_book, validate_archive_password


def _set_default_icon() -> None:
    bundled = Path(__file__).resolve().parent.parent / "assets" / "icons" / f"{APP_ID}-256.png"
    if bundled.is_file():
        Gtk.Window.set_default_icon_from_file(str(bundled))
    else:
        Gtk.Window.set_default_icon_name(APP_ID)


class ConverterWindow(Gtk.Window):
    def __init__(self) -> None:
        super().__init__(title=APP_NAME)
        self.set_default_size(760, 560)
        self.set_border_width(18)
        self.set_resizable(True)
        self._busy = False
        self._password_book_cancel = threading.Event()

        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        self.add(root)

        heading = Gtk.Label()
        heading.set_markup("<big><b>PDG 转 PDF</b></big>\n支持目录、ZIP/UVZ、伪 PDG、HH 容器、早期加密 PDG 和文字版 PDG")
        heading.set_xalign(0)
        root.pack_start(heading, False, False, 0)

        source_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        source_label = Gtk.Label(label="输入目录、ZIP 或 UVZ")
        source_label.set_xalign(0)
        self.source_entry = Gtk.Entry()
        self.source_entry.set_hexpand(True)
        folder_button = Gtk.Button(label="选目录")
        folder_button.connect("clicked", self._choose_source_folder)
        zip_button = Gtk.Button(label="选 ZIP/UVZ")
        zip_button.connect("clicked", self._choose_source_zip)
        source_row.pack_start(source_label, False, False, 0)
        source_row.pack_start(self.source_entry, True, True, 0)
        source_row.pack_start(folder_button, False, False, 0)
        source_row.pack_start(zip_button, False, False, 0)
        root.pack_start(source_row, False, False, 0)
        output_row, self.output_entry = self._path_row("输出 PDF", self._choose_output)
        self._output_is_auto = True
        self._output_update_in_progress = False
        self.output_entry.connect("changed", self._on_output_changed)
        root.pack_start(output_row, False, False, 0)

        title_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        title_label = Gtk.Label(label="PDF 标题")
        title_label.set_xalign(0)
        self.title_entry = Gtk.Entry()
        self.title_entry.set_hexpand(True)
        title_row.pack_start(title_label, False, False, 0)
        title_row.pack_start(self.title_entry, True, True, 0)
        root.pack_start(title_row, False, False, 0)

        settings = Gtk.Grid(column_spacing=10, row_spacing=8)
        root.pack_start(settings, False, False, 0)
        self.dpi_entry = self._numeric_entry("DPI", "300")
        self.width_entry = self._numeric_entry("统一宽度(px)", "")
        self.quality_entry = self._numeric_entry("JPEG质量", "90")
        self.format_combo = Gtk.ComboBoxText()
        for value, label in (("original", "原格式"), ("jpeg", "JPEG"), ("png", "PNG"), ("tiff", "TIFF")):
            self.format_combo.append(value, label)
        self.format_combo.set_active_id("original")
        self.gray_check = Gtk.CheckButton(label="转为灰度")
        self.bookmark_check = Gtk.CheckButton(label="生成书签")
        self.bookmark_check.set_active(True)
        settings.attach(self.dpi_entry[0], 0, 0, 1, 1)
        settings.attach(self.dpi_entry[1], 1, 0, 1, 1)
        settings.attach(self.width_entry[0], 2, 0, 1, 1)
        settings.attach(self.width_entry[1], 3, 0, 1, 1)
        settings.attach(self.quality_entry[0], 0, 1, 1, 1)
        settings.attach(self.quality_entry[1], 1, 1, 1, 1)
        format_label = Gtk.Label(label="输出图像格式")
        format_label.set_xalign(0)
        settings.attach(format_label, 2, 1, 1, 1)
        settings.attach(self.format_combo, 3, 1, 1, 1)
        settings.attach(self.gray_check, 0, 2, 2, 1)
        settings.attach(self.bookmark_check, 2, 2, 2, 1)

        bookmark_row, self.bookmark_entry = self._path_row("编辑书签(JSON)", self._choose_bookmarks)
        root.pack_start(bookmark_row, False, False, 0)

        self.progress = Gtk.ProgressBar()
        self.progress.set_show_text(True)
        root.pack_start(self.progress, False, False, 0)

        self.status = Gtk.Label(label="请选择输入目录、ZIP 或 UVZ 文件")
        self.status.set_xalign(0)
        self.status.set_line_wrap(True)
        root.pack_start(self.status, False, False, 0)

        button_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.convert_button = Gtk.Button(label="开始转换")
        self.convert_button.connect("clicked", self._start_conversion)
        close_button = Gtk.Button(label="关闭")
        close_button.connect("clicked", self._on_close_clicked)
        button_row.pack_end(close_button, False, False, 0)
        button_row.pack_end(self.convert_button, False, False, 0)
        root.pack_end(button_row, False, False, 0)

        self.connect("destroy", self._on_destroy)

    def _numeric_entry(self, label: str, value: str):
        widget = Gtk.Label(label=label)
        widget.set_xalign(0)
        entry = Gtk.Entry()
        entry.set_text(value)
        entry.set_width_chars(8)
        return widget, entry

    def _on_close_clicked(self, _button) -> None:
        self._password_book_cancel.set()
        self.destroy()

    def _on_destroy(self, _window) -> None:
        self._password_book_cancel.set()
        if Gtk.main_level() > 0:
            Gtk.main_quit()

    def _path_row(self, label: str, callback):
        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        text = Gtk.Label(label=label)
        text.set_xalign(0)
        entry = Gtk.Entry()
        entry.set_hexpand(True)
        button = Gtk.Button(label="选择")
        button.connect("clicked", callback, entry)
        row.pack_start(text, False, False, 0)
        row.pack_start(entry, True, True, 0)
        row.pack_start(button, False, False, 0)
        return row, entry

    def _choose_source_folder(self, _button) -> None:
        dialog = Gtk.FileChooserDialog(title="选择输入目录", parent=self, action=Gtk.FileChooserAction.SELECT_FOLDER, buttons=("取消", Gtk.ResponseType.CANCEL, "选择", Gtk.ResponseType.OK))
        response = dialog.run()
        if response == Gtk.ResponseType.OK:
            self._set_source(dialog.get_filename() or "")
        dialog.destroy()

    def _choose_source_zip(self, _button) -> None:
        dialog = Gtk.FileChooserDialog(title="选择输入 ZIP 或 UVZ", parent=self, action=Gtk.FileChooserAction.OPEN, buttons=("取消", Gtk.ResponseType.CANCEL, "选择", Gtk.ResponseType.OK))
        filter_zip = Gtk.FileFilter()
        filter_zip.set_name("ZIP / UVZ archive")
        filter_zip.add_pattern("*.zip")
        filter_zip.add_pattern("*.uvz")
        dialog.add_filter(filter_zip)
        response = dialog.run()
        if response == Gtk.ResponseType.OK:
            self._set_source(dialog.get_filename() or "")
        dialog.destroy()

    def _choose_bookmarks(self, _button, entry: Gtk.Entry) -> None:
        dialog = Gtk.FileChooserDialog(title="选择书签 JSON", parent=self, action=Gtk.FileChooserAction.OPEN, buttons=("取消", Gtk.ResponseType.CANCEL, "选择", Gtk.ResponseType.OK))
        response = dialog.run()
        if response == Gtk.ResponseType.OK:
            entry.set_text(dialog.get_filename() or "")
        dialog.destroy()

    def _set_source(self, filename: str) -> None:
        self.source_entry.set_text(filename)
        if self._output_is_auto or not self.output_entry.get_text().strip():
            self._output_update_in_progress = True
            self.output_entry.set_text(str(Path(filename).with_suffix(".pdf")))
            self._output_update_in_progress = False

    def _on_output_changed(self, _entry) -> None:
        if not self._output_update_in_progress:
            self._output_is_auto = False

    def _choose_output(self, _button, entry: Gtk.Entry) -> None:
        dialog = Gtk.FileChooserDialog(title="选择输出 PDF", parent=self, action=Gtk.FileChooserAction.SAVE, buttons=("取消", Gtk.ResponseType.CANCEL, "保存", Gtk.ResponseType.OK))
        dialog.set_do_overwrite_confirmation(True)
        response = dialog.run()
        if response == Gtk.ResponseType.OK:
            filename = dialog.get_filename() or ""
            if not filename.lower().endswith(".pdf"):
                filename += ".pdf"
            entry.set_text(filename)
            self._output_is_auto = False
        dialog.destroy()

    def _start_conversion(self, _button) -> None:
        if self._busy:
            return
        source = self.source_entry.get_text().strip()
        output = self.output_entry.get_text().strip()
        if not source or not output:
            self.status.set_text("请先选择输入和输出路径")
            return
        self._busy = True
        self.convert_button.set_sensitive(False)
        self.progress.set_fraction(0)
        self.progress.set_text("准备中")
        args = (
            source,
            output,
            self.title_entry.get_text().strip(),
            self.dpi_entry[1].get_text().strip(),
            self.width_entry[1].get_text().strip(),
            self.quality_entry[1].get_text().strip(),
            self.format_combo.get_active_id() or "original",
            self.gray_check.get_active(),
            self.bookmark_check.get_active(),
            self.bookmark_entry.get_text().strip(),
        )
        threading.Thread(target=self._convert_worker, args=(args, None), daemon=True).start()

    def _convert_worker(self, args, archive_password: str | None) -> None:
        (
            source,
            output,
            title,
            dpi,
            width,
            quality,
            image_format,
            grayscale,
            bookmarks,
            bookmark_file,
        ) = args
        try:
            result = convert_book(
                source,
                output,
                title=title or None,
                dpi=float(dpi) if dpi else None,
                fixed_width=int(width) if width else None,
                jpeg_quality=int(quality) if quality else 90,
                image_format=image_format,
                grayscale=grayscale,
                no_bookmarks=not bookmarks,
                bookmarks_file=bookmark_file or None,
                archive_password=archive_password,
                progress=lambda done, total, name: GLib.idle_add(self._progress, done, total, name),
            )
            message = f"转换完成：{result.output}，共 {result.page_count} 页"
            if result.warnings:
                message += f"，已跳过 {len(result.warnings)} 项"
            GLib.idle_add(self._finished, message, list(result.warnings))
        except ArchivePasswordRequired:
            GLib.idle_add(self._ask_archive_password, args, False)
        except ArchivePasswordError:
            GLib.idle_add(self._ask_archive_password, args, True)
        except Exception as exc:
            GLib.idle_add(self._finished, f"转换失败：{exc}", [])

    def _ask_archive_password(self, args, invalid: bool) -> bool:
        dialog = Gtk.Dialog(title="输入压缩包密码", transient_for=self, flags=0)
        dialog.add_button("取消", Gtk.ResponseType.CANCEL)
        dialog.add_button("继续", Gtk.ResponseType.OK)
        dialog.set_default_response(Gtk.ResponseType.OK)
        content = dialog.get_content_area()
        content.set_spacing(8)
        message = "请输入 ZIP/UVZ 压缩包密码。"
        if invalid:
            message = "密码错误，请重新输入 ZIP/UVZ 压缩包密码。"
        label = Gtk.Label(label=message)
        label.set_xalign(0)
        label.set_line_wrap(True)
        content.pack_start(label, False, False, 0)
        entry = Gtk.Entry()
        entry.set_visibility(False)
        entry.set_activates_default(True)
        entry.set_hexpand(True)
        content.pack_start(entry, False, False, 0)
        dialog.add_button("加载密码本", Gtk.ResponseType.APPLY)
        dialog.show_all()
        response = dialog.run()
        password = entry.get_text()
        dialog.destroy()
        if response == Gtk.ResponseType.OK:
            self.status.set_text("正在验证压缩包密码…")
            threading.Thread(target=self._convert_worker, args=(args, password), daemon=True).start()
        elif response == Gtk.ResponseType.APPLY:
            self._choose_password_file(args)
        else:
            self._finished("已取消转换", [])
        return False

    def _choose_password_file(self, args) -> None:
        dialog = Gtk.FileChooserDialog(
            title="选择密码本",
            parent=self,
            action=Gtk.FileChooserAction.OPEN,
            buttons=("取消", Gtk.ResponseType.CANCEL, "打开", Gtk.ResponseType.OK),
        )
        filter_text = Gtk.FileFilter()
        filter_text.set_name("文本密码本")
        filter_text.add_pattern("*.txt")
        filter_text.add_pattern("*.dict")
        filter_text.add_pattern("*.lst")
        dialog.add_filter(filter_text)
        response = dialog.run()
        filename = dialog.get_filename() if response == Gtk.ResponseType.OK else None
        dialog.destroy()
        if filename:
            self._password_book_cancel.clear()
            threading.Thread(target=self._password_book_worker, args=(args, filename), daemon=True).start()
        else:
            GLib.idle_add(self._ask_archive_password, args, False)

    def _password_book_worker(self, args, filename: str) -> None:
        try:
            passwords = self._read_password_book(filename)
            if not passwords:
                raise ValueError("密码本中没有可用密码")
            source = args[0]
            total = len(passwords)
            for index, password in enumerate(passwords, 1):
                if self._password_book_cancel.is_set():
                    GLib.idle_add(self._password_book_cancelled)
                    return
                GLib.idle_add(self._password_book_progress, index, total)
                try:
                    validate_archive_password(source, password)
                except ArchivePasswordError:
                    continue
                GLib.idle_add(self._password_book_found, args, password)
                return
            GLib.idle_add(self._password_book_failed, args, total)
        except Exception as exc:
            GLib.idle_add(self._password_book_error, args, str(exc))

    @staticmethod
    def _read_password_book(filename: str) -> list[str]:
        path = Path(filename)
        raw = path.read_bytes()
        text = None
        for encoding in ("utf-8-sig", "gb18030", "big5"):
            try:
                text = raw.decode(encoding)
                break
            except UnicodeDecodeError:
                continue
        if text is None:
            raise ValueError("无法读取密码本，请使用 UTF-8、GB18030 或 Big5 编码")
        passwords = []
        seen = set()
        for line in text.splitlines():
            password = line.strip("\r\n")
            if password and password not in seen:
                passwords.append(password)
                seen.add(password)
        return passwords

    def _password_book_progress(self, index: int, total: int) -> bool:
        self.status.set_text(f"正在尝试密码本：{index}/{total}")
        self.progress.set_fraction(index / total)
        self.progress.set_text(f"密码本 {index}/{total}")
        return False

    def _password_book_found(self, args, password: str) -> bool:
        self.status.set_text("已找到正确密码，正在继续转换…")
        threading.Thread(target=self._convert_worker, args=(args, password), daemon=True).start()
        return False

    def _password_book_failed(self, args, total: int) -> bool:
        self._finished(f"密码本中未找到正确密码（已尝试 {total} 个）", [])
        return False

    def _password_book_error(self, args, message: str) -> bool:
        self._finished(f"密码本读取失败：{message}", [])
        return False

    def _password_book_cancelled(self) -> bool:
        self._finished("已取消密码本尝试", [])
        return False

    def _progress(self, done: int, total: int, name: str) -> bool:
        if total:
            self.progress.set_fraction(done / total)
            display_name = _display_text(name)
            self.progress.set_text(f"{done}/{total}  {display_name}")
            self.status.set_text(f"正在处理：{display_name}" if done else display_name)
        else:
            display_name = _display_text(name)
            self.progress.pulse()
            self.progress.set_text(display_name)
            self.status.set_text(display_name)
        return False

    def _finished(self, message: str, warnings: list[str] | None = None) -> bool:
        self._busy = False
        self.convert_button.set_sensitive(True)
        self.status.set_text(message)
        if message.startswith("转换完成"):
            self.progress.set_fraction(1)
            self.progress.set_text("完成")
        else:
            self.progress.set_text("失败")
        if warnings:
            dialog = Gtk.MessageDialog(
                transient_for=self,
                flags=0,
                message_type=Gtk.MessageType.WARNING,
                buttons=Gtk.ButtonsType.CLOSE,
                text=f"已跳过 {len(warnings)} 个页面",
            )
            dialog.format_secondary_text("\n".join(warnings[:20]))
            dialog.run()
            dialog.destroy()
        return False


def run_gui() -> int:
    GLib.set_prgname(APP_ID)
    GLib.set_application_name(APP_NAME)
    if sys.platform == "darwin":
        screen = Gdk.Screen.get_default()
        if screen is not None:
            provider = Gtk.CssProvider()
            provider.load_from_data(b"* { font-family: 'PingFang SC', sans-serif; }")
            Gtk.StyleContext.add_provider_for_screen(
                screen, provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
            )
    _set_default_icon()
    window = ConverterWindow()
    window.show_all()
    Gtk.main()
    return 0
