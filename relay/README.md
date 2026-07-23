# Relay Server Deployment Guide

This guide covers deploying the WeChat API relay server on a cloud server with a fixed IP.

## Why a Relay Server?

WeChat's Official Account API requires all calling IPs to be whitelisted. If your local IP changes frequently (home broadband, mobile office, etc.), you'd need to update the whitelist every time — which is impractical.

The relay server sits on a fixed-IP cloud server. All your local API requests go through it, so only the server's IP needs to be whitelisted — once.

## Prerequisites

- A cloud server with a fixed public IP (Tencent Cloud / Alibaba Cloud / AWS / etc.)
- SSH access (root or sudo user)
- Python 3.8+ on the server

## Architecture

```
Local script ──HTTP──▶ Relay Server (fixed IP) ──HTTPS──▶ api.weixin.qq.com
                         │
                         └── IP already whitelisted
```

## Deployment Steps

### 1. Upload relay code

```bash
scp relay_server.py root@<SERVER_IP>:/opt/wx-relay/relay_server.py
```

If the directory doesn't exist:
```bash
ssh root@<SERVER_IP> "mkdir -p /opt/wx-relay"
```

### 2. Install dependencies

```bash
ssh root@<SERVER_IP> "pip3 install flask requests"
```

### 3. Generate a secret key

```bash
python3 -c "import secrets; print(secrets.token_hex(16))"
```

Save the output — this is your `RELAY_KEY`.

### 4. Create systemd service

```bash
ssh root@<SERVER_IP> 'cat > /etc/systemd/system/wx-relay.service << "EOF"
[Unit]
Description=WeChat API Relay Server
After=network.target

[Service]
Type=simple
WorkingDirectory=/opt/wx-relay
Environment=RELAY_SECRET=<YOUR_KEY>
Environment=PORT=8080
ExecStart=/usr/bin/python3 /opt/wx-relay/relay_server.py
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
EOF
systemctl daemon-reload && systemctl enable wx-relay && systemctl start wx-relay'
```

Replace `<YOUR_KEY>` with the key from step 3.

### 5. Open firewall port

**Cloud provider security group**: Add inbound rule — TCP:8080 — allow 0.0.0.0/0

**Server local firewall**:
```bash
# firewalld (CentOS/OpenCloudOS)
firewall-cmd --permanent --add-port=8080/tcp && firewall-cmd --reload

# ufw (Ubuntu/Debian)
ufw allow 8080/tcp
```

### 6. Verify

```bash
# Local on server
ssh root@<SERVER_IP> "curl -s http://localhost:8080/health"
# Expected: {"status":"ok"}

# From your machine (external)
curl -s http://<SERVER_IP>:8080/health
# Expected: {"status":"ok"}
```

### 7. Add server IP to WeChat whitelist

1. Log in to [WeChat Official Account Platform](https://mp.weixin.qq.com)
2. Settings & Development → Basic Configuration → IP Whitelist
3. Add the server's public IP
4. Admin scans QR code to confirm

### 8. Configure local .env

```env
WECHAT_APPID=your_appid
WECHAT_SECRET=your_appsecret
RELAY_URL=http://<SERVER_IP>:8080
RELAY_KEY=<YOUR_KEY>
```

### 9. End-to-end test

```bash
curl -s -H "X-Relay-Key: <YOUR_KEY>" \
  "http://<SERVER_IP>:8080/cgi-bin/token?grant_type=client_credential&appid=<APPID>&secret=<APPSECRET>"
```

If the response contains `access_token`, everything is working!

If you see `errcode: 40164`, the server IP is not yet whitelisted — re-check step 7.

## Maintenance

```bash
# Check status
ssh root@<SERVER_IP> "systemctl status wx-relay"

# Restart
ssh root@<SERVER_IP> "systemctl restart wx-relay"

# View logs
ssh root@<SERVER_IP> "journalctl -u wx-relay -f"

# Update code
scp relay_server.py root@<SERVER_IP>:/opt/wx-relay/relay_server.py
ssh root@<SERVER_IP> "systemctl restart wx-relay"
```

## Troubleshooting

| Problem | Cause | Fix |
|---------|-------|-----|
| External access timeout | Security group or firewall blocking 8080 | Open TCP:8080 in cloud console + local firewall |
| `40164` errcode | Server IP not in WeChat whitelist | Add server IP to whitelist, admin scan to confirm |
| `41005` errcode | Multipart header forwarding issue | Ensure relay_server.py strips Content-Type/Content-Length headers |
| `403` response | Wrong or missing relay key | Check RELAY_KEY matches RELAY_SECRET on server |
| Garbled Chinese text | JSON re-serialization with ensure_ascii | Ensure relay forwards raw bytes, not re-serialized JSON |
