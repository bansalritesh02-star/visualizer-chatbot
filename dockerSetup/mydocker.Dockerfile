# Dockerfile for blank RedHat 9.7 machine
#
# Build:
#   docker -H tcp://127.0.0.1:2375 build \
#     -f mydocker.Dockerfile \
#     -t blank-machine-rh9 .

FROM rockylinux:8

# Install dependencies
RUN dnf install -y \
        curl which \
    && dnf clean all && rm -rf /var/cache/dnf

# Install uv
RUN curl -LsSf https://astral.sh/uv/install.sh | sh
ENV PATH="/root/.local/bin:${PATH}"

# Cleanup
RUN dnf clean all && rm -rf /var/cache/dnf

# Install Python 3.11
RUN dnf install -y python3.11 python3.11-pip \
    && alternatives --install /usr/bin/python3 python3 /usr/bin/python3.11 1 \
    && alternatives --set python3 /usr/bin/python3.11 \
    && ln -s /usr/bin/python3 /usr/bin/python \
    && ln -s /usr/bin/pip3.11 /usr/bin/pip \
    && dnf clean all && rm -rf /var/cache/dnf

# Install runtime dependencies and useful packages
RUN dnf install -y \
        git tcsh \
        epel-release \
        vim-X11 \
        procps-ng \
        grep \
        findutils \
        net-tools \
        wget \
        tar \
        gzip \
        make \
        gcc \
        less \
        tree \
        hostname \
    && dnf config-manager --set-enabled powertools \
    && dnf install -y xorg-x11-apps terminator tmux \
    && dnf clean all && rm -rf /var/cache/dnf

# Copy python-chat-demon-whl dist
COPY dist /TEST_DIR/dist/

# Copy agentic_scripts
COPY agentic_scripts /TEST_DIR/agentic_scripts/

# Copy setup script
COPY setup.csh /TEST_DIR/setup.csh
RUN chmod +x /TEST_DIR/setup.csh

# Copy and extract testcases
RUN mkdir -p /TEST_DIR/testcases
COPY xtrace_qdc.tgz /tmp/xtrace_qdc.tgz
RUN tar xzf /tmp/xtrace_qdc.tgz -C /TEST_DIR/testcases && rm /tmp/xtrace_qdc.tgz
COPY Arteries_debug_demo_2_q1atk_V2_t.tar.gz /tmp/Arteries_debug_demo_2_q1atk_V2_t.tar.gz
RUN tar xzf /tmp/Arteries_debug_demo_2_q1atk_V2_t.tar.gz -C /TEST_DIR/testcases && rm /tmp/Arteries_debug_demo_2_q1atk_V2_t.tar.gz

# Copy a1tk installation and install script (now mounted via run_image.csh)
#COPY a1tk_installation /TEST_DIR/a1tk_installation
#COPY install_a1tk.csh /TEST_DIR/install_a1tk.csh
#RUN chmod +x /TEST_DIR/install_a1tk.csh

# Install Node.js 20 + npm
RUN curl -L -o /tmp/node.tar.gz https://nodejs.org/dist/v20.18.0/node-v20.18.0-linux-x64.tar.gz \
    && tar xzf /tmp/node.tar.gz -C /usr/local --strip-components=1 \
    && rm /tmp/node.tar.gz
ENV PATH="/usr/local/bin:${PATH}"

# Additional packages (append here to avoid rebuilding earlier layers)
RUN dnf install -y mesa-libGL mesa-dri-drivers libxkbcommon libxkbcommon-x11 xcb-util xcb-util-image xcb-util-keysyms xcb-util-renderutil xcb-util-wm libXcomposite libXcursor libXdamage libXrandr libXtst libXinerama nss at-spi2-atk alsa-lib libdrm libgbm && dnf clean all && rm -rf /var/cache/dnf

# Install Google Chrome
RUN dnf install -y \
    https://dl.google.com/linux/direct/google-chrome-stable_current_x86_64.rpm \
    && dnf clean all && rm -rf /var/cache/dnf

# Install GitHub Copilot CLI
RUN mkdir -p /root/copilot && cd /root/copilot && npm init -y && npm install @github/copilot
ENV PATH="/root/copilot/node_modules/.bin:${PATH}"

# Shell config
COPY .cshrc /root/.cshrc
COPY .cshrc /etc/csh.cshrc

# Set up working directory
RUN mkdir -p /TEST_DIR
WORKDIR /TEST_DIR

CMD ["/bin/csh"]
