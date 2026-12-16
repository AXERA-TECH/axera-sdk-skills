# AX615 / AX8860 源码兼容表

## X6：AXHELIX SDK V0.9.0_20261126224712_NO34

以下是该交付包静态核对，不代表其他 X6 版本或板端运行状态。`msp/out/arm64_glibc/include/ax_sys_api.h` 声明 `AX_SYS_MemAlloc` / `AX_SYS_MemAllocCached` 与 `AX_SYS_MemFree` 配对，size 为 `AX_U64`；`AX_SYS_MemGetBlockInfoByPhy` 的大小输出为 `AX_U64 *`，且明确不支持 Pool block。头文件包含 `AX_POOL_GetBlock` / `AX_POOL_ReleaseBlock`，按各 API 注释核对生命周期。MemAlloc 返回的原始映射由 MemFree 处理；额外 Mmap 的映射单独 Munmap。

交付包的 `rootfs/arm64/glibc/rootfs_extend/etc/init.d/S60logservice` 启动 logserviced，`etc/logservice.conf` 的 `LOG_SERVICE_path` 默认是 `/opt/data`；这不证明目标镜像安装或运行了服务，也不证明日志子目录。先查看运行中的进程、配置和实际文件。

该包未核实 CMM/Pool 驱动实现、proc 节点和字段、日志关键字及 VIN 能力。板端先检查 `/proc/ax_proc/` 实际存在的节点及帮助，再决定采集命令；不存在时保留应用日志、串口、dmesg，并向 SDK 实现或供应方确认。扫描器命中和 615/8860 错误码只作线索，须对照 X6 日志和头文件，不能直接定性。不要由未发现 VIN header 推断模块一定不存在。

## AX615 / AX8860

依据 2026-11-17 本地 trunk 静态核对；路径相对对应 SDK。实际发布版本、项目和镜像优先。

| 项目 | AX615 | AX8860 |
|---|---|---|
| Pool/CMM proc | `/proc/ax_proc/pool`、`/proc/ax_proc/mem_cmm_info` | 同左 |
| MemGetBlockInfoByPhy 大小输出 | `AX_U32 *` | `AX_U64 *` |
| VIN/ISP | 有 VIN API 与实现 | 当前 header/msp/kernel/osdrv 未提供实现，组件 CMake 未构建 VIN/ISP |
| SDK 日志工具 | logserviced、logmesg | 同左 |
| 持久日志配置 | DTS/服务通常指定 `/etc/logservice.conf` | 同左 |

依据：`header/external/ax_sys_api.h`；`kernel/osdrv/private_drv/sys/pool/src/ax_pool_drv.c` 的 AX_POOL_PROC_NAME；`msp/component/CMakeLists.txt`；`rootfs/logservice/Makefile`。AX8860 保留 AX_ID_VIN、Pool VIN 列及通用类型，不代表模块可用。VIN 错误码仅用于有 VIN 实现的版本；其他平台先查本机头文件。

查询链：`AX_SYS_MemGetBlockInfoByPhy → ioctl → _ioctrl_get_block_status_by_phyaddr → ioctrl_get_block_byaddr → get_blockinfo_safe`，查询当前 CMM 文件上下文的记录，非全局 owner 表。两端公开 API 均无 token 输出；8860 头文件明确 Pool block 不受支持。615 还存在 takeover 恢复记录，不能假定记录全是当前进程新申请。查询失败不证明全局地址无效。

日志路径按 [采集指南](log-capture-guide.md) 发现。已核对 logctl：615 Linux 4.19、8860 Linux 6.18；615 5.10 及其他版本先读取节点帮助。已查 615 emmc/haps 等、8860 nor/nand defconfig 未启用 PSTORE；8860 emmc/haps 以合并后的 `.config` 为准。源码不证明板端服务已启动或复位后 RAM 可保留。
