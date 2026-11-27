# Debian Xray REALITY Skill

[English](README.en.md)

把一台新的 Debian 13 VPS 配成 Xray VLESS + REALITY 节点，并生成 Windows、macOS、Linux、iOS 和 Android 可使用的 Clash Mi 配置。Skill 也可用于排查已有节点的连接问题。

## 能做什么

- 更新 APT 索引，校验官方 Xray-core 发布包的 SHA-256，部署 VLESS + REALITY + XTLS Vision。
- 检查内核原生 BBR，设置并验证 `bbr` 和默认队列 `fq`。用 systemd 管理 Xray。
- 可选为新 VPS 启用独立的 nftables 入站规则，保留 SSH 端口并放行节点端口。已有防火墙由原管理工具维护。
- 在 VPS 生成节点凭据，从 VLESS 链接生成可本地导入的 YAML，并验证客户端 HTTPS 和出口 IP。

## 安装到 Codex

克隆仓库后，在该目录打开 Codex 即可调用 `$debian-xray-reality`。如需在其他项目使用，把完整的技能文件夹复制到用户技能目录。 [Codex 技能目录说明](https://learn.chatgpt.com/docs/build-skills#where-codex-loads-local-skills)

```text
git clone https://github.com/saigula/debian-xray-reality-skill.git
cd debian-xray-reality-skill
```

**macOS / Linux 终端**

```bash
skill_dest="$HOME/.agents/skills/debian-xray-reality"
mkdir -p "$(dirname "$skill_dest")"
if [ ! -e "$skill_dest" ] && [ ! -L "$skill_dest" ]; then
  cp -R .agents/skills/debian-xray-reality "$skill_dest"
fi
```

**Windows PowerShell**

```powershell
$skillDest = Join-Path $HOME '.agents\skills\debian-xray-reality'
if (Test-Path -LiteralPath $skillDest) { throw 'The skill folder already exists.' }
New-Item -ItemType Directory -Path (Split-Path -Parent $skillDest) -Force | Out-Null
Copy-Item -LiteralPath '.\.agents\skills\debian-xray-reality' -Destination $skillDest -Recurse
```

也可从 [GitHub Releases](https://github.com/saigula/debian-xray-reality-skill/releases/latest) 下载技能 ZIP。首次安装复制完整文件夹，更新前可先备份旧版本。

> 用 $debian-xray-reality 部署我的 Debian 13 VPS，监听 TCP 443，验证 BBR，并保留 SSH 访问。给我的 Windows、Mac、Linux 电脑和手机生成可导入 Clash Mi 的配置。

## 在 VPS 上部署

服务器端需要 Debian 13（amd64 或 arm64）、systemd、Python 3.11+、原生 BBR 和管理权限。从 Windows 可以用 PowerShell + OpenSSH Client 管理 VPS，从 macOS 或 Linux 可以用终端。请仅在自有或获授权的服务器上运行，并提前确认服务商控制台可用。

[部署 VPS 和可选防火墙（含 PowerShell 命令）](.agents/skills/debian-xray-reality/references/deploy.md) · [已有 Xray 的维护与恢复](.agents/skills/debian-xray-reality/references/operations.md)

## 在电脑和手机上连接

把 VLESS 链接交给生成器，然后将输出的 `vps.yaml` 导入各设备。每台设备在 Clash Mi 中选择 **我的配置 → ＋ → 导入配置文件**，选择 **规则** 模式以及 **VPS** 策略组后连接。 [Clash Mi 官方使用手册](https://clashmi.app/guide/)

| 客户端 | 安装与连接 |
| --- | --- |
| **Windows** | 官方提供 x64 安装包和便携 ZIP。用 PowerShell 导出节点并生成 YAML。浏览器可用系统代理，使用 TUN 时以管理员身份启动 Clash Mi，并在核心设置中开启 TUN 和覆写。 [PowerShell 导出步骤](.agents/skills/debian-xray-reality/references/clients.md#windows-powershell) · [Windows TUN FAQ](https://clashmi.app/guide/faq) |
| **macOS** | 用官方 macOS 安装包，按系统提示允许 VPN 配置。先使用默认路由。排查出其他 VPN 或接口冲突后，再生成绑定实际网卡的配置。 [macOS 指南](https://clashmi.app/guide/macos) |
| **Linux 桌面** | 官方 amd64 包提供 `.deb`、`.rpm` 和 AppImage。按发行版选择，导入 YAML 后使用系统代理或依照应用提示启用 TUN。 [Linux 安装指南](https://clashmi.app/guide/linux) |
| **Linux 命令行** | 有 ARM64 或无桌面环境时，可用对应架构的 Mihomo 核心，以普通用户运行本机 HTTP/SOCKS 混合端口，给指定程序使用。 [Mihomo 命令行步骤](.agents/skills/debian-xray-reality/references/clients.md#linux-cli-and-headless-hosts) |
| **iOS / Android** | 私下把 YAML 传到手机，在 Clash Mi 中导入，首次连接时允许系统 VPN 配置。 [官方客户端下载](https://clashmi.app/download) |

连接后打开 [出口检测页](https://1.1.1.1/cdn-cgi/trace)，核对 `ip=` 是否为 VPS 的预期出口，再访问一个普通 HTTPS 域名。电脑和手机可同时使用，共享 VPS 的带宽和流量额度。节点 URI、YAML 和服务器私钥请私下保存。 [各系统验收与排障命令](.agents/skills/debian-xray-reality/references/clients.md#verify-from-each-device)

## 验证和贡献

- GitHub Actions 在 Windows、macOS、Linux 测试配置生成器，包括 Windows 文本编码、含中文和空格的路径及防覆盖。Linux CI 另验证服务端配置和官方 Xray 的回环 REALITY/HTTPS。
- 在 Windows 运行 `py -3 -m unittest discover -s tests -p test_clash_profile.py -v`。macOS/Linux 可运行 `python3 -m unittest discover -s tests -v`。
- 连接验收以实际设备、Mihomo/Xray 版本和网络为准。全新 VPS 的开机行为和公网连通性需要现场验证。提交问题时附上系统、客户端和核心版本，以及脱敏日志。

仓库代码使用 [MIT 许可证](LICENSE)。Xray-core、Mihomo 及 Clash Mi 各自适用其上游许可证。
