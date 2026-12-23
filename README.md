# 北京市人工智能产业链企业画像研究平台 V5（224 家公开画像终评版）

本工程面向中国信通院规划所内部研究人员，围绕“北京市人工智能产业链”构建可溯源的优质中小企业六维数据库与交互式强链补链研究平台（Python 工作台 + 零依赖离线单页双态交付）。

当前为**第五轮终评通过 + 省市级全链路扩展版**（主库数据版本 `f7f673de79a38699`，离线单页 SHA-256 `2e47553a6970a9303b2cb6a48acc0437fb760dca6762ed3a2baa14e8781ddd3a`）。全部五轮记录与历史失败对照见 `../ledger.jsonl`、`../PROGRESS.md` 与 `../logs/R5/gemini-224-review.md`；省市级 M1–M5 五大环节 × 每环节 3 轮 Actor-Critic 对抗优化账本见 `../logs/R6_SCALE/actor_critic_ledger.jsonl`。

## 核心数据规模与严格隔离边界

| 数据区 | 本版核对结果 | 使用边界与纪律 |
|---|---|---|
| **公开披露画像** | **224 家**北京 AI 企业、**228 条**历史资质身份，覆盖北京全部 **17 个区域分组（含经开区）** 与全部 **12 个产业链环节**；含 4 类真实身份（专精特新中小企业 222、小巨人 4、科小 1、创小 1）；**区划口径显性分层**：注册区域直证 168 + 所属区与 GB 32100 双印证 47 + 定期报告 9；**新增 16 家上市/标杆企业六维实证档案**与 **6 项跨三层真实产业链合作**（摩尔线程/清微智能→硅基流动/北电数智→月之暗面/生数/百川→数势云创） | **214 家产品与服务（95.54%）**、**9 家业务关联**、**1 家专利申请**（沐言智语），证据强度分开显示；六维实证档案中未上市企业营收严格保持 `NULL`/`null`。研究样本不可外推为全北京总体；所属区双印证企业需另核跨区迁址变更；历史批次不等同于当前资质有效期。 |
| **认定名录（辅助检索）** | 北京市经信局 **14 份**历史附件，**9,915 行**、按信用代码去重 **9,881 家** | 跨行业全量名录，保留“注册区域”与“所属区”之别，仅用于线索发现，严禁整表标为 AI 企业。 |
| **AI 服务索引（辅助检索）** | 国家网信办 **14 份**附件（截至 2026 年 10 月），北京属地 **572 条**事件（325 备案、246 登记、1 变更）、**571 个**服务编号、**430 种**单位署名 | 机构名称含高校与科研院所，不作企业主键；通过全称 + 认定名录信用代码人工/规则双印证后方可纳入公开库（已关联 51 家）。 |
| **模拟研究库（方法演示）** | **125 家**企业、**168 对**有向供应关系（载入 4 条增量样例后 **128 家、173 对**）；与公开库有 17 个信用代码重叠 | 与公开披露严格隔离，仅用于演示分布集聚、薄弱环节蒙特卡洛、重点对比、16 组合政策沙盘与供应网络断链推演，严禁将模拟指标混入公开画像或推断真实供应链。 |

## 快速打开（断网离线演示）

1. 直接双击打开 `standalone_web/北京AI企业画像_V5.html`（纯内联 CSS + 原生 JS + 原生 SVG，**零外部 CDN 依赖**，断网会议室开箱即用）。
2. 顶部四大视图无缝切换：**公开披露（224 家 + 一企一档 360° 全景画像 + 研究员反馈动态推送 + 样本结构研判）**、**认定名录（9,881 家跨行业检索）**、**AI 服务索引（572 条网信办事件）**、**模拟研究（6 大分析页 + 增量更新 + 图文专报导出）**。
3. 浏览器本地编辑与研究员反馈（查看/⭐关注/人工标注）分别按快照版本隔离存入 `localStorage`（支持从第五轮 27/43 家旧版安全迁移已改标注，损坏存储自动隔离不破坏公开标注），不会自动写回 SQLite；演示顺序见《[现场演示与答辩.md](现场演示与答辩.md)》。

## Python 工作台启动

推荐 Python 3.12（单文件 SQLite WAL 存储，无需外部数据库服务；默认本地词典分类，禁用外部模型外发）：

