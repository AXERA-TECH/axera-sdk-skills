#!/usr/bin/env bash
# AX8860 SDK 编译环境检查脚本（只读，不安装任何东西）。
# 输出：已满足项 / 缺失项 + 建议命令。安装动作交由用户确认后执行。
set -u

# 以 dpkg -s 检查的 apt 包
PKGS=(
    make gcc g++ gdb build-essential
    libc6:i386 lib32stdc++6 lib32z1 zlib1g-dev
    libncurses5-dev ncurses-term libncursesw5-dev
    u-boot-tools texinfo texlive gawk
    libssl-dev bc bison flex
    device-tree-compiler ninja-build podman kmod
)

# 以 command -v 检查的命令（pip cmake 与 apt cmake 二选一即可）
CMDS=(openssl dtc cmake python3 pip3)

# 以 python 导入检查的 pip 模块
PYMODS=(lxml elftools rsa Crypto)

missing_pkgs=()
missing_cmds=()
missing_pymods=()

echo "== AX8860 SDK build environment check =="

echo
echo "-- apt packages --"
for p in "${PKGS[@]}"; do
    if dpkg -s "$p" >/dev/null 2>&1; then
        echo "  [ok]   $p"
    else
        echo "  [miss] $p"
        missing_pkgs+=("$p")
    fi
done

echo
echo "-- commands --"
for c in "${CMDS[@]}"; do
    if command -v "$c" >/dev/null 2>&1; then
        echo "  [ok]   $c"
    else
        echo "  [miss] $c"
        missing_cmds+=("$c")
    fi
done

echo
echo "-- pip modules --"
for m in "${PYMODS[@]}"; do
    if python3 -c "import $m" >/dev/null 2>&1; then
        echo "  [ok]   $m"
    else
        echo "  [miss] $m"
        missing_pymods+=("$m")
    fi
done

echo
echo "-- toolchain --"
if command -v aarch64-none-linux-gnu-gcc >/dev/null 2>&1; then
    echo "  [ok]   aarch64-none-linux-gnu-gcc: $(aarch64-none-linux-gnu-gcc -dumpversion 2>/dev/null)"
else
    echo "  [miss] aarch64-none-linux-gnu-gcc (arm-gnu-toolchain-13.3.rel1-x86_64-aarch64-none-linux-gnu)"
fi

echo
echo "-- /bin/sh --"
sh_link="$(readlink -f /bin/sh 2>/dev/null || echo /bin/sh)"
echo "  /bin/sh -> $sh_link"
if [[ "$(basename "$sh_link")" == "dash" ]]; then
    echo "  [warn] /bin/sh 指向 dash，建议: sudo dpkg-reconfigure dash 并选择 No"
fi

echo
echo "== summary =="
if [[ ${#missing_pkgs[@]} -eq 0 && ${#missing_cmds[@]} -eq 0 && ${#missing_pymods[@]} -eq 0 ]]; then
    echo "all checks passed (toolchain 需另行确认 cross_arm64_glibc.mak 的 CROSS 路径)"
else
    [[ ${#missing_pkgs[@]} -gt 0 ]] && echo "missing apt packages: ${missing_pkgs[*]}"
    [[ ${#missing_cmds[@]} -gt 0 ]] && echo "missing commands:     ${missing_cmds[*]}"
    [[ ${#missing_pymods[@]} -gt 0 ]] && echo "missing pip modules:  ${missing_pymods[*]}"
    echo
    echo "建议安装（请人工确认后执行）："
    [[ ${#missing_pkgs[@]} -gt 0 ]] && echo "  sudo apt-get install -y ${missing_pkgs[*]}"
    [[ ${#missing_cmds[@]} -gt 0 ]] && echo "  # 缺失命令对应包：${missing_cmds[*]}（见文档 1.1.1 节）"
    [[ ${#missing_pymods[@]} -gt 0 ]] && echo "  sudo pip3 install ${missing_pymods[*]}"
fi
