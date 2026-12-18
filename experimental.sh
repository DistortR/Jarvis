#!/bin/sh
set -eu

cd -P -- "$(dirname -- "$0")"
root=$PWD
folder="$root/.jarvis/experimental"
launcher="${XDG_DATA_HOME:-$HOME/.local/share}/applications/jarvis-settings.desktop"

case "${1:-}" in
    --uninstall)
        if [ "${2:-}" != "--yes" ]; then
            printf 'Remove experimental models, dependencies and launcher? [y/N] '
            read -r decision
            case "$decision" in y|Y|yes) ;; *) exit 0 ;; esac
        fi
        .wake-venv/bin/python -B settings.py disable
        rm -rf -- "$folder"
        if [ -f "$launcher" ] && grep -Fxq "X-Jarvis-Project=$root" "$launcher"; then
            rm -- "$launcher"
        fi
        systemctl --user try-restart jarvis.service
        exit 0
        ;;
    --install|--gpu) ;;
    *) printf 'Usage: %s --install | --gpu | --uninstall [--yes]\n' "$0" >&2; exit 2 ;;
esac

if [ ! -x .wake-venv/bin/python ]; then
    printf 'Install the base Jarvis service with install.sh first.\n' >&2
    exit 1
fi

umask 077
mkdir -p "$folder/asr"
export UV_CACHE_DIR="$folder/cache"

download() (
    url=$1
    destination=$2
    digest=$3
    check() {
        printf '%s  %s\n' "$digest" "$1" | sha256sum --check --status
    }
    if [ -f "$destination" ] && check "$destination"; then
        exit 0
    fi
    pending=$(mktemp "$destination.XXXXXX")
    trap 'rm -f -- "$pending"' EXIT
    trap 'exit 1' HUP INT TERM
    curl --fail --location --silent --show-error --retry 2 "$url" --output "$pending"
    check "$pending"
    mv -f -- "$pending" "$destination"
)

gpu=OFF
if [ "$1" = "--gpu" ]; then gpu=ON; fi

asr=https://huggingface.co/csukuangfj/sherpa-onnx-streaming-zipformer-en-2023-06-26/resolve/672fbf1b30579d6585301139bb363f42a0ad4a24
for entry in \
    'tokens.txt 49e3c2646595fd907228b3c6787069658f67b17377c60aeb8619c4551b2316fb' \
    'encoder-epoch-99-avg-1-chunk-16-left-128.int8.onnx 563fde436d16cf7607cf408cd6b30909819d03162652ef389c2450ced3f45ac1' \
    'decoder-epoch-99-avg-1-chunk-16-left-128.onnx 7bf787f90b194b307e5a4ad6a34fadb4e748304c35f78a8d66358a05b13ee6ef' \
    'joiner-epoch-99-avg-1-chunk-16-left-128.int8.onnx d944208d660d67c8d72cd2acaeac971fa5ceb8c80e76c1968148846fedd6e297'
do
    name=${entry%% *}
    download "$asr/$name" "$folder/asr/$name" "${entry#* }"
done
uv pip install --python .wake-venv/bin/python --target "$folder/python" sherpa-onnx==2.0.4

install_launcher() {
    mkdir -p "$(dirname -- "$launcher")"
    if [ -e "$launcher" ] && ! grep -Fxq "X-Jarvis-Project=$root" "$launcher"; then
        printf 'Existing launcher is not owned by this Jarvis project: %s\n' "$launcher" >&2
        return 1
    fi
    cat > "$launcher" <<DESKTOP
[Desktop Entry]
Type=Application
Name=Jarvis Settings
Exec=qs -n -p "$root/settings.qml"
Icon=preferences-system
Terminal=false
X-Jarvis-Project=$root
DESKTOP
    chmod 644 "$launcher"
}
install_launcher

commit=7b923e60af99239b876f33c192b736623ab573cf
if [ ! -x "$folder/bin/llama-server" ] || { [ "$gpu" = ON ] && [ ! -f "$folder/gpu" ]; }; then
    download "https://codeload.github.com/ggml-org/llama.cpp/tar.gz/$commit" \
        "$folder/llama-source.tar.gz" f9de435f3b356d0be32198a3db551c100dcf2f6a4c85afb9c0f69a986a422fc0
    mkdir -p "$folder/llama-source"
    tar -xzf "$folder/llama-source.tar.gz" -C "$folder/llama-source" --strip-components=1
    cmake -S "$folder/llama-source" -B "$folder/build-$gpu" -DCMAKE_BUILD_TYPE=Release \
        -DBUILD_SHARED_LIBS=OFF -DGGML_VULKAN="$gpu" -DLLAMA_BUILD_TESTS=OFF \
        -DLLAMA_BUILD_EXAMPLES=OFF -DLLAMA_BUILD_SERVER=ON -DLLAMA_OPENSSL=OFF
    cmake --build "$folder/build-$gpu" --target llama-server --parallel 6
    mkdir -p "$folder/bin"
    install -m 700 "$folder/build-$gpu/bin/llama-server" "$folder/bin/.llama-server"
    mv -f -- "$folder/bin/.llama-server" "$folder/bin/llama-server"
    if [ "$gpu" = ON ]; then touch "$folder/gpu"; fi
fi

candidate=https://huggingface.co/ggml-org/Qwen3.5-4B-GGUF/resolve/8d43d974efc48399cb58957ad49c8b26bf5a109c
download "$candidate/Qwen3.5-4B-Q4_K_M.gguf" "$folder/Qwen3.5-4B-Q4_K_M.gguf" \
    217002fa8008ef4fc6d548353a3aebef055a96e6ff8e0e2c0953ef8254a89c14
qwen=https://huggingface.co/Qwen/Qwen3-4B-GGUF/resolve/bc640142c66e1fdd12af0bd68f40445458f3869b
download "$qwen/Qwen3-4B-Q4_K_M.gguf" "$folder/Qwen3-4B-Q4_K_M.gguf" \
    7485fe6f11af29433bc51cab58009521f205840f5b4ae3a32fa7f92e8534fdf5
printf 'Enable the features in Jarvis Settings. Models are in %s.\n' "$folder"
