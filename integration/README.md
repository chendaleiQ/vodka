# Windows 整合版维护

[upstreams.json](upstreams.json) 记录两个提交、Kerosene 发布包的 SHA-256 和整合版版本。启动器与运行时继续使用 VODKA 的构建编号。Kerosene 的 Git 补丁在编译前应用，保留它的原生绘制和键盘、手柄输入。VODKA 主题读取启动器的六套预设和自定义颜色。启动器与游戏界面优先使用 Segoe UI 和 Windows 中文字体。F4 由 ViceHook 使用 DirectWrite 排版。F9 和 F10 使用同样的 Segoe UI Semibold、DirectWrite 自动字体回退和灰度抗锯齿，按字符缓存，缺字时使用内置的 Archivo 和 Noto Sans SC。F4 和 F10 共用启动器的 Archivo 斜体标识。不同 Windows 字体包和 WebView 的字距与笔画仍可能不同。各面板按可用空间和 DPI 缩放。

## 界面与按键回放

启动器、F4 的 VODKA 主题与 F10 使用 16 像素正文、14 像素说明和 24 像素标题作为基准。F4 和 F10 以 1920×1080 为基准按可用宽高缩放，F4 保留用户的字号和位置微调。F9 继续尊重性能面板的独立大小设置。其他自选的 Kerosene 皮肤保持原样。

手动运行 [Menu interaction checks](../.github/workflows/ui.yml) 可下载面板画面（PPM）和启动器截图（PNG）。启动器用 Chromium 运行实际前端，模拟本机接口，在 100% 和 125% 下记录操作与浏览器实际选用的字体（launcher-fonts.json）。F4 通过固定版本的 Kerosene 模拟层加载实际菜单、输入处理和绘制代码，在 Windows 用 DirectWrite 重放绘制指令，检查预览、取消、确认和切换。F9 和 F10 在 Windows 上直接导出面板画面，性能数据为测试值，设置和改键使用隔离目录。这些检查不启动游戏，不能验证显卡合成、游戏抢键或玩家电脑的字体回退。

## 简中维护

从启动器进入游戏时，F9、F10 和编译提示读取启动器语言。F4 首次会读取相同语言，旧版自动保存的英语在启动器明确选择简体中文时会迁移。用户在 F4 里手动选过语言后以该选择为准。安装向导根据 Windows 界面语言选择简体中文或英语。

[kerosene-zh.ini](kerosene-zh.ini) 补充上游语言表中缺失的文本，保留模型编号和文件名。更新时测试逐项比较英文界面键和格式占位符。运行包和随附源码使用同一份合并结果。更改 F9 或 F10 文案后，运行 `python -B crates/larp-gpu/src/overlay/bake_chinese.py --check` 验证字形覆盖。新增字形需要用脚本说明中的字体文件、Pillow 和 fonttools 运行 `--font 字体文件路径` 并提交生成的字形表。

## 更新流程

1.0.4 引入 VODKA 0.7.2 和新版启动器。旧更新器会跳过四种着色器绑定文件。新启动器只在同目录的核心构建编号和对应 DXIL 内容均匹配时补齐缺失的文件，跳过自定义文件和链接。Windows 打包测试会从实际发布包中移除这四类文件，验证恢复结果逐字节相同，并再次运行确认无重复写入。后续版本正常通过 ZIP 安装完整绑定文件。

腾讯云的 [systemd 定时器](cloud/vodka-watch.timer) 每小时第 2、12、22、32、42 和 52 分钟独立检查两个仓库的 GitHub Releases。错过的检查会在服务器恢复后补跑一次。只跟随 `releases/latest`，忽略普通提交、单独的标签、草稿和预发布。Kerosene 名称中带 alpha 但按正式版发布时也会跟进。10 分钟是检查间隔，Windows 编译、安装测试和镜像同步另需时间。

[服务器检查脚本](cloud_watch.py) 对比两个上游正式版、main 中锁定的版本和本仓库已发布版本。有构建在跑时跳过，发现新版或整合版尚未发布时触发 [GitHub 检查工作流](../.github/workflows/upstreams.yml)。同一提交上的同一版本失败后退避一小时。连续两次失败后，服务器等待主分支修复或上游新发布。网络错误和派发请求超时不影响下一轮定时检查。正式发布满 10 分钟后，若镜像任务没有启动、失败或超时，可单独补发镜像任务，后续每小时最多补试一次。已有成功记录、正在同步、人工取消或禁用镜像时会跳过。

