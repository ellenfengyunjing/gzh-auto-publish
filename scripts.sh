#!/bin/bash
# WeChat Official Account Draft Publisher - Bash Helper Scripts
# Usage: source scripts.sh
#
# Environment variables (recommended: use .env with `set -a; source .env; set +a`)

require_cmd() {
    command -v "$1" >/dev/null 2>&1 || {
        echo "ERROR: missing command: $1" >&2
        return 1
    }
}

require_env() {
    local name=$1
    local val
    eval "val=\${${name}:-}"
    if [[ -z "$val" ]]; then
        echo "ERROR: missing env var: ${name}" >&2
        return 1
    fi
}

# ============ WeChat API ============

# WeChat API base URL: use relay if configured, otherwise direct
WX_API_BASE="${RELAY_URL:-https://api.weixin.qq.com}"
WX_API_BASE="${WX_API_BASE%/}"

# Relay auth header (empty if not configured)
RELAY_HEADER=""
if [[ -n "${RELAY_KEY:-}" ]]; then
    RELAY_HEADER="-H X-Relay-Key:${RELAY_KEY}"
fi

# Get access_token
# Usage: get_wechat_token
get_wechat_token() {
    require_cmd curl || return 1
    require_cmd jq   || return 1
    require_env WECHAT_APPID  || return 1
    require_env WECHAT_SECRET || return 1
    curl -s ${RELAY_HEADER} \
        "${WX_API_BASE}/cgi-bin/token?grant_type=client_credential&appid=${WECHAT_APPID}&secret=${WECHAT_SECRET}" \
        | jq -r '.access_token'
}

# Upload image to WeChat permanent material library (for cover images)
# Usage: upload_wechat_image <token> <image_path>
# Returns: JSON with media_id field
upload_wechat_image() {
    require_cmd curl || return 1
    local token=$1
    local image_path=$2
    curl -s -X POST ${RELAY_HEADER} \
        "${WX_API_BASE}/cgi-bin/material/add_material?access_token=${token}&type=image" \
        -F "media=@${image_path}"
}

# Create draft
# Usage: create_draft <token> <json_file>
# Returns: JSON with media_id field (draft ID)
create_draft() {
    require_cmd curl || return 1
    local token=$1
    local json_file=$2
    curl -s -X POST ${RELAY_HEADER} \
        "${WX_API_BASE}/cgi-bin/draft/add?access_token=${token}" \
        -H "Content-Type: application/json" \
        -d @"${json_file}"
}

echo "Scripts loaded. Available functions:"
echo "  get_wechat_token     - Get WeChat access_token"
echo "  upload_wechat_image  - Upload cover image, returns media_id"
echo "  create_draft         - Create draft, returns draft media_id"
if [[ -n "${RELAY_URL:-}" ]]; then
    echo "  [Relay mode]: ${WX_API_BASE}"
else
    echo "  [Direct mode] (no RELAY_URL configured, may hit IP whitelist issue)"
fi
