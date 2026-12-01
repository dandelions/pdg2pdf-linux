# macOS 发行版

`build-app.sh` 使用 PyInstaller 构建图形应用，并使用 `hdiutil` 生成 `.dmg` 文件。

脚本需要在 macOS 上执行，并要求 Homebrew 提供 GTK3、GObject Introspection 和 DjVuLibre：

```bash
brew install gtk+3 gobject-introspection djvulibre
packaging/macos/build-app.sh
```

输出文件默认位于 `dist/pdg2pdf-<version>-macos-<architecture>.dmg`。

GitHub Actions 当前使用 Apple Silicon macOS runner 构建 `.dmg`。应用使用 macOS 系统自带的 PingFang SC 中文字体，不需要下载或安装额外字体；用户打开 `.dmg` 后把 `pdg2pdf.app` 拖到“应用程序”文件夹即可安装。
