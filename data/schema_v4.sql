-- 北京市人工智能产业链优质中小企业数据库 V4 (7表第三范式关系模型 + WAL高性能覆盖索引 + 治理审计表)
PRAGMA journal_mode = WAL;
PRAGMA synchronous = NORMAL;
PRAGMA temp_store = MEMORY;
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS dim_enterprise (
    credit_code TEXT PRIMARY KEY,
    enterprise_name TEXT NOT NULL,
    short_name TEXT NOT NULL,
    district TEXT NOT NULL,
    industrial_park TEXT,
    founded_date TEXT NOT NULL,
    founded_year INTEGER NOT NULL,
    reg_capital_wan REAL,
    highest_tier TEXT NOT NULL,
    is_sme TEXT NOT NULL DEFAULT '是',
    capital_stage TEXT,
    stock_code TEXT,
    custom_tags TEXT,
    business_scope TEXT,
    disclosure_level TEXT
);

CREATE TABLE IF NOT EXISTS fact_qualification (
    qual_id TEXT PRIMARY KEY,
    credit_code TEXT NOT NULL,
    short_name TEXT NOT NULL,
    qualification_type TEXT NOT NULL,
    qualification_level TEXT NOT NULL,
    batch_name TEXT NOT NULL,
    valid_from TEXT,
    valid_to TEXT,
    status TEXT NOT NULL,
    issuing_authority TEXT,
    FOREIGN KEY (credit_code) REFERENCES dim_enterprise(credit_code) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS dim_chain_taxonomy (
    segment_code TEXT PRIMARY KEY,
    chain_layer TEXT NOT NULL,
    segment_name TEXT NOT NULL,
    core_products_desc TEXT,
    strategic_positioning TEXT,
    standard_reference TEXT
);

CREATE TABLE IF NOT EXISTS rel_enterprise_chain (
    map_id TEXT PRIMARY KEY,
    credit_code TEXT NOT NULL,
    short_name TEXT NOT NULL,
    segment_code TEXT NOT NULL,
    chain_layer TEXT NOT NULL,
    segment_name TEXT NOT NULL,
    role_type TEXT NOT NULL,
    core_product TEXT NOT NULL,
    benchmark_tag TEXT,
    llm_confidence REAL,
    evidence_snippet TEXT,
    review_status TEXT,
    FOREIGN KEY (credit_code) REFERENCES dim_enterprise(credit_code) ON DELETE CASCADE,
    FOREIGN KEY (segment_code) REFERENCES dim_chain_taxonomy(segment_code)
);

CREATE TABLE IF NOT EXISTS fact_enterprise_metrics (
    credit_code TEXT PRIMARY KEY,
    short_name TEXT NOT NULL,
    highest_tier TEXT NOT NULL,
    is_high_tech TEXT NOT NULL,
    invention_patents INTEGER DEFAULT 0,
    software_copyrights INTEGER DEFAULT 0,
    trademarks_count INTEGER DEFAULT 0,
    standards_count INTEGER DEFAULT 0,
    tech_awards_count INTEGER DEFAULT 0,
    has_municipal_rd_center TEXT DEFAULT '否',
    capital_stage TEXT,
    revenue_2025_yi REAL,
    revenue_band TEXT,
    growth_signal TEXT,
    gov_bid_count INTEGER DEFAULT 0,
    rd_personnel_ratio_pct REAL DEFAULT 40.0,
    has_talent_workstation TEXT DEFAULT '否',
    core_team_tag TEXT,
    disclosure_level TEXT,
    FOREIGN KEY (credit_code) REFERENCES dim_enterprise(credit_code) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS rel_supply_chain (
    edge_id TEXT PRIMARY KEY,
    upstream_credit_code TEXT NOT NULL,
    upstream_short_name TEXT NOT NULL,
    downstream_credit_code TEXT NOT NULL,
    downstream_short_name TEXT NOT NULL,
    relation_type TEXT NOT NULL,
    dependency_weight REAL,
    evidence_source TEXT,
    FOREIGN KEY (upstream_credit_code) REFERENCES dim_enterprise(credit_code),
    FOREIGN KEY (downstream_credit_code) REFERENCES dim_enterprise(credit_code)
);

CREATE TABLE IF NOT EXISTS sys_audit_log (
    log_id INTEGER PRIMARY KEY AUTOINCREMENT,
    event_time TEXT NOT NULL,
    action_type TEXT NOT NULL,
    target_credit_code TEXT,
    operator_role TEXT NOT NULL,
    change_detail TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_ent_sme_dist_tier ON dim_enterprise(is_sme, district, highest_tier);
CREATE INDEX IF NOT EXISTS idx_qual_cc_type ON fact_qualification(credit_code, qualification_type);
CREATE INDEX IF NOT EXISTS idx_chain_role_seg ON rel_enterprise_chain(role_type, segment_code, credit_code);
CREATE UNIQUE INDEX IF NOT EXISTS idx_supply_pair ON rel_supply_chain(upstream_credit_code, downstream_credit_code);

CREATE UNIQUE INDEX IF NOT EXISTS idx_one_main ON rel_enterprise_chain(credit_code) WHERE role_type='主环节';

-- 公开披露与模拟数据物理分表，独立存储研究标注
CREATE TABLE IF NOT EXISTS public_enterprise (
 credit_code TEXT PRIMARY KEY, enterprise_name TEXT NOT NULL, district TEXT NOT NULL,
 segment_code TEXT NOT NULL REFERENCES dim_chain_taxonomy(segment_code),
 product TEXT NOT NULL, period TEXT NOT NULL, source TEXT NOT NULL, registration TEXT,
 extra TEXT, note TEXT, tags TEXT DEFAULT '',
 identity_basis TEXT, proof_kind TEXT, proof_url TEXT, proof_locator TEXT
);
CREATE TABLE IF NOT EXISTS public_qualification (
 credit_code TEXT REFERENCES public_enterprise(credit_code), qualification_type TEXT NOT NULL,
 PRIMARY KEY(credit_code,qualification_type)
);
