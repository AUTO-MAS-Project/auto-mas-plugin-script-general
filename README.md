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

# AUTO-MAS 通用脚本插件

`general_adapter` 接管通用脚本托管、账号和计划表。可设置本地程序、启动参数、游戏绑定、日志判定与推送规则、运行时限和配置恢复。支持自动代理、原生配置编辑及备份查看。

## 从内置版本升级

- 使用已移除内置 General、支持托管所属计划的配套宿主。升级时宿主按版本清单和现有配置补装插件，保留托管、账号、计划表与队列标识。
- 继续识别旧的 `GeneralConfig`、`GeneralUserConfig`、`UniversalPlanConfig` 文档。原生配置按文件或目录原样备份，迁移不会解析第三方脚本私有格式。
- 新账号使用脚本原生配置。计划只能绑定到创建它的托管。复制托管后新账号回到固定配置。可修改计划模式、轮换天数与换日时间，按日打开脚本的原生设置界面。明确保存才会写入当天模板，关闭和超时均保留原件。
- 日志预览仅在宿主的本地授权环境可用。分享模板前请检查提示的路径和参数。模板不携带账号、通知凭据、设备绑定或计划内容。

## 本地验证

在 `frontend` 运行 `npm ci`、`npm run typecheck`、`npm run build` 和 `npm test`，再从仓库根目录运行 `uv build`。三个面板随 wheel 分发。联调可把仓库放在配套宿主的 `plugins/general_adapter`，或安装构建出的 wheel，二者选择一种。

后端测试使用匹配的宿主开发环境和独立临时数据。设置 `AUTO_MAS_HOST_SOURCE` 为宿主源码路径，再在本仓运行 `python -m pytest tests`。设置 `AUTO_MAS_ADAPTER_SITE` 可改用已解包的 wheel。发布前需确认 SDK 标签指向包含本次契约的宿主。