[发布任务](../.github/workflows/integrated.yml) 在 GitHub 上验证标签、提交和下载摘要，合并 VODKA 的新发布提交，为整合版递增版本。版本文件只允许包含上游原文、整合版版本信息和验签依赖。上游工作流、整合脚本不参与自动合并。Kerosene 的改动通过补丁跟随新源码，直接应用失败时用新旧两版源码和本地补丁尝试三方合并。

GitHub 保留每小时第 7、17、27、37、47 和 57 分钟的[原生定时检查](https://github.com/chendaleiQ/vodka/actions/workflows/upstreams.yml?query=event%3Aschedule)，以及[备用检查](../.github/workflows/upstream-watch.yml)。仓库变量 `VODKA_WATCH_ENABLED=true` 时，推送备用检查脚本或工作流、手动启动或每小时的原生定时任务均可启动备用检查。环境 `upstream-delay` 只允许 main，必须配置 10 分钟等待，无需密钥。每轮只排入一个后续任务。派发超时或返回 5xx 时先核对是否已有下一轮，再按需重试。仍未成功时照常检查本轮版本，另由恢复任务尝试补排下一轮。可以查看[实际运行记录](https://github.com/chendaleiQ/vodka/actions/workflows/upstream-watch.yml)。备用检查在上次失败一小时后可再次尝试构建。

### 服务器部署与排查

使用带 systemd 加密凭据支持和 Python 3.11+ 的主机。为此仓库单独配置仅含 Actions 读写及默认元数据权限的细粒度 GitHub 令牌。通过安全的标准输入将令牌交给 `systemd-creds encrypt --name=dispatch_token - /etc/credstore.encrypted/vodka-check`。部署时由 root 从已审查的副本执行 [cloud/install.sh](cloud/install.sh)，它会安装两个 Python 文件和两个 systemd 单元，启用定时器并立即检查一次。脚本只向本仓库指定的 Actions 接口发送凭据，只允许在 main 上派发 `upstreams.yml` 和 `mirror.yml`。令牌到期前需要轮换。服务器无需 GitHub CLI、模型密钥或签名私钥。

- 用 `systemctl list-timers vodka-watch.timer` 查看下次检查，用 `journalctl -u vodka-watch.service -n 30` 核对决定和构建编号。手动补查用 `systemctl start vodka-watch.service`。
- 在服务器执行 `python3 -I -B /usr/local/lib/vodka-watch/cloud_watch.py --dry-run` 可以匿名只读演练。实际服务用加密凭据查询工作流状态。
- 停止服务器检查可执行 `systemctl disable --now vodka-watch.timer`。停止 GitHub 备用检查需将变量设为 `false` 并取消等待中的任务。禁用 `upstreams.yml` 后，两种检查都会停止派发。GitHub 备用检查还会在 main 连续 60 天无提交或环境计时异常时停止续排。

Windows 任务分开运行自动化测试和构建，执行 NSIS 静默安装、覆盖升级和启动器真实 ZIP 替换测试。仅全部成功后才允许发布任务推送候选提交与标签、创建 Release。失败时查看 Actions 日志，在 main 修复后重新运行。已有正式版且只改了本仓库时，手动运行工作流并勾选递增版本。发布前确认两个上游的变更和发布包来源可信。自动化测试不加载游戏，也不能验证实际帧率、游戏兼容性、按键手感和画面。

## 自动汉化和界面适配

只有发现上游新版或手动勾选演练时才进入适配流程。没有需要判断的内容时不会请求模型。

- F10 设置名、说明和 F9 指标按实际列宽检查，过长时再精简一次。启动器优先复用同名新设置的短译文。F4 补齐语言表和可识别的菜单文字。检查数字、占位符、特殊标记和字形，缺字时使用校验过的 Noto Sans SC 重新生成字形表。
- 启动器六套预设的 84 项颜色直接同步给 F4、F9 和 F10。新加入的简单 CSS 控件允许模型从现有颜色、圆角、字体和字号中选择。复杂的新控件、动态拼接文本和实际操作手感仍需人工检查。
- 小范围的样式和词条冲突只能选择双方已有的行。保留独立改动，校验键名和顺序。一次合并分别允许最多 16 份启动器语言表和 12 份其他受支持的界面文件。涉及程序逻辑、无法识别的格式或未通过校验时停止本次发布。不会用模型输出执行命令或修改发布脚本。

维护任务从 GitHub Actions Secret `OPENCODE_GO_API_KEY` 调用 [OpenCode Go](https://opencode.ai/docs/console/go/) 的 `muse-ember-1.1-free`。只发送公开界面文案、候选样式或局部冲突数据。官方列明该模型限时免费，数据保留 30 天。每次任务最多发出 48 次请求，包含重试。模型不可用且确需 AI 时停止发布，不切换模型。密钥仅交给适配步骤，Windows 构建、发布任务和玩家端均不需要密钥。

手动运行工作流并勾选「仅演练 AI」可在临时副本中模拟两边同时更新，真实调用模型，验证中文、字形、选项样式、冲突和插件补丁。演练优先于递增版本开关，跳过发布。离线回归可运行 `python3 -B -m unittest discover -s integration -p 'test_*.py'`。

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

### 构建缓存及腾讯云分发

Windows 分开执行测试、核心和 Kerosene 构建。启动器内嵌核心的着色器，等核心和插件传输校验通过后打包。三个 Rust 缓存仅用于依赖，首次构建或工具链变更可能需要重新编译。版本脚本会在上游清单和锁文件上补齐签名验证的两个直接依赖，其余手动修改仍触发保护。

从 1.0.10 开始，Windows 启动器仅通过腾讯云[签名清单](https://codex-reset.opentunnel.asia/vodka-updates/index.json)检查新版本、列出可回退版本和下载更新。启动器验证 Ed25519 签名，按已确认的版本、大小和 SHA-256 校验安装包。网络请求不跟随重定向，临时连接问题会通过 IPv4 重试。从 1.0.11 开始，两次连接均失败时还会用 Windows 系统代理和证书再次访问同一腾讯云地址，网络错误会保留 Windows 错误码。若服务不可用或清单落后，启动器显示错误。旧版客户端可用新版 VODKA-Setup.exe 覆盖安装。

后台仍使用 GitHub Actions 构建并发布。只有 main 可使用 vodka-mirror 环境。发布任务对最新 10 个稳定整合版的版本、大小和文件摘要签名，使用受限的 SSH 会话向腾讯云推送清单和缺少的文件。源站只通过该会话接收文件，验证签名、大小及 SHA-256，所有文件齐全后原子替换清单，再清理过期文件。清单仅列出源站保留的版本。

发布端使用一条 SSH 连接发送签名清单。接收端验签后，为每个缺失的大文件生成一次性传输编号，发布端通过另外 8 条 SSH 连接并行发送分片。每个失败分片可重试一次，接收端按顺序拼接并核对完整文件摘要。小于 1 MiB 的文件和旧版发布脚本仍使用单路传输。

部署时将 [接收脚本](mirror/receive.py) 放在源站的 `/usr/local/lib/vodka-receive.py`，仅 root 能修改，依赖 Python 3.11+ 和 cryptography。专用账号 `vodka-publish` 仅可写入 `/srv/vodka-updates`，使用 root 管理的 authorized_keys 和 `restrict,command="/usr/bin/timeout 1200 /usr/bin/python3 -I /usr/local/lib/vodka-receive.py"`。在对应 TLS 虚拟主机包含 [Nginx 片段](mirror/nginx.conf)。环境密钥为 MIRROR_HOST、MIRROR_KNOWN_HOSTS（别名 vodka-origin）、MIRROR_SSH_KEY 和 MIRROR_SIGNING_KEY（Ed25519 PEM）。密钥不进入安装包和构建任务。变更签名公钥须同步接收端与启动器并安排旧客户端过渡。

上传中断可重跑失败任务。已有正式版时，后续检查若发现镜像缺失或落后，会补传而不重复编译。定时检查还会验证公开清单的签名和最新版本的三个下载地址。[镜像任务](../.github/workflows/mirror.yml) 在发布或定时检查成功后独立运行，不阻塞下一轮编译。手动运行镜像任务可重新核对服务器保留的所有文件。
