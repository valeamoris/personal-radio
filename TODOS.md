# 个人电台 — 未实现功能清单

## M2 剩余

- [ ] **`radio export`** — 导出 Markdown 节目单（含 DJ 话语 + 歌单 + 时间戳）。SQLite 已有数据，加一个渲染函数即可。
- [ ] **`radio like` / `radio skip` CLI 命令** — 目前仅支持播放时按 `l`/`s` 键盘快捷键，无独立 CLI 子命令。

## M3 — 后台陪伴（全部未开始）

- [ ] **守护进程模式 (launchd)** — `radio daemon start/stop/status`，后台运行不依赖终端窗口。
- [ ] **基于时间的节目调度** — 每天早上 8:00 自动启动晨间节目，支持 cron 或 launchd 定时触发。
- [ ] **播放队列管理** — `radio queue add/list/clear/skip`，支持查看和操作播放队列。
- [ ] **优雅关闭和状态恢复** — 中断时保存当前进度，重启后可从断点恢复。

## 设计文档 Deferred 项

- [ ] **终端显示专辑封面** — mpv cover-art + chafa 终端图片渲染。
- [ ] **每周主题日** — 周二考古日 / 周四新发行 / 周末深度聆听（prompt engineering 方向）。
- [ ] **天气感知** — wttr.in API 获取当地天气，注入 DJ prompt 影响选歌和问候语。
- [ ] **多DJ人格 YAML 配置架构预留** — 当前 DJ "老周" 硬编码，未支持 persona 配置切换。
- [ ] **LLM 回退预设播放列表** — Claude API 不可用时使用本地预设歌单兜底。
- [ ] **mpv 播放超时防护** — 网络异常时 mpv 可能无限等待，需要超时和自动跳过。
- [ ] **listen_history 自动修剪** — 防止数据库无限增长，设置历史记录保留上限。

## Bed Music 回退方案

## Completed

- [x] **FFmpeg 预混音 Fallback** — 如双 mpv 实例在 macOS 上产生音频冲突（CoreAudio 独占），改用 FFmpeg 将 TTS 和歌曲前段混合成一个文件，单 mpv 实例播放。需要 `shutil.which("ffmpeg")` 检查依赖。 **Completed:** v0.1.0.0 (2026-05-09)