```bash
python -m pip install -r requirements.txt
unset ENABLE_REMOTE_TAGGING
export PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1
python -m streamlit run app.py --server.address 127.0.0.1 --server.port 8501 --browser.gatherUsageStats false
```

亦可在激活虚拟环境后运行 `bash run_mac_linux.sh`（macOS/Linux）或 `run_windows.bat`（Windows）。

## Fork 即用：实时采集、人工复核与多端自动同步（「我更新、他同步」）

工程已内置零额外依赖的公开源实时采集器（`services/live_collector.py`）、多端实时同步服务（`scripts/live_sync_server.py`）与 GitHub Actions 定时采集工作流（`.github/workflows/auto_crawl_and_sync.yml`）：

1. **方式 A · 局域网 / 云主机实时同步（秒级 SSE 推送）**：
   ```bash
   # 启动服务（--interval 3600 可开启每小时定时自动采集；0 表示手动触发）
   python scripts/live_sync_server.py --host 0.0.0.0 --port 8765 --interval 3600
   ```
   管理员与查看方打开 `http://<服务器IP>:8765/`（或在离线 HTML 中点顶部「实时采集与同步」填入 `http://<服务器IP>:8765/api/v1/sync/feed`）。你这边点击「立即实时采集」→「✅ 审核通过并全端同步」，对方浏览器立即通过 SSE 推送自动同步并重算全部图表。
2. **方式 B · GitHub Fork 即用（零服务器免费托管 + 定时爬虫 PR 审核）**：
   Fork 本仓库至 GitHub 后开启 Actions 与 Pages：每周自动采集官方公开源并生成待审 PR；你审核执行 `python -m services.live_collector --approve <item_id>` 并 push 后，`data/live_sync_feed.json` 自动生效，对方在页面点击「立即同步」或开启自动同步即可实时拉取你的最新数据。

## 验证、编译与真实浏览器落盘复测

所有写入与重构命令在工程目录下遵循修改前备份规则（`python ../protect.py run <唯一英文标签> <命令>`）：

```bash
export PYTHONPATH="$PWD" PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1
unset ENABLE_REMOTE_TAGGING

# 1. 从 SQLite 一致性快照与 web/ 源码确定性编译离线单页
python scripts/build_standalone_html.py

# 2. 全量单元测试（119 项，含 M1–M5 省市级全链路与动态调标 Actor-Critic 门禁测试）
python -m unittest discover -s tests -p "test_*.py" -v

# 2b. 10 万家跨省市全链路实机压测（独立临时目录，不污染生产库）
python scripts/scale_benchmark.py 100000

# 3. 隔离 Chrome 真实落盘下载探针（file:// 断网，关闭浏览器后读盘核验 CSV 与 128 家三图 DOCX）
python scripts/download_probe.py

# 4. 第五轮 27 项模块复测与纯源码解压全流程复测
python ../logs/R5/gemini_cycles_224.py
python ../logs/R5/gemini_flow_224.py 5
python ../logs/R5/gemini_browser_e2e.py
```

### 实测关键指标（2026-12-23，macOS Python 3.12 + Node 24 + Chrome 159）

