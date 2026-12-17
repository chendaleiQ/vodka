// Native errors are English strings (including anyhow context chains), unlike
// UI labels. Translate only known messages and keep technical details intact.
const messages: Record<string, string> = {
  "No saved settings": "找不到已保存的设置。",
  "Unknown graphics adapter": "无法识别显卡。",
  "Unsupported vendor": "不支持该显卡厂商。",
  "Non-UTF8 plan": "启动参数包含无效的 UTF-8 字符。",
  "No working directory": "未指定工作目录。",
  "Missing adapter name": "缺少显卡名称。",
  "Expected a launcher settings directory": "需要指定启动器设置目录。",
  "Cannot safely move the shortcut for verification. The desktop folder must support no-overwrite renames.": "无法安全移动快捷方式进行验证。桌面文件夹必须支持在遇到同名文件时取消重命名。",
  "Checking the desktop shortcut": "无法检查桌面快捷方式",
  "Could not locate the desktop folder": "找不到桌面文件夹",
  "Could not locate the launcher": "找不到启动器",
  "Could not locate the launcher folder.": "找不到启动器所在的文件夹。",
  "Could not locate the launcher.": "找不到启动器。",
  "Could not verify a private runner process group": "无法确认运行程序是否拥有独立的进程组。",
  "Creating a temporary desktop shortcut": "无法创建临时桌面快捷方式",
  "Desktop shortcuts cannot use a launcher path containing %. Move the launcher to a folder without %.": "桌面快捷方式不支持含有 % 的启动器路径。请将启动器移到路径中不含 % 的文件夹。",
  "Driver profiles require Windows": "驱动程序配置文件仅适用于 Windows。",
  "Expected a settings object": "设置数据应为一个对象。",
  "Install xdg-utils to open links and folders": "请安装 xdg-utils，以便打开链接和文件夹。",
  "Invalid process status": "进程状态无效。",
  "Invalid release metadata": "版本发布信息无效。",
  "Invalid release order": "版本列表未按从新到旧的顺序排列。",
  "Invalid runtime folder": "VODKA 核心所在的文件夹无效。",
  "Invalid setting for resolution": "分辨率设置无效。",
  "Invalid signature encoding": "签名编码无效。",
  "Invalid update index": "更新索引无效。",
  "Invalid update index signature": "更新索引的签名无效。",
  "Linux compiler setup is unavailable": "当前无法在 Linux 上配置编译器。",
  "Linux settings import is unavailable": "当前无法导入 Linux 设置。",
  "Linux setup is unavailable": "当前无法运行 Linux 安装程序。",
  "Missing desktop folder": "找不到桌面文件夹。",
  "Missing installation": "找不到安装目录。",
  "Missing launcher folder": "找不到启动器所在的文件夹。",
  "Missing runtime path": "缺少 VODKA 核心路径。",
  "Missing shader path": "缺少着色器路径。",
  "Missing signed digest": "缺少已签名的 SHA-256 校验值。",
  "No pending settings import": "没有待确认的设置导入任务。",
  "No settings to import": "没有可导入的设置。",
  "Opening the desktop shortcut for removal": "无法打开要删除的桌面快捷方式",
  "Opening the target with Explorer": "无法使用文件资源管理器打开目标",
  "Reading the desktop shortcut": "无法读取桌面快捷方式",
  "Releasing the failed launcher restart": "启动器重启失败，无法清理重启凭据",
  "Removing the desktop shortcut": "无法删除桌面快捷方式",
  "Review the Microsoft Windows SDK license and confirm the compiler download": "请阅读 Microsoft Windows SDK 许可协议，并确认下载编译器。",
  "Runner group did not stop after SIGKILL": "发送 SIGKILL 后，运行程序的进程组仍未停止。",
  "Running Linux setup": "无法运行 Linux 安装程序",
  "Saving the desktop shortcut": "无法保存桌面快捷方式",
  "Set HOME to an absolute Linux path": "请将 HOME 设为 Linux 绝对路径。",
  "Signalling the Linux runner group": "无法向 Linux 运行程序的进程组发送信号",
  "Starting the Linux runner": "无法启动 Linux 运行程序",
  "The bundled shader directory escapes this installation": "内置着色器文件夹指向当前安装目录之外的位置。",
  "The desktop folder does not exist.": "桌面文件夹不存在。",
  "The desktop shortcut changed.": "桌面快捷方式已更改。",
  "The desktop shortcut changed. The file was kept.": "桌面快捷方式已更改，已保留该文件。",
  "The desktop shortcut could not be removed. The file was kept.": "无法删除桌面快捷方式，已保留该文件。",
  "The desktop shortcut is customized. Rename it first.": "桌面快捷方式已自定义，请先将其重命名。",
  "The launcher path contains characters unsupported by desktop shortcuts.": "启动器路径中含有桌面快捷方式不支持的字符。",
  "The launcher path must be UTF-8.": "启动器路径必须使用 UTF-8 编码。",
  "The runtime is outside this installation": "VODKA 核心位于当前安装目录之外。",
  "Unexpected mirror asset": "镜像站的更新包与预期不符。",
  "Unexpected update index response": "更新索引的响应与预期不符。",
  "Unknown setting": "无法识别的设置项",
  "Unsupported override": "此设置不支持在启动时覆盖。",
  "VODKA did not finish starting or restarting. Try again.": "VODKA 未能完成启动或重启，请重试。",
  "VODKA is already running. Open its existing window to continue.": "VODKA 已在运行，请打开已有的窗口继续操作。",
  "VODKA needs a graphical desktop session. Open vodka-launcher from your desktop or use bash linux/run.sh --help for command-line options.": "VODKA 需要图形桌面环境。请从桌面启动 vodka-launcher，或运行 bash linux/run.sh --help 查看命令行选项。",
  "Writing the desktop shortcut": "无法写入桌面快捷方式",
  'An update is in progress': '正在更新，请稍候。',
  'Another installation or update is already in progress': '已有安装或更新任务正在进行。',
  'Stop VODKA before installing an update': '请先停止 VODKA，再安装更新。',
  'Runtime installation is in progress': '正在安装运行库。',
  'Cannot install Neural Rendering into a linked directory': '不能将神经渲染组件安装到链接指向的文件夹。',
  'Neural Rendering requires separate runtime directories': '神经渲染组件需要单独的运行库文件夹。',
  'An installation is already in progress': '已有安装任务正在进行。',
  'Stop the current LARP operation before installing runtimes': '请先停止当前操作，再安装运行库。',
  'Unknown link': '无法识别的链接',
  'The Windows folder could not be located': '找不到 Windows 文件夹',
  'Opening the link in your browser': '无法在浏览器中打开链接',
  'Creating the logs folder': '无法创建日志文件夹',
  'Choose a console': '请选择主机型号。',
  'Choose a supported resolution': '请选择支持的分辨率。',
  'Choose a supported DLSS preset': '请选择支持的 DLSS 预设。',
  'Choose a supported DLSS INT8 mode': '请选择支持的 DLSS INT8 模式。',
  'Choose a ray tracing mode': '请选择光线追踪模式。',
  'Choose a supported launcher language': '请选择启动器支持的语言。',
  'Choose a supported game language': '请选择游戏支持的语言。',
  'Mip bias must be a finite number': '纹理层级偏移量必须是有限数值。',
  'Choose a supported shader preparation mode': '请选择支持的着色器准备模式。',
  'Subrender workers must be between 5 and 8': '子渲染线程数必须在 5 到 8 之间。',
  'Stream budget must be a positive number of MB': '资源流送预算必须大于 0 MB。',
  'Card budget must be a positive number of MB': '显存预算必须大于 0 MB。',
  'DirectStorage cache cap is too large': 'DirectStorage 缓存上限过大。',
  'Unknown theme': '无法识别的主题',
  'Select a mods folder': '请选择模组文件夹。',
  'Destination has no parent directory': '目标路径没有上级文件夹。',
  'Key binding cannot be empty': '按键绑定不能为空。',
  'Stick sensitivity must be between 0.005 and 5.0': '摇杆灵敏度必须在 0.005 到 5.0 之间。',
  '1:1 Aim sensitivity must be between 0.00005 and 0.05': '1:1 瞄准灵敏度必须在 0.00005 到 0.05 之间。',
  'Sprint mode must be click, hold, tap, or holda': '冲刺模式只能填 click、hold、tap 或 holda。',
  'Prompts must be auto, keys, xbox, or playstation': '按键提示只能填 auto、keys、xbox 或 playstation。',
  'Vehicle auto-center must be auto, off, or on': '载具镜头自动回正只能填 auto、off 或 on。',

  // Update checks, the previous-version picker, archive verification and rollback.
  'Creating HTTP client for updater': '无法初始化更新程序的网络连接',
  'Release is missing vodka-win64.zip': '此版本缺少 vodka-win64.zip。',
  'Refusing download from an unknown host': '已拒绝从未知来源下载更新。',
  'Release is missing SHA256SUMS.txt — cannot verify update integrity': '此版本缺少 SHA256SUMS.txt，无法验证更新包的完整性。',
  'Refusing checksums from an unknown host': '已拒绝从未知来源下载校验文件。',
  'Reading SHA256SUMS.txt': '无法读取 SHA256SUMS.txt',
  'Unexpected download host': '下载地址的域名与预期不符。',
  'Update archive exceeds size limit': '更新包超过大小限制。',
  'Creating temporary download file': '无法创建临时下载文件',
  'Reading update archive': '无法读取更新包',
  'Update archive exceeded size limit': '下载的更新包超过大小限制。',
  'Writing update archive': '无法写入更新包',
  'Release size differs from the published metadata': '更新包大小与发布信息不符。',
  'Flushing update archive': '无法将更新包写入磁盘',
  'Another update is in progress': '已有更新任务正在进行。',
  'VODKA is closing': 'VODKA 正在关闭。',
  'Could not determine VODKA install directory': '无法确定 VODKA 的安装目录。',
  'Locating current launcher executable': '找不到当前的启动器程序',
  'Reopening downloaded update archive': '无法重新打开下载的更新包',
  'Release is missing shader-replace': '更新包缺少 shader-replace 文件夹。',
  'Missing shader name': '着色器文件缺少名称。',
  'Linked nvidia-od directory': 'nvidia-od 文件夹是链接，无法安全更新。',
  'Invalid nvidia-od directory': 'nvidia-od 文件夹无效。',
  'Choose a stable integrated release such as v1.0.0': '请选择整合版的稳定版本，例如 v1.0.0。',
  'Choose an older integrated VODKA release': '请选择更早的 VODKA 整合版。',
  'Unexpected release host': '版本信息来源与预期不符。',
  'Release response exceeds size limit': '服务器返回的版本信息过大。',
  'Expected a stable release': '需要稳定版。',
  'Unexpected release page': '版本发布页地址与预期不符。',
  'The selected release changed or could not be verified. Check for updates and try again.': '所选版本已变更或无法验证。请重新检查更新，确认版本后再试。',
  'Invalid release asset size': '发布文件大小无效。',
  'Invalid launcher version': '启动器版本号无效。',
  'Not a VODKA executable': '所选文件不是有效的 VODKA 程序。',
  'Conflicting VODKA build IDs': 'VODKA 构建编号冲突。',
  'Missing VODKA build ID': '缺少 VODKA 构建编号。',
  'Invalid integrated release version': '整合版版本号无效',
  'Launcher and runner builds do not match': '启动器与 VODKA 核心的构建版本不一致。',
  'Release requires a launcher': '此版本缺少启动器。',
  'Unexpected legacy runtime': '发现不应包含的旧版运行库。',
  'Missing replacement shaders': '缺少替换着色器。',
  'Opening downloaded ZIP archive': '无法打开下载的 ZIP 压缩包',
  'Reading ZIP entry': '无法读取 ZIP 压缩包中的文件',
  'Downloaded release archive is missing the core executable': '下载的更新包缺少 VODKA 核心程序。',
  'Downloaded VODKA release is missing vodka-launcher.exe': '下载的更新包缺少 vodka-launcher.exe。',
  'Installed file was replaced with a directory': '已安装的文件被替换成了文件夹。',
  'Missing update directory': '找不到更新目录。',
  'Installed file changed during update': '更新期间，已安装的文件发生了变化。',
  'Installed file grew during update': '更新期间，已安装的文件变大了。',
  'Missing launcher directory': '找不到启动器目录。',
  'Missing update path': '缺少更新路径。',
  'Running launcher has been moved': '正在运行的启动器已被移动。',
  'Older launchers cannot read this configuration. Change and save a launcher setting, reopen VODKA, then retry the rollback.': '旧版启动器无法读取当前配置。请修改并保存一项启动器设置，重新打开 VODKA 后再尝试回退版本。',
  'The VODKA path changed. Reopen the launcher before rolling back.': 'VODKA 路径已更改。请重新打开启动器后再回退版本。',
  'Missing VODKA directory': '找不到 VODKA 目录。',
  'Missing plugin directory': '找不到插件目录。',
  'Missing plugin name': '缺少插件名称。',
  'expected value': '缺少有效值',
  'key must be a string': '键名必须是字符串',
  'trailing comma': '末尾多了一个逗号',
  'trailing characters': '末尾有多余字符',
  'EOF while parsing a value': '值不完整',
  'EOF while parsing an object': '对象不完整',
  'EOF while parsing a string': '字符串不完整',
  'EOF while parsing a list': '数组不完整',
  'operation timed out': '操作超时',
  'error decoding response body': '无法解析服务器响应',
  'The system cannot find the file specified.': '系统找不到指定的文件。',
  'The system cannot find the path specified.': '系统找不到指定的路径。',
  'Access is denied.': '访问被拒绝。',
  'The process cannot access the file because it is being used by another process.': '文件正被其他程序占用，无法访问。',
  'There is not enough space on the disk.': '磁盘空间不足。',

  'Choose a local folder, not a drive root': '请选择本机文件夹，不能直接选择磁盘根目录。',
  'Choose a local drive path': '请选择本机磁盘上的路径。',
  'Select vodka.exe first': '请先选择 vodka.exe。',
  'Select an existing runner executable': '请选择现有的 VODKA 核心程序。',
  'Choose an existing mods folder': '请选择已有的模组文件夹。',
  'Choose a user mods folder outside system directories': '请选择系统目录以外的个人模组文件夹。',
  'Choose a dedicated mods folder outside runtime, data and system folders': '请选择独立的模组文件夹，避开运行库、数据和系统目录。',
  'Choose a separate mods folder outside the runner and game directories': '请选择独立的模组文件夹，避开 VODKA 核心和游戏目录。',
  'Invalid file name in mods folder': '模组文件夹中存在无效文件名。',
  'Mod disappeared during scan. Refresh the list.': '扫描期间模组已被移除。请刷新列表。',
  'Extra mods folder': '额外模组文件夹',
  'Default mods folder': '默认模组文件夹',
  'VISE proxy is missing': '缺少 VISE 代理文件。',
  'Missing VISE installer file list': '缺少 VISE 安装程序的文件清单。',
  'The VISE installer does not claim this proxy': 'VISE 安装清单中没有此代理文件。',
  'Missing VISE file list': '缺少 VISE 文件清单。',
  'Missing VISE proxy hash': '缺少 VISE 代理文件的哈希值。',
  'Multiple xinput1_4 proxies are present. Resolve the conflict first.': '检测到多个 xinput1_4 代理文件。请先解决冲突。',
  'Expected a relative VISE folder': 'VISE 文件夹必须使用相对路径。',
  'VISE needs a subfolder': 'VISE 需要一个子文件夹。',
  'vise.ini is not UTF-8': 'vise.ini 未使用 UTF-8 编码。',
  'Invalid NUL in vise.ini': 'vise.ini 中存在无效的空字符。',
  'Expected key = value in vise.ini': 'vise.ini 应使用「键 = 值」格式。',
  'Invalid enable_luau_watch in vise.ini': 'vise.ini 中的 enable_luau_watch 值无效。',
  'Folder disappeared. Refresh and try again.': '文件夹已被移除，请刷新后重试。',
  'No extra mods folder selected': '尚未选择额外模组文件夹。',
  'VISE is not installed': '尚未安装 VISE。',
  'Unknown mods folder': '无法识别的模组文件夹。',
  'Missing parent folder': '找不到上级文件夹。',
  'File disappeared. Refresh and try again.': '文件已被移除，请刷新后重试。',
  'Not in a managed mods folder': '此文件不在受管理的模组文件夹中。',
  'Mod no longer listed. Refresh and try again.': '此模组已不在列表中，请刷新后重试。',
  'Multiple copies of this mod exist in the same folder': '同一文件夹中存在此模组的多个副本。',
  'Mod state changed. Refresh and try again.': '模组状态已更改，请刷新后重试。',
  'VISE state changed. Refresh and try again.': 'VISE 状态已更改，请刷新后重试。',
  'Unknown VISE item kind': '无法识别的 VISE 项目类型。',
  'VISE item no longer listed. Refresh and try again.': '此 VISE 项目已不在列表中，请刷新后重试。',
  'Multiple copies of this VISE item exist': '存在此 VISE 项目的多个副本。',
  'VISE item state changed. Refresh and try again.': 'VISE 项目状态已更改，请刷新后重试。',
  'Backing up saves before installing the update': '安装更新前备份存档失败',
  'Stop the current operation before changing saves.': '请先停止当前操作，再更改存档。',
  'Saves changed. Review the import again.': '存档已更改，请重新确认要导入的存档。',
  'Backup already exists. Please retry.': '备份已存在，请重试。',
  'Invalid save backup ID': '存档备份 ID 无效。',
  'no complete committed save version': '找不到完整保存的存档版本。',
  'Missing destination drive': '找不到目标磁盘。',
  'Copying the saves': '无法复制存档',
  'Checking the current saves': '无法检查当前存档',
  'Installing the imported saves': '无法安装导入的存档',
  'File exceeds the download limit': '文件超过下载大小限制。',
  'Opening the runtime archive': '无法打开运行库压缩包',
  'Unknown runtime package': '无法识别的运行库包。',
  'Choose at least one runtime file': '请至少选择一个运行库文件。',
  'Missing file name': '缺少文件名。',
  'The LARP executable needs a parent directory': '核心程序所在的文件夹无效。',
  'Checking the key bindings file (Settings -> Keybinds)': '无法检查按键绑定文件（设置 → 按键绑定）',
  'Key bindings file (Settings -> Keybinds)': '按键绑定文件（设置 → 按键绑定）',
  'An operation is already running': '已有操作正在进行，请稍候。',
  'Stopping vodka.exe': '无法停止 vodka.exe',
  'NVIDIA profile requires an NVIDIA GPU.': '应用 NVIDIA 配置需要 NVIDIA 显卡。',
  'Starting vodka.exe': '无法启动 vodka.exe',
  'shader-replace is already clean.': 'shader-replace 中没有需要清理的文件。',

  // Preserve fault codes, file names and the original troubleshooting steps.
  'Shader preparation crashed (0xC0000005). Click Prepare Shaders again: finished shaders are kept, so it continues where it stopped. If it keeps crashing, update your GPU driver, set your Windows pagefile to System Managed, and close other heavy apps.': '着色器准备时崩溃（0xC0000005）。已完成的着色器会保留，再次点击「准备着色器」即可继续。如果反复崩溃，请更新显卡驱动，将 Windows 页面文件设为由系统管理，并关闭其他占用大量资源的程序。',
  '30-Second Hang Watchdog (0xC0000005): A game frame or shader/pipeline compile stalled for over 30s. Click Play again — compiled shaders are already saved. If it happens mid-game, close heavy background apps and check crashes.log.': '游戏画面或着色器、管线编译卡住超过 30 秒（0xC0000005）。已编译的着色器已保存，请再次点击「开始游戏」。如果游玩时遇到此问题，请关闭占用大量资源的后台程序并查看 crashes.log。',
  'Crash (0xC0000005 in NVIDIA / Frame Gen driver): Try turning off Built-in MFG-Unlocker or Frame Generation, and update your NVIDIA driver.': 'NVIDIA 或帧生成驱动崩溃（0xC0000005）。请尝试关闭内置 MFG-Unlocker 或帧生成，并更新 NVIDIA 驱动。',
  'Crash (0xC0000005 inside game code): Check that your Windows pagefile is System Managed (at least 2x RAM) and verify your game .rpf files are not corrupted.': '游戏代码崩溃（0xC0000005）。请检查 Windows 页面文件是否由系统管理（至少为内存的两倍），并确认游戏的 .rpf 文件未损坏。',
  'Crash (0xC0000005 access violation): Try disabling Built-in MFG-Unlocker in Settings -> Upscaling, ensure Windows pagefile is System Managed, and check crashes.log in Open Logs Folder.': '访问冲突导致崩溃（0xC0000005）。请尝试在设置中关闭内置 MFG-Unlocker，确认 Windows 页面文件由系统管理，再打开日志文件夹查看 crashes.log。',
  'Game Assertion (0x80000003): Missing data\\ttdb\\graphics\\ttdb_graphics.ttpf in your game folder. Re-verify your game dump.': '游戏断言失败（0x80000003）。游戏文件夹中缺少 data\\ttdb\\graphics\\ttdb_graphics.ttpf，请重新校验游戏文件。',
  'Game Assertion (0x80000003): Missing or corrupted appdata0.rpf. Ensure game_scarlett_master.exe is in the same folder as your .rpf files.': '游戏断言失败（0x80000003）。appdata0.rpf 缺失或损坏。请确认 game_scarlett_master.exe 与 .rpf 文件在同一文件夹中。',
  'Game assertion at +0x2219650 (0x80000003). If you use Native/DLAA on Series S, try Quality or Performance. Otherwise check crashes.log for details.': '游戏在 +0x2219650 处断言失败（0x80000003）。如果正在使用 Series S 和原生分辨率（DLAA），请尝试质量或性能模式。其他情况请查看 crashes.log。',
  'Game Assertion (0x80000003): Corrupted or truncated .rpf archive in your game folder. Re-copy your game files.': '游戏断言失败（0x80000003）。游戏文件夹中的 .rpf 文件已损坏或不完整，请重新复制游戏文件。',
  '30-Second Hang Watchdog (0x80000003): First-time shader/pipeline compile took over 30s. Simply click Play again — compiled shaders are already saved!': '首次编译着色器或管线超过 30 秒（0x80000003）。已编译的着色器已保存，请再次点击「开始游戏」。',
  'Game Assertion / Breakpoint (0x80000003): Check data\\7952987A\\crashes.log for the +0x offset, or verify your game files.': '游戏断言失败或触发断点（0x80000003）。请在 data\\7952987A\\crashes.log 中查看 +0x 偏移量，或校验游戏文件。',
  'Unsupported GPU (exit 78): Your GPU does not support DirectX 12 Hardware Ray Tracing (DXR), which the game requires (RTX 20-series / RX 6000-series or newer).': '显卡不受支持（退出码 78）。游戏需要 DirectX 12 硬件光线追踪（DXR）支持，请使用 RTX 20 系列、RX 6000 系列或更新的显卡。',
  'Direct3D 12 reported an invalid SDK configuration (0x887E0003). Check the Agility SDK in Runtimes.': 'Direct3D 12 报告 SDK 配置无效（0x887E0003）。请在「运行库」中检查 Agility SDK。',
  'Update your GPU driver, try with Frame Generation and Built-in MFG-Unlocker off, and click Play again. If it keeps happening, report it on GitHub with your logs (Logs -> Open Logs Folder).': '请更新显卡驱动，尝试关闭帧生成和内置 MFG-Unlocker，再点击「开始游戏」。如果仍然出现此问题，请在 GitHub 上反馈并附上日志（日志 → 打开日志文件夹）。',
  'The GPU driver reset: update your graphics driver, use Series S on 8 GB cards, and close browsers and overlays.': '显卡驱动已重置。请更新显卡驱动，关闭浏览器和叠加层。显存为 8 GB 时请使用 Series S。',
  'Windows ran out of memory: set your pagefile to System Managed and close other heavy apps.': 'Windows 内存不足。请将页面文件设为由系统管理，并关闭其他占用大量资源的程序。',
  'It came from DLSS / Frame Generation: turn off Built-in MFG-Unlocker or Frame Generation and update your NVIDIA driver.': '错误来自 DLSS 或帧生成。请关闭内置 MFG-Unlocker 或帧生成，并更新 NVIDIA 驱动。',
}

