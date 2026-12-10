# code2doc

代码到文档的自动化流水线 - 从代码仓库同步更新 PRD 和使用说明书。

## 功能特性

- **PRD 自动同步**：从代码提交自动更新产品需求文档
- **说明书生成**：基于 PRD 自动生成符合 CONVENTIONS 规范的使用说明书
- **配图管理**：自动检测 UI 变更，生成配图需求清单
- **合规归档**：符合 EU MDR 2021/2226 法规要求的版本归档
- **人工门控**：关键节点支持人工审批
- **断点续跑**：支持会话恢复和文件回滚

## 快速开始

### 安装

#### 方式一：Docker（推荐）

```bash
# 构建镜像
docker build -t code2doc:latest .

# 运行
docker run -it --rm \
  -v $(pwd)/workspace:/workspace \
  -e CODE2DOC_LLM_KEY=your-api-key \
  code2doc:latest init
```

#### 方式二：本地安装

**环境要求：**
- Python 3.11+
- pandoc（用于文档构建）
- weasyprint（用于 PDF 生成）
- pngquant（用于图片压缩）
- git

**安装步骤：**

```bash
# 克隆仓库
git clone <repo-url>
cd code2doc

# 创建虚拟环境
python -m venv .venv
source .venv/bin/activate  # Linux/macOS
# .venv\Scripts\activate  # Windows

# 安装依赖
pip install -e ".[dev]"

# 验证安装
code2doc --version
```

### 初始化工作区

```bash
# 初始化工作区
code2doc init --workspace /path/to/workspace

# 这将创建：
# - config.yaml（配置文件）
# - manual/（说明书目录）
# - figures/（配图目录）
# - sessions/（会话目录）
# - archive/（归档目录）
# - reports/（报告目录）
# - knowledge/（知识库目录）
```

### 配置

编辑 `config.yaml`：

```yaml
# 代码仓库路径
repos:
  backend: ./yuwell-breathcare-management
  web: ./yuwell-breathcare-management-web
  admin: ./yuwell-breathcare-management-admin

# PRD 文件
prd: ./PRD.md

# 说明书配置
manual:
  source: ./manual/source.md
  img: ./manual/img
  build_dir: ./manual/manual_build
  footer_name: BreathCare WEB 使用说明书

# 归档配置
archive:
  dir: ./archive
  retention_years: 15

# LLM 配置
llm:
  base_url: https://dashscope.aliyuncs.com/compatible-mode/v1
  api_key_env: CODE2DOC_LLM_KEY  # 环境变量名
  models:
    strong: qwen-max
    weak: qwen-plus
  max_tokens_per_run: 4000000
  timeout_s: 120
  retries: 3

# 人工门控
gates:
  prd_confirm: true
  manual_release: true
  max_rewrite_rounds: 3
  tty_prompt: auto  # auto/always/never

# 配图管理
figures:
  lib_dir: ./manual/img
  registry: ./figures/index.json
  inbox: ./figures/inbox
  min_dpi: 150
  waive_policy: gate_recorded

# 语言配置
languages:
  prd: zh-CN
  manual: [zh-CN]

# 并发配置
concurrency:
  research_workers: 2
  chapter_workers: 4
  ui_judge_workers: 8

# 可观测性
observability:
  trace: true
  sessions_dir: ./sessions
```

设置 LLM API 密钥：

```bash
export CODE2DOC_LLM_KEY=your-api-key-here
```

## 使用指南

### 执行流水线

```bash
# 完整运行
code2doc run --baseline 2026-11-23

# 跳过某些阶段
code2doc run --skip ui,manual,archive

# 指定会话 ID
code2doc run --session my-session-001
```

### 查看会话状态

```bash
# 列出所有会话
code2doc status

# 查看特定会话
code2doc status my-session-001
```

### 人工门控

```bash
# 列出所有门控
code2doc gate list

# 批准门控
code2doc gate approve --session my-session --gate-id GATE1 --note "审核通过"

# 拒绝门控
code2doc gate reject --session my-session --gate-id GATE1 --note "需要修改权限矩阵"
```

