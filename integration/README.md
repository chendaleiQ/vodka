# Windows 整合版维护

[upstreams.json](upstreams.json) 记录两个提交、Kerosene 发布包的 SHA-256 和整合版版本。启动器与运行时继续使用 VODKA 的构建编号。Kerosene 的 Git 补丁在编译前应用，保留它的原生绘制和键盘、手柄输入。VODKA 主题读取启动器的六套预设和自定义颜色。启动器与游戏界面优先使用 Segoe UI 和 Windows 中文字体。F4 由 ViceHook 排版，F9 和 F10 通过 Windows GDI 读取字形并缓存，缺字时使用内置的 Archivo 和 Noto Sans SC。VODKA 标识保留 Archivo 斜体。各面板按可用空间和 DPI 缩放。

## 简中维护

从启动器进入游戏时，F9、F10 和编译提示读取启动器语言。F4 首次会读取相同语言，旧版自动保存的英语在启动器明确选择简体中文时会迁移。用户在 F4 里手动选过语言后以该选择为准。安装向导根据 Windows 界面语言选择简体中文或英语。

[kerosene-zh.ini](kerosene-zh.ini) 补充上游语言表中缺失的文本，保留模型编号和文件名。更新时测试逐项比较英文界面键和格式占位符。运行包和随附源码使用同一份合并结果。更改 F9 或 F10 文案后，运行 `python -B crates/larp-gpu/src/overlay/bake_chinese.py --check` 验证字形覆盖。新增字形需要用脚本说明中的字体文件、Pillow 和 fonttools 运行 `--font 字体文件路径` 并提交生成的字形表。

## 更新流程

[发布任务](../.github/workflows/integrated.yml) 每六小时检查一次 GitHub Releases。两边任意一边有新版时，任务验证标签、提交和下载摘要，合并 VODKA 的新发布提交，为整合版递增版本。版本文件只允许包含上游原文和本脚本添加的版本信息。上游工作流、整合脚本不参与自动合并。Kerosene 的改动通过补丁跟随新源码，补丁无法应用时应人工检查。

Windows 任务分开运行自动化测试和构建，执行 NSIS 静默安装、覆盖升级和启动器真实 ZIP 替换测试。仅全部成功后才允许发布任务推送候选提交与标签、创建 Release。失败时查看 Actions 日志，在 main 修复后重新运行。已有正式版且只改了本仓库时，手动运行工作流并勾选递增版本。发布前确认两个上游的变更和发布包来源可信。自动化测试不加载游戏，也不能验证实际帧率、游戏兼容性、按键手感和画面。

## 本地构建

使用上游 README 列出的 Windows x64 工具链及 Python 3.11+、Git 和 GitHub CLI。在仓库根目录的干净检出运行以下 PowerShell 命令。输出在 dist/integrated，原版的 build-release.ps1 单独运行不会生成完整的整合包。

```powershell
$pin = Get-Content -Raw integration/upstreams.json | ConvertFrom-Json
$dir = Join-Path $env:TEMP ([guid]::NewGuid().ToString())
$src = Join-Path $dir 'Kerosene'
git -c core.autocrlf=false clone --depth 1 --branch $pin.kerosene.tag https://github.com/ACDevkit/Kerosene.git $src
if ($LASTEXITCODE -or (git -C $src rev-parse HEAD) -ne $pin.kerosene.commit) { throw 'Wrong upstream source' }
python -B integration/test_kerosene.py $src
if ($LASTEXITCODE) { throw 'Patch tests failed' }
git -C $src apply --ignore-space-change "$PWD/integration/kerosene.patch"
if ($LASTEXITCODE) { throw 'Patch conflict' }
& "$src/build.bat"
if ($LASTEXITCODE) { throw 'Plugin build failed' }
gh release download $pin.kerosene.tag -R ACDevkit/Kerosene -p '*-larp.zip' --output "$dir/larp.zip"
./scripts/build-release.ps1 -SkipInstaller
python -B integration/package.py $src "$dir/larp.zip"
```

只从校验过的 Kerosene 发行包取 ViceHook.dll。VODKA 自带的原生模组加载器负责启动它。安装器不附加 XInput 代理、额外 SDL3、独立更新脚本或调试实验室。已有第三方文件不会被自动清理。升级应先关闭游戏，备份自定义设置和改过的内置资源。用户的 settings.ini、额外模组、存档、键位和缓存不在发布文件列表内。模组被停用时按原有 .disabled 或 .off 文件名替换。

## 许可与来源

本分叉保留 [VODKA 的 GPL-3.0-or-later](../LICENSE)，对应源码位于每次发布的 Git 标签。基于 MIT 的 Kerosene 的修改源码和构建脚本附在 Kerosene-source.zip，原始项目由 ACDevkit 维护。ViceHook 取自该版本的 larp 包。安装目录下的 licenses 文件夹包含 Kerosene、ViceHook、Archivo 和 Noto Sans SC 的许可和第三方说明。感谢 KLVS and Z-ROX 的研究成果，完整署名见 THIRD-PARTY.txt。项目与游戏发行商无隶属关系。