const formatted: readonly [RegExp, string][] = [
  [/^(.+)\. Could not put back (.+) \((.+)\)$/, '$1。无法还原 $2（$3）。'],
  [/^Invalid theme color (.+)$/, '主题颜色无效：$1'],
  [/^Unknown setting (.+)$/, '未知设置项：$1'],
  [/^(\w+) is a launch setting$/, '$1 是启动选项，请在启动设置中修改。'],
  [/^(.+) is a file$/, '$1 是文件，请选择文件夹。'],
  [/^Invalid hex virtual key code: (.+)$/, '十六进制虚拟键码无效：$1'],
  [/^Virtual key code must be between 0x01 and 0xFE: (.+)$/, '虚拟键码必须在 0x01 至 0xFE 之间：$1'],
  [/^Unsupported key binding: (.+)$/, '不支持的按键绑定：$1'],
  [/^bindings\.ini line (\d+): expected Key = Value$/, 'bindings.ini 第 $1 行应使用「键 = 值」格式。'],
  [/^bindings\.ini line (\d+): invalid key$/, 'bindings.ini 第 $1 行的按键无效'],
  [/^bindings\.ini line (\d+): invalid (\w+)$/, 'bindings.ini 第 $1 行的 $2 值无效'],
  [/^Unknown keybind action '(.+)'$/, '无法识别的按键操作：$1'],
  [/^SHA256SUMS\.txt download returned HTTP (.+)$/, '下载 SHA256SUMS.txt 失败，服务器返回 HTTP $1。'],
  [/^SHA256SUMS\.txt did not contain a SHA-256 entry for (.+)$/, 'SHA256SUMS.txt 中找不到 $1 的 SHA-256 校验值。'],
  [/^Update download returned HTTP (.+)$/, '更新包下载失败，服务器返回 HTTP $1。'],
  [/^SHA-256 mismatch for (.+): expected (\S+), got (\S+)$/, '$1 的 SHA-256 校验失败。预期值为 $2，实际值为 $3。'],
  [/^VODKA v([\d.]+) is already up to date$/, 'VODKA v$1 已是最新版本。'],
  [/^(v[\d.]+) is missing (.+)$/, '版本 $1 缺少 $2。'],
  [/^Ambiguous release asset (.+)$/, '发布文件 $1 的名称不唯一或大小写不符。'],
  [/^Unexpected (.+) URL for (v[\d.]+)$/, '版本 $2 中 $1 的下载地址与预期不符。'],
  [/^Downloaded launcher does not report version (.+)$/, '下载的启动器版本与 $1 不符。'],
  [/^Invalid bundled plugin: (.+)$/, '内置插件无效：$1'],
  [/^Missing or empty integrated release file: (.+)$/, '整合版文件缺失或为空：$1'],
  [/^Duplicate release entry (.+)$/, '更新包中存在重复文件：$1'],
  [/^Unsupported shader file (.+)\. Extract the complete release manually\.$/, '不支持的着色器文件：$1。请手动解压完整的发布包。'],
  [/^Invalid shader file (.+)$/, '着色器文件无效：$1'],
  [/^Orphaned shader file (.+)$/, '着色器文件缺少对应的 DXIL 文件：$1'],
  [/^Moving stale shader (.+)$/, '无法移动旧版着色器文件：$1'],
  [/^Archive member (.+) exceed(?:s|ed) size limit$/, '压缩包中的文件超过大小限制：$1'],
  [/^Empty executable in update: (.+)$/, '更新包中的可执行文件为空：$1'],
  [/^Refusing to replace a linked path: (.+)$/, '无法替换链接指向的路径：$1'],
  [/^Not a directory: (.+)$/, '此路径不是文件夹：$1'],
  [/^Not a regular file: (.+)$/, '此路径不是普通文件：$1'],
  [/^A launcher backup already exists at (.+)\. Close all VODKA windows, wait for the old launcher to exit, then reopen VODKA and retry\.$/, '$1 已有启动器备份。请关闭所有 VODKA 窗口，等旧启动器退出后再重新打开 VODKA 并重试。'],
  [/^Could not protect (.+) from startup cleanup \((.+)\)\. Copy it before reopening (.+)$/, '无法阻止启动时清理 $1（$2）。请在重新打开 $3 前复制此文件。'],
  [/^Not a plugin file: (.+)$/, '此文件不是插件：$1'],
  [/^Conflicting enabled or disabled plugin copies: (.+)$/, '发现重复的插件文件（含已禁用的副本）：$1'],
  [/^error sending request for url \((.+)\)$/, '发送网络请求失败（$1）'],
  [/^Linked paths cannot be managed: (.+)$/, '无法管理链接路径：$1'],
  [/^Unsafe folder path: (.+)$/, '文件夹路径不安全：$1'],
  [/^(.+) is not a directory$/, '$1 不是文件夹。'],
  [/^Choose a dedicated mods folder without runtime files or executables \((.+)\)$/, '请选择不含运行库或可执行文件的独立模组文件夹。检测到 $1。'],
  [/^Invalid mod file: (.+)$/, '无效的模组文件：$1'],
  [/^Invalid or oversized (.+)$/, '文件无效或过大：$1'],
  [/^Oversized (.+)$/, '文件过大：$1'],
  [/^Cannot verify (.+) as the VISE proxy\. It was left untouched\.$/, '无法确认 $1 是 VISE 代理文件，已保留原文件。'],
  [/^Unexpected VISE manifest format in (.+)$/, 'VISE 清单格式不符合预期：$1'],
  [/^VISE proxy differs from (.+)$/, 'VISE 代理文件与 $1 中的记录不符。'],
  [/^Invalid VISE folder: (.+)$/, 'VISE 文件夹无效：$1'],
  [/^(.+) already exists$/, '$1 已存在。'],
  [/^Moving (.+) to (.+)\. Close the game and refresh\.$/, '无法将 $1 移到 $2。请关闭游戏后刷新。'],
  [/^Invalid VISE (plugin|script) name$/, 'VISE 插件或脚本名称无效。'],
  [/^Choose a plain copy of your saves without links or special files\. Found (.+)$/, '请选择不含链接或特殊文件的普通存档副本。检测到 $1。'],
  [/^Save changed while copying (.+)$/, '复制期间存档发生了变化：$1'],
  [/^Backup at (.+) is incomplete\. Expected (\d+) slots, found (\d+)\.$/, '备份不完整：$1。应有 $2 个存档位，实际找到 $3 个。'],
  [/^(?:Import|Installing the imported saves) failed \((.+)\)\. Restore your previous saves from (.+)$/, '存档导入失败（$1）。请从 $2 恢复原有存档。'],
  [/^Installing the restored saves failed \((.+)\)\. Restore your previous saves from (.+)$/, '存档还原失败（$1）。请从 $2 恢复原有存档。'],
  [/^(.+) exceeds the download size limit$/, '$1 超过下载大小限制。'],
  [/^(.+) exceeds the file size limit$/, '$1 超过文件大小限制。'],
  [/^Finding (.+) in the runtime archive$/, '运行库压缩包中找不到 $1'],
  [/^(.+) is not a verified file or archive for (.+)$/, '无法将 $1 验证为 $2 的文件或压缩包。'],
  [/^Creating the shader cache directory: (.+)$/, '无法创建着色器缓存目录：$1'],
  [/^The configured shader-replace folder does not exist: (.+)\. Extract the full vodka-win64\.zip archive or fix Shader Replacements in Settings -> Advanced\.$/, '配置的替换着色器文件夹不存在：$1。请完整解压 vodka-win64.zip，或在「设置 → 高级」中更正替换着色器文件夹。'],
  [/^Retired shader file (.+) found\. Restore shader-replace from the matching release\.$/, '发现已停用的着色器文件 $1。请从对应版本的安装包中恢复 shader-replace。'],
  [/^One or more files differ from the bundled shader pack\. Restore the entire shader-replace folder from the matching release\.$/, '部分文件与内置着色器包不符。请从对应版本的安装包中恢复整个 shader-replace 文件夹。'],
  [/^Removing foreign shader file (.+)$/, '无法移除外来着色器文件：$1'],
  [/^Nothing to apply for (.+)$/, '$1 没有需要应用的更改。'],
  [/^GPU failure \((0x[\da-f]+)\)\. Check the driver and see launcher\.log for details\.$/i, '显卡发生错误（$1）。请检查显卡驱动，详情见 launcher.log。'],
]