### 配图管理

```bash
# 查看配图需求
code2doc figures requests

# 列出所有配图
code2doc figures list

# 查看特定配图
code2doc figures show --fig-id fig-patient-list-zh

# 导入配图
code2doc figures ingest \
  --inbox-file /path/to/screenshot.png \
  --fig-id fig-patient-list-zh \
  --lang zh-CN \
  --route /patient \
  --width-in 4.0

# 豁免配图需求
code2doc figures waive --request-id req-001 --note "此页面已废弃"
```

### 归档管理

```bash
# 列出所有归档
code2doc archive list

# 验证归档完整性
code2doc archive verify --version V2.1.18.0-r1

# 发布归档
code2doc archive publish --version V2.1.18.0-r1 --url https://docs.example.com/manuals/V2.1.18.0-r1
```

### 会话恢复

```bash
# 恢复暂停的会话
code2doc resume my-session-001
```

### 文件回滚

```bash
# 查看可用快照
code2doc rollback my-session-001

# 回滚 PRD 到快照
code2doc rollback my-session-001 --file prd --index 0

# 回滚说明书到快照
code2doc rollback my-session-001 --file manual --index 1
```

### 生成报告

```bash
# 生成会话报告
code2doc report my-session-001
```

## 工作流程

### 标准同步流程

```
1. 代码提交 → 2. 基线检测 → 3. 提交聚类 → 4. 调研分析
                                              ↓
5. PRD 更新 ← 6. 一致性检查 ← 7. 事实核查 ←─┘
    ↓
8. GATE1（PRD 确认）
    ↓
9. UI 变更判定 → 10. 配图需求生成
    ↓
11. 人工补图（异步）
    ↓
12. 说明书改写 → 13. 构建 PDF/HTML → 14. QA 检查
    ↓
15. GATE2（发布确认）
    ↓
16. 归档 → 17. 报告生成
```

### 人工门控说明

**GATE1 - PRD 确认**
- 检查 PRD 变更是否符合预期
- 审核待确认项和高危发现
- 批准后继续 UI 判定

**GATE2 - 发布确认**
- 检查说明书质量报告
- 审核合规性报告
- 确认配图完整性
- 批准后执行归档

## 运维指南

### 日志查看

```bash
# 查看会话追踪日志
cat sessions/<session-id>/trace.jsonl | jq .

# 查看门控记录
cat sessions/<session-id>/gate/GATE1.json | jq .
```

### 故障排查

**问题：LLM 调用失败**
```bash
# 检查 API 密钥
echo $CODE2DOC_LLM_KEY

# 检查网络连接
curl -I https://dashscope.aliyuncs.com

# 查看错误日志
cat sessions/<session-id>/trace.jsonl | grep llm_call
```

**问题：构建失败**
```bash
# 检查 CONVENTIONS 违规
code2doc report <session-id>

# 手动验证 pandoc
pandoc --version

# 检查 source.md
cat manual/source.md
```

**问题：会话卡住**
```bash
# 查看会话状态
code2doc status <session-id>

# 恢复会话
code2doc resume <session-id>

# 回滚到快照
code2doc rollback <session-id> --file prd --index 0
```

### 性能优化

**调整并发参数**

编辑 `config.yaml`：

```yaml
concurrency:
  research_workers: 4  # 增加调研并发数
  chapter_workers: 8   # 增加章节改写并发数
  ui_judge_workers: 16 # 增加 UI 判定并发数
```

**优化 LLM 调用**

```yaml
llm:
  models:
    strong: qwen-max    # 用于关键决策
    weak: qwen-plus     # 用于分类任务
  max_tokens_per_run: 8000000  # 增加 token 预算
  timeout_s: 180               # 增加超时时间
```

### 备份策略

```bash
# 备份工作区
tar -czf workspace-backup-$(date +%Y%m%d).tar.gz \
  config.yaml \
  PRD.md \
  manual/ \
  figures/ \
  archive/ \
  knowledge/

# 备份会话（可选）
tar -czf sessions-backup-$(date +%Y%m%d).tar.gz sessions/
```

