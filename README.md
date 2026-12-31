<!-- auto-mas:i18n
{
  "display_name_i18n": {
    "zh_CN": "通用脚本",
    "zh_TW": "通用腳本",
    "en": "General scripts",
    "ja": "汎用スクリプト",
    "de_DE": "Allgemeine Skripte",
    "sv_SE": "Allmänna skript"
  },
  "description_i18n": {
    "zh_CN": "配置并运行本地脚本，支持多账号、日志判定和轮换计划。",
    "zh_TW": "設定並執行本機腳本，支援多帳號、日誌判定和輪替計畫。",
    "en": "Run local scripts with multiple accounts, log checks and rotating schedules.",
    "ja": "複数アカウント、ログ判定、ローテーションに対応したローカルスクリプトを実行します。",
    "de_DE": "Lokale Skripte mit mehreren Konten, Protokollprüfung und wechselnden Zeitplänen ausführen.",
    "sv_SE": "Kör lokala skript med flera konton, loggkontroller och roterande scheman."
  },
  "tags_i18n": {
    "zh_CN": [
      "通用脚本",
      "脚本适配"
    ],
    "zh_TW": [
      "通用腳本",
      "腳本介接"
    ],
    "en": [
      "General scripts",
      "Script adapter"
    ],
    "ja": [
      "汎用スクリプト",
      "スクリプト連携"
    ],
    "de_DE": [
      "Allgemeine Skripte",
      "Skriptadapter"
    ],
    "sv_SE": [
      "Allmänna skript",
      "Skriptadapter"
    ]
  }
}
-->

<h1 align="center">AUTO-MAS · 通用脚本</h1>

<p align="center">把本地脚本加入 AUTO-MAS 的多账号调度队列。</p>

<p align="center">
  <a href="https://github.com/AUTO-MAS-Project/auto-mas-plugin-script-general/stargazers"><img alt="Stars" src="https://img.shields.io/github/stars/AUTO-MAS-Project/auto-mas-plugin-script-general?style=flat-square"></a>
  <a href="https://github.com/AUTO-MAS-Project/auto-mas-plugin-script-general/forks"><img alt="Forks" src="https://img.shields.io/github/forks/AUTO-MAS-Project/auto-mas-plugin-script-general?style=flat-square"></a>
  <a href="https://github.com/AUTO-MAS-Project/auto-mas-plugin-script-general/commits/trunk"><img alt="最近提交" src="https://img.shields.io/github/last-commit/AUTO-MAS-Project/auto-mas-plugin-script-general?style=flat-square"></a>
  <a href="https://github.com/AUTO-MAS-Project/auto-mas-plugin-script-general/graphs/contributors"><img alt="贡献人数" src="https://img.shields.io/github/contributors/AUTO-MAS-Project/auto-mas-plugin-script-general?style=flat-square"></a>
  <a href="https://github.com/AUTO-MAS-Project/auto-mas-plugin-script-general/actions/workflows/ci.yml"><img alt="CI" src="https://img.shields.io/github/actions/workflow/status/AUTO-MAS-Project/auto-mas-plugin-script-general/ci.yml?style=flat-square"></a>
  <a href="https://pypi.org/project/auto-mas-general-adapter/"><img alt="PyPI" src="https://img.shields.io/pypi/v/auto-mas-general-adapter?style=flat-square"></a>
  <a href="https://github.com/AUTO-MAS-Project/auto-mas-plugin-script-general/blob/trunk/LICENSE"><img alt="许可证" src="https://img.shields.io/github/license/AUTO-MAS-Project/auto-mas-plugin-script-general?style=flat-square"></a>
</p>

