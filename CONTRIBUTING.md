# 贡献指南

感谢你考虑为 EnterpriseRAG-Matcher 做出贡献！

## 开发流程

1. Fork 本仓库
2. 创建特性分支 (`git checkout -b feature/AmazingFeature`)
3. 提交变更 (`git commit -m 'Add some AmazingFeature'`)
4. 推送到分支 (`git push origin feature/AmazingFeature`)
5. 提交 Pull Request

## 本地开发环境

```bash
# 1. 克隆
git clone https://github.com/<your-username>/EnterpriseRAG-Matcher.git
cd EnterpriseRAG-Matcher

# 2. 复制环境变量模板
cp .env.example .env
# 编辑 .env 填入实际配置

# 3. 安装 Python 依赖
python -m venv venv
source venv/bin/activate  # Windows: venv\Scripts\activate
pip install -r requirements.txt

# 4. 安装前端依赖
cd frontend && npm install && cd ..

# 5. 启动 Ollama
ollama serve
ollama pull qwen2.5:3b
ollama pull qwen2.5vl:3b

# 6. 启动后端
python -m backend.main

# 7. 启动前端（新终端）
cd frontend && npm run dev
```

## 代码规范

### Python
- 遵循 PEP 8
- 使用 `black` 格式化（`black backend/`）
- 类型注解必须（函数签名 + 复杂变量）
- Docstring 用 Google 风格

### TypeScript / React
- 遵循项目 `.eslintrc`
- 函数组件 + Hooks
- Props interface 必须显式声明

## 提交规范

遵循 [Conventional Commits](https://www.conventionalcommits.org/)：

```
feat: 新功能
fix:  修复 bug
docs: 文档变更
refactor: 重构（既不修 bug 也不加功能）
test: 增加/修改测试
chore: 构建/工具链/依赖变更
```

## 测试

```bash
# 后端
pytest tests/ -v --cov=backend

# 前端
cd frontend && npm test
```

## 报告 Bug

提交 Issue 时请包含：
- 复现步骤
- 期望行为
- 实际行为
- 截图/日志
- 环境信息（OS / Python 版本 / Ollama 版本）

## 提出新功能

先开 Issue 讨论，再写代码。大型特性请先写 RFC。

## License

贡献的代码遵循 MIT License。
