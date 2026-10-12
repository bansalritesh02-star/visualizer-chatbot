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

# Use pre-installed uv from host-mounted path
ENV PATH="/u/prod/inhouse_tools/uv/0.9.26/linux_x86_64/bin:${PATH}"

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
        vim vim-X11 \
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


# Use pre-installed Node.js from host-mounted path
ENV PATH="/u/prod/inhouse_tools/node/node-v22.12.0-linux-x64/bin:${PATH}"

# Additional packages (append here to avoid rebuilding earlier layers)
RUN dnf install -y mesa-libGL mesa-dri-drivers libxkbcommon libxkbcommon-x11 xcb-util xcb-util-image xcb-util-keysyms xcb-util-renderutil xcb-util-wm libXcomposite libXcursor libXdamage libXrandr libXtst libXinerama nss at-spi2-atk alsa-lib libdrm libgbm && dnf clean all && rm -rf /var/cache/dnf

# Install Google Chrome
RUN dnf install -y \
    https://dl.google.com/linux/direct/google-chrome-stable_current_x86_64.rpm \
    && dnf clean all && rm -rf /var/cache/dnf

# Copy visualizer-chatbot-demo-package to /opt
COPY visualizer-chatbot-demo-package /opt/visualizer-chatbot-demo-package/
RUN tar xzf /opt/visualizer-chatbot-demo-package/xtrace_qdc.tgz -C /opt/visualizer-chatbot-demo-package/ \
    && rm /opt/visualizer-chatbot-demo-package/xtrace_qdc.tgz \
    && tar xzf /opt/visualizer-chatbot-demo-package/Arteries_debug_demo_2_q1atk_V2_t.tar.gz -C /opt/visualizer-chatbot-demo-package/ \
    && rm /opt/visualizer-chatbot-demo-package/Arteries_debug_demo_2_q1atk_V2_t.tar.gz \
    && chmod -R a+rX /opt/visualizer-chatbot-demo-package
ENV PATH="/opt/visualizer-chatbot-demo-package/agentic_scripts:${PATH}"

# Shell config
COPY .cshrc /root/.cshrc
COPY .cshrc /etc/csh.cshrc

# Codex CLI config
COPY codex_config.toml /root/.codex/config.toml

# Claude Code settings
COPY claude_settings.json /root/.claude/settings.json

# Copy startup script
COPY startup.csh /opt/startup.csh
RUN chmod a+rx /opt/startup.csh \
    && mkdir -p /opt/npm-tools && chmod a+rwx /opt/npm-tools

# Set up working directory
WORKDIR /opt/visualizer-chatbot-demo-package

CMD ["/opt/startup.csh"]
