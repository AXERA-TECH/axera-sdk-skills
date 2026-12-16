#!/usr/bin/env bash
# 检查 AX8860 交叉工具链，并核对 SDK 的 build/cross_arm64_glibc.mak 中 CROSS 路径。
# 只读，不修改任何文件。
set -u

EXPECT_VER="13.3"

sdk_root="${1:-}"

echo "== AX8860 toolchain check =="

# 1. 工具链是否在 PATH 中，及版本
if command -v aarch64-none-linux-gnu-gcc >/dev/null 2>&1; then
    gcc_bin="$(command -v aarch64-none-linux-gnu-gcc)"
    gcc_ver="$(aarch64-none-linux-gnu-gcc -dumpversion 2>/dev/null)"
    echo "[ok]   aarch64-none-linux-gnu-gcc 在 PATH 中: $gcc_bin"
    echo "       version: $gcc_ver"
    if [[ "$gcc_ver" != "${EXPECT_VER}"* ]]; then
        echo "       [warn] 期望版本为 arm-gnu-toolchain-${EXPECT_VER}.rel1，当前为 $gcc_ver，可能不兼容"
    fi
else
    echo "[miss] aarch64-none-linux-gnu-gcc 不在 PATH 中"
    echo "       期望安装 arm-gnu-toolchain-${EXPECT_VER}.rel1-x86_64-aarch64-none-linux-gnu"
    echo "       解压到 /usr/local/ 并把 bin 目录加入 PATH"
fi

# 2. 默认安装路径是否真的存在
default_bin="/usr/local/arm-gnu-toolchain-${EXPECT_VER}.rel1-x86_64-aarch64-none-linux-gnu/bin/aarch64-none-linux-gnu-gcc"
if [[ -x "$default_bin" ]]; then
    echo "[ok]   默认安装路径存在: $default_bin"
else
    echo "[info] 默认安装路径不存在: $default_bin"
fi

# 3. 核对 SDK 的 CROSS 配置
if [[ -n "$sdk_root" ]]; then
    cross_file="$sdk_root/build/cross_arm64_glibc.mak"
    if [[ -f "$cross_file" ]]; then
        echo
        echo "-- $cross_file --"
        cross_line="$(grep -E '^[[:space:]]*CROSS[[:space:]]*:?=' "$cross_file" | head -1)"
        echo "  $cross_line"
        # 提取 = 后内容，去掉尾随空白
        cross_val="$(echo "$cross_line" | sed -E 's/^[^=]*=[[:space:]]*//; s/[[:space:]]+$//')"
        if [[ "$cross_val" == *'$(CROSS)'* ]]; then
            echo "  [warn] CROSS 是递归变量，请人工确认其实际值"
        elif [[ -n "$cross_val" ]]; then
            # CROSS 是编译前缀（以 - 结尾），直接拼 gcc 得到编译器路径
            gcc_path="${cross_val}gcc"
            if [[ -x "$gcc_path" ]]; then
                echo "  [ok]   CROSS 指向的 gcc 存在: $gcc_path"
            else
                echo "  [miss] CROSS 指向的 gcc 不存在: $gcc_path"
                echo "        请修改 $cross_file 中的 CROSS 为实际工具链路径"
            fi
        fi
    else
        echo "[miss] 未找到 $cross_file（请确认 SDK 根目录是否正确）"
    fi
else
    echo
    echo "[info] 未提供 SDK 根目录，跳过 cross_arm64_glibc.mak 核对"
    echo "       用法: $0 /path/to/AXHELIX_SDK_Vx.x.x"
fi
