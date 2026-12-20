#!/usr/bin/env bash
# Deploy FDX to an existing, dedicated Ubuntu 24.04 ARM64 EC2 instance.
set -euo pipefail
umask 077

require_ubuntu() {
    if [[ $(uname -m) != aarch64 || $(id -un) != ubuntu ]] || ! grep -qx 'VERSION_ID="24.04"' /etc/os-release; then
        echo 'Use a dedicated Ubuntu 24.04 ARM64 VM and connect as ubuntu.' >&2
        exit 1
    fi
    sudo -n true
}

prepare_vm() {
    require_ubuntu
    echo 'Installing system packages, Docker, and ngrok on EC2.'
    sudo apt-get update
    sudo apt-get install -y ca-certificates curl make openssl pipx python3.12 python3.12-venv rsync xz-utils
    sudo install -m 0755 -d /etc/apt/keyrings
    sudo curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
    sudo curl -fsSL https://ngrok-agent.s3.amazonaws.com/ngrok.asc -o /etc/apt/keyrings/ngrok.asc
    sudo chmod a+r /etc/apt/keyrings/{docker,ngrok}.asc
    sudo tee /etc/apt/sources.list.d/docker.sources >/dev/null <<'EOF'
Types: deb
URIs: https://download.docker.com/linux/ubuntu
Suites: noble
Components: stable
Architectures: arm64
Signed-By: /etc/apt/keyrings/docker.asc
EOF
    printf '%s\n' 'deb [signed-by=/etc/apt/keyrings/ngrok.asc] https://ngrok-agent.s3.amazonaws.com buster main' \
        | sudo tee /etc/apt/sources.list.d/ngrok.list >/dev/null
    sudo apt-get update
    sudo apt-get install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin ngrok
    sudo systemctl enable --now docker
    sudo usermod -aG docker ubuntu

    # Add build headroom on a small VM with no existing swap.
    if [[ -z $(swapon --noheadings --show=NAME) && ! -e /swapfile-fdx ]]; then
        sudo fallocate -l 2G /swapfile-fdx
        sudo chmod 600 /swapfile-fdx
        sudo mkswap /swapfile-fdx
        sudo swapon /swapfile-fdx
        printf '%s\n' '/swapfile-fdx none swap sw 0 0' | sudo tee -a /etc/fstab >/dev/null
    fi
}

install_project_tools() {
    export PATH="$HOME/.local/bin:$HOME/.local/opt/node/bin:$PATH"
    if ! command -v uv >/dev/null; then
        pipx install uv
    fi
    if [[ $(node --version 2>/dev/null || true) != v24.18.0 ]]; then
        (
            fdx_download_dir=$(mktemp -d)
            trap 'rm -rf -- "$fdx_download_dir"' EXIT
            cd "$fdx_download_dir"
            curl -fsSLO https://nodejs.org/dist/v24.18.0/node-v24.18.0-linux-arm64.tar.xz
            printf '%s\n' '58c9520501f6ae2b52d5b210444e24b9d0c029a58c5011b797bc1fe7105886f6  node-v24.18.0-linux-arm64.tar.xz' \
                | sha256sum -c -
            mkdir -p "$HOME/.local/opt/node"
            tar -xJf node-v24.18.0-linux-arm64.tar.xz -C "$HOME/.local/opt/node" --strip-components=1
        )
    fi
    if [[ $(pnpm --version 2>/dev/null || true) != 11.16.0 ]]; then
        npm install --global --prefix "$HOME/.local" pnpm@11.16.0
    fi
}

