# proc 与 API：关联地址、引用和生命周期

CMM 节点 `/proc/ax_proc/mem_cmm_info`，Pool 节点 `/proc/ax_proc/pool`。先检查节点是否存在，版本差异见 [平台表](platform-compatibility.md)。CMM 实现在 `kernel/osdrv/private_drv/sys/cmm/src/ax_cmm_mem.c`，打印格式见 `cmm/include/osal_mmz.h`。

通过物理地址及块大小定位块，区间使用 `[start, start + size)`；不要把末地址误认作下一块。name/token 是申请时的命名线索，不是强制所有权校验。结合复现前快照、申请调用和释放线程确认；事后地址可能已重用，查不到记录不能还原历史 owner。

| API | 能力与限制 |
|---|---|
| AX_SYS_MemGetBlockInfoByPhy | 返回缓存类型、相应虚拟地址和偏移后剩余大小；不返回 owner/token，不是全局 Pool 查询 |
| AX_SYS_MemGetBlockInfoByVirt | 在对应管理上下文反查地址/类型，不能证明释放权限 |
| AX_SYS_MemGetPartitionInfo | 查看分区布局 |
| AX_SYS_MemQueryStatus | 查看总量/已用等状态，需多次采样判断趋势 |
| AX_SYS_MemGetMaxFreeRegionInfo | 辅助判断连续空间，结合申请分区、大小和对齐 |

MemGetBlockInfoByPhy 的大小输出在 615 是 AX_U32，在 8860 是 AX_U64；按头文件声明变量，禁止用指针强转掩盖宽度差异。查询失败也可能是上下文不管理该地址，不能直接诊断为重复释放。

Pool 输出按表头识别 PoolId、BlkSize、BlkCnt、FreeCnt、MinFreeCnt、各模块引用及 ReqSize。8860 有更多模块列，VIN 列不代表存在 VIN 实现。FreeCnt=0 只说明当前无空闲块；MinFreeCnt 是历史最低值。引用计数可大于 1；只有结合多次采样、应归还的时机和代码才可判断泄漏。转 [内存定界](nomem-diagnosis.md)。
