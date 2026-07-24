#!/bin/bash
# Start the server in the background
source .venv/bin/activate 2>/dev/null || true
uvicorn main_sse:app --host 127.0.0.1 --port 8000 &
SERVER_PID=$!
echo "Started server with PID: $SERVER_PID"

# Wait for server to start
sleep 3

# Test the endpoint
echo "Testing /chat endpoint..."
curl -N -X POST http://127.0.0.1:8000/chat -H "Content-Type: application/json" -d '{"message":"hello"}' &
CURL_PID=$!

# Wait a bit for response
sleep 2

# Cleanup
echo "Stopping test..."
kill $CURL_PID 2>/dev/null || true
kill $SERVER_PID 2>/dev/null || true

echo "Test complete"
