#!/bin/bash

# ===========================================
#   Agent T - Cloudflare Tunnel Launcher
# ===========================================

echo "==========================================="
echo "   Agent T - Cloudflare Tunnel"
echo "==========================================="

# Check if cloudflared is installed
if ! command -v cloudflared &> /dev/null; then
    echo "❌ cloudflared is not installed."
    echo ""
    echo "Install it with:"
    echo "  macOS:   brew install cloudflare/cloudflare/cloudflared"
    echo "  Linux:   curl -L https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-amd64 -o /usr/local/bin/cloudflared && chmod +x /usr/local/bin/cloudflared"
    echo "  Windows: Download from https://github.com/cloudflare/cloudflared/releases"
    exit 1
fi

echo "✅ cloudflared found: $(cloudflared --version)"
echo ""

# Default port
PORT=${1:-8000}

echo "🚀 Starting Cloudflare Tunnel to localhost:$PORT..."
echo ""
echo "⏳ Waiting for tunnel URL (this may take a few seconds)..."
echo ""

# Start cloudflared and capture output
# The URL appears in stderr, so we redirect it
cloudflared tunnel --url http://localhost:$PORT 2>&1 | while read line; do
    echo "$line"
    # Look for the trycloudflare.com URL
    if echo "$line" | grep -q "trycloudflare.com"; then
        URL=$(echo "$line" | grep -oE 'https://[a-zA-Z0-9-]+\.trycloudflare\.com')
        if [ ! -z "$URL" ]; then
            echo ""
            echo "==========================================="
            echo "🎉 TUNNEL ACTIVE!"
            echo ""
            echo "   Public URL: $URL"
            echo ""
            echo "   Update your .env file:"
            echo "   CALLBACK_URI_HOST=$URL"
            echo "==========================================="
        fi
    fi
done
