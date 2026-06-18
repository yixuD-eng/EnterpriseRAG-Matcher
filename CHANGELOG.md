# 更新日志

所有重要变更都记录在此文件。格式基于 [Keep a Changelog](https://keepachangelog.com/zh-CN/1.1.0/)，
项目遵循 [语义化版本](https://semver.org/lang/zh-CN/)。

## [Unreleased]

### Added
- **P0-2** 多信号融合的 Excel 结构检测（7+ 维度信号，LLM 调用率下降 ~70%）
- **P1-1** 段边界感知的分块抽取（软 50行/6KB + 硬 12KB + 上下文卡片）
- **P1-2** 横向合并单元格处理（`horizontal_merge_map` + 跨列值回填）
- **P1-3** COM 路径结构化输出（`merge_map` + `section_boundaries` + 动态列映射）
- **P2-1** 字段级无损提取（双指纹 SHA256(前100 + 后30) + 截断占位符检测与回补）
- **P2-2** 反馈驱动的自适应学习闭环（`ExtractionRule` + 累积 3 次自动换方法）
- **P3-1** 多 Sheet 跨表关联抽取（角色分类 + 查找表抽取 + 4 级 JOIN）

### Changed
- `text_client.py` 清理 ~150 行死代码，重构为"预处理 → 结构检测 → 分块抽取 → 校验对齐"四段式

## [1.0.0] - 2024-Q4

### Added
- 初始版本：FastAPI + React 全栈骨架
- 三级匹配引擎（关键词 + 语义 + LLM）
- BGE-large-zh-v1.5 嵌入 (1024-dim)
- ChromaDB 持久化
- Qwen2.5 (via Ollama) + Qwen2.5VL 双模型支持
- Win32 COM Excel 解析
- 异步任务管线
- 反馈统计 + 训练数据导出
- 类别规则引擎
- 监控 + 健康检查

[Unreleased]: https://github.com/<user>/EnterpriseRAG-Matcher/compare/v1.0.0...HEAD
[1.0.0]: https://github.com/<user>/EnterpriseRAG-Matcher/releases/tag/v1.0.0