// Save errors carry a path or slot name. Match individual contexts so a
// following filesystem error can still be translated separately.
const saveContexts: readonly [string, string][] = [
  ['Expected a regular directory at ', '此处应为普通文件夹'],
  ['Backup no longer exists at ', '备份已不存在'],
  ['Incomplete backup at ', '备份不完整'],
  ['Invalid backup record at ', '备份记录无效'],
  ['Backup ID mismatch at ', '备份 ID 不匹配'],
  ['Writing backup record for ', '无法写入备份记录'],
  ['Creating backup at ', '无法创建备份'],
  ['No saves to back up at ', '此处没有可备份的存档'],
  ['No saves at ', '此处没有存档'],
  ['Copying backup from ', '无法复制备份'],
  ['Restoring backup from ', '无法还原备份'],
  ['Installing the restored saves at ', '无法写入还原的存档'],
  ['Installing the imported saves at ', '无法写入导入的存档'],
  ['Preserving the save date on ', '无法保留存档时间'],
  ['Keeping current slot ', '无法保留当前存档位'],
  ['Cannot preserve save slot ', '无法保留存档位'],
]

const operations: Record<string, string> = {
  Reading: '读取', Writing: '写入', Replacing: '替换', Creating: '创建', Opening: '打开',
  Checking: '检查', Copying: '复制', Relaunching: '重新启动', Extracting: '解压',
  Staging: '暂存', 'Backing up': '备份', Installing: '安装', Downloading: '下载',
}
const processKinds: Record<string, string> = {
  Play: '游戏', 'Prepare Shaders': '着色器准备', 'NVIDIA Shader Profile': 'NVIDIA 着色器配置',
}
const failures: readonly [RegExp, string][] = [
  [/^ended unexpectedly$/, '意外结束。'],
  [/^ended with exit code (-?\d+) \((0x[\da-f]+)\)$/i, '已结束，退出码为 $1（$2）。'],
  [/^stopped unexpectedly \(0xC0000409\)\. This code alone does not identify the cause\. Check launcher\.log for the last error \((?:Console|Logs) → Open Logs Folder\)\.$/, '意外停止（0xC0000409）。仅凭此代码无法确定原因。请在「日志 → 打开日志文件夹」中查看 launcher.log 的最后一条错误。'],
  [/^stopped because LLVM ran out of memory \((0x[\da-f]+)\)\. Close heavy apps and check the Windows pagefile\.$/i, '因 LLVM 内存不足而停止（$1）。请关闭占用大量资源的程序，并检查 Windows 页面文件。'],
  [/^stopped because LLVM ran out of memory \((0x[\da-f]+)\)\. Close heavy apps and check RAM and swap in System\.$/i, '因 LLVM 内存不足而停止（$1）。请关闭占用大量资源的程序，并在「系统」中检查内存和交换空间。'],
  [/^stopped after a reported GPU failure \(exit (0x[\da-f]+)\)\. Check launcher\.log for the device error\.$/i, '在显卡报错后停止（退出码 $1）。请查看 launcher.log 中的设备错误。'],
  [/^stopped on an illegal instruction \(0xC000001D\)(?: at (.+))?\. Include your CPU model and launcher\.log in the report \((?:Console|Logs) → Open Logs Folder\)\.$/, '因非法指令而停止（0xC000001D）$1。请在反馈中附上 CPU 型号和 launcher.log（日志 → 打开日志文件夹）。'],
  [/^stopped on an internal VODKA error(.*?): (.+)\. Update VODKA to the latest version; if it still happens, report it on GitHub with your logs \((?:Console|Logs) → Open Logs Folder\)\.$/, '因 VODKA 内部错误而停止$1：$2。请将 VODKA 更新至最新版，如仍然出错，请在 GitHub 上反馈并附上日志（日志 → 打开日志文件夹）。'],
]

