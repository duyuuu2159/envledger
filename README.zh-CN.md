# EnvLedger（开发环境指纹与漂移检查）

EnvLedger 是零运行时依赖的 Python 命令行工具。它比较开发工具版本、归一化的 PATH、配置文件是否存在和磁盘容量，帮助定位环境差异，也可用于 CI 漂移检查。

从 0.1.0 升级后请重新采集基线：严格模式的格式已变，瞬时可用磁盘空间不再参与指纹。
显式传入的 `--out` 可原子替换已有的非输入文件。

## 快速开始

请在可信的工作目录和环境中使用 Python 3.12 或更高版本。下列 PowerShell 命令无需激活虚拟环境：

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python -m pip install .
$ledger = ".\.venv\Scripts\envledger.exe"
& $ledger capture --privacy strict --out baseline.json
& $ledger doctor baseline.json
& $ledger capture --privacy strict --out current.json
& $ledger diff baseline.json current.json
```

- `capture` 将 JSON 输出到终端，设置 `--out` 可同时写入文件。加 `--markdown` 只改变终端格式，文件仍是 JSON。
- `diff BASE CURRENT` 比较两份已有快照，不执行版本探测；忽略生成时间、指纹和浮动的剩余空间。`diff` 和 `doctor` 可加 `--markdown` 将终端报告格式化为 Markdown；`doctor --json` 显式选择 JSON，`--out` 始终写 JSON。
- `doctor BASELINE` 采集当前环境后与基线比较。默认沿用基线的隐私模式，也可用 `--privacy` 覆盖。切换模式本身也可能产生差异。
- `diff` 和 `doctor` 返回 `0` 表示一致，`1` 表示有差异，`2` 表示输入或参数无效。`--out` 必须与所有输入文件不同。

## 信任边界和隐私

**请确认 PATH 和当前工作目录可信。** `capture` 和 `doctor` 会运行当前 Python 解释器、`python -m pip --version`，以及由主机解析到的 Node、npm、uv 和 Git 版本命令。EnvLedger 使用固定参数列表并设置超时，但不会验证或隔离这些程序、启动脚本和 Python 导入模块。它们以当前用户的权限执行，可能运行本地代码、写文件或联网。EnvLedger 本身没有遥测或上传功能。若只想比较已有文件，请使用 `diff`。

默认模式保留工具的版本文本和截断后的错误信息，并将用户主目录替换为 `<home>`。`--privacy strict` 对路径字段做稳定哈希，只保留识别出的版本号和通用错误；无法识别的版本记为 `null`。两种模式都会记录归一化的 PATH 和环境变量名，并遮盖疑似敏感的变量名，而不会逐项收集其他环境变量值。

严格模式只影响本次采集，不能保证匿名，也不会清洗传入的旧快照。比较报告可能包含旧快照中的原始数据，分享前请先检查。

[MIT 许可证](LICENSE) · [安全说明](SECURITY.md) · [参与贡献](CONTRIBUTING.md)