- **回归与跨端一致性**：**119/119 单元测试通过**（含 `test_public_sixdim.py`、`test_research_recommender.py` 与 `test_provincial_scale_pipeline.py` M1–M5 省市级 T1–T3 全链路与动态调标 Actor-Critic 测试）；旧版 `scripts/accept.py 5` 回归 27/27（跨端七组样本核心算法最大绝对误差 `0.0`）；纯源码解压重建离线 HTML 逐字节一致。
- **动态调标 Actor-Critic（`actor_critic_gate.py`，T1≥95.0 → T2≥97.0 → T3≥98.5）**：M1 `97.50→98.46→99.59`、M2 `97.47→98.53→99.65`、M3 `97.65→98.65→99.75`、M4 `97.62→98.62→98.92`、M5 `97.27→98.58→(并发锁拦截88.59→修复提速10×)→99.87`，全部突破 T3（≥98.5）。
- **省市级 10 万家全链路压测（`scripts/scale_benchmark.py 100000`，跨 7 省市）**：M1 流式接入 **92,295 家/秒**；M2 SQLite WAL+FTS5 trigram 游标分页 **2.08 ms**、中文子串检索 **7.29 ms**、SQL 下推聚合 **113.52 ms**；M3 Aho-Corasick 打标 **185,019 家/秒**、10 万家 LQ/HHI **49.99 ms**、1.5 万节点稀疏大图 **595.61 ms**、16 项政策 Beam-Pareto **9.44 ms**；M4 分省倒排时序注意力推荐 P95 **3.69 ms**；M5 网关带 RBAC 中文检索 P95 **11.54 ms**。
- **交互延迟（30 次热测，冷热分开）**：Streamlit AppTest 首开 `355.86 ms`，热切换 **P50 `59.13 ms` / P95 `72.6 ms`**；离线 Chrome（`file://`）冷启动 `146 ms`，224 家公开检索 **P50 `10.3 ms` / P95 `26.3 ms`**，模拟口径切换 **P50 `10.0 ms` / P95 `10.8 ms`**（均 ≤ 200 ms）。
- **真实落盘下载**：`scripts/download_probe.py` 与 `gemini_browser_e2e.py` 在隔离 Chrome 中触发原生下载并关闭浏览器后读盘验证：`公开披露样本.csv`（含区划口径与六维实证列）与 `北京AI产业链_模拟专报.docx`（含 `128 家`、`173 对` 与 3 幅互异非空 PNG 图表）。

## 工程结构与交付清单

- `app.py` / `distribution_view.py`：Streamlit 交互工作台与模块化分布视图（按需生成专报，避免重跑卡顿）。
- `services/`：核心研究模块（`db_service.py`、`evidence.py`、`roster.py`、`filings.py`、`public_sixdim.py`、`public_research.py`、`research_recommender.py`、`analytics_engine.py`、`llm_tagger.py`、`report_exporter.py`、`source_notes.py`）+ **省市级十万至百万全链路扩展模块**：`scale_ingestion.py`（M1 全国 31 省 GB/T 2260+GB 32100 分区、流式 CSV/JSONL、血缘防覆盖与实体消歧）、`scale_storage.py`（M2 SQLite WAL+FTS5 trigram、游标分页、多期 SCD-2 面板与 PostgreSQL 16 分区 DDL）、`scale_analytics.py`（M3 Aho-Corasick 自动机、向量化 LQ/HHI、自适应大图 CSR+Brandes 与 m>12 政策 Beam-Pareto）、`temporal_attention.py`（M4 分省倒排 BM25 与白盒遗忘/输入/注意力门控序列模型）、`platform_api.py`（M5 标准 WSGI/REST 网关、4 级 RBAC 脱敏、限流与审计）、`actor_critic_gate.py`（代码内置 Actor-Critic 质检门禁）。
- `web/`：`template.html`、`platform.js`、`research.js`、`public_study.js`、`word.js`（离线单页源码，由 `scripts/build_standalone_html.py` 统一编译至 `standalone_web/北京AI企业画像_V5.html`）。
- `data/`：主库 `caict_beijing_ai_v4.db`、回退库 `caict_beijing_ai_v4_backup.db`、来源清单 `disclosures.json`、六维实证 `public_sixdim.json`、认定名录 `roster.json`、网信办索引 `filings.json`、增量样例 CSV 与 `schema_v4.sql`。
- 配套文档：`简要设计说明.docx`（3 页以内）、`现场演示与答辩.md`（18 分钟演示方案）、`五轮验收报告.md`、`outputs/模拟样本诊断专报.docx`。

## 覆盖范围与局限声明

1. 本平台为单机研究原型，适用于规划所内部专题研究与现场离线演示；暂未设计多人并发鉴权，公开样本 224 家属于可溯源实名样本，不代表北京市全量 AI 企业结构。
2. 47 家来自“所属区”批次的企业采用“认定附件所属区 + GB 32100 登记区划码一致”双印证规则并显式披露边界，若企业发生跨区迁址需结合工商变更接口二次核对；所有历史认定与备案记录均按原件发布时点记录，不自动代表当前有效期。
3. 政策模拟保留 16 组合精确穷举，因缺乏多期状态转移与可验证财政奖励数据，未引入强化学习；模拟库 125→128 家企业与 168→173 对关系仅用于算法与交互验证。
4. 实机验证覆盖 macOS（Python 3.12 + Node 24 + Chrome 159 离线 `file://`），Windows 实机与桌面版 Microsoft Word 视觉排版留待跨平台现场复核。
