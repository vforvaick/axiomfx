#!/bin/bash
# AxiomFX Security Hardening Script
# Ubuntu 22.04 LTS security configuration

set -euo pipefail

# Colors
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0m'

echo_info() {
    echo -e "${GREEN}[INFO]${NC} $1"
}

echo_warn() {
    echo -e "${YELLOW}[WARN]${NC} $1"
}

echo_error() {
    echo -e "${RED}[ERROR]${NC} $1"
}

# Check if running as root
if [[ $EUID -ne 0 ]]; then
   echo_error "This script must be run as root"
   exit 1
fi

# Parse arguments
ACTION="${1:---all}"

# Function: Configure UFW firewall
configure_firewall() {
    echo_info "Configuring UFW firewall..."
    
    # Install UFW if not installed
    apt-get install -y ufw
    
    # Default policies
    ufw default deny incoming
    ufw default allow outgoing
    
    # Allow SSH (change port if using non-standard)
    ufw allow 22/tcp comment 'SSH'
    
    # Allow Grafana (internal network only recommended)
    ufw allow 3000/tcp comment 'Grafana'
    
    # Allow HTTP/HTTPS (if using Nginx)
    ufw allow 80/tcp comment 'HTTP'
    ufw allow 443/tcp comment 'HTTPS'
    
    # Allow InfluxDB (internal network only recommended)
    ufw allow from 172.28.0.0/16 to any port 8086 proto tcp comment 'InfluxDB'
    
    # Allow PostgreSQL (internal network only)
    ufw allow from 172.28.0.0/16 to any port 5432 proto tcp comment 'PostgreSQL'
    
    # Allow Redis (internal network only)
    ufw allow from 172.28.0.0/16 to any port 6379 proto tcp comment 'Redis'
    
    # Rate limiting for SSH
    ufw limit 22/tcp comment 'SSH rate limit'
    
    # Enable firewall
    echo "y" | ufw enable
    
    # Show status
    ufw status verbose
    
    echo_info "Firewall configured successfully"
}

# Function: Configure Fail2ban
configure_fail2ban() {
    echo_info "Configuring Fail2ban..."
    
    # Install Fail2ban
    apt-get install -y fail2ban
    
    # Create local configuration
    cat > /etc/fail2ban/jail.local << 'EOF'
[DEFAULT]
bantime = 3600
findtime = 600
maxretry = 5
destemail = alerts@yourdomain.com
sendername = Fail2Ban
action = %(action_mwl)s

[sshd]
enabled = true
port = 22
filter = sshd
logpath = /var/log/auth.log
maxretry = 3
bantime = 86400

[nginx-limit-req]
enabled = true
port = http,https
filter = nginx-limit-req
logpath = /var/log/nginx/error.log

[nginx-botsearch]
enabled = true
port = http,https
filter = nginx-botsearch
logpath = /var/log/nginx/access.log
maxretry = 2
EOF
    
    # Restart Fail2ban
    systemctl enable fail2ban
    systemctl restart fail2ban
    
    # Show status
    fail2ban-client status
    
    echo_info "Fail2ban configured successfully"
}

# Function: Configure SSH hardening
configure_ssh() {
    echo_info "Hardening SSH configuration..."
    
    # Backup original config
    cp /etc/ssh/sshd_config /etc/ssh/sshd_config.backup
    
    # Apply hardening
    cat >> /etc/ssh/sshd_config << 'EOF'

# AxiomFX Security Hardening
PermitRootLogin no
PasswordAuthentication no
PubkeyAuthentication yes
PermitEmptyPasswords no
X11Forwarding no
MaxAuthTries 3
ClientAliveInterval 300
ClientAliveCountMax 2
Protocol 2
AllowUsers axiomfx
EOF
    
    # Restart SSH
    systemctl restart sshd
    
    echo_info "SSH hardened successfully"
    echo_warn "Ensure you have SSH key authentication set up before disconnecting!"
}

# Function: Setup automatic security updates
configure_auto_updates() {
    echo_info "Configuring automatic security updates..."
    
    apt-get install -y unattended-upgrades
    
    cat > /etc/apt/apt.conf.d/50unattended-upgrades << 'EOF'
Unattended-Upgrade::Allowed-Origins {
    "${distro_id}:${distro_codename}-security";
    "${distro_id}ESMApps:${distro_codename}-apps-security";
    "${distro_id}ESM:${distro_codename}-infra-security";
};
Unattended-Upgrade::AutoFixInterruptedDpkg "true";
Unattended-Upgrade::MinimalSteps "true";
Unattended-Upgrade::Remove-Unused-Kernel-Packages "true";
Unattended-Upgrade::Remove-Unused-Dependencies "true";
Unattended-Upgrade::Automatic-Reboot "false";
Unattended-Upgrade::Automatic-Reboot-Time "02:00";
EOF
    
    cat > /etc/apt/apt.conf.d/20auto-upgrades << 'EOF'
APT::Periodic::Update-Package-Lists "1";
APT::Periodic::Download-Upgradeable-Packages "1";
APT::Periodic::AutocleanInterval "7";
APT::Periodic::Unattended-Upgrade "1";
EOF
    
    echo_info "Automatic security updates configured"
}

