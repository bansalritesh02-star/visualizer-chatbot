#!/bin/csh

# Install the Questa One Agentic Toolkit inside the container
# Prerequisites: host paths must be mounted via run_image.csh
#   /mnt/q1sfv      -> Q1SFV installation
#   /mnt/qdc        -> QDC installation
#   /mnt/q1atk_models -> embedding and reranker models

cd /u/release/q1atk/QuestaOneAgenticToolkit-2026.2_a4_2-linux_x86_64

./install --batch \
    --debug \
    --debug-q1sfv-path /mnt/q1sfv \
    --qdc-install-dir /mnt/qdc \
    --fuse \
    --fuse-fuse-url https://orw-edai.wv.mentorg.com \
    --context-rag \
    --context-rag-embedding-provider local \
    --context-rag-embedding-model-name BAAI/bge-large-en-v1.5 \
    --context-rag-embedding-model-path /mnt/q1atk_models/BAAI/bge-large-en-v1.5 \
    --context-rag-reranker-provider local \
    --context-rag-reranker-model-name cross-encoder/ms-marco-MiniLM-L-6-v2 \
    --context-rag-reranker-model-path /mnt/q1atk_models/cross-encoder/ms-marco-MiniLM-L-6-v2

echo ""
echo "a1tk installation complete."
echo "Set up environment with:"
echo "  setenv Q1ATK_HOME /u/release/q1atk/QuestaOneAgenticToolkit-2026.2_a4_2-linux_x86_64"
echo '  setenv PATH "$Q1ATK_HOME/bin:$PATH"'
