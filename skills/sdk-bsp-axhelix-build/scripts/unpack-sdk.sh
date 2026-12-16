#!/usr/bin/env bash
# AX8860 SDK 展开/校验/清理辅助脚本。
#
# 用法：
#   unpack-sdk.sh unpack <sdk_root> [-k kernel.tgz] [-u uboot.tbz2] [-a atf.zip] [-o optee.zip]
#   unpack-sdk.sh verify <sdk_root>
#   unpack-sdk.sh clean  <sdk_root>          # 强警告 + 二次确认后调用 sdk_clean.sh
set -u

usage() {
    echo "usage:"
    echo "  $0 unpack <sdk_root> [-k kernel.tar.gz] [-u u-boot.tar.bz2] [-a atf.zip] [-o optee.zip]"
    echo "  $0 verify <sdk_root>"
    echo "  $0 clean  <sdk_root>"
    exit 2
}

mode="${1:-}"; shift || true
case "$mode" in
    unpack|verify|clean) ;;
    *) usage ;;
esac

sdk_root="${1:-}"; shift || true
[[ -n "$sdk_root" && -d "$sdk_root" ]] || { echo "sdk_root 不存在: ${sdk_root:-<empty>}" >&2; usage; }

cd "$sdk_root" || exit 1

case "$mode" in
    unpack)
        extra_args=()
        while [[ $# -gt 0 ]]; do
            case "$1" in
                -k|-u|-a|-o)
                    [[ $# -ge 2 ]] || { echo "缺少 $1 参数" >&2; usage; }
                    extra_args+=("$1" "$2"); shift 2 ;;
                *) usage ;;
            esac
        done
        [[ -x ./sdk_unpack.sh ]] || { echo "未找到 ./sdk_unpack.sh" >&2; exit 1; }
        echo "== 执行 ./sdk_unpack.sh ${extra_args[*]} =="
        ./sdk_unpack.sh "${extra_args[@]}"
        echo "== 校验展开结果 =="
        "$0" verify "$sdk_root"
        ;;
    verify)
        ok=1
        for d in \
            boot/atf/arm-trusted-firmware-lts-v2.8.36 \
            boot/uboot/u-boot-2026.01 \
            boot/optee/optee_os-4.6.0 \
            kernel/linux/linux-6.18.33; do
            if [[ -d "$d" ]]; then
                echo "  [ok]   $d"
            else
                echo "  [miss] $d"
                ok=0
            fi
        done
        [[ "$ok" == 1 ]] && echo "展开结果完整" || echo "展开结果不完整，请检查 sdk_unpack.sh 是否成功"
        ;;
    clean)
        [[ -x ./sdk_clean.sh ]] || { echo "未找到 ./sdk_clean.sh" >&2; exit 1; }
        cat >&2 <<'EOF'
!! 警告：sdk_clean.sh 会删除 build/app/axcl/rootfs/boot/kernel/msp/third-party/tools 等
!! 展开产物，且不保留任何用户修改/新增的文件。
!! 执行前请务必备份私有数据。
EOF
        read -r -p "确认执行 sdk_clean.sh？输入 YES 继续: " ans
        [[ "$ans" == "YES" ]] || { echo "已取消"; exit 0; }
        ./sdk_clean.sh
        ;;
esac