# Function: Setup audit logging
configure_audit_logging() {
    echo_info "Configuring audit logging..."
    
    apt-get install -y auditd
    
    # Add audit rules
    cat >> /etc/audit/rules.d/axiomfx.rules << 'EOF'
# Monitor AxiomFX files
-w /opt/axiomfx/ -p wa -k axiomfx_changes
-w /opt/axiomfx/config/ -p wa -k axiomfx_config
-w /opt/axiomfx/deployment/env/ -p wa -k axiomfx_secrets

# Monitor sensitive system files
-w /etc/passwd -p wa -k passwd_changes
-w /etc/shadow -p wa -k shadow_changes
-w /etc/sudoers -p wa -k sudoers_changes

# Monitor Docker
-w /var/lib/docker/ -p wa -k docker_changes
-w /etc/docker/ -p wa -k docker_config
EOF
    
    systemctl enable auditd
    systemctl restart auditd
    
    echo_info "Audit logging configured"
}

# Function: Harden sysctl settings
configure_sysctl() {
    echo_info "Hardening sysctl settings..."
    
    cat >> /etc/sysctl.conf << 'EOF'

# AxiomFX Security Hardening
# IP Forwarding
net.ipv4.ip_forward = 0
net.ipv6.conf.all.forwarding = 0

# Syn flood protection
net.ipv4.tcp_syncookies = 1
net.ipv4.tcp_syn_retries = 2
net.ipv4.tcp_synack_retries = 2
net.ipv4.tcp_max_syn_backlog = 4096

# Disable ICMP redirects
net.ipv4.conf.all.accept_redirects = 0
net.ipv4.conf.default.accept_redirects = 0
net.ipv6.conf.all.accept_redirects = 0
net.ipv6.conf.default.accept_redirects = 0

# Disable source routing
net.ipv4.conf.all.accept_source_route = 0
net.ipv4.conf.default.accept_source_route = 0
net.ipv6.conf.all.accept_source_route = 0
net.ipv6.conf.default.accept_source_route = 0

# Enable IP spoofing protection
net.ipv4.conf.all.rp_filter = 1
net.ipv4.conf.default.rp_filter = 1

# Ignore ICMP ping requests
net.ipv4.icmp_echo_ignore_all = 0
net.ipv4.icmp_echo_ignore_broadcasts = 1

# Log suspicious packets
net.ipv4.conf.all.log_martians = 1
net.ipv4.conf.default.log_martians = 1
EOF
    
    # Apply settings
    sysctl -p
    
    echo_info "Sysctl hardened successfully"
}

# Function: Setup Let's Encrypt SSL
configure_ssl() {
    echo_info "Setting up Let's Encrypt SSL..."
    
    # Install Certbot
    apt-get install -y certbot python3-certbot-nginx
    
    echo_warn "To obtain SSL certificate, run:"
    echo_warn "sudo certbot --nginx -d yourdomain.com"
    echo_warn "sudo certbot renew --dry-run"
    
    # Setup auto-renewal
    cat > /etc/cron.d/certbot << 'EOF'
0 */12 * * * root certbot renew --quiet --deploy-hook "docker-compose -f /opt/axiomfx/docker-compose.yml restart nginx"
EOF
    
    echo_info "SSL setup instructions provided"
}

# Function: Security audit
security_audit() {
    echo_info "Running security audit..."
    
    # Check for updates
    echo_info "Checking for security updates..."
    apt-get update
    apt-get upgrade -s | grep -i security
    
    # Check SSH configuration
    echo_info "SSH configuration:"
    grep -E "^(PermitRootLogin|PasswordAuthentication)" /etc/ssh/sshd_config
    
    # Check firewall status
    echo_info "Firewall status:"
    ufw status
    
    # Check Fail2ban status
    echo_info "Fail2ban status:"
    fail2ban-client status
    
    # Check for listening ports
    echo_info "Listening ports:"
    ss -tulpn
    
    # Check Docker security
    echo_info "Docker security:"
    docker info | grep -i security
    
    # Check file permissions
    echo_info "Critical file permissions:"
    ls -la /opt/axiomfx/deployment/env/
    
    echo_info "Security audit completed"
}

# Main execution
case "${ACTION}" in
    --all)
        configure_firewall
        configure_fail2ban
        configure_auto_updates
        configure_audit_logging
        configure_sysctl
        echo_info "All security hardening completed"
        ;;
    --configure-firewall)
        configure_firewall
        ;;
    --configure-fail2ban)
        configure_fail2ban
        ;;
    --configure-ssh)
        configure_ssh
        ;;
    --configure-ssl)
        configure_ssl
        ;;
    --audit)
        security_audit
        ;;
    *)
        echo "Usage: $0 [--all|--configure-firewall|--configure-fail2ban|--configure-ssh|--configure-ssl|--audit]"
        exit 1
        ;;
esac

echo_info "Security hardening script completed"