// The System check appends a repair note and an optional orphan after the file list.
function shaderMessage(text: string): string | undefined {
  const incomplete = /^Incomplete bundled shader pack \((\d+) missing\)\. Restore shader-replace from the matching VODKA release\.(?: Missing files: (.+))?$/.exec(text)
  if (incomplete) {
    const prefix = '内置着色器包不完整，缺少 ' + incomplete[1] + ' 个文件。请从对应版本的 VODKA 安装包中恢复 shader-replace。'
    if (!incomplete[2]) return prefix
    const files = incomplete[2]
      .replace(/\. Missing declarations were not restored because the shader-replace folder does not match this release's shader pack\./,
        '。shader-replace 文件夹与当前版本的着色器包不匹配，未自动恢复缺失的声明文件。')
      .replace(/\. Missing declarations were not restored because the selected vodka\.exe is (.+?) and this launcher is build (\S+)\. Select vodka\.exe and shader-replace from the same release as this launcher\./,
        (_, runtime: string, launcher: string) => {
          const selected = runtime === 'a runtime without a readable build ID'
            ? '无法读取所选 vodka.exe 的构建编号'
            : '所选 vodka.exe 的版本为 ' + runtime.replace(/\bbuild /, '构建编号 ')
          return '。' + selected + '，当前启动器的构建编号为 ' + launcher + '，未自动恢复缺失的声明文件。请使用与启动器同一版本的 vodka.exe 和 shader-replace。'
        })
      .replace(/ Orphaned sidecar (\S+)\.$/, ' 声明文件 $1 缺少对应的 DXIL 文件。')
    return prefix + '缺失文件：' + files
  }
  const invalid = /^Cannot verify the bundled shader pack \((.+)\)\. Restore the entire shader-replace folder from the matching release\.$/.exec(text)
  if (invalid) {
    const reason = invalid[1].replace(/^Invalid size for (.+)$/, '文件大小无效：$1')
      .replace(/^Incomplete read of (.+)$/, '未能完整读取文件：$1')
      .replace(/^Missing (.+)$/, '缺少文件：$1')
    return '无法验证内置着色器包（' + reason + '）。请从对应版本的安装包中恢复整个 shader-replace 文件夹。'
  }
}

