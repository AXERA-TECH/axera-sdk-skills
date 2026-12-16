#!/bin/sh
# Scan evidence, not root causes. Compatible with POSIX/BusyBox sh.
LOG=${1:-}
if [ -z "$LOG" ] || [ ! -f "$LOG" ] || [ ! -r "$LOG" ]; then
    echo "用法: sh $0 <readable-logfile>" >&2
    exit 2
fi
# Redirection supports filenames beginning with '-'.
scan() {
    count=$(grep -Eic "$2" < "$LOG")
    printf '[%s] %s\n' "$count" "$1"
    if [ "$count" -gt 0 ]; then
        grep -Ein "$2" < "$LOG" | head -n 5
    fi
}
printf '扫描文件: %s（命中仅为线索，需结合模块和时序）\n' "$LOG"
scan '释放查找/句柄异常' 'ax_cmm_free.*fail|Block not found|BlockId[[:space:]]*:?[[:space:]]*0x[0-9a-f]+.*invalid|getblockviraddr.*fail|handle2(physaddr|poolid).*fail'
scan '归还/退出持有线索' 'giveback_to_pool|frame node virt get fail|blocks are not free|should not be unregistered'
scan '分配失败/NOMEM线索' "CMM partition memory isn't enough|mem agent malloc failed|ax_block_alloc.*fail|create pool failed|Creat user pool fail|Pool init\(.*failed|Init.*MbufPool.*fail|(^|[^[:alnum:]_])0x(800b0018|800b0118|800b0418|80070218|80110118)([^[:alnum:]_]|$)"
scan 'VIN通用失败（有VIN的平台适用，单独不证明NOMEM）' '(^|[^[:alnum:]_])0x80110180([^[:alnum:]_]|$)'
scan 'VENC缓冲满错误码线索（具体缓冲类型需查API）' '(^|[^[:alnum:]_])0x80070221([^[:alnum:]_]|$)'
scan '缓冲统计/日志上下文（表头、零值、音频不能判为VENC故障）' 'BufFull|bBuffFull'
scan 'Pool压力线索（瞬时为零不证明泄漏）' 'FreeCnt[[:space:]]*[:=][[:space:]]*0([^0-9]|$)'
scan '退出阶段' 'ivps_sched_chn_disable|session_deinit|StopRecvPic|_Deinit|Destroy'
printf '%s\n' '地址/句柄锚点（原始行号，保留64位值）：'
grep -Ein '(phyaddr[[:space:]]*=[[:space:]]*0x[0-9a-f]+|BlockId[[:space:]]*:?[[:space:]]*0x[0-9a-f]+|u32BlkId[[:space:]:=]+0x[0-9a-f]+)' < "$LOG" || :
printf '%s\n' '下一步：按 references/log-keywords.md 判读全部命中；结合 /proc/ax_proc/pool 和 mem_cmm_info 的复现前后快照。未命中不能排除内存问题。'