configure_credentials() {
    local fdx_origin fdx_model_key fdx_viewer_password fdx_tunnel_token
    mkdir -p "$HOME/.config/fdx-demo" "$HOME/.config/ngrok"
    if [[ ! -s .env ]]; then
        read -r -p 'ngrok Dev Domain (host or HTTPS URL): ' fdx_origin
        fdx_origin=${fdx_origin#https://}
        fdx_origin=${fdx_origin%/}
        if [[ ! $fdx_origin =~ ^[a-z0-9][a-z0-9-]*\.ngrok-free\.(dev|app)$ ]]; then
            echo 'Copy your assigned ngrok-free.dev or ngrok-free.app domain from the ngrok dashboard.' >&2
            exit 1
        fi
        read -r -s -p 'DeepSeek API key: ' fdx_model_key
        printf '\n'
        if [[ ! $fdx_model_key =~ ^[A-Za-z0-9_-]+$ ]]; then
            echo 'Enter the DeepSeek API key from your provider account.' >&2
            exit 1
        fi
        cat >.env <<EOF
FDX_PUBLIC_ORIGIN=https://$fdx_origin
FDX_SYNTHETIC=1
FDX_DSH_ENABLED=1
FDX_DSH_LIVE_OPT_IN=1
FDX_PROVIDER=deepseek
FDX_MODEL=deepseek-flash
FDX_APPROVED_PROVIDER_HOST=api.deepseek.com
DEEPSEEK_BASE_URL=https://api.deepseek.com/anthropic
DEEPSEEK_API_KEY=$fdx_model_key
FDX_DSH_MAX_REQUESTS=6
FDX_DSH_MAX_SPEND_USD=0.10
FDX_DSH_INPUT_USD_PER_MILLION=0.30
FDX_DSH_OUTPUT_USD_PER_MILLION=1.20
EOF
        unset fdx_model_key
    fi

    local fdx_policy="$HOME/.config/fdx-demo/ngrok-policy.yml"
    if [[ ! -s $fdx_policy ]]; then
        read -r -s -p 'Choose a demo password (16–64 characters, using letters, numbers, or _@%+=.-): ' fdx_viewer_password
        printf '\n'
        if [[ ! $fdx_viewer_password =~ ^[A-Za-z0-9_@%+=.-]{16,64}$ ]]; then
            echo 'Use 16–64 characters from letters, numbers, and _@%+=.-.' >&2
            exit 1
        fi
        cat >"$fdx_policy" <<EOF
on_http_request:
  - actions:
      - type: basic-auth
        config:
          credentials:
            - "demo:$fdx_viewer_password"
EOF
        unset fdx_viewer_password
    fi

    local fdx_ngrok_config="$HOME/.config/ngrok/ngrok.yml"
    if ! grep -Eq '^[[:space:]]*authtoken:[[:space:]]+[^[:space:]]' "$fdx_ngrok_config" 2>/dev/null; then
        read -r -s -p 'ngrok Authtoken: ' fdx_tunnel_token
        printf '\n'
        if [[ ! $fdx_tunnel_token =~ ^[A-Za-z0-9_-]+$ ]]; then
            echo 'Enter the ngrok agent Authtoken from the dashboard.' >&2
            exit 1
        fi
        ngrok config add-authtoken "$fdx_tunnel_token" --config "$fdx_ngrok_config"
        unset fdx_tunnel_token
    fi
    chmod 600 .env "$fdx_policy" "$fdx_ngrok_config"
    ngrok config check --config "$fdx_ngrok_config"
}

start_services() {
    local fdx_link=$1
    sudo tee /etc/systemd/system/fdx.service >/dev/null <<'EOF'
[Unit]
Description=FDX demo
After=network-online.target docker.service
Wants=network-online.target
Requires=docker.service

[Service]
User=ubuntu
WorkingDirectory=/home/ubuntu/fdx-digital-worker
Environment=PATH=/home/ubuntu/.local/bin:/home/ubuntu/.local/opt/node/bin:/usr/local/bin:/usr/bin:/bin
ExecStart=/home/ubuntu/fdx-digital-worker/.venv/bin/python /home/ubuntu/fdx-digital-worker/scripts/dev.py --production
Restart=on-failure
RestartSec=5

[Install]
WantedBy=multi-user.target
EOF
    sudo tee /etc/systemd/system/fdx-ngrok.service >/dev/null <<EOF
[Unit]
Description=FDX password-protected HTTPS link
After=network-online.target fdx.service
Wants=network-online.target fdx.service

[Service]
User=ubuntu
ExecStart=/usr/bin/ngrok http 127.0.0.1:3210 --url $fdx_link --config /home/ubuntu/.config/ngrok/ngrok.yml --traffic-policy-file /home/ubuntu/.config/fdx-demo/ngrok-policy.yml --inspect=false --log stdout
Restart=on-failure
RestartSec=5

[Install]
WantedBy=multi-user.target
EOF
    sudo systemctl daemon-reload
    sudo systemctl restart fdx.service
    curl -fsS --retry 16 --retry-delay 1 --retry-connrefused http://127.0.0.1:3210/health >/dev/null
    sudo systemctl restart fdx-ngrok.service

    # Expect the tunnel to prompt for authentication before sharing the URL.
    local fdx_http_code attempt
    for attempt in {1..15}; do
        fdx_http_code=$(curl -s --max-time 4 -o /dev/null -w '%{http_code}' "$fdx_link/" || true)
        if [[ $fdx_http_code == 401 || $fdx_http_code == 200 ]]; then
            break
        fi
        sleep 2
    done
    if [[ $fdx_http_code != 401 ]]; then
        sudo systemctl disable --now fdx-ngrok.service
        echo "The HTTPS access check returned HTTP $fdx_http_code instead of 401. The tunnel was stopped." >&2
        echo 'On the VM run sudo journalctl -u fdx-ngrok.service -n 40 --no-pager.' >&2
        exit 1
    fi
    sudo systemctl enable fdx.service fdx-ngrok.service
    printf '\nFDX demo URL: %s\nViewer username: demo\nUse the demo password you chose.\n' "$fdx_link"
}

configure_vm() {
    require_ubuntu
    cd "$HOME/fdx-digital-worker"
    docker info --format '{{.Architecture}}'
    configure_credentials
    install_project_tools
    echo 'Building FDX and its isolated DeepSeek runner.'
    make -j1 setup fixtures seed build dsh-build
    local fdx_link
    fdx_link=$(PYTHONPATH="$PWD/apps/api:$PWD" .venv/bin/python - <<'PY'
from fdx.settings import Settings

settings = Settings()
if settings.live_blockers():
    raise SystemExit("DeepSeek settings are incomplete. Review the VM's .env file.")
if settings.web_port != 3210 or not settings.public_origin.endswith((".ngrok-free.app", ".ngrok-free.dev")):
    raise SystemExit("Use FDX web port 3210 and the HTTPS ngrok Dev Domain in FDX_PUBLIC_ORIGIN.")
print(settings.public_origin)
PY
)
    local fdx_run_live
    read -r -p 'Run the two paid synthetic DeepSeek smoke tests now? [y/N] ' fdx_run_live
    if [[ $fdx_run_live == [yY] ]]; then
        make dsh-live
    fi
    start_services "$fdx_link"
}

upload_and_deploy() (
    if [[ $# != 2 || ! $1 =~ ^[A-Za-z0-9][A-Za-z0-9.-]*$ || ! -f $2 ]]; then
        echo 'Usage: bash scripts/deploy_aws.sh EC2_PUBLIC_IP /path/to/key.pem' >&2
        exit 2
    fi
    local fdx_repo_dir fdx_host fdx_ssh_wrapper
    fdx_repo_dir=$(cd "$(dirname "$0")/.." && pwd)
    fdx_host="ubuntu@$1"
    export FDX_EC2_SSH_KEY=$2
    fdx_ssh_wrapper=$(mktemp /tmp/fdx-ssh.XXXXXX)
    trap 'rm -f -- "$fdx_ssh_wrapper"' EXIT
    cat >"$fdx_ssh_wrapper" <<'EOF'
#!/bin/sh
exec ssh -o IdentitiesOnly=yes -i "$FDX_EC2_SSH_KEY" "$@"
EOF
    chmod 700 "$fdx_ssh_wrapper"
    "$fdx_ssh_wrapper" "$fdx_host" 'bash -s -- --prepare-vm' <"$0"
    rsync -az -e "$fdx_ssh_wrapper" --include='.env.example' --exclude='.env*' \
        --exclude='.git' --exclude='.venv' --exclude='.fdx' --exclude='.cache' \
        --exclude='.next' --exclude='node_modules' --exclude='artifacts' --exclude='__pycache__' \
        --exclude='*.tsbuildinfo' "$fdx_repo_dir/" "$fdx_host:~/fdx-digital-worker/"
    "$fdx_ssh_wrapper" -t "$fdx_host" 'bash ~/fdx-digital-worker/scripts/deploy_aws.sh --configure-vm'
)

case ${1:-} in
    --prepare-vm) prepare_vm ;;
    --configure-vm) configure_vm ;;
    --help|-h) echo 'Usage: bash scripts/deploy_aws.sh EC2_PUBLIC_IP /path/to/key.pem' ;;
    *) upload_and_deploy "$@" ;;
esac
