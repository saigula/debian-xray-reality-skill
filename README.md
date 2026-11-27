# Debian Xray REALITY Skill

[English](README.en.md)

把一台新的 Debian 13 VPS 配成 Xray VLESS + REALITY 节点，并为电脑和手机生成可导入 Clash Mi 的配置。Skill 也可用于排查已有节点的连接问题。

## 能做什么

- 刷新 APT 索引，校验 Xray-core 官方发布包的 SHA-256，部署 VLESS + REALITY + XTLS Vision。
- 检查内核原生 BBR，设置并验证 `bbr` 和默认队列 `fq`。用 systemd 管理 Xray。
- 可选启用独立的 nftables 入站规则，保留现有 SSH 端口并放行节点端口。发现已有防火墙时，部署流程交由原规则管理。
- 在服务器生成节点凭据，并把客户链接转换成 Clash Mi 本地 YAML。用 HTTPS 请求和出口 IP 验证连通性。

## 安装到 Codex

克隆仓库后，从仓库目录打开 Codex 就能发现 `$debian-xray-reality`。首次安装到个人技能目录，可执行下面的命令。 [Codex 技能目录说明](https://learn.chatgpt.com/docs/build-skills#where-codex-loads-local-skills)

```bash
git clone https://github.com/saigula/debian-xray-reality-skill.git
cd debian-xray-reality-skill
skill_dest="$HOME/.agents/skills/debian-xray-reality"
mkdir -p "$(dirname "$skill_dest")"
if [ ! -e "$skill_dest" ] && [ ! -L "$skill_dest" ]; then
  cp -R .agents/skills/debian-xray-reality "$skill_dest"
fi
```

也可以从 [GitHub Releases](https://github.com/saigula/debian-xray-reality-skill/releases/latest) 下载 `debian-xray-reality.zip`，把解压得到的技能文件夹放入 `~/.agents/skills/`。

在 Codex 中运行类似的请求，并填入你的真实 VPS 地址、SSH 端口和目标 SNI。SSH 凭据通过本机密钥或交互提示提供。

> 用 $debian-xray-reality 部署我的 Debian 13 VPS，监听 TCP 443，验证 BBR。保留 SSH 访问，并为 Mac 和手机生成 Clash Mi 配置。

## 手动使用

服务器需要 Debian 13（amd64 或 arm64）、systemd、Python 3 和管理权限。脚本面向首次部署。对于已有 Xray 的服务器，可用 [维护说明](.agents/skills/debian-xray-reality/references/operations.md) 检查和升级。

1. [部署 VPS、BBR 和可选防火墙](.agents/skills/debian-xray-reality/references/deploy.md)
2. [导出节点、导入 Clash Mi 和验证出口](.agents/skills/debian-xray-reality/references/clients.md)
3. [备份、更新和故障恢复](.agents/skills/debian-xray-reality/references/operations.md)

手机和电脑可以同时连接，同用 VPS 的带宽与流量额度。节点 URI、真实 YAML 和服务器私钥请私下保存。示例使用文档专用地址与域名。

## 验证和贡献

使用 Python 3.11 或以上运行 `python3 -m unittest discover -s tests -v`。GitHub Actions 用测试数据检查发布包校验、部署回滚和客户端配置生成，再用官方 Xray 核心验证回环 REALITY 握手和 HTTPS 转发。提交问题时附上系统、客户端和核心版本，以及脱敏后的错误日志。

仓库代码使用 [MIT 许可证](LICENSE)。Xray-core、Mihomo 及 Clash Mi 各自适用其上游许可证。