### 监控指标

关键指标：
- 会话执行时间
- LLM token 使用量
- 门控审批时长
- 配图完成率
- 归档完整性

```bash
# 查看 token 使用
code2doc report <session-id> | grep -A 5 "Token Usage"

# 查看门控历史
ls -la sessions/*/gate/

# 查看归档列表
code2doc archive list
```

## 开发指南

### 项目结构

```
code2doc/
├── src/code2doc/          # 源代码
│   ├── cli.py             # CLI 入口
│   ├── orchestrator.py    # 流水线编排
│   ├── config.py          # 配置管理
│   ├── session.py         # 会话管理
│   ├── gate_manager.py    # 门控管理
│   ├── git_recon.py       # Git 侦察
│   ├── research_worker.py # 调研 worker
│   ├── prd_editor.py      # PRD 编辑
│   ├── ui_classifier.py   # UI 分类
│   ├── manual_author.py   # 说明书编写
│   ├── review_agent.py    # 审查代理
│   ├── figures.py         # 配图管理
│   ├── archive.py         # 归档管理
│   ├── report.py          # 报告生成
│   ├── consistency.py     # 一致性检查
│   ├── matrix.py          # 矩阵构建
│   ├── i18n_terms.py      # 国际化术语
│   ├── manual_build.py    # 手册构建
│   ├── llm_gateway.py     # LLM 网关
│   ├── prompt_assembler.py # Prompt 组装
│   ├── trace.py           # 追踪日志
│   ├── schemas.py         # 数据模型
│   └── knowledge/         # 知识库
├── tests/                 # 测试
├── prompts/               # Prompt 模板
├── knowledge/             # 知识种子
├── Dockerfile             # Docker 构建
└── pyproject.toml         # 项目配置
```

### 运行测试

```bash
# 运行所有测试
pytest

# 运行特定测试
pytest tests/test_cli.py -v

# 运行集成测试
pytest tests/test_build_integration.py -v

# 运行 E2E 测试
pytest tests/test_e2e.py -v

# 生成覆盖率报告
pytest --cov=code2doc --cov-report=html
```

### 代码质量

```bash
# 代码检查
ruff check .

# 自动修复
ruff check --fix .

# 格式化
ruff format .

# 检查格式
ruff format --check .
```

### 添加新功能

1. 在 `src/code2doc/` 创建模块
2. 在 `tests/` 添加测试
3. 更新 `orchestrator.py` 接线
4. 添加 CLI 命令（如需要）
5. 更新文档

## 故障排除

### 常见问题

**Q: 如何跳过 UI 判定阶段？**
```bash
code2doc run --skip ui
```

**Q: 如何只更新 PRD 不更新说明书？**
```bash
code2doc run --skip manual
```

**Q: 如何查看详细的 LLM 调用日志？**
```bash
cat sessions/<session-id>/trace.jsonl | jq 'select(.event == "llm_call")'
```

**Q: 如何恢复被拒绝的门控？**
```bash
# 重新批准
code2doc gate approve --session <session-id> --gate-id GATE1 --note "重新审核通过"

# 或恢复会话
code2doc resume <session-id>
```

**Q: 如何处理配图需求过多？**
```bash
# 批量豁免
for req_id in req-001 req-002 req-003; do
  code2doc figures waive --request-id $req_id --note "批量豁免"
done
```

## 法规合规

本系统符合以下法规要求：

- **EU MDR 2021/2226**：医疗器械法规
- **EU 2025/1234**：电子说明书实施法规
- **Art.5(13)**：所有已发布版本可追溯
- **Art.7(2)**：网站发布要求

归档包包含：
- 完整文档（PDF + HTML）
- 版本清单（manifest.json）
- 校验和验证（SHA256）
- 保留期限（15 年）

## 许可证

[待添加]

## 贡献指南

[待添加]

## 支持

如有问题，请提交 Issue 或联系开发团队。