<!-- maintainers:start -->
**主要负责人**　[@TrivialHe](https://github.com/TrivialHe)
<!-- maintainers:end -->

## 功能介绍

为本地程序设置启动参数、设备绑定和运行时限，再按日志内容判断运行结果、触发推送。多个账号可以分别保存脚本配置，按设定的天数轮换计划。

## 首次使用

1. 在兼容的宿主中启用「通用脚本」，新建托管并选择本地程序。
2. 保存程序路径、启动参数和游戏绑定，再为账号选择原生配置或配置副本。
3. 先手动运行并核对日志判定结果。需要轮换时，在同一托管下建立计划表，设置轮换天数和换日时间。

### 从内置版本升级

- 使用已移除内置 General、支持托管所属计划的配套宿主。升级时宿主按版本清单和现有配置补装插件，保留托管、账号、计划表与队列标识。
- 继续识别旧的 `GeneralConfig`、`GeneralUserConfig`、`UniversalPlanConfig` 文档。原生配置按文件或目录原样备份，迁移不会解析第三方脚本私有格式。
- 新账号使用脚本原生配置。计划只能绑定到创建它的托管。复制托管后新账号回到固定配置。可修改计划模式、轮换天数与换日时间，已有的每日模板可继续运行。暂不支持按日编辑原生配置。
- 通用脚本仅支持主桌面。选择时间戳或调试规则时，请手动选择当前浏览器所在设备上的日志文件。浏览器逐行读取预览，优先使用 UTF-8，解码失败的行用 GB18030 重试。运行时的日志路径保持不变。
- 统计通知的标题和纯文本跟随桌面端保存的界面语言。未保存语言时使用简体中文。
- 分享模板前请检查提示的路径和参数。模板不携带账号、通知凭据、设备绑定或计划内容。

## 问题反馈

遇到问题或有功能建议，请前往 [AUTO-MAS 主仓 Issues](https://github.com/AUTO-MAS-Project/AUTO-MAS/issues) 反馈。

## 参与贡献

先阅读[插件开发与调试](https://doc.auto-mas.top/developer/plugins/fundamentals/develop.html)。插件源码位于 [src](https://github.com/AUTO-MAS-Project/auto-mas-plugin-script-general/tree/trunk/src)，SDK 和第三方依赖见 [pyproject.toml](https://github.com/AUTO-MAS-Project/auto-mas-plugin-script-general/blob/trunk/pyproject.toml)。历次更新见[更新日志](https://github.com/AUTO-MAS-Project/auto-mas-plugin-script-general/blob/trunk/CHANGELOG.md)。

<details>
<summary>开发、测试与发布说明</summary>

### 接口与迁移

- 宿主按需安装通用脚本。存量升级时，根据活动托管或计划表补装。使用新账号默认的原生配置不影响旧账号，旧账号缺少来源字段时仍按独立配置处理。
- 托管表单在根目录变更时需要一起保存关联路径，并保护排队保存期间的输入。账号页使用宿主草稿，支持快捷键保存和离页提交。计划设置按字段提交。分享模板前先保存当前表单。
- 面板文案随包提供。模板检查、上传、项目转换和规则调试使用面板请求。宿主创建向导调用 `general.template.v1.import`，面板通过文件选择器预览日志。仅旧客户端的本机日志预览接口经过宿主鉴权后调用 `general.logs.v1.preview`。
- 配置、任务流程和通知优先使用 SDK 的公共入口。旧格式迁移、进程窗口、历史记录和部分任务助手仍使用 `auto_mas_core.host` 兼容接口，需与宿主 SDK 一起验证。
- 统计通知暂时从桌面端私有的 `config/frontend_config.json` 读取语言，读取失败时使用默认文案。这是通用脚本迁移的兼容措施。待 SDK 提供本地化统计文案后，移除该读取逻辑和重复词条。

### 本地验证

在 `frontend` 运行 `npm ci`、`npm run typecheck`、`npm run build` 和 `npm test`，再从仓库根目录运行 `uv build`。三个面板随 wheel 分发。联调可把仓库放在配套宿主的 `plugins/general_adapter`，或安装构建出的 wheel，二者选择一种。

后端测试使用匹配的宿主开发环境和独立临时数据。转换测试使用真实 MFW 配置模型，在隔离测试环境中执行 `uv pip install --no-deps -r tests/requirements-mfw.txt` 安装测试依赖。设置 `AUTO_MAS_HOST_SOURCE` 为宿主源码路径，再在本仓运行 `python -m pytest tests`。设置 `AUTO_MAS_ADAPTER_SITE` 可改用已解包的 wheel。面板使用宿主现有的 Panel API 2。

</details>

## 关于

### 特别鸣谢

- 感谢 [AUTO-MAS](https://github.com/AUTO-MAS-Project/AUTO-MAS) 社区维护通用脚本托管、账号和计划表的原始实现。

### 贡献者

感谢以下贡献者对本项目做出的贡献

<a href="https://github.com/AUTO-MAS-Project/auto-mas-plugin-script-general/graphs/contributors">

  <img src="https://contrib.rocks/image?repo=AUTO-MAS-Project/auto-mas-plugin-script-general" />

</a>

### Star History

[![仓库 Star 趋势](https://api.star-history.com/chart?repos=AUTO-MAS-Project/auto-mas-plugin-script-general&type=date)](https://www.star-history.com/?repos=AUTO-MAS-Project/auto-mas-plugin-script-general&type=date)

### 官方社区

欢迎加入 AUTO-MAS 项目组官方社群！

- QQ 交流群：[957750551](https://qm.qq.com/q/bd9fISNoME)
- QQ 开发者交流群：[1094208135](https://qm.qq.com/q/MJYbfjwScM)
- Telegram：[@AUTO_MAS_top](https://t.me/AUTO_MAS_top)

## 维护更新日志

用户可见改动请新增一个 [`changelog.d/` 碎片](changelog.d/README.md)，日常 PR 不改版本号和根日志。
发版 PR 由维护者标记 `release` 后按现有版本约定运行 `python scripts/changelog.py collect`；标签本身不发布版本。