const updateFailures: Record<string, string> = {
  'timed out': '请求超时',
  'connection failed': '连接失败',
  'invalid signed index': '更新清单验证失败',
  'index behind installed version': '清单版本低于已安装版本',
  'version missing': '找不到指定版本',
  'unexpected response': '响应异常',
}

const windowsUpdateFailures: Record<string, string> = {
  '12002': '请求超时',
  '12007': '域名解析失败',
  '12029': '无法建立连接',
  '12030': '连接中断',
  '12175': '安全连接失败',
}

function updateFailure(reason: string): string {
  const windows = /^Windows error (\d+)$/.exec(reason)
  if (windows) return (windowsUpdateFailures[windows[1]] ?? '网络请求失败') + '（Windows ' + windows[1] + '）'
  if (/^HTTP \d{3}$/.test(reason)) return '返回 ' + reason
  return Object.hasOwn(updateFailures, reason) ? updateFailures[reason] : reason
}

function message(text: string, t: (key: string) => string): string | undefined {
  if (Object.hasOwn(messages, text)) return messages[text]
  if (Object.hasOwn(updateFailures, text) || /^Windows error \d+$/.test(text)) return updateFailure(text)
  const update = /^Update check failed \(Tencent Cloud: ([^,)]+)\)$/.exec(text)
  if (update) return '检查更新失败。腾讯云' + updateFailure(update[1]) + '。'
  if (!text.includes(': ')) {
    for (const [prefix, label] of saveContexts) {
      if (text.startsWith(prefix)) return label + '：' + text.slice(prefix.length)
    }
  }
  const shader = shaderMessage(text)
  if (shader) return shader
  const json = /^(.+) at line (\d+) column (\d+)$/.exec(text)
  if (json && !json[1].includes(': ')) return '第 ' + json[2] + ' 行第 ' + json[3] + ' 列：' + (Object.hasOwn(messages, json[1]) ? messages[json[1]] : json[1])
  const setting = /^Invalid value for (.+)$/.exec(text)
  if (setting) return '设置值无效：' + t(setting[1])
  const process = /^(Play|Prepare Shaders|NVIDIA Shader Profile) (.+)$/.exec(text)
  if (process) {
    const name = processKinds[process[1]]
    const reason = process[2]
    for (const [pattern, replacement] of failures) {
      if (pattern.test(reason)) return name + reason.replace(pattern, replacement)
    }
    const cpp = /^stopped on an error the game or a graphics component did not handle \(0xE06D7363\)(?:: the game said "(.+)"| (\(.+\)))?\. (.+)$/.exec(reason)
    if (cpp) return name + '因游戏或图形组件未处理的异常而停止（0xE06D7363）'
      + (cpp[1] ? '。游戏提示：「' + cpp[1] + '」' : cpp[2] ?? '') + '。' + (Object.hasOwn(messages, cpp[3]) ? messages[cpp[3]] : t(cpp[3]))
  }
  for (const [pattern, replacement] of formatted) {
    if (pattern.test(text)) return text.replace(pattern, replacement)
  }
  return undefined
}

