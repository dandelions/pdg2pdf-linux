# macOS 发行版

`build-app.sh` 使用 PyInstaller 构建图形应用，并使用 `hdiutil` 生成 `.dmg` 文件。

脚本需要在 macOS 上执行，并要求 Homebrew 提供 GTK3、GObject Introspection 和 DjVuLibre：

```bash
brew install gtk+3 gobject-introspection djvulibre
packaging/macos/build-app.sh
```

输出文件默认位于 `dist/pdg2pdf-<version>-macos-<architecture>.dmg`。

GitHub Actions 当前使用 Apple Silicon macOS runner 构建 `.dmg`。应用包含 Python 依赖、`ddjvu` 和 Noto Sans CJK SC 中文字体，因此用户不需要另外安装 Python 或中文字体；GTK3 和 DjVuLibre 的动态库会在构建阶段收集进应用包。字体下载设置了超时和重试，下载失败时构建会明确失败，不会无限等待。
