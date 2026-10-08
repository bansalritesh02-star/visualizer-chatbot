#!/bin/csh

# Copy folders into build context
cp -r ../python-chat-demon-whl/dist/ ./dist/
cp -r ../agentic_scripts/ ./agentic_scripts/
#cp -r /u/release/q1atk/QuestaOneAgenticToolkit-2026.2_a4_2-linux_x86_64 ./a1tk_installation/

# Build the Docker image
docker build -f mydocker.Dockerfile -t rockylinux-chatbot .

# Clean up
rm -rf ./dist/ ./agentic_scripts/
#rm -rf ./a1tk_installation/