// The native IPC reply uses ": " between error contexts. Only consume known
// contexts, leaving drive letters, URLs and arbitrary diagnostics untouched.
function translateLine(line: string, t: (key: string) => string): string | undefined {
  const kept = /^(.+)\. Previous shaders retained in (.+)$/.exec(line)
  if (kept) return (translateLine(kept[1], t) ?? kept[1]) + '。旧版着色器已保存在 ' + kept[2]
  const restore = /^(.+)\. Could not restore all files: (.+)\. Backups retained in (.+)$/.exec(line)
  if (restore) return (message(restore[1], t) ?? restore[1]) + '。部分文件未能恢复：' + restore[2] + '。备份保留在 ' + restore[3]
  let prefix = ''
  let rest = line
  while (rest) {
    const exact = message(rest, t)
    if (exact) return prefix + exact
    // "bindings.ini line 12: invalid key" is a context of its own.
    const binding = /^bindings\.ini line \d+: invalid \w+/.exec(rest)
    const separator = rest.indexOf(': ', binding?.[0].length ?? 0)
    if (separator < 0) break
    const part = rest.slice(0, separator)
    const action = /^(Reading|Writing|Replacing|Creating|Opening|Checking|Copying|Relaunching|Extracting|Staging|Backing up|Installing|Downloading) (.+)$/.exec(part)
    const context = message(part, t)
      ?? (action ? '无法' + operations[action[1]] + ' ' + action[2] : undefined)
      ?? (/^(?:VISE|[a-z]:[\\/].+|\\\\.+)$/i.test(part) ? part : undefined)
    if (!context) break
    prefix += context + '：'
    rest = rest.slice(separator + 2)
  }
  const win = /^(.+) \(os error (\d+)\)$/.exec(rest)
  if (win) return prefix + (message(win[1], t) ?? win[1]) + '（系统错误 ' + win[2] + '）'
  return prefix ? prefix + rest : undefined
}

export function nativeText(source: string, t: (key: string) => string): string | undefined {
  if (!source.includes('\n')) return translateLine(source, t)
  const result = source.split('\n').map(line => translateLine(line, t) ?? line).join('\n')
  return result !== source ? result : undefined
}
