#!/bin/bash
# AxiomFX Notification Script
# Send notifications via Telegram and/or email

set -euo pipefail

# Configuration
MESSAGE="${1:-No message provided}"
PRIORITY="${2:-info}"  # info, warning, critical

# Load environment
if [[ -f /opt/axiomfx/deployment/env/.env.production ]]; then
    set -a
    source /opt/axiomfx/deployment/env/.env.production
    set +a
fi

# Send Telegram notification
send_telegram() {
    if [[ -n "${TELEGRAM_BOT_TOKEN:-}" ]] && [[ -n "${TELEGRAM_CHAT_ID:-}" ]]; then
        local emoji=""
        case "${PRIORITY}" in
            info) emoji="ℹ️" ;;
            warning) emoji="⚠️" ;;
            critical) emoji="🚨" ;;
        esac
        
        curl -s -X POST "https://api.telegram.org/bot${TELEGRAM_BOT_TOKEN}/sendMessage" \
            -d chat_id="${TELEGRAM_CHAT_ID}" \
            -d text="${emoji} AxiomFX: ${MESSAGE}" \
            -d parse_mode="HTML" > /dev/null 2>&1 || true
    fi
}

# Send email notification
send_email() {
    if [[ -n "${ALERT_EMAIL:-}" ]] && [[ -n "${SMTP_HOST:-}" ]]; then
        # Using mail command (requires mailutils)
        echo "${MESSAGE}" | mail -s "[AxiomFX] ${PRIORITY^^}: Notification" "${ALERT_EMAIL}" 2>/dev/null || true
    fi
}

# Send notifications
send_telegram
send_email

exit 0
