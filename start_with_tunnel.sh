#!/bin/bash

# ===========================================
#   Agent T - Full Stack Launcher
#   (App + Cloudflare Tunnel in Docker)
# ===========================================

echo "==========================================="
echo "   Agent T - Full Stack Launcher"
echo "==========================================="

# Cleanup Mac metadata files
echo "🧹 Cleaning up macOS metadata files..."
find . -name "._*" -delete 2>/dev/null

# Stop existing containers
echo "🛑 Stopping existing containers..."
docker-compose down 2>/dev/null
docker rm -f agent-t-app agentt1_cflared 2>/dev/null

# Build and start
echo "🏗️  Building and starting services..."
docker-compose up --build -d

# Wait for tunnel to start
echo ""
echo "⏳ Waiting for tunnel URL..."
sleep 5

# Get tunnel URL from logs
TUNNEL_URL=$(docker logs agentt1_cflared 2>&1 | grep -oE 'https://[a-zA-Z0-9-]+\.trycloudflare\.com' | head -1)

if [ ! -z "$TUNNEL_URL" ]; then
    echo ""
    echo "==========================================="
    echo "🎉 ALL SERVICES RUNNING!"
    echo ""
    echo "   App:    http://localhost:8000"
    echo "   Tunnel: $TUNNEL_URL"
    echo ""
    echo "   ⚠️  Update your .env file:"
    echo "   CALLBACK_URI_HOST=$TUNNEL_URL"
    echo ""
    echo "   Then restart: docker-compose restart app"
    echo "==========================================="
else
    echo ""
    echo "⏳ Tunnel still starting... check logs with:"
    echo "   docker logs agent-t-tunnel"
    echo ""
    echo "   App is running at: http://localhost:8000"
fi

echo ""
echo "📋 View logs:     docker-compose logs -f"
echo "🛑 Stop all:      docker-compose down"
