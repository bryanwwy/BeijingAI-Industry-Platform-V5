# AGENTS.md — 北京市人工智能产业链企业画像研究平台 (CAICT V4)

## 1. 项目定位与不可破坏的业务红线
本项目面向中国信通院规划所内部研究人员，围绕“北京市人工智能产业链”构建优质中小企业六维数据库与交互式强链补链研究平台。任何代码重构或优化必须严守以下红线：
1. **主键与国家标准校验**：所有企业跨表关联必须以18位统一社会信用代码 (`credit_code`) 为唯一主键，任何写入/导入入口不得绕过 `verify_gb32100_credit_code` (GB 32100-2015 MOD-31 第18位加权校验位核验)。
2. **数据真实性纪律**：未上市且未公开披露营收的中小企业，`revenue_2025_yi` 必须保持 `NULL` (JSON 序列化必须使用 `allow_nan=False` 输出 `null`，严禁出现 `NaN` 字面量或伪造财务数字)。
3. **梯度正金字塔单调性**：`fact_qualification` 历史累计认定家次必须保持 `科技型中小企业 > 创新型中小企业 > 专精特新中小企业 > 专精特新“小巨人”企业 > 制造业单项冠军企业` 的正金字塔结构。
4. **双态零依赖可移植性**：
   - Python 后端必须保持单文件 `SQLite (WAL)` 存储，严禁引入需要外部守护进程的 MySQL/PostgreSQL/Neo4j/Redis，确保面试官电脑开箱即跑。
   - `standalone_web/*.html` 必须保持**零外部 CDN 依赖**（纯内联 CSS + 原生 JS + 原生 SVG），确保断网会议室双击直接流畅运行。

## 2. 验证与回归测试命令
每次修改代码后，必须运行以下测试并确保全绿通过：
```bash
python -m unittest discover -s tests -p "test_*.py" -v
```

## 3. 优先优化任务清单 (Codex Optimization Roadmap)
1. **消除 `app.py` 侧边栏重跑卡顿**：利用 `@st.cache_data` 缓存或按需懒加载重构侧边栏 `generate_diagnosis_report_v4_docx` 调用，避免每次 UI 交互重复渲染 3 张 220-DPI Matplotlib 图表。
2. **构建单一数据源同步脚本**：编写 `scripts/build_standalone_html.py`，从 `data/caict_beijing_ai_v4.db` 与增量 CSV 自动提取并校验注入 `standalone_web/*.html` 的 `RAW_DATA` (`allow_nan=False`)。
3. **双端算法与功能对齐**：
   - 在 `standalone_web/*.html` 的 `computeNetworkV4()` 中用幂迭代法实现反向图 PageRank，使 JS 端复合瓶颈分与 Python `analytics_engine.py` 数学公式一致；
   - 为 HTML 端增加 `localStorage` 变更持久化（重置按钮同步清除 `localStorage`），并将核心 SVG 图表转 Base64 PNG 嵌入浏览器端导出的 Word 专报中。
4. **幂等性与跨平台加固**：
   - 将 `rel_supply_chain(upstream_credit_code, downstream_credit_code)` 设为唯一索引并支持幂等 Upsert；
   - 为 `evaluate_weak_links_blas_mc_v4` 与 `evaluate_policy_pareto_frontier_v4` 补齐可选 `districts` / `layers` 子样本过滤参数；
   - 在 `services/report_exporter.py` 中补齐 Windows (`msyh.ttc`/`simhei.ttf`) 与 macOS (`PingFang.ttc`) 中文字体自动探测，并为上述新特性补充单元测试用例。
