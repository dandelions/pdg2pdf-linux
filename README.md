# pdg2pdf

Linux 原生 PDG 转 PDF 工具，提供命令行和 GTK3 图形界面。转换核心为纯 Python，不依赖 Wine。

## 支持格式

- 伪 PDG：文件内容实际为 JPEG、PNG、BMP、TIFF 或 GIF，只是扩展名为 `.pdg`
- 标准 HH 容器 PDG：包括 JPEG、PNG、BMP、DjVu 等页面载荷
- 早期历史版本加密 PDG：Type 1-5、11-1C、A0-AF
- 输入目录、ZIP 或 UVZ 书包（UVZ 是 ZIP 容器，可直接选择）
- `bookinfo.dat` / `bookInfo.txt` 标题和作者
- `BookContents.dat` 目录书签

无法解码或已损坏的页面会被记录并从输出中跳过，其余页面继续转换；书签页码会按实际输出的页序调整。

对于 DjVu 页面，需要安装 DjVuLibre：

```bash
sudo apt install python3-gi gir1.2-gtk-3.0 djvulibre-bin
python3 -m pip install --user -r requirements.txt pytest
```

## Linux（Debian）

安装 `.deb` 软件包（1.0.6 及更新版本已内置 Python 3.10–3.14 的私有依赖）：

```bash
sudo apt install ./pdg2pdf-linux_<版本>_amd64.deb
```

安装后使用以下命令：

```bash
# 命令行转换
pdg2pdf input-book output.pdf
pdg2pdf input-book.zip output.pdf --title "自定义标题"
pdg2pdf input-book.uvz output.pdf
pdg2pdf input-book output.pdf --fixed-width 1200 --dpi 300
pdg2pdf input-book output.pdf --image-format jpeg --jpeg-quality 85
pdg2pdf input-book --export-bookmarks bookmarks.json
pdg2pdf input-book output.pdf --bookmarks-file bookmarks.json

# 启动图形界面
pdg2pdf-gui
```

也可以从应用程序菜单启动 **PDG 转 PDF**。`input-book` 可以是包含 PDG 页面的目录、ZIP 或 UVZ 档案，输出路径省略时默认为同名 `.pdf`。

## macOS

打开发布的 DMG 文件，将 `pdg2pdf.app` 拖入“应用程序”文件夹。安装后启动图形界面：

```bash
open -a pdg2pdf
```

也可以在“应用程序”中双击 **pdg2pdf**。当前 macOS 安装包提供图形界面应用，命令行转换请使用 Linux Debian 版本的 `pdg2pdf` 命令。

图形界面支持选择输入目录或 ZIP、选择输出文件、设置标题、进度显示和后台转换。打开带密码的 ZIP/UVZ 时会弹出密码窗口；密码错误可重新输入，也可以点击“加载密码本”选择文本密码本，程序会逐行尝试密码，找到正确密码后继续解压转换。密码本支持 UTF-8、UTF-8 BOM、GB18030 和 Big5 编码，每行一个密码，空行和重复密码会被忽略。

## 发行版

推送到 `main` 后，GitHub Actions 会运行测试并同时构建：

- Debian `.deb` 包
- Apple Silicon macOS `.dmg` 包

当前 GitHub Actions 使用可用的 Apple Silicon macOS runner 构建 `.dmg`。构建成功后，Debian 和 macOS 包会作为同一个 GitHub Release 的附件发布。也可以在 GitHub Actions 页面手动运行该流程。macOS 构建说明见 [packaging/macos/README.md](packaging/macos/README.md)。

## 已知限制

- Type FF 和 6x 等 DRM 绑定格式不属于早期普通加密格式，当前不承诺支持。
- 目录页码依赖来源书包的 `BookContents.dat` 编码；缺失或损坏时仍会生成 PDF，但不生成书签。
