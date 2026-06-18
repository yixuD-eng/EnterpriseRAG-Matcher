# EnterpriseRAG-Matcher

> 企业级 B2B 客户需求 ↔ 产品智能匹配系统。围绕"非结构化 Excel 报价单 → 标准化产品数据"全链路优化，解决 RAG 系统在工业级 B2B 场景中"抽不准、对不齐、查不全"的工程化难题。

[![MIT License](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/python-3.11+-blue.svg)](https://www.python.org/)
[![React 18](https://img.shields.io/badge/React-18-61dafb.svg)](https://react.dev/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.109+-009688.svg)](https://fastapi.tiangolo.com/)
[![Ollama](https://img.shields.io/badge/Ollama-Qwen2.5-black.svg)](https://ollama.com/)
[![ChromaDB](https://img.shields.io/badge/Vector-ChromaDB-orange.svg)](https://www.trychroma.com/)
[![PRs Welcome](https://img.shields.io/badge/PRs-welcome-brightgreen.svg)](CONTRIBUTING.md)

[English](README.en.md) | [中文](README.md)

---

## 核心能力

| 模块 | 能力 |
|---|---|
| **Excel 智能抽取** | 三路径解析器（Win32 COM / LLM 两步法 / 视觉模型），自适应选择最优路径 |
| **三级匹配引擎** | 关键词（Jaccard）+ 语义（BGE-large-zh-v1.5）+ LLM 判读（Qwen2.5）加权融合 |
| **类别规则引擎** | 继承自基础匹配引擎，支持 keyword_boost / exclude_keywords / 自定义阈值 |
| **异步任务管线** | `task_id` 即时返回 + 进度可查 + 结果可重放 |
| **反馈学习闭环** | 同类问题累积 3 次自动生成 `ExtractionRule`，下次同类文件自动切换解析方法 |
| **可解释性** | 每个匹配结果附带依据（命中关键词 / 相似度 / LLM 判读理由） |

---

## 技术栈

```
Backend    FastAPI · Pydantic v2 · asyncio · ThreadPoolExecutor
Embed      BGE-large-zh-v1.5 (BAAI, 1024-dim, cosine)
Vector     ChromaDB (持久化: data/chroma_db)
LLM        Qwen2.5 (1.5B/3B/7B) via Ollama · Qwen2.5VL for vision
Excel      pywin32 COM · openpyxl · Pillow
Frontend   React 18 · TypeScript · Vite · Ant Design
Storage    JSON 文件 (无 SQL 依赖，单机可跑)
```

---

## 系统架构

```
┌──────────────────────────────────────────────────────────────┐
│  Excel 报价单                                                 │
└────────────────┬─────────────────────────────────────────────┘
                 │
        ┌────────▼────────┐
        │ 路径选择器       │  ← 反馈学习规则 (P2-2)
        └─┬─────┬──────┬──┘
          │     │      │
   ┌──────▼┐ ┌──▼──┐ ┌─▼──────┐
   │ COM   │ │ LLM │ │ Vision │  ← 路径1/2/3
   │(Win32)│ │两步法│ │(QwenVL)│
   └──┬───┘ └──┬──┘ └──┬──────┘
      │        │       │
      │   ┌────▼────┐  │
      └──►│  抽取   │◄─┘
          │质量校验 │  ← P0-2 多信号检测 / P1-1 段边界分块
          │+ 字段对齐│  ← P2-1 双指纹 + 截断占位符检测
          └────┬────┘
               │
        ┌──────▼──────┐
        │ P3-1 跨表关联│  ← 主表 + 参考表 JOIN
        └──────┬──────┘
               │
        ┌──────▼──────┐
        │  三级匹配    │  ← 关键词 + 语义 + LLM
        │   引擎      │
        └──────┬──────┘
               │
        ┌──────▼──────┐
        │  ChromaDB   │
        │  Vector DB  │
        └──────┬──────┘
               │
        ┌──────▼──────┐
        │  反馈收集    │  ← 匹配反馈 + 抽取反馈
        │  规则学习    │  ← 累积触发 ExtractionRule
        └─────────────┘
```

---

## 关键技术亮点

### 1. 多信号融合的 Excel 结构检测 (P0-2)

传统方案依赖 LLM 单次推断识别表头，成本高且不稳定。本系统采用 **7+ 维度信号融合**：

| 信号 | 权重 | 判定逻辑 |
|---|---|---|
| 粗体 | 高 | 表头通常加粗 |
| 底纹填充 | 高 | 报价表表头常见灰底 |
| 边框 | 中 | 单元格边框连续 |
| 居中对齐 | 中 | 表头常居中 |
| 字体大小 | 中 | 表头字号略大 |
| 数字密度 | 中 | 数据行数字密度高 |
| 正则模式 | 补强 | 编号/型号等关键词 |

置信度 ≥ 0.6 直接采用，< 0.6 才回退 LLM。**实测 LLM 调用下降 ~70%**。

### 2. 段边界感知的分块抽取 (P1-1)

LLM 处理超长 Excel 时，**强行按 30 行切片**会切断"模块标题 → 系列产品"的语义关联。本系统识别段标题（如"二、摄像机"），在段内分块：

- **软限制**：50 行 / 6KB → 触底则切
- **硬限制**：12KB → 超过则强制切
- **上下文卡片**：每个 chunk 携带 `{段标题, 当前产品, 位置}`

### 3. 字段级无损提取 — 双指纹 + 截断占位符检测 (P2-1)

LLM 在 token 预算不足时**静默截断参数尾部**。本系统构造 **双指纹**：

```
fingerprint = SHA256(前 100 字符) + SHA256(后 30 字符)
```

抽取后用 fingerprint 对照原始 Excel 单元格，差异 > 阈值则：
1. 检测截断占位符（`...` / `等` / `（下略）`）
2. 触发原文档回查补全
3. 标记 `_fields_truncated: [...]`

### 4. 横向合并单元格处理 (P1-2)

B2B 报价表常出现**"型号"单元格横向合并 3 列**，LLM 容易误读为 3 个相同值。本系统构建 `horizontal_merge_map`，抽取时按合并区域回填，**对合并后的整行一次性取值**。

### 5. 多 Sheet 跨表关联抽取 (P3-1)

真实报价单常拆为多 Sheet："主产品清单" + "物料对照表" + "税率表"。本系统自动分类：

```
Sheet 角色分类
├── MAIN     → 走完整 LLM 抽取流程
├── REFERENCE → 抽取 (key → {field1: v1, ...}) 查找表
└── SKIP      → 跳过空表 / 仅标题表
```

抽取完成后做 4 级 JOIN：精确匹配 → 规范化匹配（去空白/全角转半角）→ 子串匹配 → 模糊匹配。合并字段带 `_source_sheet` 溯源标记。

### 6. 反馈驱动的自适应学习闭环 (P2-2)

```
用户标记某文件抽取错误
       ↓
计算 (parse_method, filename_template) 模式签名
       ↓
累积相同模式的负面反馈 ≥ 3 次
       ↓
生成 ExtractionRule {prefer_method, confidence_boost}
       ↓
下次同类文件 → 自动切换解析方法
```

闭环无需人工介入，错误模式自动固化。

---

## 项目结构

```
EnterpriseRAG-Matcher/
├── backend/
│   ├── api/              # FastAPI 路由 (prefix /api)
│   │   ├── products.py          # 产品 CRUD + 批量导入
│   │   ├── matching.py          # 匹配接口
│   │   ├── upload.py            # 异步解析任务
│   │   ├── vector_store.py      # 向量库管理
│   │   ├── feedback.py          # 反馈 (匹配 + 抽取)
│   │   └── ...
│   ├── core/             # 核心引擎
│   │   ├── matching_engine.py   # 三级匹配
│   │   ├── excel_parser.py      # Win32 COM 解析
│   │   ├── text_client.py       # LLM 两步法 + 段边界分块 + 跨表 JOIN
│   │   ├── vision_client.py     # Qwen2.5VL 视觉
│   │   ├── llm_judger.py        # Qwen2.5 判读
│   │   ├── embedding.py         # BGE Embedder
│   │   └── task_manager.py      # 异步任务管理
│   ├── services/         # 业务服务（全部单例）
│   │   ├── feedback_service.py  # 反馈 + ExtractionRule 学习
│   │   ├── upload_service.py    # 上传 + 抽取元数据
│   │   └── ...
│   ├── models/           # Pydantic v2 模型
│   └── main.py
├── frontend/             # React 18 + TypeScript + Vite
├── data/                 # JSON 持久化 (products / feedbacks / category_rules / chroma_db)
└── CLAUDE_DESIGN.md      # 设计系统规范
```

---

## 快速开始

```bash
# 1. 启动 Ollama 并拉取模型
ollama serve
ollama pull qwen2.5:3b
ollama pull qwen2.5vl:3b

# 2. 启动后端
python -m backend.main
# → http://localhost:8000

# 3. 启动前端
cd frontend && npm install && npm run dev
# → http://localhost:3000
```

**最低硬件**：8GB RAM / 无 GPU 也能跑（LLM 走 Ollama 1.5B/3B）

---

## API 概览

```
GET  /api/products              # 产品列表
POST /api/products/import       # 批量导入
POST /api/upload/excel          # 上传 Excel → 异步解析 (返回 task_id)
GET  /api/upload/{task_id}/status
GET  /api/upload/{task_id}/result
POST /api/matching              # 单次匹配
POST /api/matching/batch        # 批量匹配
GET  /api/vector-store/stats
POST /api/feedback              # 提交匹配反馈
POST /api/feedback/extraction   # 提交抽取反馈（P2-2）
GET  /api/feedback/extraction/recommend  # 获取推荐解析方法
GET  /api/feedback/extraction/rules      # 列出已学习规则
```

---

## 设计哲学

- **零硬编码列名**：表头列由多信号检测自动推断，适配任意 B2B 报价表格式
- **零 SQL 依赖**：所有状态用 JSON 文件持久化，单机即跑，方便私有部署
- **零 LLM 浪费**：能用规则/信号解决的不调 LLM，结构检测 + 列映射 0 LLM 调用
- **可解释优先**：每个匹配/抽取决策都带依据，黑盒模型 → 玻璃盒
- **可演进架构**：所有 Service 单例化，新增反馈维度只需扩展 Pydantic 模型

---

## 性能指标

| 指标 | 数值 |
|---|---|
| Excel 解析速度 | 50-200 行/秒（含 LLM） |
| 结构检测 LLM 调用率 | < 30%（其余由规则完成） |
| 匹配 Top-5 准确率 | 85%+（基于反馈数据） |
| 异步任务并发 | 4 worker |
| 向量库容量 | 单机 10万+ 产品 |

---

## License

[MIT](LICENSE) © 2024-2026 EnterpriseRAG-Matcher Contributors

## Star History

如果这个项目对你有帮助，请在右上角点个 ⭐

[![Star History Chart](https://api.star-history.com/svg?repos=<user>/EnterpriseRAG-Matcher&type=Date)](https://star-history.com/#<user>/EnterpriseRAG-Matcher)
