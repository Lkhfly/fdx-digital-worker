#!/usr/bin/env bash
# Deploy FDX to an existing, dedicated Ubuntu ARM64 or Amazon Linux x86 EC2 instance.
set -euo pipefail
umask 077

require_vm() {
    case "$(uname -m):$(id -un)" in
        aarch64:ubuntu)
            grep -qx 'ID=ubuntu' /etc/os-release && grep -qx 'VERSION_ID="24.04"' /etc/os-release || return 1
            ;;
        x86_64:ec2-user)
            grep -qx 'ID="amzn"' /etc/os-release && grep -qx 'VERSION_ID="2023"' /etc/os-release || return 1
            ;;
        *) return 1 ;;
    esac
    sudo -n true
}

install_ubuntu() {
    sudo apt-get update
    sudo apt-get install -y ca-certificates curl make python3.12 python3.12-venv rsync xz-utils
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
}

install_amazon_linux() {
    sudo dnf install -y ca-certificates make python3.12 python3.12-pip rsync tar gzip xz docker
    if ! command -v ngrok >/dev/null; then
        (
            fdx_download_dir=$(mktemp -d)
            trap 'rm -rf -- "$fdx_download_dir"' EXIT
            cd "$fdx_download_dir"
            curl -fsSL https://bin.ngrok.com/c/bNyj1mQVY4c/ngrok-v3-stable-linux-amd64.tgz -o ngrok.tgz
            tar -xzf ngrok.tgz ngrok
            sudo install -m 755 ngrok /usr/local/bin/ngrok
        )
    fi
}

check_vm() {
    if ! require_vm; then
        echo 'Use Ubuntu 24.04 ARM64 as ubuntu or Amazon Linux 2023 x86_64 as ec2-user, with sudo access.' >&2
        exit 1
    fi
}

prepare_vm() {
    check_vm
    echo 'Installing system packages, Docker, and ngrok on EC2.'
    if [[ $(id -un) == ec2-user ]]; then
        install_amazon_linux
    else
        install_ubuntu
    fi
    sudo systemctl enable --now docker
    sudo usermod -aG docker "$(id -un)"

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
    if ! command -v uv >/dev/null; then
        mkdir -p "$HOME/.local/bin"
        python3.12 -m venv "$HOME/.local/opt/fdx-uv"
        "$HOME/.local/opt/fdx-uv/bin/python" -m pip install uv
        ln -sf "$HOME/.local/opt/fdx-uv/bin/uv" "$HOME/.local/bin/uv"
    fi
    if [[ $(node --version 2>/dev/null || true) != v24.18.0 ]]; then
        (
            case $(uname -m) in
                x86_64)
                    fdx_node_archive=node-v24.18.0-linux-x64.tar.xz
                    fdx_node_digest=55aa7153f9d88f28d765fcdad5ae6945b5c0f98a36881703817e4c450fa76742
                    ;;
                aarch64)
                    fdx_node_archive=node-v24.18.0-linux-arm64.tar.xz
                    fdx_node_digest=58c9520501f6ae2b52d5b210444e24b9d0c029a58c5011b797bc1fe7105886f6
                    ;;
            esac
            fdx_download_dir=$(mktemp -d)
            trap 'rm -rf -- "$fdx_download_dir"' EXIT
            cd "$fdx_download_dir"
            curl -fsSLO "https://nodejs.org/dist/v24.18.0/$fdx_node_archive"
            printf '%s  %s\n' "$fdx_node_digest" "$fdx_node_archive" | sha256sum -c -
            mkdir -p "$HOME/.local/opt/node"
            tar -xJf "$fdx_node_archive" -C "$HOME/.local/opt/node" --strip-components=1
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
    local fdx_link=$1 fdx_user fdx_ngrok
    fdx_user=$(id -un)
    fdx_ngrok=$(command -v ngrok)
    sudo tee /etc/systemd/system/fdx.service >/dev/null <<EOF
[Unit]
Description=FDX demo
After=network-online.target docker.service
Wants=network-online.target
Requires=docker.service

[Service]
User=$fdx_user
WorkingDirectory=$HOME/fdx-digital-worker
Environment=PATH=$HOME/.local/bin:$HOME/.local/opt/node/bin:/usr/local/bin:/usr/bin:/bin
ExecStart=$HOME/fdx-digital-worker/.venv/bin/python $HOME/fdx-digital-worker/scripts/dev.py --production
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
User=$fdx_user
ExecStart=$fdx_ngrok http 127.0.0.1:3210 --url $fdx_link --config $HOME/.config/ngrok/ngrok.yml --traffic-policy-file $HOME/.config/fdx-demo/ngrok-policy.yml --inspect=false --log stdout
Restart=on-failure
RestartSec=5

[Install]
WantedBy=multi-user.target
EOF
    sudo systemctl daemon-reload
    sudo systemctl restart fdx.service
    curl -fs --retry 16 --retry-delay 1 --retry-connrefused http://127.0.0.1:3210/api/capabilities >/dev/null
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
    check_vm
    cd "$HOME/fdx-digital-worker"
    export PATH="$HOME/.local/bin:$HOME/.local/opt/node/bin:/usr/local/bin:$PATH"
    docker info --format '{{.Architecture}}'
    docker buildx version
    configure_credentials
    install_project_tools
    echo 'Building FDX and its isolated DeepSeek runner.'
    make -j1 setup fixtures seed build dsh-build
    finish_vm
}

finish_vm() {
    check_vm
    cd "$HOME/fdx-digital-worker"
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
    if [[ $# != 2 || ! $1 =~ ^((ubuntu|ec2-user)@)?[A-Za-z0-9][A-Za-z0-9.-]*$ || ! -f $2 ]]; then
        echo 'Usage: bash scripts/deploy_aws.sh [USER@]EC2_HOST /path/to/key.pem' >&2
        exit 2
    fi
    local fdx_repo_dir fdx_host fdx_ssh_wrapper
    fdx_repo_dir=$(cd "$(dirname "$0")/.." && pwd)
    fdx_host=$1
    if [[ $fdx_host != *@* ]]; then
        fdx_host="ubuntu@$fdx_host"
    fi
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
    --finish-vm) finish_vm ;;
    --help|-h) echo 'Usage: bash scripts/deploy_aws.sh [USER@]EC2_HOST /path/to/key.pem' ;;
    *) upload_and_deploy "$@" ;;
esac
