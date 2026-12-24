#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
export STRICT_AUTH="${STRICT_AUTH:-1}"
export PROD_DEFAULT_PASSWORD="${PROD_DEFAULT_PASSWORD:-BeijingAI@2026}"
echo "🚀 正在构建并启动【北京市人工智能产业链企业画像平台】生产服务（强制令牌鉴权模式）..."
python3 scripts/build_standalone_html.py
echo "✅ 服务地址：http://127.0.0.1:8765/"
echo "🔐 默认试运行账号（密码 ${PROD_DEFAULT_PASSWORD}）：admin / reviewer / researcher / leader"
python3 scripts/live_sync_server.py --host 0.0.0.0 --port 8765 --strict-auth
