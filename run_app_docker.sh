#!/bin/bash

# Define names
CONTAINER_NAME="agent-t-app"
IMAGE_NAME="agent-t-image"

echo "==========================================="
echo "   Agent T - Docker Launcher"
echo "==========================================="

# 1. Cleanup Mac Metadata (avoids build errors)
echo "🧹 Cleaning up macOS metadata files..."
find . -name "._*" -delete

# 2. Stop and Remove existing container if it exists
if [ "$(docker ps -aq -f name=$CONTAINER_NAME)" ]; then
    echo "🛑 Stopping old container '$CONTAINER_NAME'..."
    docker stop $CONTAINER_NAME
    docker rm $CONTAINER_NAME
fi

# 3. Build the Image
echo "🏗️  Building Docker Image '$IMAGE_NAME'..."
docker build -t $IMAGE_NAME .

# Check if build succeeded
if [ $? -ne 0 ]; then
    echo "❌ Build FAILED. Please check the logs above."
    exit 1
fi

# 4. Run the Container
echo "🚀 Starting Container '$CONTAINER_NAME' on port 8000..."
docker run -d --name $CONTAINER_NAME -p 8000:8000 $IMAGE_NAME

echo "==========================================="
echo "✅ SUCCESS!"
echo "   Open Docker Desktop and look for '$CONTAINER_NAME'."
echo "   App is running at: http://localhost:8000"
echo "==========================================="
